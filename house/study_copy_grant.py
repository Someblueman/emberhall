"""Journal state for a Steward's single-use study copy grant."""
from __future__ import annotations

import re
from pathlib import Path

from .model import integer, require, string
from .study_copy_access import StudyCopyApproval, require_eligible

MAX_APPROVAL_SECONDS = 24 * 3600
CONSUMED = "study copy grant has already been consumed"
# A delivery the host refuses returns the grant this many times, then it stays spent.
FAILED_DELIVERIES = 3


def validate_grant(state: dict, grant: object) -> dict:
    require(isinstance(grant, dict) and set(grant) == {
        "source", "receipt_path", "receipt_sha256", "task", "producer", "uses", "lifetime_seconds",
    }, "invalid study copy grant fields")
    for key in ("source", "receipt_path"):
        path = string(grant, key, 4096)
        require("\x00" not in path and Path(path).is_absolute(), f"study copy {key} must be absolute")
    digest = string(grant, "receipt_sha256", 64)
    require(re.fullmatch(r"[0-9a-f]{64}", digest), "invalid study copy receipt sha256")
    require(string(grant, "producer", 100) in state["residents"], "unknown study copy producer")
    string(grant, "task", 100)
    integer(grant, "uses", 1, 1)
    integer(grant, "lifetime_seconds", 1, MAX_APPROVAL_SECONDS)
    return grant.copy()


def select(state: dict, resident: str, run: str, at: float) -> tuple[str, dict, int]:
    """Find the newest answered grant whose claim the requester can use.

    Newest first, so a replacement grant is not shadowed by an older one
    whose inputs have since gone missing."""
    needs = state.get("shelf", {}).get("needs", {})
    available = sorted(((key, need) for key, need in needs.items() if "study_copy_grant" in need),
                       key=lambda item: item[1]["closed_sequence"], reverse=True)
    consumed = False
    refusal = None
    for key, need in available:
        if "study_copy_binding" in need:
            consumed = True
            continue
        grant = need["study_copy_grant"]
        try:
            generation = require_eligible(state, resident=resident, run=run, producer=grant["producer"],
                                          task=grant["task"], at=at)
        except ValueError as error:
            if refusal is None:
                refusal = str(error)
        else:
            return key, grant, generation
    if consumed:
        raise ValueError(CONSUMED)
    raise ValueError(refusal or "no study copy is approved")


def bind(state: dict, data: dict, at: float, sequence: int) -> None:
    """Replay a controller observation, fencing consumption by the live claim."""
    require(set(data) == {"kind", "need", "run", "resident", "generation"},
            "invalid study copy binding fields")
    key = string(data, "need", 100)
    run = string(data, "run", 100)
    resident = string(data, "resident", 100)
    need = state.get("shelf", {}).get("needs", {}).get(key, {})
    grant = need.get("study_copy_grant")
    require(grant is not None, "no study copy grant for this need")
    require("study_copy_binding" not in need, CONSUMED)
    generation = require_eligible(state, resident=resident, run=run, producer=grant["producer"],
                                  task=grant["task"], at=at)
    require(type(data["generation"]) is int and generation == data["generation"],
            "study copy rerun claim generation changed")
    need["study_copy_binding"] = {"run": run, "resident": resident, "generation": generation,
                                  "expires_at": at + grant["lifetime_seconds"], "sequence": sequence}


def approval_for(state: dict, key: str) -> tuple[str, StudyCopyApproval] | None:
    need = state.get("shelf", {}).get("needs", {}).get(key, {})
    binding = need.get("study_copy_binding")
    if binding is None:
        return None
    grant = need["study_copy_grant"]
    approval = StudyCopyApproval(state["house_id"], grant["producer"], binding["resident"], grant["task"],
                                 binding["generation"], binding["expires_at"], grant["receipt_sha256"])
    return binding["run"], approval


def unbind(state: dict, data: dict) -> None:
    """Replay a refused delivery: nothing was published, so the grant is usable again."""
    require(set(data) == {"kind", "need", "run", "reason"}, "invalid study copy unbind fields")
    key = string(data, "need", 100)
    run = string(data, "run", 100)
    string(data, "reason", 500)
    need = state.get("shelf", {}).get("needs", {}).get(key, {})
    binding = need.get("study_copy_binding")
    require(binding is not None and binding["run"] == run, "no matching study copy binding")
    failures = need.get("study_copy_failures", 0) + 1
    need["study_copy_failures"] = failures
    if failures < FAILED_DELIVERIES:
        del need["study_copy_binding"]
