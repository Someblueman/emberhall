"""Controller-side authorization for a single already approved study copy."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from math import isfinite
from time import time

from .governance import canonical
from .model import require
from .record import Record


@dataclass(frozen=True)
class StudyCopyApproval:
    """Trusted controller data binding an input receipt to one rerun claim."""

    house_id: str
    producer: str
    recipient: str
    task: str
    generation: int
    expires_at: float
    receipt_sha256: str


def require_eligible(state: dict, *, resident: str, run: str, producer: str, task: str, at: float) -> int:
    """Return the live claim generation for an independent, launched resident."""
    require(bool(producer) and resident != producer, "study copy requires its independent recipient")
    assignment = state.get("life", {}).get("runs", {}).get(run, {})
    require(assignment.get("status") == "active" and assignment.get("resident") == resident and
            type(assignment.get("launched_sequence")) is int and
            assignment.get("workspace") == "residents/" + run and
            state["residents"].get(resident, {}).get("awake") is True,
            "study copy requires the recipient's active launched room")

    claim = state["tasks"].get(task, {})
    require(claim.get("status") == "claimed" and claim.get("owner") == resident and
            claim["until"] > at, "study copy requires the recipient's live rerun claim")
    return claim["generation"]


def require_access(
    record: Record,
    approval: StudyCopyApproval | None,
    *,
    resident: str,
    run: str,
    held_receipt: dict,
) -> None:
    """Check current eligibility or raise ValueError without delivering data.

    The controller supplies the approval from private state, the identity from
    the fixed channel, and the receipt from verification of the controller-held
    copy. Request arguments cannot supply those values. The approval binds
    SHA-256 of the receipt's canonical JSON. Call again under the journal writer
    lock immediately before making a verified copy visible in the pinned room.
    """
    require(approval is not None, "no study copy is approved")
    require(bool(approval.producer) and resident == approval.recipient and
            resident != approval.producer, "study copy requires its independent recipient")

    state = record.read_state()
    now = max(time(), state["at"])
    require(state["house_id"] == approval.house_id, "study copy belongs to another house")
    require(isfinite(approval.expires_at) and now < approval.expires_at,
            "study copy approval expired or invalid")

    generation = require_eligible(state, resident=resident, run=run, producer=approval.producer,
                                  task=approval.task, at=now)
    require(type(approval.generation) is int and generation == approval.generation,
            "study copy rerun claim generation changed")
    require(sha256(canonical(held_receipt)).hexdigest() == approval.receipt_sha256,
            "held study copy differs from the approved input receipt")
