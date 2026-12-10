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

    assignment = state.get("life", {}).get("runs", {}).get(run, {})
    require(assignment.get("status") == "active" and assignment.get("resident") == resident and
            type(assignment.get("launched_sequence")) is int and
            assignment.get("workspace") == "residents/" + run and
            state["residents"].get(resident, {}).get("awake") is True,
            "study copy requires the recipient's active launched room")

    task = state["tasks"].get(approval.task, {})
    require(task.get("status") == "claimed" and task.get("owner") == resident and
            task["until"] > now, "study copy requires the recipient's live rerun claim")
    require(type(approval.generation) is int and task["generation"] == approval.generation,
            "study copy rerun claim generation changed")
    require(sha256(canonical(held_receipt)).hexdigest() == approval.receipt_sha256,
            "held study copy differs from the approved input receipt")
