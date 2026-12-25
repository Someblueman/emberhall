"""A serialized action worker, a checkpoint worker and bounded read-only source inspectors."""
from __future__ import annotations

import argparse
import copy
from dataclasses import dataclass, replace
import fcntl
import hashlib
import json
import math
import os
import stat
from pathlib import Path
import subprocess
import sys
import time

from .mailbox import directory, read_json, write_json, parse, MAX_RESPONSE, ERRORS, ID
from .record import Record
from . import mailbox, record_work
from .providers import install_after_review, review_load_changed, review_queue_changed, warm_workers_changed
from .resident_actions import ACTIONS, execute, known_result, parse as parse_action
from .review_clock import pending_review
from .files import workspace_path
from .watch import group_members, group_stopped, kill_group

LIMIT = MAX_RESPONSE + 300_000
# A responsive coordinator gives source reviewers a retryable answer even when
# the inspection lane is saturated or an inspector is still running.
INSPECT_REPLY_SECONDS = 30
JOB_CACHE_ENTRIES = 65_536
JOB_CACHE_BYTES = 64_000_000
ACTIVE_AUDIT_SECONDS = 30.0
STABLE_READ_ATTEMPTS = 4
RETAINED_READS = {"status", "wake-prompt"}
JOURNAL_READ_JOBS = getattr(mailbox, "JOURNAL_READ_JOBS", frozenset())
RETAINED_MARKER = "--retained-read-worker"
RETAIN_READS_ENV = "EMBERHALL_RETAIN_MAILBOX_READS"
READER_SLOTS = ("reader.lock", "reader-1.lock")
# Keep two event-free retained inspection workers. Overflow still uses the
# lane's ordinary cold slots.
INSPECTION_READERS = READER_SLOTS
BOOT = "import sys;sys.path.insert(0,sys.argv[1]);from house.mailbox_jobs import main;raise SystemExit(main(sys.argv[2:]))"


def record_arguments(record: Record) -> list[str]:
    """Carry the coordinator's source and optional journal to a trusted child."""
    args = ["--repo", str(record.root)]
    if record.journal_root != record.root:
        args.extend(["--journal-root", str(record.journal_root)])
    return args


@dataclass(frozen=True)
class ReadWorker:
    process: subprocess.Popen
    runtime: str
    digest: str
    marker: str
    inspection: bool


class ColdInspection(Exception):
    """A retained inspection needs a fresh process and a full replay."""


class ReaderRecord(Record):
    inspection = False

    def _verified_read(self, *, extension_only: bool = False):
        return self._verify_for_worker(super()._verified_read, extension_only=extension_only)

    def _verified_state(self, *, extension_only: bool = False):
        return self._verify_for_worker(super()._verified_state, extension_only=extension_only)

    def _verify_for_worker(self, verify, *, extension_only: bool):
        if not self.inspection:
            return verify(extension_only=extension_only)
        try:
            verified = verify(extension_only=True)
        except (*ERRORS, subprocess.SubprocessError) as error:
            raise ColdInspection from error
        if not warm_workers_changed(verified[0]):
            raise ColdInspection
        return verified


def write(path: Path, value: dict):
    with directory(path.parent) as parent:
        write_json(parent, path.name, value, LIMIT)


def read(path: Path):
    with directory(path.parent) as parent:
        return read_json(parent, path.name, LIMIT)


def publish_target(record: Record, item: dict) -> str | None:
    """Return the target for a parsed publish request; other actions are not deduped."""
    try:
        args = parse(item["argv"], record.root,
                     workspace_path(record, item["run"]), item["resident"])
    except (*ERRORS, SystemExit):
        return None
    if args.command == "integrate" and args.publish and not args.inspect:
        return args.target
    return None


def publish_owner_precedes(owner: dict, item: dict) -> bool:
    """Running work owns its process; queued work follows one stable order."""
    return owner["id"] != item["id"] and (
        owner["status"] == "running" or (owner["status"] == "queued" and
        (owner["created_at"], owner["id"]) < (item["created_at"], item["id"])))


def pending_publish(record: Record, request: dict, target: str):
    """Find a running or earlier queued publish of the same contribution."""
    matches = []
    for item in active_jobs(record):
        if (not publish_owner_precedes(item, request) or
                publish_target(record, item) != target):
            continue
        # The worker writes its terminal action response before the coordinator
        # marks job.json done. Once that response exists, retries must not report
        # the acceptance as pending.
        action_result = record.common / "house-home" / "jobs" / item["id"] / "result.json"
        if action_result.exists():
            try:
                response = read(action_result)
            except (OSError, ValueError, TypeError):
                continue
            detail = response.get("result") if isinstance(response, dict) else None
            if not (response.get("ok") is True and isinstance(detail, dict) and
                    detail.get("status") == "in-progress"):
                continue
            # This is an interrupted duplicate response, not an action worker.
            continue
        matches.append(item)
    return min(matches, key=lambda item: (item["status"] != "running",
               item["created_at"], item["id"])) if matches else None


def duplicate_response(record: Record, item: dict, owner: dict):
    """Persist a prompt, nonterminal answer while the original publish is pending."""
    path = record.common / "house-home" / "jobs" / item["id"]
    response = {"ok": True, "result": {
        "status": "in-progress", "contribution": publish_target(record, item),
        "intent": "publish", "existing_job": owner["id"],
        "existing_status": owner["status"], "existing_resident": owner["resident"],
        "note": ("an equivalent publish for this contribution is already queued or running; "
                 "observe its terminal receipt instead of waiting behind it. Queued work is "
                 "cancelled if its requesting run exits before it starts. This answer is "
                 "not a terminal outcome. If that work "
                 "fails or is interrupted, submit a new request id.")}}
    write(path / "result.json", response)
    item.update(status="done", finished_at=time.time(), duplicate_of=owner["id"])
    write(path / "job.json", item)
    _forget_active(record, item["id"])


def remove_result(path: Path):
    with directory(path.parent) as parent:
        try:
            os.unlink(path.name, dir_fd=parent)
            os.fsync(parent)
        except FileNotFoundError:
            pass


def repair_duplicate(record: Record, item: dict) -> bool:
    """Finish or reopen a duplicate admission interrupted between durable writes."""
    path = record.common / "house-home" / "jobs" / item["id"]
    result_path = path / "result.json"
    marker = item.get("duplicate_of")
    response = None
    if result_path.exists():
        try:
            candidate = read(result_path)
        except (OSError, ValueError, TypeError):
            candidate = None
        detail = candidate.get("result") if isinstance(candidate, dict) else None
        if isinstance(detail, dict) and detail.get("status") == "in-progress":
            response = candidate
            marker = marker or detail.get("existing_job")
    if not marker:
        return False
    owner = None
    if isinstance(marker, str) and ID.fullmatch(marker):
        try:
            candidate = read(record.common / "house-home" / "jobs" / marker / "job.json")
        except FileNotFoundError:
            candidate = None
        if (isinstance(candidate, dict) and candidate.get("id") == marker
                and publish_owner_precedes(candidate, item)):
            owner = candidate
    target = publish_target(record, item)
    if owner is not None and target is not None and publish_target(record, owner) == target:
        owner_result = record.common / "house-home" / "jobs" / owner["id"] / "result.json"
        if not owner_result.exists():
            if response is None:
                duplicate_response(record, item, owner)
            else:
                detail = response["result"]
                if detail.get("existing_status") != owner["status"]:
                    detail["existing_status"] = owner["status"]
                    write(result_path, response)
                item.update(status="done", finished_at=item.get("finished_at", time.time()),
                            duplicate_of=owner["id"])
                write(path / "job.json", item)
                _forget_active(record, item["id"])
            return True
    # A terminal or missing owner makes an old in-progress answer stale. Clear
    # it before reopening the same exact request for normal serialized work.
    if response is not None or item.get("duplicate_of"):
        remove_result(result_path)
        item.pop("duplicate_of", None)
        item.pop("finished_at", None)
        item["status"] = "queued"
        _register_active(record, item["id"])
        write(path / "job.json", item)
    return False


def pending_inspection(record: Record, run: str, resident: str, argv: list[str]) -> str | None:
    """Reuse unfinished work only when the fixed resident and inspection options match."""
    if argv[:1] != ["integrate"] or "--inspect" not in argv:
        return None
    try:
        args = parse_action(argv, resident)
    except (ValueError, SystemExit):
        return None
    if not args.inspect or args.preview:
        # A merge preview depends on the current source head, so never reuse one.
        return None
    args.request = None
    matches = []
    for item in active_jobs(record):
        if (item["run"] != run or item["resident"] != resident or item["status"] not in {"queued", "running"}
                or item["argv"][:1] != ["integrate"] or "--inspect" not in item["argv"]):
            continue
        try:
            other = parse_action(item["argv"], resident)
        except (ValueError, SystemExit):
            continue
        other.request = None
        if args == other:
            matches.append(item)
    if matches:
        owner = min(matches, key=lambda item: (item["status"] != "running", item["created_at"], item["id"]))
        return owner["id"]
    return None


def enqueue(record: Record, run: str, argv: list[str], requestid: str) -> str:
    job = hashlib.sha256(requestid.encode()).hexdigest()
    root = record.common / "house-home" / "jobs"
    path = root / job
    metadata = path / "job.json"
    if metadata.exists():
        item = read(metadata)
        if item["run"] != run or item["argv"] != argv or item["requestid"] != requestid:
            raise ValueError("job id reused with different content")
        # A retry must never replace durable process ownership with a duplicate
        # answer, even if another admission was interrupted after its queued write.
        if item["status"] == "running":
            _register_active(record, job)
            record._mailbox_jobs_pending = True
            return job
        if repair_duplicate(record, item):
            return job
        if item["status"] == "done":
            return job
    else:
        resident = record.read_state()["life"]["runs"][run]["resident"]
        existing = pending_inspection(record, run, resident, argv)
        if existing is not None:
            record._mailbox_jobs_pending = True
            return existing
        runtime = Path(getattr(record, "_mailbox_runtime", ""))
        if not runtime.is_file() or runtime.is_symlink():
            raise ValueError("coordinator has no trusted pinned job runtime")
        root.mkdir(mode=0o700, exist_ok=True)
        path.mkdir(mode=0o700, exist_ok=True)
        item = {"id": job, "run": run, "resident": resident, "argv": argv,
                "requestid": requestid, "runtime": str(runtime),
                "runtime_sha256": hashlib.sha256(runtime.read_bytes()).hexdigest(),
                "status": "queued", "created_at": time.time()}
        _register_active(record, job)
        write(metadata, item)

    target = publish_target(record, item)
    owner = pending_publish(record, item, target) if target is not None else None
    if owner is not None:
        duplicate_response(record, item, owner)
    if item["status"] == "queued":
        record._mailbox_jobs_pending = True
    return job


def result(record: Record, job: str):
    path = record.common / "house-home" / "jobs" / job
    metadata = read(path / "job.json")
    if metadata["status"] == "done":
        return read(path / "result.json")
    if metadata["argv"][0] != "integrate" or "--inspect" not in metadata["argv"]:
        return None
    wait_seconds = time.time() - metadata["created_at"]
    if wait_seconds < INSPECT_REPLY_SECONDS:
        return None
    args = action_args(record, metadata)
    if args.command != "integrate" or not args.inspect:
        return None

    order = (metadata["created_at"], metadata["id"])
    jobs_ahead = sum(
        item["status"] != "done" and (item["created_at"], item["id"]) < order
        for item in active_jobs(record)
    )
    queued = metadata["status"] == "queued"
    reply = {
        "run": args.target,
        "status": "queue-wait" if queued else "timeout",
        "retryable": True,
        "detail": ("Inspection remains queued." if queued
                   else "Inspection is still running; its result is not yet available."),
        "wait_seconds": int(wait_seconds),
        "jobs_ahead": jobs_ahead,
    }
    if queued:
        obstacles = getattr(record, "_mailbox_dispatch_obstacles", {})
        reply["dispatch_reason"] = obstacles.get(job, "no-observation")
    return {"ok": True, "result": reply}


def jobs(record: Record):
    root = record.common / "house-home" / "jobs"
    if not root.exists():
        record._mailbox_job_cache = {}
        return []
    previous = getattr(record, "_mailbox_job_cache", {})
    current, result, cached_bytes = {}, [], 0
    # Still enumerate every directory and inspect every file on every scan.
    # Only decoding unchanged metadata is reused; this is not an active-job index.
    with os.scandir(root) as entries:
        for entry in entries:
            if not ID.fullmatch(entry.name) or not entry.is_dir(follow_symlinks=False):
                continue
            with directory(Path(entry.path)) as parent:
                try:
                    before = os.stat("job.json", dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                if not stat.S_ISREG(before.st_mode) or before.st_size > LIMIT:
                    raise ValueError("mailbox entry must be a bounded regular file")
                owner = os.fstat(parent)
                identity = lambda item: (owner.st_dev, owner.st_ino, item.st_dev,
                                         item.st_ino, item.st_size, item.st_mtime_ns,
                                         item.st_ctime_ns, item.st_mode)
                stamp = identity(before)
                saved = previous.get(entry.name)
                snapshot = None
                if saved is not None and saved[0] == stamp:
                    value = copy.deepcopy(saved[1])
                    after = os.stat("job.json", dir_fd=parent, follow_symlinks=False)
                    if identity(after) != stamp:
                        value = read_json(parent, "job.json", LIMIT)
                    else:
                        snapshot = saved[1]
                else:
                    value = read_json(parent, "job.json", LIMIT)
                after = os.stat("job.json", dir_fd=parent, follow_symlinks=False)
                if (identity(after) == stamp and len(current) < JOB_CACHE_ENTRIES
                        and cached_bytes + before.st_size <= JOB_CACHE_BYTES):
                    current[entry.name] = (stamp, snapshot if snapshot is not None else copy.deepcopy(value))
                    cached_bytes += before.st_size
                result.append(value)
    # Rebuild from observed entries so removed jobs never accumulate in memory.
    record._mailbox_job_cache = current
    return result


_ORIGINAL_JOBS = jobs


def _jobs_root(record: Record) -> Path:
    return record.common / "house-home" / "jobs"


def _job_identity(owner, item) -> tuple:
    return (owner.st_dev, owner.st_ino, item.st_dev, item.st_ino,
            item.st_size, item.st_mtime_ns, item.st_ctime_ns, item.st_mode)


def _active_order_key(item: dict) -> tuple:
    return (item.get("created_at", 0), str(item.get("id", "")))


def _active_state(record: Record) -> tuple[set[str], dict[str, tuple[tuple, dict]]] | None:
    active = getattr(record, "_mailbox_active_jobs", None)
    cache = getattr(record, "_mailbox_active_cache", None)
    if (isinstance(active, set) and isinstance(cache, dict)
            and getattr(record, "_mailbox_active_root", None) == str(_jobs_root(record))):
        return active, cache
    return None


def _register_active(record: Record, job_id: str) -> None:
    """Register an active job ID before writing metadata; invalidate any cached stamp."""
    if not (isinstance(job_id, str) and ID.fullmatch(job_id)):
        return
    state = _active_state(record)
    if state is None:
        return
    active, cache = state
    active.add(job_id)
    cache.pop(job_id, None)


def _forget_active(record: Record, job_id: str) -> None:
    """Remove a completed job ID after its terminal write succeeds."""
    state = _active_state(record)
    if state is None:
        return
    active, cache = state
    active.discard(job_id)
    cache.pop(job_id, None)


def clear_active_index(record: Record) -> None:
    for name in ("_mailbox_active_jobs", "_mailbox_active_cache",
                 "_mailbox_active_root", "_mailbox_active_audit_at"):
        try:
            delattr(record, name)
        except AttributeError:
            pass


def _read_active_job(root: Path, job_id: str,
                     cache: dict[str, tuple[tuple, dict]]) -> dict | None:
    """Read one active job.json with before/after stat validation and bounded retry.

    Never caches stale content under a newer stat stamp when a concurrent writer
    transitions the file between queued, running, and done.
    """
    if not ID.fullmatch(job_id):
        raise ValueError("invalid mailbox job ID")
    try:
        with directory(root / job_id) as parent:
            owner = os.fstat(parent)
            try:
                before = os.stat("job.json", dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                cache.pop(job_id, None)
                return None
            if not stat.S_ISREG(before.st_mode) or before.st_size > LIMIT:
                raise ValueError("mailbox entry must be a bounded regular file")
            before_stamp = _job_identity(owner, before)
            saved = cache.get(job_id)
            if saved is not None and saved[0] == before_stamp:
                try:
                    after = os.stat("job.json", dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    cache.pop(job_id, None)
                    return None
                if _job_identity(owner, after) == before_stamp:
                    value = copy.deepcopy(saved[1])
                    if not isinstance(value, dict) or value.get("id") != job_id:
                        raise ValueError("mailbox job ID does not match its directory")
                    return value
                before = after
                if not stat.S_ISREG(before.st_mode) or before.st_size > LIMIT:
                    raise ValueError("mailbox entry must be a bounded regular file")
                before_stamp = _job_identity(owner, before)

            last_value = None
            for attempt in range(STABLE_READ_ATTEMPTS):
                if attempt > 0:
                    try:
                        before = os.stat("job.json", dir_fd=parent, follow_symlinks=False)
                    except FileNotFoundError:
                        cache.pop(job_id, None)
                        return None
                    if not stat.S_ISREG(before.st_mode) or before.st_size > LIMIT:
                        raise ValueError("mailbox entry must be a bounded regular file")
                    before_stamp = _job_identity(owner, before)
                try:
                    value = read_json(parent, "job.json", LIMIT)
                    after = os.stat("job.json", dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    cache.pop(job_id, None)
                    return None
                if not isinstance(value, dict) or value.get("id") != job_id:
                    raise ValueError("mailbox job ID does not match its directory")
                last_value = value
                after_stamp = _job_identity(owner, after)
                if before_stamp == after_stamp:
                    if value.get("status") == "done":
                        cache.pop(job_id, None)
                    else:
                        cache[job_id] = (after_stamp, copy.deepcopy(value))
                    return value
            # Concurrent transitions persisted across all attempts: return the
            # latest parsed value without caching an unverified stamp.
            cache.pop(job_id, None)
            return last_value
    except FileNotFoundError:
        cache.pop(job_id, None)
        return None


def rebuild_active_index(record: Record) -> list[dict]:
    """Seed active job IDs from one full scan without retaining finished metadata."""
    root = _jobs_root(record)
    all_jobs = jobs(record)
    active_ids: set[str] = set()
    pending: list[dict] = []
    for item in all_jobs:
        if not isinstance(item, dict):
            continue
        if item.get("status") == "done":
            continue
        job_id = item.get("id")
        if isinstance(job_id, str) and ID.fullmatch(job_id):
            active_ids.add(job_id)
        pending.append(item)
    record._mailbox_active_jobs = active_ids
    # Leave active cache empty so no unverified stamp from a full scan is cached.
    record._mailbox_active_cache = {}
    record._mailbox_active_root = str(root)
    record._mailbox_active_audit_at = time.monotonic()
    # Do not retain finished job metadata between periodic audits.
    record._mailbox_job_cache = {}
    pending.sort(key=_active_order_key)
    return pending


def active_jobs(record: Record) -> list[dict]:
    """Return only queued/running jobs without opening finished job directories."""
    if jobs is not _ORIGINAL_JOBS:
        return [item for item in jobs(record)
                if not isinstance(item, dict) or item.get("status") != "done"]
    state = _active_state(record)
    if (state is None
            or time.monotonic() - getattr(record, "_mailbox_active_audit_at", 0.0) >= ACTIVE_AUDIT_SECONDS):
        return rebuild_active_index(record)
    active_ids, cache = state
    root = _jobs_root(record)
    pending: list[dict] = []
    for job_id in sorted(active_ids):
        item = _read_active_job(root, job_id, cache)
        if item is None or item.get("status") == "done":
            active_ids.discard(job_id)
            cache.pop(job_id, None)
            continue
        pending.append(item)
    pending.sort(key=_active_order_key)
    return pending


def complete(record: Record, item: dict, response: dict):
    path = record.common / "house-home" / "jobs" / item["id"]
    write(path / "result.json", response)
    item.update(status="done", finished_at=time.time())
    write(path / "job.json", item)
    _forget_active(record, item["id"])


def _stop_process(record: Record, item: dict) -> None:
    if item.get("retained"):
        slot = reader_slot(item)
        if owns_reader(getattr(record, "_mailbox_readers", {}).get(slot), item):
            close_reader(record, slot, interrupt=True)
            return
        if not lock_held(record.common / "house-home" / "jobs" / slot):
            return
    if item.get("pgid"):
        members = group_members(item["pgid"])
        marker = item["retained"] if item.get("retained") else item["id"]
        if members and not any(marker in command for command in members):
            raise ValueError("unidentified action worker group; no signal sent")
        if members:
            kill_group(item["pgid"])
        if not group_stopped(item["pgid"]):
            raise ValueError("action worker group has not stopped")
    processes = getattr(record, "_mailbox_processes", {})
    child = processes.pop(item["id"], None)
    if child is not None:
        child.wait(timeout=5)


def _finish_interrupted(record: Record, item: dict, *, retry_retained: bool = False) -> None:
    path = record.common / "house-home" / "jobs" / item["id"]
    if (path / "result.json").exists():
        response = read(path / "result.json")
    elif retry_retained and item.get("retained") and lane(record, item) == "inspection":
        retry_inspection(path.parent, item)
        return
    else:
        previous = None
        if item["argv"][0] not in JOURNAL_READ_JOBS:
            previous = known_result(record, item["resident"], item["run"], item["argv"], item["requestid"])
        response = ({"ok": True, "result": previous} if previous is not None else
                    {"ok": False, "error": "action interrupted without a durable result; inspect preserved state before a new request"})
        if previous is None:
            try:
                inspection = lane(record, item) == "inspection"
            except ValueError:
                inspection = False
            if inspection:
                response = {**response, "status": "timeout", "retryable": True}
    complete(record, item, response)


def interrupt(record: Record, item: dict):
    _stop_process(record, item)
    _finish_interrupted(record, item)


def recover(record: Record, *, before_finalize=None):
    running = [item for item in rebuild_active_index(record) if item["status"] == "running"]
    if before_finalize is None:
        for item in running:
            _stop_process(record, item)
            _finish_interrupted(record, item, retry_retained=True)
        close_readers(record)
    else:
        # Stopped workers release integration.lock before receipt recovery reads their results.
        for item in running:
            _stop_process(record, item)
        close_readers(record)
        before_finalize()
        for item in running:
            _finish_interrupted(record, item, retry_retained=True)


def stop(record: Record, run: str, *, running: bool = True):
    for item in active_jobs(record):
        if item["run"] == run and (item["status"] == "queued" or
                                   (running and item["status"] == "running")):
            interrupt(record, item)


def _state(record: Record) -> dict:
    """Verified state for the current journal head, shared by every check in one poll.

    Worker polls run every few seconds and reparse every queued and running job;
    a full read_state() copy per job cost about a second each. Callers only read it.
    """
    snapshot = getattr(mailbox, "state_snapshot", None)
    if snapshot is None:
        # Cold runtime fixtures can pair this module with an older mailbox API.
        return record.read_state()
    return snapshot(record)[0]


def action_args(record: Record, item: dict):
    args = parse(item["argv"], record.root, workspace_path(record, item["run"], _state(record)),
                 item["resident"])
    if args.command not in ACTIONS | JOURNAL_READ_JOBS:
        raise ValueError("not a trusted action command")
    return args


def retained_read(args) -> bool:
    return args.command == "council" and args.action in RETAINED_READS


def lane(record: Record, item: dict) -> str:
    """Reparse the fixed-channel command; never trust a stored lane label."""
    return action_lane(action_args(record, item))


def reject_target(record: Record, item: dict) -> str | None:
    """Target run of an explicit rejection, else None. Rejections are worker-lane
    work; the tick lets one run beside a publish of another contribution."""
    try:
        args = action_args(record, item)
    except (*ERRORS, SystemExit):
        return None
    if args.command == "integrate" and args.reject is not None and not args.inspect:
        return args.target
    return None


def action_lane(args) -> str:
    if args.command == "checkpoint":
        return "checkpoint"
    if args.command == "reedbank":
        from .daughter import READ_ONLY
        return "inspection" if args.door in READ_ONLY else "worker"
    if args.command in {"view", "read-site"} | JOURNAL_READ_JOBS:
        return "inspection"
    if args.command == "integrate" and args.inspect:
        return "inspection"
    return "worker"


def retained_inspection(args) -> bool:
    # Lens materializes the entire history. Receipt looks up one verified event.
    return action_lane(args) == "inspection" and args.command != "lens"


def mid_tick_inspection(args) -> bool:
    """Read-only inspections that write neither room files nor per-run counters."""
    return (args.command == "integrate" and args.inspect) or args.command in JOURNAL_READ_JOBS


def unfinished_changes(record: Record, run: str) -> list[dict]:
    changes = []
    for item in active_jobs(record):
        if item["run"] != run or item["status"] not in {"queued", "running"}:
            continue
        try:
            job_lane = lane(record, item)
        except ValueError:
            job_lane = "worker"
        if job_lane != "inspection":
            changes.append(item)
    return changes


# Read-only looks run side by side (Steward, 21 November: "Still can't see anything different really?").
# One inspection at a time took 20 to 60 seconds each; a reviewer asking for ten paths held the lane for up to
# fifteen minutes, and five reviews that afternoon gave up with nothing decided. Inspections change nothing, so
# three may run at once, each holding its own lock. Checkpoint exports have a separate slot.
SLOTS = {"worker": 1, "checkpoint": 1, "inspection": 6}
LEGACY_INSPECTION_SLOTS = 3
# A queued inspect older than this answers with a typed queue-wait outcome
# instead of waiting for a lane slot until the client gives up (1800s).
INSPECT_QUEUE_BOUND = 300


def lane_slots(name: str, state: dict) -> int:
    if name == "inspection" and (review_load_changed(state) or not review_queue_changed(state)):
        return LEGACY_INSPECTION_SLOTS
    return SLOTS[name]


# Rejections may start beside the one serialized worker when they target other
# contributions; integration itself still serializes decisions with its locks.
MAX_PARALLEL_REJECTS = 2


def _worker_targets_distinct(record: Record, items: list[dict]) -> bool:
    """Overflow is allowed only for rejections of other contributions: at most one
    non-rejection worker, plus rejections with distinct targets that differ from it."""
    args = [action_args(record, item) for item in items]
    def is_reject(parsed) -> bool:
        return parsed.command == "integrate" and parsed.reject is not None and not parsed.inspect
    rejects = [parsed.target for parsed in args if is_reject(parsed)]
    basis = [parsed for parsed in args if not is_reject(parsed)]
    if len(basis) > 1 or len(rejects) > MAX_PARALLEL_REJECTS:
        return False
    if len(set(rejects)) != len(rejects):
        return False
    return not (basis and basis[0].command == "integrate" and basis[0].target in rejects)


def _running_lanes(record: Record, all_jobs: list[dict]) -> tuple[list[dict], dict[str, int]]:
    running = [item for item in all_jobs if item["status"] == "running"]
    occupied: dict[str, int] = {}
    workers: dict[str, list[dict]] = {}
    for item in running:
        name = lane(record, item)
        occupied[name] = occupied.get(name, 0) + 1
        workers.setdefault(name, []).append(item)
        if occupied[name] > SLOTS[name] and not (
                name == "worker" and occupied[name] <= SLOTS[name] + MAX_PARALLEL_REJECTS
                and _worker_targets_distinct(record, workers[name])):
            raise ValueError("more trusted action workers recorded in a lane than it has slots")
    inspections = occupied.get("inspection", 0)
    # More than three is only impossible before the review-queue upgrade; after the lighter-load upgrade, up to six
    # started earlier simply finish while no new ones start.
    if inspections > LEGACY_INSPECTION_SLOTS and not review_queue_changed(_state(record)):
        raise ValueError("more trusted action workers recorded in a lane than it has slots")
    return running, occupied


def poll_needed(record: Record) -> bool:
    """An in-process hint for extra polls between the regular dispatch scans."""
    return getattr(record, "_mailbox_jobs_pending", False)


def tick(record: Record, *, launch_new: bool = True, inspection_runs: set[str] | None = None) -> None:
    """With inspection_runs set, only launch inspection jobs for those resident runs."""
    root = record.common / "house-home" / "jobs"
    if not root.exists():
        # Validate the job snapshot without creating a dispatch lock for an idle house.
        _running_lanes(record, active_jobs(record))
        record._mailbox_dispatch_obstacles = {}
        record._mailbox_jobs_pending = False
        return
    with (root / "dispatch.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        _tick(record, root, launch_new=launch_new, inspection_runs=inspection_runs)


def _dispatch_order(record: Record, pending: list[dict]) -> list[dict]:
    pending.sort(key=lambda item: (item["created_at"], item["id"]))
    now = time.time()
    cutoff = now - INSPECT_REPLY_SECONDS
    fresh_inspections = [item for item in pending if item["created_at"] > cutoff
                         and item["argv"][:1] == ["integrate"] and "--inspect" in item["argv"]]
    if not fresh_inspections:
        return pending

    state, _ = mailbox.state_snapshot(record)
    runs = state.get("life", {}).get("runs", {})
    observed = max(now, state.get("at", now))
    assigned = set()
    for item in fresh_inspections:
        run = runs.get(item["run"], {})
        review = pending_review(run)
        if (review is None or run.get("status") != "active" or run.get("resident") != item["resident"]
                or observed >= review["deadline"]):
            continue
        try:
            args = parse_action(item["argv"], item["resident"])
        except (ValueError, SystemExit):
            continue  # The normal dispatcher handles invalid commands.
        if args.inspect and args.target == review["target"]:
            assigned.add(item["id"])
    if assigned:
        # Jobs at the ordinary reply threshold keep their turn ahead of younger jobs.
        pending.sort(key=lambda item: item["created_at"] > cutoff and item["id"] not in assigned)
    return pending


def _tick(record: Record, root: Path, *, launch_new: bool, inspection_runs: set[str] | None) -> None:
    all_jobs = active_jobs(record)
    running, occupied = _running_lanes(record, all_jobs)
    processes = getattr(record, "_mailbox_processes", {})
    # The environment opt-in still controls the original council reads.
    retain_reads = os.environ.get(RETAIN_READS_ENV) == "1"
    readers = getattr(record, "_mailbox_readers", {})
    for slot, worker in list(readers.items()):
        if worker.process.poll() is not None:
            close_reader(record, slot)
    busy_readers = set()
    running_ids = {item["id"] for item in running}
    for job, child in list(processes.items()):
        if job not in running_ids and child.poll() is not None:
            processes.pop(job)
    for item in running:
        if item.get("retained"):
            path = root / item["id"]
            slot = reader_slot(item)
            name = lane(record, item)
            if (path / "result.json").exists():
                complete(record, item, read(path / "result.json"))
            elif owns_reader(readers.get(slot), item) and readers[slot].process.poll() is None:
                if time.time() - item["started_at"] < 1200:
                    busy_readers.add(slot)
                    continue
                interrupt(record, item)
            elif lock_held(root / slot):
                # A second tick can observe this job but cannot interrupt its owner.
                busy_readers.add(slot)
                continue
            else:
                # The result may have landed just before the worker released
                # its lock. Check again before retrying a read.
                _finish_interrupted(record, item, retry_retained=True)
            occupied[name] -= 1
            continue
        child = processes.get(item["id"])
        if child is not None and child.poll() is None and time.time() - item["started_at"] < 1200:
            continue
        if child is None and item.get("slot") and lock_held(root / item["slot"]):
            continue
        interrupt(record, item)
        occupied[lane(record, item)] -= 1
    for slot, worker in list(readers.items()):
        if slot in busy_readers:
            continue
        if not worker.inspection and (occupied.get("worker") or occupied.get("checkpoint")):
            continue
        selected = Path(getattr(record, "_mailbox_runtime", worker.runtime))
        if worker.inspection:
            if not reader_runtime_matches(record, selected, worker):
                close_reader(record, slot)
        elif not retain_reads or selected != Path(worker.runtime):
            close_reader(record, slot)
    if not launch_new:
        record._mailbox_jobs_pending = any(item["status"] != "done" for item in all_jobs)
        return
    pending = _dispatch_order(record, [item for item in all_jobs if item["status"] == "queued"
                                      and (inspection_runs is None or item["run"] in inspection_runs)])
    obstacles: dict[str, str] = {}
    for item in pending:
        try:
            args = action_args(record, item)
            name = action_lane(args)
        except (*ERRORS, SystemExit):
            if inspection_runs is None:
                complete(record, item, {"ok": False, "error": "invalid trusted action command"})
            continue
        if inspection_runs is not None and (name != "inspection" or not mid_tick_inspection(args)):
            # Mid-tick polls start only read-only source and journal inspections;
            # view and read-site write room files, so they wait for the end of reap.
            continue
        if name == "inspection":
            waited = time.time() - item["created_at"]
            if waited > INSPECT_QUEUE_BOUND:
                complete(record, item, {
                    "ok": False, "status": "queue-wait", "retryable": True,
                    "waited_seconds": round(waited),
                    "error": f"inspect request waited {round(waited)} seconds in queue; retry with a new request"})
                continue
        parallel = False
        if (name == "worker" and args.command == "integrate" and args.reject is not None
                and not args.inspect and occupied.get(name, 0) >= SLOTS[name]):
            # A rejection of another contribution may start beside the serialized
            # worker; integration still serializes decisions with its own locks.
            busy = []
            for entry in all_jobs:
                if entry["status"] != "running":
                    continue
                try:
                    if lane(record, entry) == "worker":
                        busy.append(action_args(record, entry))
                except (*ERRORS, SystemExit):
                    continue
            busy_rejects = [parsed for parsed in busy if parsed.command == "integrate"
                            and parsed.reject is not None and not parsed.inspect]
            targets = {parsed.target for parsed in busy if parsed.command == "integrate"}
            parallel = (args.target not in targets
                        and len(busy_rejects) < MAX_PARALLEL_REJECTS)
        if not parallel and occupied.get(name, 0) >= SLOTS[name]:
            if name == "inspection":
                obstacles[item["id"]] = "lane-full"
            continue
        state = _state(record)
        limit = lane_slots(name, state)
        if not parallel and occupied.get(name, 0) >= limit:
            if name == "inspection":
                obstacles[item["id"]] = "lane-full"
            continue
        run = state.get("life", {}).get("runs", {}).get(item["run"], {})
        if run.get("status") != "active" or run.get("resident") != item["resident"]:
            complete(record, item, {"ok": False, "error": "requesting resident has stopped"})
            continue
        if args.command in JOURNAL_READ_JOBS and "launched_sequence" not in run:
            complete(record, item, {"ok": False, "error": "requesting resident has not launched"})
            continue
        runtime = Path(item["runtime"])
        if not runtime_matches(runtime, item["runtime_sha256"]):
            complete(record, item, {"ok": False, "error": "trusted action runtime bytes changed before launch"})
            continue
        current = getattr(record, "_mailbox_runtime", runtime)
        inspection = retained_inspection(args) and warm_workers_changed(state)
        active = None
        if inspection:
            try:
                active = installed_runtime(record)
            except ERRORS:
                inspection = False
            if active is not None:
                current = Path(active["entry"])
        if install_after_review(state) and runtime != current:
            # Queued jobs have no live worker yet. Use the selected archive so
            # they can replay the install event written while they were queued.
            if active is None:
                from .runtime import selected
                active = selected(record)
            item.update(runtime=active["entry"], runtime_sha256=active["runtime_sha256"])
        launched = False
        # Up to two event-free replays stay resident. Overflow still gets the
        # rest of the inspection lane's existing capacity through cold slots.
        if inspection and not item.get("retained_fallback") and Path(item["runtime"]) == Path(current):
            for slot in INSPECTION_READERS:
                if slot not in busy_readers and start_reader(record, root, item, slot, inspection=True):
                    busy_readers.add(slot)
                    launched = True
                    break
                if item.get("retained_fallback"):
                    break
        if not launched:
            if retain_reads and retained_read(args):
                slot = READER_SLOTS[0]
                if slot not in busy_readers and start_reader(record, root, item):
                    busy_readers.add(slot)
                    launched = True
            else:
                overflow = SLOTS[name] + MAX_PARALLEL_REJECTS + 1 if parallel else limit
                launched = start(record, item, name, processes, limit=overflow)
        if launched:
            occupied[name] = occupied.get(name, 0) + 1
        elif name == "inspection" and item["status"] == "queued":
            obstacles[item["id"]] = "worker-unavailable"
    if inspection_runs is None:
        # A full dispatch pass replaces the observations; reap-only passes
        # above keep the last ones, and a filtered poll only rewrites the
        # jobs it actually considered.
        record._mailbox_dispatch_obstacles = obstacles
    else:
        record._mailbox_dispatch_obstacles = {
            **getattr(record, "_mailbox_dispatch_obstacles", {}), **obstacles}
    record._mailbox_jobs_pending = any(item["status"] != "done" for item in all_jobs)


def lock_held(path: Path) -> bool:
    with path.open("a+b") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def reader_slot(item: dict) -> str:
    slot = item.get("slot", READER_SLOTS[0])
    if slot not in READER_SLOTS:
        raise ValueError("invalid retained worker slot")
    return slot


def owns_reader(worker: ReadWorker | None, item: dict) -> bool:
    return (worker is not None and worker.process.pid == item["pgid"]
            and worker.marker == item["retained"])


def runtime_matches(runtime: Path, digest: str) -> bool:
    return (not runtime.is_symlink() and runtime.is_file()
            and hashlib.sha256(runtime.read_bytes()).hexdigest() == digest)


def installed_runtime(record: Record) -> dict | None:
    if (record.common / "house-home" / "active-runtime.json").exists():
        from .runtime import selected
        return selected(record)
    return None


def reader_runtime_matches(record: Record, runtime: Path, worker: ReadWorker) -> bool:
    try:
        active = installed_runtime(record)
        if active is not None:
            return (worker.runtime, worker.digest) == (active["entry"], active["runtime_sha256"])
        return runtime == Path(worker.runtime) and runtime_matches(runtime, worker.digest)
    except ERRORS:
        return False


def retry_inspection(root: Path, item: dict) -> None:
    # Only a read-only job without a durable result may be sent again.
    for field in ("pgid", "started_at", "slot", "retained"):
        item.pop(field, None)
    item.update(status="queued", retained_fallback=True)
    write(root / item["id"] / "job.json", item)


def close_readers(record: Record) -> None:
    for slot in list(getattr(record, "_mailbox_readers", {})):
        close_reader(record, slot)


def close_reader(record: Record, slot: str, *, interrupt: bool = False) -> None:
    readers = getattr(record, "_mailbox_readers", {})
    worker = readers.get(slot)
    if worker is None:
        return
    child = worker.process
    if interrupt and child.poll() is None:
        kill_group(child.pid)
    child.stdin.close()
    try:
        child.wait(timeout=1)
    except subprocess.TimeoutExpired:
        kill_group(child.pid)
        child.wait(timeout=5)
    readers.pop(slot)


def start_reader(record: Record, root: Path, item: dict, slot: str = READER_SLOTS[0],
                 *, inspection: bool = False) -> bool:
    runtime, digest = item["runtime"], item["runtime_sha256"]
    readers = getattr(record, "_mailbox_readers", {})
    worker = readers.get(slot)
    if worker is not None and (worker.runtime, worker.digest) != (runtime, digest):
        close_reader(record, slot)
        worker = None
    child = None
    try:
        if worker is None:
            with (root / slot).open("a+b") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    # The old reader can still be alive after a coordinator exit.
                    return False
                marker = RETAINED_MARKER + "=" + os.urandom(16).hex()
                child = subprocess.Popen(
                    [sys.executable, "-I", "-c", BOOT, runtime, *record_arguments(record), marker,
                     "--reader-runtime", runtime, "--reader-digest", digest],
                    cwd=root, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, bufsize=0, start_new_session=True,
                    pass_fds=(lock.fileno(),))
            worker = readers[slot] = ReadWorker(child, runtime, digest, marker, inspection)
            record._mailbox_readers = readers
        elif inspection and not worker.inspection:
            worker = readers[slot] = replace(worker, inspection=True)
        child = worker.process
        item.update(status="running", pgid=child.pid, started_at=time.time(), retained=worker.marker)
        if inspection:
            item["slot"] = slot
        _register_active(record, item["id"])
        write(root / item["id"] / "job.json", item)
        command = item["id"].encode("ascii") + b"\n"
        if child.stdin.write(command) != len(command):
            raise OSError("incomplete retained worker dispatch")
    except (*ERRORS, subprocess.SubprocessError):
        close_reader(record, slot, interrupt=not inspection)
        if inspection:
            retry_inspection(root, item)
            return False
        complete(record, item, {"ok": False, "error": "trusted action worker failed to launch"})
    return True


def start(record: Record, item: dict, name: str, processes: dict, *, limit: int | None = None) -> bool:
    root = record.common / "house-home" / "jobs"
    if limit is None:
        limit = lane_slots(name, _state(record))
    for slot in range(limit):
        if launch(record, item, root / ((name if slot == 0 else f"{name}-{slot}") + ".lock"), processes):
            return True
    return False


def launch(record: Record, item: dict, lock_path: Path, processes: dict) -> bool:
    """Start the job under this lock when it is free; False when another worker holds it."""
    root = record.common / "house-home" / "jobs"
    path = root / item["id"]
    with lock_path.open("a+b") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        gate_read, gate_write = os.pipe()
        child = None
        try:
            with (path / "stdout.log").open("ab") as output, (path / "stderr.log").open("ab") as errors:
                os.chmod(output.name, 0o600); os.chmod(errors.name, 0o600)
                child = subprocess.Popen([sys.executable, "-I", "-c", BOOT, item["runtime"],
                    *record_arguments(record), "--job", item["id"], "--gate", str(gate_read)],
                    cwd=path, stdin=subprocess.DEVNULL, stdout=output, stderr=errors,
                    start_new_session=True, pass_fds=(gate_read, lock.fileno()))
            item.update(status="running", pgid=child.pid, started_at=time.time(), slot=lock_path.name)
            _register_active(record, item["id"])
            write(path / "job.json", item)
            processes[item["id"]] = child
            record._mailbox_processes = processes
            os.write(gate_write, b"go")
        except (OSError, ValueError, subprocess.SubprocessError):
            if child is not None:
                kill_group(child.pid); child.wait()
            complete(record, item, {"ok": False, "error": "trusted action worker failed to launch"})
        finally:
            os.close(gate_read); os.close(gate_write)
    return True


def save_worker_work(record: Record, path: Path, item: dict, response: dict,
                     runtime_verified: bool, *, before=(0, 0, 0, 0)) -> None:
    """Best-effort private diagnostics; never authority or an action result.

    Fresh workers report the Record lifetime. Retained workers report a
    per-dispatch delta. A missing/null observation is unavailable, never zero.
    """
    try:
        job, runtime_hash = item["id"], item["runtime_sha256"]
        started = item.get("started_at")
        if (not isinstance(job, str) or not ID.fullmatch(job) or path.name != job
                or not isinstance(runtime_hash, str) or not ID.fullmatch(runtime_hash)
                or type(started) not in (int, float) or not math.isfinite(started)
                or started < 0 or type(response.get("ok")) is not bool
                or type(runtime_verified) is not bool):
            return
        counts = record_work.difference(before, record_work.snapshot(record))
        value = {"format": "house-worker-record-work-v1", "job": job,
                 "pid": os.getpid(), "started_at": started, "runtime_sha256": runtime_hash,
                 "runtime_verified": runtime_verified, "action_ok": response["ok"],
                 "record_work": counts}
        with directory(path) as parent:
            write_json(parent, "record-work.json", value, 4096)
    except Exception:
        # Diagnostics cannot erase a durable result or replace its error.
        pass


def worker_work(record: Record, job: str, run: str | None = None,
         runtime_sha256: str | None = None) -> dict | None:
    """Read only a successful completed attempt's matching private observation.

    This is the archived evidence path: it reads only durable job/result/
    observation files and never inspects live host processes, so it is
    readable under the native sandbox where ``ps`` is denied. It validates
    the stored run/job/runtime identities: the job id must be the hash of
    its stored requestid, the run must be the caller's expected run when
    one is given, and both stored hashes must match the expected runtime
    when one is given. This validates provenance fields, not installation
    or whole-system coverage. Missing, stale, failed, oversized or
    malformed evidence stays unavailable (``None``).
    """
    try:
        if not isinstance(job, str) or not ID.fullmatch(job):
            return None
        if run is not None and (not isinstance(run, str) or len(run) != 32
                                or any(c not in "0123456789abcdef" for c in run)):
            return None
        if (runtime_sha256 is not None and
                (not isinstance(runtime_sha256, str) or not ID.fullmatch(runtime_sha256))):
            return None
        path = record.common / "house-home" / "jobs" / job
        item = read(path / "job.json")
        response = read(path / "result.json")
        with directory(path) as parent:
            value = read_json(parent, "record-work.json", 4096)
        fields = {"format", "job", "pid", "started_at", "runtime_sha256",
                  "runtime_verified", "action_ok", "record_work"}
        if (not isinstance(item.get("run"), str) or len(item["run"]) != 32
                or any(c not in "0123456789abcdef" for c in item["run"])
                or not isinstance(item.get("requestid"), str)
                or hashlib.sha256(item["requestid"].encode()).hexdigest() != job):
            return None
        if run is not None and item["run"] != run:
            return None
        if (runtime_sha256 is not None
                and item.get("runtime_sha256") != runtime_sha256):
            return None
        if (not isinstance(value, dict) or set(value) != fields
                or value["format"] != "house-worker-record-work-v1"
                or item.get("id") != job or item.get("status") != "done"
                or value["job"] != job or value["runtime_verified"] is not True
                or response.get("ok") is not True or value["action_ok"] is not True
                or type(value["pid"]) is not int or value["pid"] <= 0
                or type(item.get("pgid")) is not int or value["pid"] != item.get("pgid")
                or type(value["started_at"]) not in (int, float)
                or not math.isfinite(value["started_at"]) or value["started_at"] < 0
                or type(item.get("started_at")) not in (int, float)
                or value["started_at"] != item.get("started_at")
                or not isinstance(value["runtime_sha256"], str)
                or not ID.fullmatch(value["runtime_sha256"])
                or value["runtime_sha256"] != item.get("runtime_sha256")):
            return None
        counts = value["record_work"]
        if (not isinstance(counts, dict) or set(counts) != set(record_work.FIELDS)
                or any(type(v) is not int or not 0 <= v <= record_work.LIMIT
                       for v in counts.values())):
            return None
        if read(path / "job.json") != item or read(path / "result.json") != response:
            return None
        return copy.deepcopy(value)
    except Exception:
        return None


def main(argv=None):
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--repo", required=True)
    options.add_argument("--journal-root")
    mode = options.add_mutually_exclusive_group(required=True)
    mode.add_argument("--job")
    mode.add_argument(RETAINED_MARKER, dest="reader")
    options.add_argument("--gate", type=int)
    options.add_argument("--reader-runtime")
    options.add_argument("--reader-digest")
    args = options.parse_args(argv)
    if args.reader:
        return reader_main(args)
    if not ID.fullmatch(args.job) or args.gate is None or os.read(args.gate, 2) != b"go":
        return 2
    os.close(args.gate)
    if args.journal_root is None:
        record = Record(args.repo)
    else:
        record = Record(args.repo, journal_root=args.journal_root)
    return run_job(record, args.job)


def reader_main(args) -> int:
    if (args.gate is not None or not args.reader_runtime or
            not ID.fullmatch(args.reader_digest or "")):
        return 2
    record = ReaderRecord(args.repo, journal_root=args.journal_root)
    marker = RETAINED_MARKER + "=" + args.reader
    for line in iter(lambda: sys.stdin.buffer.readline(66), b""):
        if len(line) != 65 or not line.endswith(b"\n"):
            return 2
        job = line[:-1].decode("ascii")
        if not ID.fullmatch(job):
            return 2
        if run_job(record, job, reader=(marker, args.reader_runtime, args.reader_digest)):
            return 2
    return 0


def run_job(record: Record, job: str, *, reader=None) -> int:
    path = record.common / "house-home" / "jobs" / job
    item = read(path / "job.json")
    if item["status"] != "running" or item["pgid"] != os.getpid() or item["id"] != job:
        return 2
    if reader is not None and (item.get("retained"), item["runtime"], item["runtime_sha256"]) != reader:
        return 2
    before = (0, 0, 0, 0) if reader is None else record_work.snapshot(record)
    inspection = reader is not None and item.get("slot") in READER_SLOTS
    runtime_verified = False
    try:
        runtime = Path(item["runtime"])
        if runtime.is_symlink() or hashlib.sha256(runtime.read_bytes()).hexdigest() != item["runtime_sha256"]:
            raise ValueError("trusted action runtime bytes changed")
        runtime_verified = True
        if reader is not None:
            if inspection:
                try:
                    active = installed_runtime(record)
                except ERRORS as error:
                    raise ColdInspection from error
                if active is not None and (active["entry"], active["runtime_sha256"]) != reader[1:]:
                    raise ColdInspection
                record.inspection = True
                # Journal command parsing resolves the room using journal state.
                # Do that only after enabling extension-only verification.
                if item["argv"][0] in JOURNAL_READ_JOBS:
                    args = action_args(record, item)
                else:
                    args = parse_action(item["argv"], item["resident"])
                if not retained_inspection(args):
                    raise ValueError("retained inspection worker accepts only inspection reads")
            elif not retained_read(parse_action(item["argv"], item["resident"])):
                raise ValueError("retained worker accepts only council reads")
        os.environ["EMBERHALL_ACTION_JOB"] = item["id"]
        if item["argv"][0] in JOURNAL_READ_JOBS:
            # Admission checks the fixed active, launched room. These reads
            # remain available before arrival and after a journal sleep.
            if reader is None:
                args = action_args(record, item)
            if args.command == "receipt":
                value = mailbox.journal_receipt(record, item["run"], args.request)
            else:
                value = mailbox.dispatch(args, record=record)
            if len(json.dumps(value).encode()) > MAX_RESPONSE:
                raise ValueError("response exceeds mailbox bound; request a smaller read")
        else:
            value = execute(record, workspace_path(record, item["run"]),
                            item["resident"], item["run"], item["argv"], item["requestid"])
        response = {"ok": True, "result": value}
    except ColdInspection:
        return 2
    except (*ERRORS, subprocess.SubprocessError) as error:
        if inspection and not runtime_verified:
            return 2
        response = {"ok": False, "error": type(error).__name__ + ": " + str(error)[:300]}
    finally:
        if reader is not None:
            os.environ.pop("EMBERHALL_ACTION_JOB", None)
            record.inspection = False
    # For a retained process the result is its completion signal. Publish
    # diagnostics first so a coordinator can never race the observation.
    if reader is None:
        write(path / "result.json", response)
    save_worker_work(record, path, item, response, runtime_verified, before=before)
    if reader is not None:
        write(path / "result.json", response)
    return 0
