"""Read-only inbox fetch in a tagged worker subprocess.

Only the coordinator writes journal state. The worker takes just the public
repository slug and the since stamp and writes raw fetched payloads to its
own bounded result file; OWNER_ID validation, VETO/REPEAL filtering and
journal appends stay on the coordinator thread.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time

from .mailbox import directory, read_json, write_json, MAX_RESPONSE, ERRORS
from .record import Record

LIMIT = 64 * 1024 * 1024
JOB_ID = re.compile(r"^[0-9a-f]{64}$")
BOOT = ("import sys;sys.path.insert(0,sys.argv[1]);"
        "from house.inbox_worker import main;raise SystemExit(main(sys.argv[2:]))")
# At reset of a stuck fetch (two 45 second gh timeouts), the coordinator kills
# the group once this passes and retries on the next minute poll.
TIMEOUT_SECONDS = 150


def _root(record: Record) -> Path:
    root = record.common / "house-home" / "inbox-worker"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def _write(path: Path, value: dict) -> None:
    with directory(path.parent) as parent:
        write_json(parent, path.name, value, LIMIT)


def _read(path: Path) -> dict:
    with directory(path.parent) as parent:
        return read_json(parent, path.name, LIMIT)


def read_state(record: Record) -> dict:
    path = _root(record) / "state.json"
    return _read(path) if path.exists() else {
        "status": "idle", "job_id": None, "pgid": None, "started_at": 0, "stamp": None}


def _members(pgid: int) -> dict[int, str]:
    result = subprocess.run(["ps", "-axo", "pid=,pgid=,stat=,command="],
                            capture_output=True, text=True, check=True, timeout=5)
    members = {}
    for line in result.stdout.splitlines():
        parts = line.strip().split(None, 3)
        if len(parts) == 4 and parts[1] == str(pgid) and not parts[2].startswith("Z"):
            members[int(parts[0])] = parts[3]
    return members


def _stop_owned(pgid: int, job: str) -> None:
    """Signal only a group carrying our --job tag; keep the tagged keeper last."""
    tag = re.compile(r"(?:^|\s)--job " + job + r"(?:\s|$)")
    deadline = time.monotonic() + 5
    while True:
        members = _members(pgid)
        if not members:
            return
        tagged = [pid for pid, command in members.items() if tag.search(command)]
        if not tagged:
            raise ValueError("unidentified inbox worker group; no signal sent")
        keeper = min(tagged)
        targets = [pid for pid in members if pid != keeper]
        if not targets:
            targets = [keeper]
        for pid in targets:
            try:
                if os.getpgid(pid) == pgid:
                    os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if time.monotonic() >= deadline:
            raise ValueError("inbox worker descendants have not stopped")
        if not _members(pgid):
            return
        time.sleep(0.02)


def _stop_unreleased_child(child: subprocess.Popen) -> None:
    """Stop and reap a newly spawned child whose start gate was never released."""
    try:
        child.kill()
    except ProcessLookupError:
        pass
    child.wait(timeout=5)


def _clear(record: Record, state: dict, *, result_ready: bool = False) -> dict:
    job, pgid = state["job_id"], state["pgid"]
    if (isinstance(job, str) and JOB_ID.fullmatch(job) is not None and
            type(pgid) is int and pgid > 1):
        processes = getattr(record, "_inbox_processes", {})
        child = processes.get(job)
        # A reaped worker that wrote its result has finished both synchronous
        # gh calls. There is no live worker to identify or signal.
        completed = (child is not None and child.pid == pgid and
                     child.poll() in (0, 1) and
                     (result_ready or _result_ready(record, state) is not None))
        if not completed:
            _stop_owned(pgid, job)
            if child is not None:
                child.wait(timeout=5)
        processes.pop(job, None)
    path = _root(record) / job if isinstance(job, str) and JOB_ID.fullmatch(job) is not None else None
    if path is not None and path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)
    state.update(status="idle", job_id=None, pgid=None, started_at=0, stamp=None)
    _write(_root(record) / "state.json", state)
    return state


def _result_ready(record: Record, state: dict) -> dict | None:
    path = _root(record) / state["job_id"] / "result.json"
    if not path.exists():
        return None
    try:
        value = _read(path)
    except (OSError, ValueError):
        return None  # Partial or changed while reading; retry on a later poll.
    if value.get("job") != state["job_id"]:
        return None
    return value


def _spawn(record: Record, stamp: str, started_at: float) -> dict:
    root = _root(record)
    for entry in root.iterdir():
        if JOB_ID.fullmatch(entry.name) and entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry, ignore_errors=True)
    job = hashlib.sha256(os.urandom(32)).hexdigest()
    path = root / job
    path.mkdir(mode=0o700)
    source = str(Path(__file__).resolve().parents[1])
    from .council import REPOSITORY
    gate_read, gate_write = os.pipe()
    child = None
    persisted = False
    try:
        with (path / "stdout.log").open("ab") as output, (path / "stderr.log").open("ab") as errors:
            os.chmod(output.name, 0o600)
            os.chmod(errors.name, 0o600)
            child = subprocess.Popen(
                [sys.executable, "-I", "-c", BOOT, source,
                 "--repo", REPOSITORY, "--since", stamp, "--job", job,
                 "--out", str(path), "--gate", str(gate_read)],
                cwd=path, stdin=subprocess.DEVNULL, stdout=output, stderr=errors,
                start_new_session=True, pass_fds=(gate_read,))
        state = {"status": "running", "job_id": job, "pgid": child.pid,
                 "started_at": started_at, "stamp": stamp}
        _write(path / "job.json", {"id": job, "pgid": child.pid})
        _write(root / "state.json", state)
        processes = getattr(record, "_inbox_processes", {})
        processes[job] = child
        record._inbox_processes = processes
        persisted = True
        os.write(gate_write, b"go")
    except (OSError, ValueError, subprocess.SubprocessError):
        if gate_write >= 0:
            os.close(gate_write)
            gate_write = -1
        if not persisted:
            # Before gate release the child has not run gh or spawned descendants.
            if child is not None:
                _stop_unreleased_child(child)
            shutil.rmtree(path, ignore_errors=True)
        raise
    finally:
        if gate_read >= 0:
            os.close(gate_read)
        if gate_write >= 0:
            os.close(gate_write)
    return state


def tick(record: Record, *, stamp: str, started_at: float) -> tuple[str, dict | str | None, dict]:
    """Advance the worker one step without blocking the coordinator.

    Returns (status, payload, state): "result" with raw payloads, "error"
    with the worker error, "pending" while the fetch runs, or "spawned"
    when a fetch just started. Payloads are consumed, never cached.
    """
    state = read_state(record)
    if state["status"] == "running":
        value = _result_ready(record, state)
        child = getattr(record, "_inbox_processes", {}).get(state["job_id"])
        if value is not None and child is not None and child.poll() is None:
            # Publishing the result precedes process exit. Give it another
            # tick to exit naturally, with the usual timeout still in force.
            value = None
        if value is not None:
            started_at = state["started_at"]
            _clear(record, state, result_ready=True)
            if value.get("ok") is True:
                if not isinstance(value.get("issues"), list) or not isinstance(value.get("comments"), list):
                    return "error", "worker returned unexpected payload", state
                return "result", {"issues": value["issues"], "comments": value["comments"],
                                  "started_at": started_at}, state
            return "error", str(value.get("error", "inbox worker failed"))[:500], state
        if time.time() - state["started_at"] >= TIMEOUT_SECONDS:
            _clear(record, state)  # Timed out: kill, then retry below; no cursor advance.
        else:
            return "pending", None, state
    state = _spawn(record, stamp, started_at)
    return "spawned", None, state


def stop(record: Record) -> dict:
    state = read_state(record)
    if state["status"] == "running":
        state = _clear(record, state)
    return state


def recover(record: Record) -> dict:
    return stop(record)


def main(argv=None) -> int:
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--repo", required=True)
    options.add_argument("--since", required=True)
    options.add_argument("--job", required=True)
    options.add_argument("--out", required=True)
    options.add_argument("--gate", type=int)
    args = options.parse_args(argv)
    if JOB_ID.fullmatch(args.job) is None or os.getpgrp() != os.getpid():
        return 2
    if args.gate is not None:
        try:
            if os.read(args.gate, 2) != b"go":
                return 2
        finally:
            os.close(args.gate)
    path = Path(args.out)
    try:
        from .inbox import pages
        issues = pages(f"repos/{args.repo}/issues?state=all&since={args.since}&per_page=100")
        comments = pages(f"repos/{args.repo}/issues/comments?since={args.since}&per_page=100")
        response = {"job": args.job, "ok": True, "issues": issues, "comments": comments}
    except (*ERRORS, subprocess.SubprocessError) as error:
        response = {"job": args.job, "ok": False,
                    "error": type(error).__name__ + ": " + str(error)[:300]}
    _write(path / "result.json", response)
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
