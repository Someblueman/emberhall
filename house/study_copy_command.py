"""Provision one previously approved study copy through the fixed mailbox."""
from __future__ import annotations

import fcntl
from hashlib import sha256
from math import isfinite
import os
from pathlib import Path
import shutil
import stat
from time import perf_counter, time

from . import study_copy_grant
from .governance import canonical
from .life import CONTROLLER
from .mailbox import directory, read_json, write_json
from .mailbox_archive import file_fingerprint
from .model import require
from .record import Record
from .study_copy_access import StudyCopyApproval, require_access


APPROVAL_FILE = "study-copy-approval.json"
RETIREMENT_FILE = "study-copy-retirement.json"
JSON_LIMIT = 64 * 1024
SLOT_FILES = {"lock", "claim.json", "receipt.json", "study-copy"}
# The recipient shell runs in a per-process TMPDIR, so a scratch under
# tempfile.gettempdir() is unreachable from it (finish 130297). /tmp is
# shared by controller and recipient shells, so delivery lands there.
DELIVERY_ROOT = Path("/tmp")
WRONG_ROOM = "study copy requires its approved recipient room"


def _slot_location(record: Record) -> tuple[Path, str, Path]:
    temporary = DELIVERY_ROOT.resolve()
    name = "emberhall-study-" + sha256(os.fsencode(record.common)).hexdigest()
    return temporary, name, temporary / name


def _approval_binding(run: str, approval: StudyCopyApproval) -> dict:
    return {
        "run": run,
        "resident": approval.recipient,
        "task": approval.task,
        "generation": approval.generation,
        "receipt_sha256": approval.receipt_sha256,
        "expires_at": approval.expires_at,
    }


def _validate_approval(raw: object) -> StudyCopyApproval:
    require(isinstance(raw, dict), "invalid controller study copy approval")
    try:
        approval = StudyCopyApproval(**raw)
    except TypeError:
        raise ValueError("invalid controller study copy approval") from None
    require(
        isinstance(approval.house_id, str) and bool(approval.house_id)
        and isinstance(approval.producer, str) and bool(approval.producer)
        and isinstance(approval.recipient, str) and bool(approval.recipient)
        and isinstance(approval.task, str) and bool(approval.task)
        and isinstance(approval.receipt_sha256, str) and bool(approval.receipt_sha256)
        and type(approval.generation) is int and approval.generation >= 0
        and type(approval.expires_at) in (int, float) and isfinite(approval.expires_at),
        "invalid controller study copy approval",
    )
    return approval


def _validate_source(raw: object) -> Path:
    require(isinstance(raw, str) and bool(raw) and "\x00" not in raw,
            "invalid controller study copy inputs")
    source = Path(raw)
    require(source.is_absolute(), "invalid controller study copy inputs")
    return source


def _parse_approval_file(private_dir: Path) -> tuple[str | None, StudyCopyApproval | None, dict | None, str | None]:
    """Return (run, approval, receipt, error_reason) without mutating files."""
    try:
        with directory(private_dir) as private:
            config = read_json(private, APPROVAL_FILE, JSON_LIMIT)
    except FileNotFoundError:
        return None, None, None, "no_approval"
    except (OSError, ValueError):
        return None, None, None, "invalid_approval"
    if not isinstance(config, dict) or set(config) != {"run", "approval", "source", "receipt"}:
        return None, None, None, "invalid_approval"
    run = config["run"]
    if not isinstance(run, str) or not run:
        return None, None, None, "invalid_approval"
    try:
        approval = _validate_approval(config["approval"])
        _validate_source(config["source"])
    except (TypeError, ValueError):
        return None, None, None, "invalid_approval"
    receipt = config["receipt"]
    if (not isinstance(receipt, dict)
            or receipt.get("format") != "bounded-journal-input-receipt-v1"
            or type(receipt.get("logical_bytes")) is not int or receipt["logical_bytes"] <= 0
            or approval.recipient == approval.producer):
        return None, None, None, "invalid_approval"
    try:
        receipt_hash = sha256(canonical(receipt)).hexdigest()
    except (TypeError, ValueError):
        return None, None, None, "invalid_approval"
    if receipt_hash != approval.receipt_sha256:
        return None, None, None, "invalid_approval"
    return run, approval, receipt, None


def _approval_status(record: Record, private_dir: Path) -> tuple[str | None, dict | None, dict]:
    """Return (retire_reason, binding, metadata). retire_reason is None while live."""
    run, approval, _receipt, parse_error = _parse_approval_file(private_dir)
    if parse_error is not None or approval is None or run is None:
        return parse_error or "invalid_approval", None, {}
    binding = _approval_binding(run, approval)
    return _retirement_reason(record.read_state(), run, approval), binding, dict(binding)


def _retirement_reason(state: dict, run: str, approval: StudyCopyApproval) -> str | None:
    now = max(time(), state["at"])
    if state["house_id"] != approval.house_id:
        return "foreign_house"
    if type(approval.expires_at) not in (int, float) or not isfinite(approval.expires_at) or now >= approval.expires_at:
        return "approval_expired"
    task = state["tasks"].get(approval.task, {})
    if task.get("status") == "done":
        return "task_finished"
    assignment = state.get("life", {}).get("runs", {}).get(run, {})
    if (assignment.get("status") != "active"
            or assignment.get("resident") != approval.recipient
            or assignment.get("workspace") != "residents/" + run):
        return "run_ended"
    if task.get("status") == "claimed" and task.get("owner") == approval.recipient:
        if type(approval.generation) is not int or task.get("generation") != approval.generation:
            return "claim_generation_changed"
        if task.get("until", 0) <= now:
            return "claim_expired"
        return None
    return "claim_ended"


def _grant_status(record: Record, key: object) -> tuple[str | None, dict | None, dict]:
    if not isinstance(key, str):
        return "invalid_grant_binding", None, {}
    state = record.read_state()
    bound = study_copy_grant.approval_for(state, key)
    if bound is None:
        return "invalid_grant_binding", None, {}
    run, approval = bound
    binding = _approval_binding(run, approval) | {"need": key}
    return _retirement_reason(state, run, approval), binding, dict(binding)


def _remove_entry(slot_path: Path, name: str) -> int:
    """Remove one entry inside the private scratch slot and return logical bytes reclaimed."""
    entry = slot_path / name
    st = entry.lstat()
    if stat.S_ISDIR(st.st_mode):
        reclaimed = 0
        for root, _dirs, files in os.walk(entry, followlinks=False):
            for filename in files:
                try:
                    file_stat = os.lstat(os.path.join(root, filename))
                except OSError:
                    continue
                if stat.S_ISREG(file_stat.st_mode):
                    reclaimed += file_stat.st_size

        def _retry(function, target, _exc):
            os.chmod(os.path.dirname(target), 0o700)
            if not os.path.islink(target):
                os.chmod(target, 0o700)
            function(target)

        shutil.rmtree(entry, onexc=_retry)
        return reclaimed
    reclaimed = st.st_size if stat.S_ISREG(st.st_mode) else 0
    entry.unlink()
    return reclaimed


def _unlink_approval(private_dir: Path) -> bool:
    try:
        with directory(private_dir) as private:
            st = os.stat(APPROVAL_FILE, dir_fd=private, follow_symlinks=False)
            if stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
                os.unlink(APPROVAL_FILE, dir_fd=private)
                return True
    except FileNotFoundError:
        return False
    return False


def retire(record: Record, private: Path | None = None) -> dict | None:
    """Retire an expired, completed, or orphaned study copy without blocking live delivery.

    Returns a structured retirement/cleanup report when files or an approval were
    removed, or None when idle, live-and-clean, or another process holds the slot lock.
    """
    started = perf_counter()
    private_dir = record.common / "house-home" if private is None else private
    approval_path = private_dir / APPROVAL_FILE
    temporary, slot_name, scratch = _slot_location(record)

    has_approval = os.path.lexists(approval_path)
    has_slot = os.path.lexists(scratch)
    if not has_approval:
        if not has_slot:
            return None
        try:
            if stat.S_ISDIR(os.lstat(scratch).st_mode) and set(os.listdir(scratch)) <= {"lock"}:
                return None
        except OSError:
            pass

    reason, _binding, metadata = _approval_status(record, private_dir)
    if not has_slot:
        if reason is None or reason == "no_approval":
            return None
        removed_approval = _unlink_approval(private_dir)
        if not removed_approval:
            return None
        return {
            "reason": reason,
            "retired_at": time(),
            "reclaimed_bytes": 0,
            "removed_approval": True,
            "removed_entries": [],
            "elapsed_seconds": perf_counter() - started,
            **metadata,
        }

    reclaimed_bytes = 0
    removed_entries: list[str] = []
    removed_approval = False
    report_reason = reason
    grant_slot = False
    try:
        with directory(temporary, slot_name) as slot:
            require(not os.fstat(slot).st_mode & 0o077, "study copy scratch must be private")
            descriptor = os.open("lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=slot)
            with os.fdopen(descriptor, "rb+") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return None
                # Re-evaluate under slot/lock so live approval rotation or expiry
                # cannot race with pre-lock inspection.
                files = set(os.listdir(slot))
                payload = files - {"lock"}
                claim = None
                if "claim.json" in files:
                    try:
                        claim = read_json(slot, "claim.json", JSON_LIMIT)
                    except (OSError, ValueError):
                        pass
                grant_slot = isinstance(claim, dict) and "need" in claim
                if grant_slot:
                    reason, binding, metadata = _grant_status(record, claim["need"])
                else:
                    reason, binding, metadata = _approval_status(record, private_dir)
                if reason is None:
                    if not payload:
                        return None
                    if grant_slot and "study-copy" not in files:
                        stale = sorted(payload)
                        report_reason = "interrupted_stage_cleaned"
                    elif claim == binding:
                        stale = sorted(files - SLOT_FILES)
                        report_reason = "interrupted_stage_cleaned"
                    else:
                        stale = sorted(payload)
                        report_reason = "stale_slot_cleared"
                    for name in stale:
                        reclaimed_bytes += _remove_entry(scratch, name)
                        removed_entries.append(name)
                else:
                    report_reason = reason
                    for name in sorted(payload):
                        reclaimed_bytes += _remove_entry(scratch, name)
                        removed_entries.append(name)
                    if not grant_slot and reason != "no_approval":
                        removed_approval = _unlink_approval(private_dir)
    except FileNotFoundError:
        if not grant_slot and reason is not None and reason != "no_approval":
            removed_approval = _unlink_approval(private_dir)

    if not removed_approval and not removed_entries:
        return None
    return {
        "reason": report_reason,
        "retired_at": time(),
        "reclaimed_bytes": reclaimed_bytes,
        "removed_approval": removed_approval,
        "removed_entries": removed_entries,
        "elapsed_seconds": perf_counter() - started,
        **metadata,
    }


def _load_approval(record: Record, run: str) -> tuple[StudyCopyApproval, Path, dict] | None:
    try:
        with directory(record.common, "house-home") as private:
            config = read_json(private, APPROVAL_FILE, JSON_LIMIT)
    except FileNotFoundError:
        return None
    require(isinstance(config, dict) and set(config) == {"run", "approval", "source", "receipt"},
            "invalid controller study copy approval")
    require(isinstance(config["run"], str) and bool(config["run"]),
            "invalid controller study copy approval")
    require(config["run"] == run, WRONG_ROOM)
    approval = _validate_approval(config["approval"])
    source = _validate_source(config["source"])
    receipt = config["receipt"]
    require(isinstance(receipt, dict) and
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


def _held_source(record: Record, source: Path) -> Path:
    held = source.resolve(strict=True)
    require(held == source and not held.is_relative_to(record.root.resolve()) and
            not {".git", ".house-mailbox", ".house-residents", "house-home"}.intersection(held.parts),
            "study copy source must be a standalone approved copy")
    return held


def grant_inputs(record: Record, grant: dict) -> tuple[Path, dict]:
    """Check the controller-local inputs at grant admission and before binding."""
    source = _validate_source(grant["source"])
    require(source.is_dir(), "study copy source must be an existing directory")
    held = _held_source(record, source)
    require(not held.is_relative_to(_slot_location(record)[2]),
            "study copy source must be a standalone approved copy")
    receipt_path = Path(grant["receipt_path"])
    with directory(receipt_path.parent) as fd:
        receipt = read_json(fd, receipt_path.name, JSON_LIMIT)
    require(isinstance(receipt, dict) and receipt.get("format") == "bounded-journal-input-receipt-v1" and
            type(receipt.get("logical_bytes")) is int and receipt["logical_bytes"] > 0 and
            isinstance(receipt.get("journal_head"), str),
            "invalid controller study copy inputs")
    require(sha256(canonical(receipt)).hexdigest() == grant["receipt_sha256"],
            "held study copy differs from the approved input receipt")
    return held, receipt


def _deliver(record: Record, approval: StudyCopyApproval, resident: str, run: str,
             source: Path, receipt: dict, scratch: Path, *, read_only: bool = False) -> None:
    try:
        from .study_copy_delivery import DeliveryRefused, deliver
    except ImportError:
        raise ValueError("the reviewed study copy delivery helper is not installed") from None
    held = _held_source(record, source)
    try:
        deliver(record, approval, resident=resident, run=run, hold_dir=held,
                expected_receipt=receipt, recipient_scratch=scratch, read_only=read_only,
                receipt_of=lambda path: _verify_payload(path, receipt))
    except DeliveryRefused as error:
        raise ValueError(error.reason) from None


def provision(record: Record, resident: str, run: str) -> dict:
    from .home import LOW_DISK_BYTES

    started = perf_counter()
    try:
        legacy = _load_approval(record, run)
    except ValueError as error:
        if str(error) != WRONG_ROOM:
            raise
        # An approval file for another room must not block a shelf grant.
        state = record.read_state()
        try:
            study_copy_grant.select(state, resident, run, max(time(), state["at"]))
        except ValueError:
            raise error from None
        legacy = None
    if legacy is None:
        state = record.read_state()
        study_copy_grant.select(state, resident, run, max(time(), state["at"]))
    else:
        approval, source, receipt = legacy
        require_access(record, approval, resident=resident, run=run, held_receipt=receipt)
    temporary, name, scratch = _slot_location(record)
    target = scratch / "study-copy"
    with directory(temporary, name, create=True) as slot:
        require(not os.fstat(slot).st_mode & 0o077, "study copy scratch must be private")
        descriptor = os.open("lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=slot)
        with os.fdopen(descriptor, "rb+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if legacy is None:
                state = record.read_state()
                key, grant, generation = study_copy_grant.select(state, resident, run, max(time(), state["at"]))
            files = set(os.listdir(slot))
            require(files <= SLOT_FILES, "an interrupted study copy still occupies the scratch slot")
            if legacy is None:
                require(files == {"lock"}, "the study copy scratch slot is assigned to another approval")
                source, receipt = grant_inputs(record, grant)
                repeated = False
            else:
                require_access(record, approval, resident=resident, run=run, held_receipt=receipt)
                binding = _approval_binding(run, approval)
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
                if legacy is None:
                    # Verify the held bytes before spending the grant, so a
                    # changed or incomplete source refuses without consuming it.
                    _verify_payload(source, receipt)
                    record.append("life", CONTROLLER, {"kind": "study-copy-bind", "need": key,
                                                       "run": run, "resident": resident, "generation": generation})
                    _run, approval = study_copy_grant.approval_for(record.read_state(), key)
                    binding = _approval_binding(run, approval) | {"need": key}
                try:
                    write_json(slot, "claim.json", binding, JSON_LIMIT)
                    _deliver(record, approval, resident, run, source, receipt, scratch, read_only=legacy is None)
                except (OSError, ValueError) as error:
                    if legacy is None and not os.path.lexists(target):
                        # Nothing reached the recipient: return the grant
                        # (up to FAILED_DELIVERIES times) and free the slot.
                        record.append("life", CONTROLLER, {"kind": "study-copy-unbind", "need": key,
                                                           "run": run, "reason": str(error)[:500]})
                        try:
                            os.unlink("claim.json", dir_fd=slot)
                        except FileNotFoundError:
                            pass
                    raise
            with record.locked():
                require_access(record, approval, resident=resident, run=run, held_receipt=receipt)
                write_json(slot, "receipt.json", receipt, JSON_LIMIT)

    return {"copy": str(target), "receipt": str(scratch / "receipt.json"),
            "receipt_sha256": approval.receipt_sha256, "expires_at": approval.expires_at,
            "journal_head": receipt["journal_head"], "retained_bytes": receipt["logical_bytes"],
            "free_bytes_before": free_bytes, "disk_floor_bytes": LOW_DISK_BYTES,
            "provisioning_seconds": perf_counter() - started, "already_published": repeated}
