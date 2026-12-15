"""Record the controller's reference to one already approved study copy."""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256
import math
import os
from pathlib import Path
import shutil
from time import time

from . import study_copy_command
from .mailbox import directory, read_json, write_json
from .model import require
from .record import Record
from .study_copy_access import StudyCopyApproval, require_access
from .study_copy_command import APPROVAL_FILE, JSON_LIMIT, _verify_payload
from .study_copy_grant import MAX_APPROVAL_SECONDS

PRIVATE_SOURCE_PARTS = {".git", ".house-mailbox", ".house-residents", "house-home"}


def standalone_source(source: Path) -> Path:
    held = source.resolve(strict=True)
    require(held == source and not PRIVATE_SOURCE_PARTS.intersection(held.parts),
            "study copy source must be a standalone approved copy")
    return held


def scratch_slot(common: Path) -> Path:
    """Locate the single slot used by the fixed-channel provisioning command."""
    name = "emberhall-study-" + sha256(os.fsencode(common)).hexdigest()
    return study_copy_command.DELIVERY_ROOT.resolve() / name


def write_approval(record: Record, approval: StudyCopyApproval, *, run: str,
                   source: Path, receipt: dict) -> Path:
    """Verify and record a trusted approval for a live independent claimant.

    The controller supplies an existing grant, its deadline (at most 24 hours
    away), and the trusted receipt. Recording the reference does not copy inputs.
    A different reference requires retirement of the existing one first.
    """
    from .home import LOW_DISK_BYTES

    held = standalone_source(Path(source))
    slot = scratch_slot(record.common)
    require(not held.is_relative_to(record.root.resolve()) and not held.is_relative_to(slot),
            "study copy source must be a standalone approved copy")
    require(isinstance(receipt, dict) and receipt.get("format") == "bounded-journal-input-receipt-v1"
            and type(receipt.get("logical_bytes")) is int and receipt["logical_bytes"] > 0
            and isinstance(receipt.get("journal_head"), str), "invalid controller study copy inputs")
    now = time()
    require(type(approval.expires_at) in (int, float) and math.isfinite(approval.expires_at)
            and now < approval.expires_at,
            "study copy approval expired or invalid")
    require(approval.expires_at <= now + MAX_APPROVAL_SECONDS,
            "study copy approval must expire within 24 hours")
    require_access(record, approval, resident=approval.recipient, run=run, held_receipt=receipt)

    try:
        _verify_payload(held, receipt)
    except (KeyError, TypeError):
        raise ValueError("invalid controller study copy inputs") from None
    config = {"run": run, "approval": asdict(approval), "source": str(held), "receipt": receipt}
    with record.locked(), directory(record.common, "house-home") as private:
        require_access(record, approval, resident=approval.recipient, run=run, held_receipt=receipt)
        require(slot.resolve() == slot, "study copy scratch must be a standalone directory")
        free = shutil.disk_usage(slot if slot.is_dir() else slot.parent).free
        require(free >= LOW_DISK_BYTES + receipt["logical_bytes"],
                "study copy would cross the house disk floor")
        try:
            existing = read_json(private, APPROVAL_FILE, JSON_LIMIT)
        except FileNotFoundError:
            write_json(private, APPROVAL_FILE, config, JSON_LIMIT)
        else:
            require(existing == config, "a different study copy approval is already recorded")
    return record.common / "house-home" / APPROVAL_FILE
