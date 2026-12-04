#!/usr/bin/env python3
"""Validate pair shape without claiming untrusted files are installed evidence.

The current house has no trusted live capture attestor. Structural validation
can reject incomplete plans and captures, but hashes in JSON cannot prove that
the pinned runtime executed or that a coordinator service step was observed.
Every supplied capture therefore remains explicitly unsupported.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

FORMAT = "warm-mailbox-installed-pair-v1"
MAX_BYTES = 1024 * 1024


def _read(path):
    raw = Path(path).read_bytes()
    if len(raw) > MAX_BYTES:
        raise ValueError("input too large")
    return json.loads(raw, object_pairs_hook=_unique), hashlib.sha256(raw).hexdigest()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _ids(rows, label, allow_empty=False):
    if not isinstance(rows, list) or (not allow_empty and not rows):
        raise ValueError(f"{label} must be a non-empty list")
    result = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]:
            raise ValueError(f"invalid {label} row")
        if row["id"] in result:
            raise ValueError(f"duplicate {label} id: {row['id']}")
        result[row["id"]] = row
    return result


def validate(plan, plan_sha, captures):
    if not isinstance(plan, dict) or plan.get("format") != FORMAT:
        raise ValueError("unknown plan format")
    planned_requests = _ids(plan.get("requests"), "planned request")
    planned_ticks = _ids(plan.get("ticks"), "planned tick")
    due_times = []
    for tick in planned_ticks.values():
        due = tick.get("due_ms")
        if type(due) is not int or due < 0:
            raise ValueError("invalid planned tick due_ms")
        due_times.append(due)
    if len(planned_ticks) < 2 or due_times != sorted(set(due_times)):
        raise ValueError("planned ticks require unique ids and increasing due_ms")

    phases = {}
    for phase, capture in captures.items():
        if phase not in {"before", "after"}:
            raise ValueError("unknown phase")
        if not isinstance(capture, dict) or capture.get("format") != FORMAT:
            raise ValueError(f"invalid {phase} capture format")
        if capture.get("phase") != phase or capture.get("plan_sha256") != plan_sha:
            raise ValueError(f"{phase} capture does not match plan")
        requests = _ids(capture.get("requests"), f"{phase} request", allow_empty=True)
        if requests.keys() != planned_requests.keys():
            raise ValueError(f"{phase} request coverage mismatch")
        ticks = _ids(capture.get("ticks"), f"{phase} tick", allow_empty=True)
        if ticks.keys() != planned_ticks.keys():
            raise ValueError(f"{phase} tick coverage mismatch")
        for row in requests.values():
            for counter in ("read_calls", "replay_applies"):
                value = row.get(counter)
                if type(value) is not int or value < 0:
                    raise ValueError(f"invalid {phase} {counter}")
        phases[phase] = {"requests": len(requests), "ticks": len(ticks)}

    if not captures:
        return {"status": "unsupported", "reason": "no capture supplied; live collection is unsupported"}
    return {
        "status": "unsupported",
        "reason": (
            "capture structure is valid, but caller-supplied hashes and rows do "
            "not attest execution of the pinned runtime or observed coordinator behavior"
        ),
        "structural_phases": phases,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan")
    parser.add_argument("--before")
    parser.add_argument("--after")
    args = parser.parse_args()
    try:
        plan, plan_sha = _read(args.plan)
        captures = {}
        for phase in ("before", "after"):
            path = getattr(args, phase)
            if path:
                captures[phase] = _read(path)[0]
        result = validate(plan, plan_sha, captures)
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        print(json.dumps({"status": "rejected", "reason": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
