"""Verified journal exports into one assigned room, never automatic publication.

Private receipts fence cooperative resident retries, not hostile same-user shells.
The native-writable copies never share an inode with the protected cached payload.

The exported bundle is the house's own journal and grows with the record, so it is
bounded by its own generous ceiling rather than by the shared file bound kept for
outside files. Each output records the bound it was written under.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import time
import uuid

from .model import require
from .record import ANCHOR, REF, Record
from .watch_recovery import FILE_LIMIT
from .files import workspace_path

META_LIMIT = 256_000
# The house's own journal bundle is written by the house into its private store
# and verified by digest, so it is bounded by its own generous ceiling instead of
# the shared file bound kept for outside files. It grows with the record; the
# checkpoint document records its size so the growth stays visible.
BUNDLE_LIMIT = 256 * 1024 * 1024
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


@contextmanager
def directory(path: Path, *, create=False):
    require(path.is_absolute(), "checkpoint path must be absolute")
    fd = os.open(path.anchor, DIRECTORY)
    try:
        for part in path.parts[1:]:
            require(part not in ("", ".", ".."), "invalid checkpoint path")
            if create:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, DIRECTORY, dir_fd=fd)
            os.close(fd); fd = child
        yield fd
    finally:
        os.close(fd)


def identity(info):
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def read_file(fd: int, name: str, limit: int) -> tuple[bytes, list]:
    handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    try:
        before = os.fstat(handle)
        require(stat.S_ISREG(before.st_mode) and before.st_size <= limit,
                "checkpoint file must be bounded and regular")
        with os.fdopen(handle, "rb", closefd=False) as source:
            # Read the file's own size, not the whole bound: a generous bundle
            # ceiling must not cost that much memory on every read.
            body = source.read(before.st_size + 1)
        require(len(body) <= limit and identity(before) == identity(os.fstat(handle)),
                "checkpoint file changed during read")
        return body, identity(before)
    finally:
        os.close(handle)


def measure_file(fd: int, name: str, limit: int) -> tuple[str, int, list]:
    """Stream-hash a bounded regular file without holding its entire body in memory."""
    handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    try:
        before = os.fstat(handle)
        require(stat.S_ISREG(before.st_mode) and before.st_size <= limit,
                "checkpoint file must be bounded and regular")
        hasher = hashlib.sha256()
        total = 0
        with os.fdopen(handle, "rb", closefd=False) as source:
            while True:
                chunk = source.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                require(total <= limit, "checkpoint file must be bounded and regular")
                hasher.update(chunk)
        require(total == before.st_size and identity(before) == identity(os.fstat(handle)),
                "checkpoint file changed during read")
        return hasher.hexdigest(), total, identity(before)
    finally:
        os.close(handle)


def _fresh_export(fd: int, house_id: str, cutoff: float, now: float) -> bool:
    job, _ = read_file(fd, "job.json", META_LIMIT)
    receipt = json.loads(job)["receipt"]
    if receipt["restored_exact_state_and_events"] is not True:
        return False
    raw, _ = read_file(fd, "checkpoint.json", META_LIMIT)
    if sha(raw) != receipt["metadata_sha256"]:
        return False
    document = json.loads(raw)
    last = datetime.fromisoformat(document["last_event_utc"])
    if document["house_id"] != house_id or last.tzinfo is None or not cutoff < last.timestamp() <= now:
        return False
    bundle = os.stat("checkpoint.bundle", dir_fd=fd, follow_symlinks=False)
    return stat.S_ISREG(bundle.st_mode) and 0 < bundle.st_size == receipt["bundle_bytes"]


def has_recent_verified_export(private: Path, house_id: str, cutoff: float, now: float) -> bool:
    """Find a completed export without reading its bundle or a resident's room."""
    root = private / "checkpoints"
    try:
        with directory(root) as parent, os.scandir(parent) as entries:
            for entry in entries:
                if re.fullmatch(r"[0-9a-f]{64}", entry.name) is None:
                    continue
                try:
                    info = entry.stat(follow_symlinks=False)
                    if not stat.S_ISDIR(info.st_mode) or info.st_mtime < cutoff:
                        continue
                    with directory(root / entry.name) as fd:
                        if _fresh_export(fd, house_id, cutoff, now):
                            return True
                except (OSError, ValueError, TypeError, KeyError, OverflowError):
                    continue
    except OSError:
        pass
    return False


def write_new(fd: int, name: str, body: bytes) -> list:
    handle = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    with os.fdopen(handle, "wb") as output:
        output.write(body); output.flush(); os.fsync(output.fileno())
        result = identity(os.fstat(output.fileno()))
    os.fsync(fd)
    return result


def save(fd: int, metadata: dict) -> None:
    body = (json.dumps(metadata, sort_keys=True, allow_nan=False, indent=2) + "\n").encode()
    require(len(body) <= META_LIMIT, "checkpoint metadata exceeds bound")
    try:
        read_file(fd, "job.json", META_LIMIT)
    except FileNotFoundError:
        pass
    temporary = ".receipt-" + uuid.uuid4().hex
    write_new(fd, temporary, body)
    os.replace(temporary, "job.json", src_dir_fd=fd, dst_dir_fd=fd)
    os.fsync(fd)


def binding(record, resident, run, task, token, requestid):
    require(isinstance(run, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}", run),
            "invalid checkpoint run")
    for value, limit in ((resident, 100), (task, 100), (token, 20000), (requestid, 200)):
        require(isinstance(value, str) and 0 < len(value) <= limit, "invalid checkpoint request")
    key = sha(requestid.encode())
    return ({"resident": resident, "run": run, "task": task, "token": token, "requestid": requestid},
            record.common / "house-home" / "checkpoints" / key,
            workspace_path(record, run))


def load(fd: int, expected: dict) -> dict:
    metadata = json.loads(read_file(fd, "job.json", META_LIMIT)[0])
    require(isinstance(metadata, dict) and metadata.get("binding") == expected,
            "checkpoint request collision or identity mismatch")
    return metadata


def guard(record: Record, expected: dict, generation: int | None = None) -> int:
    state = record.read_state()
    run = state.get("life", {}).get("runs", {}).get(expected["run"], {})
    resident = expected["resident"]
    require(run.get("status") == "active" and run.get("resident") == resident and
            type(run.get("launched_sequence")) is int and
            run.get("workspace") == "residents/" + expected["run"] and
            state["residents"].get(resident, {}).get("awake") is True,
            "checkpoint needs its active launched awake resident")
    task = state["tasks"].get(expected["task"], {})
    require(task.get("status") == "claimed" and task.get("owner") == resident and
            task.get("token") == expected["token"] and task.get("until", 0) > max(time.time(), state["at"]),
            "checkpoint needs its own unexpired task token")
    require(generation is None or task["generation"] == generation, "checkpoint task generation changed")
    return task["generation"]


def output_limit(output: dict) -> int:
    """Each output carries the bound it was written under; older jobs fall back."""
    limit = output.get("limit", FILE_LIMIT)
    return limit if isinstance(limit, int) and limit > 0 else FILE_LIMIT


def cached(fd: int, output: dict) -> bytes:
    body, _ = read_file(fd, output["cache"], output_limit(output))
    require(len(body) == output["size"] and sha(body) == output["sha256"], "cached checkpoint payload changed")
    return body


def completed(fd: int, workspace: Path, metadata: dict) -> dict | None:
    if "receipt" not in metadata:
        return None
    with directory(workspace / "evidence") as target:
        for name, output in metadata["outputs"].items():
            cached(fd, output)
            body, fingerprint = read_file(target, name, output_limit(output))
            require(fingerprint == output["delivered"] and sha(body) == output["sha256"],
                    "delivered checkpoint changed; preserve it")
    return metadata["receipt"]


def known_result(record, resident, run, task, token, requestid) -> dict | None:
    """Read-only lost-reply recovery; an accepted export outlives its task lease."""
    expected, job, workspace = binding(record, resident, run, task, token, requestid)
    try:
        with directory(job) as fd:
            try:
                metadata = load(fd, expected)
            except FileNotFoundError:
                return None
            return completed(fd, workspace, metadata)
    except FileNotFoundError:
        # Missing accepted output is not an unstarted request.
        if job.exists():
            raise
        return None


def prepare(record: Record, fd: int, job: Path, metadata: dict) -> None:
    if "outputs" in metadata:
        for output in metadata["outputs"].values():
            cached(fd, output)
        return
    exported = metadata.get("prefix")
    try:
        bundle_sha256, bundle_bytes, _ = measure_file(fd, "checkpoint.bundle", BUNDLE_LIMIT)
    except FileNotFoundError:
        exported = record.bundle(str(job / "checkpoint.bundle"))
        bundle_sha256, bundle_bytes, _ = measure_file(fd, "checkpoint.bundle", BUNDLE_LIMIT)
    handle = os.open("checkpoint.bundle", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)
    os.fsync(fd)
    # A crash after bundle creation may precede the private receipt. Recover the
    # retained prefix from its advertised refs, never export a later prefix.
    advertised = record.git("bundle", "list-heads", str(job / "checkpoint.bundle")).decode().splitlines()
    refs = dict(line.split(" ", 1)[::-1] for line in advertised)
    require(set(refs) == {REF, ANCHOR} and all(re.fullmatch(r"[0-9a-f]{40}", value) for value in refs.values()),
            "invalid checkpoint bundle refs")
    if exported is not None:
        require(exported["head"] == refs[REF] and exported["anchor"] == refs[ANCHOR],
                "retained checkpoint prefix changed")
    metadata["prefix"] = {"head": refs[REF], "anchor": refs[ANCHOR]}
    save(fd, metadata)
    # Restore the retained bundle from scratch into a fresh repo (full replay,
    # no on-disk checkpoint), then verify the canonical journal prefix matches
    # every commit, canonical event blob, and (when a recent sealed checkpoint
    # is on-chain) reduced state without replaying the full history three times.
    restore_path = Path(tempfile.mkdtemp(prefix="restore-", dir=job))
    record.git("init", "--quiet", str(restore_path))
    restored = Record(restore_path)
    receipt, state, restored_commits, restored_digest, first_at, last_at = (
        restored._restore_verified(str(job / "checkpoint.bundle"), refs[ANCHOR])
    )
    head = restored.ref(REF)
    event_count = len(restored_commits)
    require(head == refs[REF] and restored.ref(ANCHOR) == refs[ANCHOR]
            and receipt == {"head": head, "anchor": refs[ANCHOR], "events": event_count},
            "checkpoint restore did not reproduce exact state and events")
    view = Record(record.journal_root, checkpoint_dir=None)
    original_ref = view.ref
    view.ref = lambda name: refs[name] if name in refs else original_ref(name)
    view_head, view_anchor, view_commits = view._load_chain()
    require(view_head == head and view_anchor == refs[ANCHOR]
            and view_commits == restored_commits
            and view._prefix_stream_digest(view_commits) == restored_digest,
            "checkpoint restore did not reproduce exact state and events")
    checkpoint_dir = record._active_checkpoint_dir()
    if checkpoint_dir is not None:
        from . import record_checkpoint
        loaded = record_checkpoint.load_checkpoint(checkpoint_dir, view_anchor, view_commits)
        if loaded is not None and len(view_commits) - loaded[0] <= 5000:
            canonical_state = view._replay_state_from(view_commits, loaded[0], loaded[1])
            require(canonical_state == state,
                    "checkpoint restore did not reproduce exact state and events")
    shutil.rmtree(restore_path)  # Only this successfully verified, generated temporary repo.
    stem = "house-checkpoint-" + str(event_count) + "-" + job.name
    from .course import enabled as course_enabled
    # Course correction: the verified bundle stays in the private store; Git keeps the summary.
    keep_private = course_enabled(record.read_state())
    bundle_path = (".git/house-home/" + job.relative_to(record.common / "house-home").as_posix()
                   + "/checkpoint.bundle") if keep_private else "evidence/" + stem + ".bundle"
    document = {"house_id": state["house_id"], "name": state["name"], "head": head,
        "anchor": refs[ANCHOR], "events": event_count, "bundle": bundle_path,
        "bundle_sha256": bundle_sha256, "bundle_bytes": bundle_bytes,
        "first_event_utc": datetime.fromtimestamp(first_at, timezone.utc).isoformat(),
        "last_event_utc": datetime.fromtimestamp(last_at, timezone.utc).isoformat(),
        "restored_exact_state_and_events": True, "restore_receipt": receipt,
        "note": "Verified fixed journal prefix. Later events may be outside this export. "
                "Not canonical publication, rule ratification or a claim of elapsed days."}
    raw = (json.dumps(document, sort_keys=True, indent=2) + "\n").encode()
    try:
        write_new(fd, "checkpoint.json", raw)
    except FileExistsError:
        require(read_file(fd, "checkpoint.json", META_LIMIT)[0] == raw, "cached checkpoint metadata differs")
    outputs = {stem + ".json": {"cache": "checkpoint.json",
        "sha256": sha(raw), "size": len(raw), "limit": META_LIMIT}}
    if not keep_private:
        outputs[stem + ".bundle"] = {"cache": "checkpoint.bundle",
            "sha256": bundle_sha256, "size": bundle_bytes, "limit": BUNDLE_LIMIT}
    metadata["outputs"] = outputs
    metadata["result"] = {"format": "emberhall-resident-checkpoint-v1", "run": metadata["binding"]["run"],
        "task": metadata["binding"]["task"], "task_generation": metadata["task_generation"], "head": head, "anchor": refs[ANCHOR], "events": event_count,
        "bundle": document["bundle"], "metadata": "evidence/" + stem + ".json",
        "bundle_sha256": bundle_sha256, "bundle_bytes": bundle_bytes,
        "metadata_sha256": sha(raw), "restored_exact_state_and_events": True}
    save(fd, metadata)


def deliver(fd: int, target: int, metadata: dict) -> None:
    for name, output in metadata["outputs"].items():
        limit = output_limit(output)
        body = cached(fd, output)
        if "delivered" in output:
            actual, fingerprint = read_file(target, name, limit)
            require(fingerprint == output["delivered"] and actual == body, "delivered checkpoint changed; preserve it")
            continue
        if "temporary" not in output:
            # Refuse even byte-identical pre-existing files: they are not ours.
            try:
                os.stat(name, dir_fd=target, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise ValueError("checkpoint destination already exists; preserve it")
            temporary = ".checkpoint-" + uuid.uuid4().hex
            fingerprint = write_new(target, temporary, body)
            output.update(temporary=temporary, inode=fingerprint[:2])
            save(fd, metadata)  # Durable intent precedes the no-clobber link.
        temporary = output["temporary"]
        try:
            actual, fingerprint = read_file(target, name, limit)
        except FileNotFoundError:
            actual, fingerprint = read_file(target, temporary, limit)
            require(actual == body and fingerprint[:2] == output["inode"], "checkpoint temporary changed")
            os.link(temporary, name, src_dir_fd=target, dst_dir_fd=target, follow_symlinks=False)
            os.fsync(target)
            actual, fingerprint = read_file(target, name, limit)
        require(actual == body and fingerprint[:2] == output["inode"], "checkpoint destination is not this delivery")
        try:
            _, temporary_fingerprint = read_file(target, temporary, limit)
            require(temporary_fingerprint[:2] == output["inode"], "checkpoint temporary replaced")
            os.unlink(temporary, dir_fd=target); os.fsync(target)
        except FileNotFoundError:
            pass  # Crash after unlink but before the delivered receipt.
        final_body, fingerprint = read_file(target, name, limit)
        require(final_body == body and fingerprint[:2] == output["inode"], "checkpoint destination changed")
        output["delivered"] = fingerprint
        save(fd, metadata)
    metadata["receipt"] = metadata["result"]
    save(fd, metadata)


def create(record, workspace, resident, run, task, token, requestid) -> dict:
    expected, job, assigned = binding(record, resident, run, task, token, requestid)
    require(workspace == assigned, "checkpoint workspace must be its assigned private room")
    previous = known_result(record, resident, run, task, token, requestid)
    if previous is not None:
        return previous
    generation = guard(record, expected)
    with directory(assigned), directory(job, create=True) as fd:
        lock = os.open("job.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        try:
            require(stat.S_ISREG(os.fstat(lock).st_mode), "checkpoint lock must be regular")
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                metadata = load(fd, expected)
            except FileNotFoundError:
                metadata = {"binding": expected, "task_generation": generation}
                save(fd, metadata)
            previous = completed(fd, assigned, metadata)
            if previous is not None:
                return previous
            require(metadata["task_generation"] == generation, "checkpoint task generation changed")
            prepare(record, fd, job, metadata)
            with record.locked():
                guard(record, expected, metadata["task_generation"])
                with directory(assigned / "evidence", create=True) as target:
                    deliver(fd, target, metadata)
            return completed(fd, assigned, metadata)
        finally:
            os.close(lock)
