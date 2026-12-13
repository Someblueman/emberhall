"""Provision one previously approved study copy through the fixed mailbox."""
from __future__ import annotations

import fcntl
from hashlib import sha256
import os
from pathlib import Path
import shutil
import stat
from time import perf_counter

from .governance import canonical
from .mailbox import directory, read_json, write_json
from .mailbox_archive import file_fingerprint
from .model import require
from .record import Record
from .study_copy_access import StudyCopyApproval, require_access


APPROVAL_FILE = "study-copy-approval.json"
JSON_LIMIT = 64 * 1024
SLOT_FILES = {"lock", "claim.json", "receipt.json", "study-copy"}
# The recipient shell runs in a per-process TMPDIR, so a scratch under
# tempfile.gettempdir() is unreachable from it (finish 130297). /tmp is
# shared by controller and recipient shells, so delivery lands there.
DELIVERY_ROOT = Path("/tmp")


def _load_approval(record: Record, run: str) -> tuple[StudyCopyApproval, Path, dict]:
    try:
        with directory(record.common, "house-home") as private:
            config = read_json(private, APPROVAL_FILE, JSON_LIMIT)
    except FileNotFoundError:
        raise ValueError("no study copy is approved") from None
    require(isinstance(config, dict) and set(config) == {"run", "approval", "source", "receipt"},
            "invalid controller study copy approval")
    require(config["run"] == run, "study copy requires its approved recipient room")
    try:
        approval = StudyCopyApproval(**config["approval"])
        source = Path(config["source"])
    except TypeError:
        raise ValueError("invalid controller study copy approval") from None
    receipt = config["receipt"]
    require(source.is_absolute() and isinstance(receipt, dict) and
            receipt.get("format") == "bounded-journal-input-receipt-v1" and
            type(receipt.get("logical_bytes")) is int and receipt["logical_bytes"] > 0,
            "invalid controller study copy inputs")
    return approval, source, receipt


def _hash_regular(path: Path) -> tuple[int, str]:
    require(stat.S_ISREG(path.lstat().st_mode), "study copy entries must be regular files")
    return file_fingerprint(path)


def _verify_payload(path: Path, expected: dict) -> dict:
    """Check the approved byte identities in the pinned runtime, which has no scripts package."""
    require(stat.S_ISDIR(path.lstat().st_mode), "study copy must be a directory")
    names = {"journal.bundle", "runs"}
    accounting = expected["input_accounting"]
    if accounting is not None:
        names.add("inputs.json")
    require({item.name for item in path.iterdir()} == names,
            "study copy entries differ from the approved receipt")

    bundle = _hash_regular(path / "journal.bundle")
    require(bundle == (expected["journal_bundle"]["bytes"], expected["journal_bundle"]["sha256"]),
            "study copy bundle differs from the approved receipt")
    if accounting is not None:
        require(_hash_regular(path / "inputs.json") == (accounting["bytes"], accounting["sha256"]),
                "study copy input accounting differs from the approved receipt")

    runs = path / "runs"
    require(stat.S_ISDIR(runs.lstat().st_mode), "study copy runs must be a directory")
    manifest = _hash_regular(runs / "manifest.json")
    require(manifest[1] == expected["runs"]["manifest_sha256"],
            "study copy run manifest differs from the approved receipt")
    # Match the receipt's depth-first tree traversal, including empty directories.
    digest, run_bytes = sha256(), 0
    pending = [runs]
    while pending:
        for item in sorted(pending.pop().iterdir()):
            relative, mode = item.relative_to(runs).as_posix(), item.lstat().st_mode
            if stat.S_ISDIR(mode):
                row = [relative, "directory"]
                pending.append(item)
            else:
                require(stat.S_ISREG(mode), "study copy runs must contain regular files and directories")
                size, checksum = file_fingerprint(item)
                row = [relative, "file", size, checksum]
                run_bytes += size
            digest.update(canonical(row) + b"\n")
    require((run_bytes, digest.hexdigest()) == (expected["runs"]["bytes"], expected["runs"]["tree_sha256"]),
            "study copy run tree differs from the approved receipt")
    accounted_bytes = 0 if accounting is None else accounting["bytes"]
    require(bundle[0] + run_bytes + accounted_bytes == expected["logical_bytes"],
            "study copy byte count differs from the approved receipt")
    return expected


def _deliver(record: Record, approval: StudyCopyApproval, resident: str, run: str,
             source: Path, receipt: dict, scratch: Path) -> None:
    try:
        from .study_copy_delivery import DeliveryRefused, deliver
    except ImportError:
        raise ValueError("the reviewed study copy delivery helper is not installed") from None
    held = source.resolve(strict=True)
    require(held == source and not held.is_relative_to(record.root.resolve()) and
            not {".git", ".house-mailbox", ".house-residents", "house-home"}.intersection(held.parts),
            "study copy source must be a standalone approved copy")
    try:
        deliver(record, approval, resident=resident, run=run, hold_dir=held,
                expected_receipt=receipt, recipient_scratch=scratch,
                receipt_of=lambda path: _verify_payload(path, receipt))
    except DeliveryRefused as error:
        raise ValueError(error.reason) from None


def provision(record: Record, resident: str, run: str) -> dict:
    from .home import LOW_DISK_BYTES

    started = perf_counter()
    approval, source, receipt = _load_approval(record, run)
    require_access(record, approval, resident=resident, run=run, held_receipt=receipt)
    temporary = DELIVERY_ROOT.resolve()
    name = "emberhall-study-" + sha256(os.fsencode(record.common)).hexdigest()
    scratch = temporary / name
    target = scratch / "study-copy"
    binding = {"run": run, "resident": resident, "task": approval.task,
               "generation": approval.generation, "receipt_sha256": approval.receipt_sha256,
               "expires_at": approval.expires_at}
    with directory(temporary, name, create=True) as slot:
        require(not os.fstat(slot).st_mode & 0o077, "study copy scratch must be private")
        descriptor = os.open("lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=slot)
        with os.fdopen(descriptor, "rb+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            require_access(record, approval, resident=resident, run=run, held_receipt=receipt)
            files = set(os.listdir(slot))
            require(files <= SLOT_FILES, "an interrupted study copy still occupies the scratch slot")
            repeated = "study-copy" in files
            if "claim.json" in files:
                require(read_json(slot, "claim.json", JSON_LIMIT) == binding,
                        "the study copy scratch slot is assigned to another approval")
            else:
                require(files == {"lock"}, "the study copy scratch slot has no approval binding")
            free_bytes = shutil.disk_usage(scratch).free
            if repeated:
                _verify_payload(target, receipt)
            else:
                require(free_bytes >= LOW_DISK_BYTES + receipt["logical_bytes"],
                        "study copy would cross the house disk floor")
                write_json(slot, "claim.json", binding, JSON_LIMIT)
                _deliver(record, approval, resident, run, source, receipt, scratch)
            with record.locked():
                require_access(record, approval, resident=resident, run=run, held_receipt=receipt)
                write_json(slot, "receipt.json", receipt, JSON_LIMIT)

    return {"copy": str(target), "receipt": str(scratch / "receipt.json"),
            "receipt_sha256": approval.receipt_sha256, "expires_at": approval.expires_at,
            "journal_head": receipt["journal_head"], "retained_bytes": receipt["logical_bytes"],
            "free_bytes_before": free_bytes, "disk_floor_bytes": LOW_DISK_BYTES,
            "provisioning_seconds": perf_counter() - started, "already_published": repeated}
