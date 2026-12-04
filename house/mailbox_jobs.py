"""A serialized action worker and bounded read-only source inspectors."""
from __future__ import annotations

import argparse
import copy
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
from . import record_work
from .providers import install_after_review, review_queue_changed
from .resident_actions import ACTIONS, execute, known_result
from .files import workspace_path
from .watch import group_members, group_stopped, kill_group

LIMIT = MAX_RESPONSE + 300_000
JOB_CACHE_ENTRIES = 4096
JOB_CACHE_BYTES = 4_000_000
BOOT = "import sys;sys.path.insert(0,sys.argv[1]);from house.mailbox_jobs import main;raise SystemExit(main(sys.argv[2:]))"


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
    for item in jobs(record):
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
    owner = next((candidate for candidate in jobs(record)
                  if candidate["id"] == marker and publish_owner_precedes(candidate, item)), None)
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
            return True
    # A terminal or missing owner makes an old in-progress answer stale. Clear
    # it before reopening the same exact request for normal serialized work.
    if response is not None or item.get("duplicate_of"):
        remove_result(result_path)
        item.pop("duplicate_of", None)
        item.pop("finished_at", None)
        item["status"] = "queued"
        write(path / "job.json", item)
    return False


def enqueue(record: Record, run: str, argv: list[str], requestid: str) -> str:
    job = hashlib.sha256(requestid.encode()).hexdigest()
    root = record.common / "house-home" / "jobs"
    root.mkdir(mode=0o700, exist_ok=True)
    path = root / job
    path.mkdir(mode=0o700, exist_ok=True)
    metadata = path / "job.json"
    if metadata.exists():
        item = read(metadata)
        if item["run"] != run or item["argv"] != argv or item["requestid"] != requestid:
            raise ValueError("job id reused with different content")
        # A retry must never replace durable process ownership with a duplicate
        # answer, even if another admission was interrupted after its queued write.
        if item["status"] == "running":
            return job
        if repair_duplicate(record, item):
            return job
        if item["status"] == "done":
            return job
    else:
        runtime = Path(getattr(record, "_mailbox_runtime", ""))
        if not runtime.is_file() or runtime.is_symlink():
            raise ValueError("coordinator has no trusted pinned job runtime")
        resident_state = record.read()[0]["life"]["runs"][run]
        item = {"id": job, "run": run, "resident": resident_state["resident"], "argv": argv,
                "requestid": requestid, "runtime": str(runtime),
                "runtime_sha256": hashlib.sha256(runtime.read_bytes()).hexdigest(),
                "status": "queued", "created_at": time.time()}
        write(metadata, item)

    target = publish_target(record, item)
    owner = pending_publish(record, item, target) if target is not None else None
    if owner is not None:
        duplicate_response(record, item, owner)
    return job


def result(record: Record, job: str):
    path = record.common / "house-home" / "jobs" / job
    metadata = read(path / "job.json")
    return read(path / "result.json") if metadata["status"] == "done" else None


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


def complete(record: Record, item: dict, response: dict):
    path = record.common / "house-home" / "jobs" / item["id"]
    write(path / "result.json", response)
    item.update(status="done", finished_at=time.time())
    write(path / "job.json", item)


def _stop_process(record: Record, item: dict) -> None:
    if item.get("pgid"):
        members = group_members(item["pgid"])
        if members and not any(item["id"] in command for command in members):
            raise ValueError("unidentified action worker group; no signal sent")
        if members:
            kill_group(item["pgid"])
        if not group_stopped(item["pgid"]):
            raise ValueError("action worker group has not stopped")
    processes = getattr(record, "_mailbox_processes", {})
    child = processes.pop(item["id"], None)
    if child is not None:
        child.wait(timeout=5)


def _finish_interrupted(record: Record, item: dict) -> None:
    path = record.common / "house-home" / "jobs" / item["id"]
    if (path / "result.json").exists():
        response = read(path / "result.json")
    else:
        previous = known_result(record, item["resident"], item["run"], item["argv"], item["requestid"])
        response = ({"ok": True, "result": previous} if previous is not None else
                    {"ok": False, "error": "action interrupted without a durable result; inspect preserved state before a new request"})
    complete(record, item, response)


def interrupt(record: Record, item: dict):
    _stop_process(record, item)
    _finish_interrupted(record, item)


def recover(record: Record, *, before_finalize=None):
    running = [item for item in jobs(record) if item["status"] == "running"]
    if before_finalize is None:
        for item in running:
            interrupt(record, item)
    else:
        # Stopped workers release integration.lock before receipt recovery reads their results.
        for item in running:
            _stop_process(record, item)
        before_finalize()
        for item in running:
            _finish_interrupted(record, item)


def stop(record: Record, run: str, *, running: bool = True):
    for item in jobs(record):
        if item["run"] == run and (item["status"] == "queued" or
                                   (running and item["status"] == "running")):
            interrupt(record, item)


def lane(record: Record, item: dict) -> str:
    """Reparse the fixed-channel command; never trust a stored lane label."""
    args = parse(item["argv"], record.root, workspace_path(record, item["run"]), item["resident"])
    if args.command not in ACTIONS:
        raise ValueError("not a trusted action command")
    # Looking at a page or reading the house's public site changes nothing, so both share the read-only lane
    # and never wait behind an integration.
    if args.command == "reedbank":
        from .daughter import READ_ONLY
        return "inspection" if args.door in READ_ONLY else "worker"
    return "inspection" if args.command in {"view", "read-site"} or (args.command == "integrate" and args.inspect) else "worker"


def unfinished_changes(record: Record, run: str) -> list[dict]:
    changes = []
    for item in jobs(record):
        if item["run"] != run or item["status"] not in {"queued", "running"}:
            continue
        try:
            job_lane = lane(record, item)
        except ValueError:
            job_lane = "worker"
        if job_lane == "worker":
            changes.append(item)
    return changes


# Read-only looks run side by side (Steward, 21 November: "Still can't see anything different really?").
# One inspection at a time took 20 to 60 seconds each; a reviewer asking for ten paths held the lane for up to
# fifteen minutes, and five reviews that afternoon gave up with nothing decided. Inspections change nothing, so
# three may run at once, each holding its own lock; actions that change the house still go one at a time.
# Steward, 4 December: six at once (owner upgrade of 4 December) each replayed the whole journal in its own
# process (~1.5 GB, 30 s or more), pushed the machine into swap and made every inspection and mailbox reply slower,
# so reviews stalled more often. Back to three until workers share the coordinator's verified replay.
SLOTS = {"worker": 1, "inspection": 3}
LEGACY_INSPECTION_SLOTS = 3


def lane_slots(name: str, state: dict) -> int:
    if name == "inspection" and not review_queue_changed(state):
        return LEGACY_INSPECTION_SLOTS
    return SLOTS[name]


def tick(record: Record, *, launch_new: bool = True) -> None:
    all_jobs = jobs(record)
    processes = getattr(record, "_mailbox_processes", {})
    running = [item for item in all_jobs if item["status"] == "running"]
    occupied: dict[str, int] = {}
    for item in running:
        name = lane(record, item)
        occupied[name] = occupied.get(name, 0) + 1
        if occupied[name] > SLOTS[name]:
            raise ValueError("more trusted action workers recorded in a lane than it has slots")
    inspections = occupied.get("inspection", 0)
    if inspections > LEGACY_INSPECTION_SLOTS and inspections > lane_slots("inspection", record.read_state()):
        raise ValueError("more trusted action workers recorded in a lane than it has slots")
    for item in running:
        child = processes.get(item["id"])
        if child is not None and child.poll() is None and time.time() - item["started_at"] < 1200:
            continue
        interrupt(record, item)
        occupied[lane(record, item)] -= 1
    if not launch_new:
        return
    pending = sorted((item for item in all_jobs if item["status"] == "queued"), key=lambda item: (item["created_at"], item["id"]))
    for item in pending:
        try:
            name = lane(record, item)
        except (*ERRORS, SystemExit):
            complete(record, item, {"ok": False, "error": "invalid trusted action command"})
            continue
        if occupied.get(name, 0) >= SLOTS[name]:
            continue
        state = record.read_state()
        limit = lane_slots(name, state)
        if occupied.get(name, 0) >= limit:
            continue
        run = state.get("life", {}).get("runs", {}).get(item["run"], {})
        if run.get("status") != "active" or run.get("resident") != item["resident"]:
            complete(record, item, {"ok": False, "error": "requesting resident has stopped"})
            continue
        runtime = Path(item["runtime"])
        if runtime.is_symlink() or not runtime.is_file() or hashlib.sha256(runtime.read_bytes()).hexdigest() != item["runtime_sha256"]:
            complete(record, item, {"ok": False, "error": "trusted action runtime bytes changed before launch"})
            continue
        current = getattr(record, "_mailbox_runtime", runtime)
        if install_after_review(state) and runtime != current:
            # Queued jobs have no live worker yet. Use the selected archive so
            # they can replay the install event written while they were queued.
            from .runtime import selected
            active = selected(record)
            item.update(runtime=active["entry"], runtime_sha256=active["runtime_sha256"])
        if start(record, item, name, processes, limit=limit):
            occupied[name] = occupied.get(name, 0) + 1


def start(record: Record, item: dict, name: str, processes: dict, *, limit: int | None = None) -> bool:
    root = record.common / "house-home" / "jobs"
    if limit is None:
        limit = lane_slots(name, record.read_state())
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
                    "--repo", str(record.root), "--job", item["id"], "--gate", str(gate_read)],
                    cwd=path, stdin=subprocess.DEVNULL, stdout=output, stderr=errors,
                    start_new_session=True, pass_fds=(gate_read, lock.fileno()))
            item.update(status="running", pgid=child.pid, started_at=time.time())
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
                     runtime_verified: bool) -> None:
    """Best-effort private diagnostics; never authority or an action result.

    This fresh worker Record's lifetime is inclusive. Other Records/processes
    are outside it. A missing/null observation is unavailable, never zero.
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
        counts = record_work.difference((0, 0, 0, 0), record_work.snapshot(record))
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
    options.add_argument("--job", required=True)
    options.add_argument("--gate", type=int, required=True)
    args = options.parse_args(argv)
    if not ID.fullmatch(args.job) or os.read(args.gate, 2) != b"go":
        return 2
    os.close(args.gate)
    record = Record(args.repo)
    path = record.common / "house-home" / "jobs" / args.job
    item = read(path / "job.json")
    if item["status"] != "running" or item["pgid"] != os.getpid():
        return 2
    runtime_verified = False
    try:
        runtime = Path(item["runtime"])
        if runtime.is_symlink() or hashlib.sha256(runtime.read_bytes()).hexdigest() != item["runtime_sha256"]:
            raise ValueError("trusted action runtime bytes changed")
        runtime_verified = True
        os.environ["EMBERHALL_ACTION_JOB"] = item["id"]
        value = execute(record, workspace_path(record, item["run"]),
                        item["resident"], item["run"], item["argv"], item["requestid"])
        response = {"ok": True, "result": value}
    except (*ERRORS, subprocess.SubprocessError) as error:
        response = {"ok": False, "error": type(error).__name__ + ": " + str(error)[:300]}
    write(path / "result.json", response)
    save_worker_work(record, path, item, response, runtime_verified)
    return 0
