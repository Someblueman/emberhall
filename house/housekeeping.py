"""Tidy finished resident rooms and integration checkouts the house no longer needs.

Every run gets a full private clone (about 85 MB) and every integration
attempt another. Nothing removed them, so a busy day left hundreds behind.

A resident room is removed only when its run has been finished for a while,
its uncommitted bytes were already saved privately (preservation.json), its
contribution (if any) has a final review result or verified retained source,
no action job for the run is still open, and any commits not already on main
were first kept as a verified git bundle in the run's private folder. An
integration checkout is removed once the review receipt that names it is final,
or, if no receipt names it, once it is old and no integration is running.
The sweep holds the integration lock, so it never races an integration.
Old private checkpoints stay while their run is active, their job is locked,
or the shared recovery instructions name them.

    python3 -m house.housekeeping            # report what would be removed
    python3 -m house.housekeeping --apply    # remove it
"""
from __future__ import annotations

import argparse
from collections.abc import Callable
from contextlib import ExitStack
from copy import deepcopy
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time

from . import home_work, providers, run_transcripts
from .files import workspace_path
from .record import Record

GRACE_SECONDS = 3600
RECORD_SECONDS = 72 * 3600    # Steward, 3 December: "Not sure why we would ever need anything after 72h"
RECORD_LIMIT = 10             # finished runs whose records one sweep tidies (a sweep every 10 minutes)
RECORDS_KEPT = "records-kept.json"
# Nothing the house still needs reads these once a run has been over for 72 hours: the coordinator takes usage,
# outcome and waits from them before run-finish, and OpenCode's files serve only that run.
SPENT = ("mailbox.tar.gz", "prompt.txt", "launch.json", "agy.log", "final.txt", "opencode.db", "opencode.db-wal",
         "opencode.db-shm", "opencode.db-journal", "xdg_data_home", "opencode-config", "opencode-settings")
# Receipts and waits stay readable from the run's verified cold-records archive, so the originals can go.
PACKED_TRANSCRIPTS = tuple(run_transcripts.packed_path(Path(name)).name for name in run_transcripts.NAMES)
PACKED = ("mailbox", "logs", *run_transcripts.NAMES, *PACKED_TRANSCRIPTS)
RETIRED_MAILBOX = ".mailbox-retired"
BACKFILL_LIMIT = 4
FINAL = {"integrated", "rejected", "conflict", "tests-failed"}
CANDIDATE = re.compile(r"integration-[0-9a-f]{32}")
JOB_ID = re.compile(r"[0-9a-f]{64}")
RUNTIME_ARCHIVE = re.compile(r"runtime-[0-9a-f]{40}\.pyz")
PENDING_REVIEW = "contribution still awaits a final review"
UPKEEP_FILE = "housekeeping.json"
LIGHT_UPKEEP_SECONDS = 24 * 3600
FULL_UPKEEP_SECONDS = 7 * LIGHT_UPKEEP_SECONDS
LARGE_PACK_BYTES = 256 * 2**20
PAGES_REFS = ("refs/heads/codex/house-pages", "refs/remotes/origin/codex/house-pages")
# The publisher runs almost without pause, so a full upkeep that gave up whenever it found a
# publication running never ran. It waits this long for the running one to finish instead;
# housekeeping runs inside the coordinator's pass, so no new publication starts meanwhile.
UPKEEP_LOCK_WAIT_SECONDS = 300
UPKEEP_LOCK_POLL_SECONDS = 1.0


def _wait_flock(fd: int, deadline: float) -> None:
    """Take an exclusive lock, waiting until deadline (monotonic); BlockingIOError if still held."""
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if time.monotonic() >= deadline:
                raise
        time.sleep(UPKEEP_LOCK_POLL_SECONDS)


def _git(root: Path, *args: str, check: bool = True, timeout: int = 120,
         pass_fds: tuple[int, ...] = ()) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=check,
                          timeout=timeout, pass_fds=pass_fds)


def _json(path: Path) -> dict | None:
    try:
        value = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _size(path: Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def _remove(path: Path) -> None:
    def retry(function, name, _):
        os.chmod(os.path.dirname(name), 0o700)
        if not os.path.islink(name):
            os.chmod(name, 0o700)
        function(name)
    shutil.rmtree(path, onexc=retry)


def open_jobs(private: Path) -> set[str]:
    runs = set()
    for path in (private / "jobs").glob("*/job.json"):
        job = _json(path)
        if job is None or job.get("status") != "done":
            runs.add(str(job.get("run")) if job else "*")
    return runs


def room_hold(record: Record, private: Path, run: str, item: dict, room: Path,
              jobs: set[str], now: float, *, retained: bool) -> str | None:
    """Why this finished room must stay, or None when it is safe to remove."""
    if item.get("status") != "completed":
        return "run is not finished"
    if now - item.get("ended_at", now) < GRACE_SECONDS:
        return "finished less than an hour ago"
    if "*" in jobs or run in jobs:
        return "an action job may still use it"
    folder = private / run
    if not (folder / "preservation.json").is_file():
        return "uncommitted work was never saved privately"
    if (folder / "preservation-error.json").exists() and (_json(folder / "preservation-error.json") or {}).get(
            "workspace_retained"):
        return "kept on purpose after a preservation error"
    contribution = _json(folder / "contribution.json") if (folder / "contribution.json").exists() else {}
    if contribution is None:
        return "contribution record unreadable"
    if contribution.get("status") == "pending-review":
        receipt = _json(folder / "integration.json") or {}
        if receipt.get("contribution") == contribution.get("commit") and receipt.get("status") in FINAL:
            return None
        if not retained or "retained_source" not in contribution:
            return PENDING_REVIEW
        try:
            base, head = _contribution_heads(item, contribution, room)
            if contribution["retained_source"] != home_work.RETAINED_SOURCE:
                raise ValueError("unknown retained source format")
            home_work.verify_retained_source(folder / ("source-" + head + ".git"), record.common, base, head)
        except (OSError, ValueError, subprocess.SubprocessError):
            return "retained contribution could not be verified"
    return None


def _contribution_heads(item: dict, contribution: dict, room: Path) -> tuple[str, str]:
    home_work.validate_contribution_identity(contribution, item.get("source_head"))
    head = contribution["commit"]
    if _room_head(room) != head:
        raise ValueError("contribution identity changed")
    return contribution["base"], head


def _room_head(room: Path) -> str:
    return _git(room, "rev-parse", "--verify", "HEAD").stdout.decode().strip()


def backfill_retained_source(path: Path, item: dict, room: Path) -> bool:
    """Copy one legacy contribution off its room before marking it retained."""
    report = _json(path)
    if report is None or report.get("status") != "pending-review" or "retained_source" in report:
        return False
    try:
        base, head = _contribution_heads(item, report, room)
        if base == head:
            return False
        home_work.retain_source(room, base, head, path)
        report["retained_source"] = home_work.RETAINED_SOURCE
        report.pop("retained_source_error", None)
        home_work.write_contribution(path, report)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return True


def keep_commits(record: Record, private: Path, run: str, item: dict, room: Path) -> str | None:
    """Bundle the room's commits that main does not already contain."""
    head = _room_head(room)
    base = item.get("source_head")
    if head == base:
        return None
    present = _git(record.root, "cat-file", "-e", head + "^{commit}", check=False).returncode == 0
    if present and _git(record.root, "merge-base", "--is-ancestor", head, "HEAD", check=False).returncode == 0:
        return None
    bundle = private / run / "room-commits.bundle"
    temporary = bundle.with_suffix(".tmp")
    exclude = ["^" + base] if base and _git(room, "cat-file", "-e", base + "^{commit}", check=False).returncode == 0 else []
    _git(room, "bundle", "create", "--quiet", str(temporary), "HEAD", *exclude)
    _git(room, "bundle", "verify", "--quiet", str(temporary))
    temporary.chmod(0o600)
    os.replace(temporary, bundle)
    return bundle.name


def candidates(private: Path) -> dict[str, str | None]:
    """Each integration checkout and the status of the receipt that names it."""
    named: dict[str, str | None] = {}
    for path in private.glob("*/integration.json"):
        receipt = _json(path) or {}
        if isinstance(receipt.get("candidate"), str):
            named[receipt["candidate"]] = receipt.get("status")
    return {path.name: named.get(path.name, None) if path.name in named else "unreferenced"
            for path in private.iterdir() if path.is_dir() and CANDIDATE.fullmatch(path.name)}


def pack_status(record: Record) -> dict:
    """Read-only summary of shared repository packs, MIDX, and commit-graph."""
    objects = record.common / "objects"
    pack_dir = objects / "pack"
    packs = [path for path in pack_dir.glob("*.pack") if path.is_file() and not path.is_symlink()] if pack_dir.is_dir() else []
    pack_bytes = 0
    for path in packs:
        try:
            pack_bytes += path.stat().st_size
        except OSError:
            pass
    return {
        "pack_count": len(packs),
        "pack_bytes": pack_bytes,
        "has_midx": (pack_dir / "multi-pack-index").is_file(),
        "has_commit_graph": (objects / "info" / "commit-graph").is_file(),
    }


def _light_upkeep(record: Record, lock_fd: int, steps: list) -> None:
    _git(record.root, "maintenance", "run", "--task=loose-objects", pass_fds=(lock_fd,))
    steps.append("packed loose objects")
    packs = {path.name: path.stat().st_size for path in (record.common / "objects/pack").glob("*.pack")}
    if packs:
        protected = {max(packs, key=packs.__getitem__)}
        protected.update(name for name, size in packs.items() if size >= LARGE_PACK_BYTES)
        # Non-pruning geometric repack rolls up small packs, writes a multi-pack-index,
        # and excludes large packs even when their object counts would put them in the roll-up.
        _git(record.root, "repack", "-dl", "--geometric=2", "--write-midx",
             *("--keep-pack=" + name for name in sorted(protected)), pass_fds=(lock_fd,))
        steps.append("repacked small packs")
        steps.append("wrote multi-pack-index")
    _git(record.root, "commit-graph", "write", "--reachable", "--changed-paths", pass_fds=(lock_fd,))
    steps.append("updated commit-graph")
    journal = getattr(record, "journal_root", record.root)
    if journal != record.root:
        # A selected journal cut writes events to its own bare hot.git with
        # gc.auto=0. Pack its loose objects locally; -l leaves the cold cut
        # it borrows from untouched, and nothing is pruned.
        _git(journal, "maintenance", "run", "--task=loose-objects", pass_fds=(lock_fd,))
        _git(journal, "repack", "-dl", "--geometric=2", pass_fds=(lock_fd,))
        steps.append("packed the selected journal writer")


def incremental_pack_upkeep(record: Record, private: Path | None = None, *, apply: bool = False) -> dict:
    """Lock-safe, non-pruning geometric pack, MIDX, and commit-graph maintenance."""
    private = record.common / "house-home" if private is None else private
    before = pack_status(record)
    if not apply:
        return {"applied": False, "before": before, "after": before, "steps": []}
    private.mkdir(mode=0o700, exist_ok=True)
    steps: list[str] = []
    with (private / "integration.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"applied": False, "skipped": "an integration is running",
                    "before": before, "after": before, "steps": []}
        _light_upkeep(record, lock.fileno(), steps)
    return {"applied": True, "before": before, "after": pack_status(record), "steps": steps}


def _check_borrowers(record: Record, private: Path, state: dict) -> None:
    borrowers = {}
    runs = state.get("life", {}).get("runs", {})
    for alternate in private.glob("*/source-*.git/objects/info/alternates"):
        source = alternate.parents[2]
        report = _json(source.parent / "contribution.json") or {}
        borrowers[source] = runs.get(source.parent.name, {}).get("source_head", report.get("base"))
    for parent in (private / "residents", record.root / ".house-residents"):
        for alternate in parent.glob("*/.git/objects/info/alternates"):
            room = alternate.parents[3]
            run = runs.get(room.name, {})
            if run.get("status") == "active":
                raise ValueError(f"resident room {room.name} can still change its borrowed objects")
            borrowers[room / ".git"] = run.get("source_head")
    if not borrowers:
        return

    main = set(_git(record.root, "--no-replace-objects", "rev-list", "--objects", "--no-object-names",
                    "refs/heads/main").stdout.decode().splitlines())
    for source, base in borrowers.items():
        if not isinstance(base, str) or base not in main:
            raise ValueError(f"could not verify the main-history base for {source.name}")
        # Every object needed outside main history must be local to the
        # borrower. Include detached HEAD, reflogs and the working index.
        needed = set(_git(source, "--no-replace-objects", "-c", "core.fsmonitor=false",
                          "rev-list", "--objects", "--no-object-names", "--all",
                          "--reflog", "--indexed-objects", "HEAD", "^" + base).stdout.decode().splitlines())
        objects = source / "objects"
        needed.difference_update(main)
        needed = {oid for oid in needed if not (objects / oid[:2] / oid[2:]).is_file()}
        for index in (objects / "pack").glob("*.idx"):
            if not needed:
                break
            if not index.with_suffix(".pack").is_file():
                continue
            with index.open("rb") as data:
                entries = subprocess.run(["git", "show-index"], stdin=data, capture_output=True,
                                         check=True, timeout=120).stdout.splitlines()
            needed.difference_update(entry.split()[1].decode() for entry in entries)
        if needed:
            raise ValueError(f"{source.name} borrows objects outside main history")


def _prune_locks(record: Record, private: Path, locks: ExitStack) -> tuple[int, ...]:
    from .publish import INDEX_STAGE
    worker = private / "publication"
    worker.mkdir(mode=0o700, exist_ok=True)
    paths = [worker / "worker.lock", private / "publisher.lock", record.common / "house-writer.lock"]
    deadline = time.monotonic() + UPKEEP_LOCK_WAIT_SECONDS
    descriptors = []
    for path in paths:
        lock = locks.enter_context(path.open("a+b"))
        _wait_flock(lock.fileno(), deadline)
        descriptors.append(lock.fileno())
    # A direct publisher's Git child can outlive its parent and still hold
    # the staging lock while it commits or updates the Pages ref.
    staging_id = hashlib.sha256(os.fsencode(private.resolve())).hexdigest()
    fallback = Path(tempfile.gettempdir()) / ("house-public-staging-" + staging_id)
    for directory in (private, fallback):
        for stage in directory.glob("house-public-index-*"):
            if not INDEX_STAGE.fullmatch(stage.name):
                continue
            try:
                lock = locks.enter_context((stage / "lock").open("rb"))
            except FileNotFoundError:
                continue
            _wait_flock(lock.fileno(), deadline)
            descriptors.append(lock.fileno())
    return tuple(descriptors)


def _full_upkeep(record: Record, lock_fds: tuple[int, ...], steps: list) -> None:
    for ref in PAGES_REFS:
        exists = _git(record.root, "reflog", "exists", ref, check=False)
        if exists.returncode == 1:
            continue
        exists.check_returncode()
        _git(record.root, "reflog", "expire", "--expire=now", ref, pass_fds=lock_fds)
        steps.append("expired " + ref)
    # With the house writers fenced, discard unreachable objects in old packs
    # directly. Pack mtimes can be refreshed when Git reuses an existing object.
    _git(record.root, "repack", "-adl", "--no-cruft", "--write-midx", pass_fds=lock_fds, timeout=900)
    steps.append("repacked reachable objects")
    steps.append("wrote multi-pack-index")
    _git(record.root, "prune", "--expire=now", pass_fds=lock_fds)
    steps.append("pruned unreachable loose objects")
    _git(record.root, "commit-graph", "write", "--reachable", "--changed-paths", pass_fds=lock_fds)
    steps.append("updated commit-graph")


def _upkeep_error(error: Exception) -> str:
    stderr = getattr(error, "stderr", None)
    if stderr:
        return (f"{type(error).__name__}: " + stderr.decode(errors="replace").strip())[:500]
    return f"{type(error).__name__}: {error}"[:500]


def _git_upkeep(record: Record, private: Path, state: dict, now: float, lock_fd: int) -> dict:
    from .home import write_private

    path = private / UPKEEP_FILE
    summary = _json(path) or {}
    previous = summary.get("git")
    upkeep = dict(previous) if isinstance(previous, dict) else {}
    objects = record.common / "objects"

    def save() -> None:
        if upkeep != previous:
            write_private(path, summary | {"git": upkeep})

    def due(task: str, interval: int) -> bool:
        last = upkeep.get(task)
        if isinstance(last, dict) and isinstance(last.get("at"), (int, float)):
            return now - last["at"] >= interval
        return True

    def run(task: str, action, *args) -> None:
        steps = []
        attempt = upkeep[task] = {"at": now, "steps": steps, "bytes_before": _size(objects),
                                 "bytes_after": None, "error": "upkeep interrupted"}
        save()
        try:
            action(record, *args, steps)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            attempt["error"] = _upkeep_error(error)
        else:
            attempt["error"] = None
        finally:
            attempt["bytes_after"] = _size(objects)
            save()

    try:
        if not upkeep.get("auto_gc_disabled"):
            _git(record.root, "config", "--local", "gc.auto", "0", pass_fds=(lock_fd,))
            upkeep["auto_gc_disabled"] = True
            save()
        if due("light", LIGHT_UPKEEP_SECONDS):
            run("light", _light_upkeep, lock_fd)
        if due("full", FULL_UPKEEP_SECONDS):
            if 2 * shutil.disk_usage(objects).free < 3 * _size(objects):
                upkeep["full_deferred"] = "free disk below 1.5 times the object store size"
            else:
                _check_borrowers(record, private, state)
                with ExitStack() as locks:
                    try:
                        descriptors = _prune_locks(record, private, locks)
                    except BlockingIOError:
                        upkeep["full_deferred"] = "a publication or journal writer is active"
                    else:
                        if 2 * shutil.disk_usage(objects).free < 3 * _size(objects):
                            upkeep["full_deferred"] = "free disk below 1.5 times the object store size"
                        else:
                            upkeep.pop("full_deferred", None)
                            run("full", _full_upkeep, (lock_fd, *descriptors))
        upkeep.pop("error", None)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        upkeep["error"] = _upkeep_error(error)
    save()
    return upkeep


def _save_sweep_summary(private: Path, now: float, report: dict) -> None:
    from .home import write_private

    records = report.get("records", {}).get("runs", 0)
    checkpoints = report["checkpoints"]
    jobs = report.get("jobs", {"jobs": 0, "bytes": 0})
    runtimes = report.get("runtimes", {"archives": 0, "bytes": 0})
    if not (report["rooms"] or report["checkouts"] or records or checkpoints["jobs"]
            or jobs.get("jobs") or runtimes.get("archives")):
        return
    # Archive packing runs without the integration lock. Reacquire briefly to
    # preserve concurrent upkeep timestamps and keep the latest sweep summary.
    with (private / "integration.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        path = private / UPKEEP_FILE
        summary = _json(path) or {}
        if summary.get("at", 0) > now:
            return
        write_private(path, summary | {"at": now, "rooms": len(report["rooms"]), "checkouts": len(report["checkouts"]),
                                      "records": records, "checkpoints": checkpoints, "jobs": jobs,
                                      "runtimes": runtimes, "bytes": report["bytes"], "kept": report["kept"]})


def _sweep_records(state: dict, private: Path, now: float, report: dict, *, apply: bool) -> None:
    with (private / "records.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        tidy_records(state, private, now, report, apply=apply)


def _remove_finished_opencode_databases(state: dict, private: Path, report: dict) -> None:
    """Catch OpenCode credential databases left in stopped runs (a straggling child can recreate them)."""
    from . import opencode_auth
    removed = 0
    for run, item in state.get("life", {}).get("runs", {}).items():
        if item.get("agent") != "opencode" or item.get("status") != "completed":
            continue
        if not re.fullmatch(r"[0-9a-f]{32}", run):
            continue
        folder = private / run
        if folder.is_symlink() or not folder.is_dir():
            continue
        if not any((folder / name).exists() or (folder / name).is_symlink()
                   for name in opencode_auth.DATABASE_FILES):
            continue
        try:
            opencode_auth.cleanup(folder)
        except OSError:
            continue
        removed += 1
    report["opencode_databases_removed"] = removed


def sweep(record: Record, private: Path | None = None, *, apply: bool = False,
          now: float | None = None, limit: int | None = None,
          active_runtime: Path | str | None = None,
          dispatch_records: Callable[[Callable[[], None]], bool] | None = None) -> dict:
    private = record.common / "house-home" if private is None else private
    now = time.time() if now is None else now
    report = {"rooms": [], "checkouts": [], "checkpoints": {"jobs": 0, "bytes": 0},
              "jobs": {"jobs": 0, "bytes": 0}, "runtimes": {"archives": 0, "bytes": 0},
              "packs": pack_status(record), "kept": {}, "bytes": 0, "applied": apply}
    with (private / "integration.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return report | {"skipped": "an integration is running"}
        state = record.read_state()
        retained = providers.housekeeping_changed(state)
        backfills = BACKFILL_LIMIT
        jobs = open_jobs(private)
        if apply:
            _remove_finished_opencode_databases(state, private, report)
        for run, item in state.get("life", {}).get("runs", {}).items():
            if limit is not None and len(report["rooms"]) + len(report["checkouts"]) >= limit:
                break
            try:
                room = workspace_path(record, run, state)
            except (OSError, ValueError):
                continue
            if not room.is_dir() or room.is_symlink():
                continue
            hold = room_hold(record, private, run, item, room, jobs, now, retained=retained)
            if hold == PENDING_REVIEW and retained and apply and backfills:
                backfills -= 1
                if backfill_retained_source(private / run / "contribution.json", item, room):
                    hold = room_hold(record, private, run, item, room, jobs, now, retained=retained)
            if hold:
                report["kept"][hold] = report["kept"].get(hold, 0) + 1
                continue
            size = _size(room)
            entry = {"run": run, "bytes": size}
            if apply:
                try:
                    entry["kept_commits"] = keep_commits(record, private, run, item, room)
                except (OSError, subprocess.SubprocessError) as error:
                    key = "could not bundle its commits"
                    report["kept"][key] = report["kept"].get(key, 0) + 1
                    continue
                _remove(room)
            report["rooms"].append(entry)
            report["bytes"] += size
        for name, status in sorted(candidates(private).items()):
            if limit is not None and len(report["rooms"]) + len(report["checkouts"]) >= limit:
                break
            path = private / name
            final = status in FINAL
            old = now - path.stat().st_mtime >= GRACE_SECONDS
            if not (final or (status == "unreferenced" and old)):
                key = "integration checkout still in use"
                report["kept"][key] = report["kept"].get(key, 0) + 1
                continue
            size = _size(path)
            if apply:
                _remove(path)
            report["checkouts"].append({"name": name, "status": status, "bytes": size})
            report["bytes"] += size
        # Read RESUME.md and prune while source integration is excluded.
        tidy_checkpoints(record, state, private, now, report, apply=apply, jobs=jobs)
        tidy_jobs(state, private, now, report, apply=apply)
        tidy_runtimes(record, state, private, now, report, apply=apply, active_runtime=active_runtime)
        if retained and apply:
            try:
                report["git"] = _git_upkeep(record, private, state, now, lock.fileno())
            except OSError as error:
                report["git"] = {"error": _upkeep_error(error)}
            report["packs"] = pack_status(record)
    if retained:
        # Outside the integration lock: packing must never hold up a merge.
        if apply and dispatch_records is not None:
            # Share neither the Record nor the returned report with the worker.
            runs = state.get("life", {}).get("runs", {})
            record_state = {"life": {"runs": runs}}
            record_report = deepcopy(report)

            def pack_records() -> None:
                _sweep_records(record_state, private, now, record_report, apply=True)
                _save_sweep_summary(private, now, record_report)

            if dispatch_records(pack_records):
                return report
        else:
            _sweep_records(state, private, now, report, apply=apply)
    if apply:
        _save_sweep_summary(private, now, report)
    return report


CHECKPOINTS_KEPT = 3  # The newest few stay even unnamed: a recovery note may still be under review.


def _named_checkpoints(root: Path, keys: list[str]) -> set[str] | None:
    """Keys that the shared checkout's docs or evidence name, or None if unknown."""
    named = set()
    for start in range(0, len(keys), 200):  # Stay well inside the argument limit.
        batch = keys[start:start + 200]
        try:
            found = subprocess.run(["git", "grep", "-h", "-o", "-F", *[arg for key in batch for arg in ("-e", key)],
                                    "--", "docs", "evidence"],
                                   cwd=root, capture_output=True, timeout=120)
        except (OSError, subprocess.SubprocessError):
            return None
        if found.returncode not in (0, 1):
            return None
        named.update(found.stdout.decode("ascii", "replace").split())
    return named


def _checkpoint_age_key(path: Path) -> float:
    """Newest first by job metadata; folders without readable metadata sort last."""
    try:
        metadata = path / "job.json"
        if metadata.is_symlink() or not metadata.is_file():
            return 0.0
        return metadata.stat().st_mtime
    except OSError:
        return 0.0


def tidy_checkpoints(record: Record, state: dict, private: Path, now: float, report: dict,
                     *, apply: bool, jobs: set[str]) -> None:
    """Remove old private checkpoints that no active run, open job or recovery note needs."""
    root = private / "checkpoints"
    if root.is_symlink() or not root.is_dir() or "*" in jobs:
        return
    folders = [path for path in root.iterdir() if not path.is_symlink() and path.is_dir()]
    folders.sort(key=_checkpoint_age_key, reverse=True)
    named = _named_checkpoints(record.root, [path.name for path in folders])
    try:
        # The recovery guide may name a bundle before that edit is committed.
        resume = (record.root / "docs" / "RESUME.md").read_text()
    except (OSError, ValueError):
        return
    if named is None:
        return
    named |= {path.name for path in folders if path.name in resume}
    runs = state.get("life", {}).get("runs", {})
    for path in folders[CHECKPOINTS_KEPT:]:
        if path.name in named:
            continue
        metadata = path / "job.json"
        if metadata.is_symlink() or not metadata.is_file():
            continue
        try:
            fd = os.open(path / "job.lock", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError:
            continue
        try:
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    continue
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if now - metadata.stat().st_mtime <= RECORD_SECONDS:
                    continue
            except OSError:
                continue
            job = _json(metadata)
            binding = job.get("binding") if job else None
            run = binding.get("run") if isinstance(binding, dict) else None
            if (not isinstance(run, str) or not run or run in jobs
                    or runs.get(run, {}).get("status") == "active"):
                continue
            size = _size(path)
            if apply:
                try:
                    _remove(path)
                except OSError:
                    reason = "checkpoint could not be removed"
                    report["kept"][reason] = report["kept"].get(reason, 0) + 1
                    continue
            report["checkpoints"]["jobs"] += 1
            report["checkpoints"]["bytes"] += size
            report["bytes"] += size
        finally:
            os.close(fd)


def tidy_jobs(state: dict, private: Path, now: float, report: dict, *, apply: bool,
              record_seconds: int = RECORD_SECONDS, held: set[str] | None = None) -> None:
    """Remove terminal done action jobs older than record_seconds for finished unheld runs."""
    root = private / "jobs"
    if root.is_symlink() or not root.is_dir():
        return
    held = _failed_hold() if held is None else set(held)
    runs = (state.get("life", {}) or {}).get("runs", {}) if isinstance(state, dict) else {}
    report.setdefault("jobs", {"jobs": 0, "bytes": 0})
    for path in sorted(root.iterdir(), key=lambda entry: entry.name):
        if path.is_symlink() or not path.is_dir() or not JOB_ID.fullmatch(path.name):
            continue
        metadata = path / "job.json"
        result_file = path / "result.json"
        if metadata.is_symlink() or not metadata.is_file():
            continue
        if result_file.is_symlink() or not result_file.is_file():
            continue
        item = _json(metadata)
        if item is None or item.get("status") != "done":
            continue
        run = item.get("run")
        if (not isinstance(run, str) or not run or run in held
                or runs.get(run, {}).get("status") != "completed"):
            continue
        finished = item.get("finished_at")
        if isinstance(finished, (int, float)) and not isinstance(finished, bool) and math.isfinite(finished):
            age_ts = float(finished)
        else:
            try:
                age_ts = metadata.stat().st_mtime
            except OSError:
                continue
        if now - age_ts <= record_seconds:
            continue
        lock_path = path / "job.lock"
        lock_fd = None
        if lock_path.exists() or lock_path.is_symlink():
            try:
                lock_fd = os.open(lock_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                if not stat.S_ISREG(os.fstat(lock_fd).st_mode):
                    continue
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                continue
            finally:
                if lock_fd is not None and not apply:
                    os.close(lock_fd)
                    lock_fd = None
        try:
            size = _size(path)
            if apply:
                try:
                    _remove(path)
                except OSError:
                    reason = "job could not be removed"
                    report["kept"][reason] = report["kept"].get(reason, 0) + 1
                    continue
            report["jobs"]["jobs"] += 1
            report["jobs"]["bytes"] += size
            report["bytes"] += size
        finally:
            if lock_fd is not None:
                os.close(lock_fd)


def _runtime_name(value: object) -> str | None:
    if not isinstance(value, (str, Path)) or not str(value):
        return None
    name = Path(value).name
    return name if RUNTIME_ARCHIVE.fullmatch(name) else None


def _head_runtime_name(value: object) -> str | None:
    if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value):
        return f"runtime-{value}.pyz"
    return None


def _referenced_runtimes(record: Record, state: dict, private: Path,
                         active_runtime: Path | str | None) -> set[str] | None:
    """Every runtime-*.pyz filename still referenced anywhere, or None on unreadable authority."""
    protected: set[str] = set()

    def add_name(value: object) -> None:
        name = _runtime_name(value)
        if name:
            protected.add(name)

    def add_head(value: object) -> None:
        name = _head_runtime_name(value)
        if name:
            protected.add(name)

    # 1. Active pinned runtime receipt (fail closed if present and unreadable).
    active_file = private / "active-runtime.json"
    if active_file.exists() or active_file.is_symlink():
        if active_file.is_symlink() or not active_file.is_file():
            return None
        receipt = _json(active_file)
        if receipt is None or not _runtime_name(receipt.get("entry")):
            return None
        add_name(receipt.get("entry"))
        add_head(receipt.get("source_head"))

    # 2. Live coordinator runtime (passed explicitly or attached to record).
    add_name(active_runtime)
    add_name(getattr(record, "_mailbox_runtime", None))

    # 3. Pending owner upgrade request (fail closed if present and unreadable).
    upgrade_file = private / "owner-install.json"
    if upgrade_file.exists() or upgrade_file.is_symlink():
        if upgrade_file.is_symlink() or not upgrade_file.is_file():
            return None
        upgrade = _json(upgrade_file)
        if upgrade is None:
            return None
        add_head(upgrade.get("source_commit"))
        add_head(upgrade.get("source_head"))
        add_name(upgrade.get("entry"))
        try:
            add_head(_git(record.root, "rev-parse", "--verify", "HEAD").stdout.decode().strip())
        except (OSError, subprocess.SubprocessError):
            pass

    # 4. Latest journaled install (matches runtime.recover_install), review_install, wake_policy,
    #    and approved pending council renovations.
    maintenance = state.get("maintenance", {}) if isinstance(state, dict) else {}
    if isinstance(maintenance, dict):
        installs = [
            entry for entry in (maintenance.get("migrations") or {}).values()
            if isinstance(entry, dict) and isinstance(entry.get("sequence"), int)
        ]
        installs.extend(
            entry for entry in (maintenance.get("renovations") or {}).values()
            if isinstance(entry, dict) and "owner_migration" not in entry
            and isinstance(entry.get("sequence"), int)
        )
        if installs:
            latest = max(installs, key=lambda entry: entry["sequence"])
            add_head(latest.get("source_head"))
        review_install = maintenance.get("review_install")
        if isinstance(review_install, dict):
            add_head(review_install.get("commit"))
            add_head(review_install.get("source_head"))

    wake_policy = state.get("wake_policy", {}) if isinstance(state, dict) else {}
    if isinstance(wake_policy, dict):
        add_head(wake_policy.get("source_head"))

    rules = (state.get("council", {}) or {}).get("rules", {}) if isinstance(state, dict) else {}
    if isinstance(rules, dict):
        for rule in rules.values():
            if isinstance(rule, dict) and rule.get("mode") == "renovation" and rule.get("status") == "approved":
                renovation = rule.get("renovation")
                if isinstance(renovation, dict):
                    add_head(renovation.get("source_commit"))

    # 5. Active resident runs (source_head, launch.json, and workspace .house-client).
    runs = (state.get("life", {}) or {}).get("runs", {}) if isinstance(state, dict) else {}
    if isinstance(runs, dict):
        for run, item in runs.items():
            if not isinstance(item, dict) or item.get("status") != "active":
                continue
            add_head(item.get("source_head"))
            launch = private / run / "launch.json"
            if launch.exists() or launch.is_symlink():
                if launch.is_symlink() or not launch.is_file():
                    return None
                try:
                    protected.update(RUNTIME_ARCHIVE.findall(launch.read_text(errors="replace")))
                except OSError:
                    return None
            try:
                room = workspace_path(record, run, state)
            except (OSError, ValueError):
                room = None
            if room is not None:
                client = room / ".house-client"
                if client.exists() or client.is_symlink():
                    if client.is_symlink() or not client.is_file():
                        return None
                    try:
                        protected.update(RUNTIME_ARCHIVE.findall(client.read_text(errors="replace")))
                    except OSError:
                        return None

    # 6. Open (non-done) action jobs (fail closed if any job.json is unreadable).
    jobs_root = private / "jobs"
    if jobs_root.is_dir() and not jobs_root.is_symlink():
        for entry in jobs_root.iterdir():
            if entry.is_symlink() or not entry.is_dir() or not JOB_ID.fullmatch(entry.name):
                continue
            meta = entry / "job.json"
            if not meta.exists() and not meta.is_symlink():
                continue
            if meta.is_symlink() or not meta.is_file():
                return None
            job = _json(meta)
            if job is None:
                return None
            if job.get("status") != "done":
                add_name(job.get("runtime"))

    # 7. Live retained mailbox read/inspection workers on this Record.
    readers = getattr(record, "_mailbox_readers", None)
    if isinstance(readers, dict):
        for worker in readers.values():
            add_name(getattr(worker, "runtime", None))

    return protected


def tidy_runtimes(record: Record, state: dict, private: Path, now: float, report: dict, *, apply: bool,
                  active_runtime: Path | str | None = None, grace_seconds: int = GRACE_SECONDS) -> None:
    """Remove retired runtime-*.pyz archives not referenced by active state, runs, jobs, or upgrades."""
    if private.is_symlink() or not private.is_dir():
        return
    report.setdefault("runtimes", {"archives": 0, "bytes": 0})
    with (private / "runtime.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            reason = "runtime activation lock is held"
            report["kept"][reason] = report["kept"].get(reason, 0) + 1
            return
        protected = _referenced_runtimes(record, state, private, active_runtime)
        if protected is None:
            reason = "runtime references unreadable"
            report["kept"][reason] = report["kept"].get(reason, 0) + 1
            return
        for path in sorted(private.iterdir(), key=lambda entry: entry.name):
            if path.is_symlink() or not path.is_file() or not RUNTIME_ARCHIVE.fullmatch(path.name):
                continue
            if path.name in protected:
                continue
            try:
                info = path.stat()
            except OSError:
                continue
            if now - info.st_mtime <= grace_seconds:
                continue
            size = info.st_size
            if apply:
                try:
                    path.unlink()
                except OSError:
                    reason = "runtime archive could not be removed"
                    report["kept"][reason] = report["kept"].get(reason, 0) + 1
                    continue
            report["runtimes"]["archives"] += 1
            report["runtimes"]["bytes"] += size
            report["bytes"] += size


def _archive_covers(folder: Path, archive: Path) -> bool:
    """True when every packed file still in the run folder is in the verified archive, byte for byte."""
    from .mailbox_archive import file_fingerprint, list_entries, verify_archive
    if archive.is_symlink() or any((folder / name).is_symlink() for name in (*PACKED, RETIRED_MAILBOX)):
        return False
    retired = folder / RETIRED_MAILBOX
    if retired.exists() and not retired.is_dir():
        return False
    verify_archive(archive)
    entries = {entry["name"]: entry for entry in list_entries(archive)}
    files: list[tuple[Path | run_transcripts.Transcript, str]] = []
    for name, prefix in (("mailbox", "mailbox"), (RETIRED_MAILBOX, "mailbox"), ("logs", "logs")):
        directory = folder / name
        if directory.is_dir():
            files.extend((path, f"{prefix}/{path.relative_to(directory).as_posix()}")
                         for path in sorted(directory.rglob("*")) if path.is_symlink() or path.is_file())
    # All copies of a top-level stream must agree with the same decoded archive entry.
    for name in run_transcripts.NAMES:
        plain = folder / name
        blocks = run_transcripts.packed_path(plain)
        if plain.exists():
            files.append((plain, "logs/" + name))
        if blocks.exists():
            files.append((run_transcripts.Transcript(blocks, packed=True), "logs/" + name))
    for source, name in files:
        path = source if isinstance(source, Path) else source.path
        if path.is_symlink():
            return False
        entry = entries.get(name)
        if entry is None or file_fingerprint(source) != (entry["bytes"], entry["sha256"]):
            return False
    return True


def tidy_records(state: dict, private: Path, now: float, report: dict, *, apply: bool) -> None:
    """Pack a finished run's mailbox and logs into its verified archive, then drop what nothing reads."""
    from .maintenance import FAILED_ATTEMPTS
    from .mailbox_archive import LOCATOR_NAME, archive_dir_for, has_sources, migrate_closed_run
    from .home import write_private
    keep = {proof.run for proof in FAILED_ATTEMPTS.values()}    # owner-release evidence stays exactly as it is
    report.setdefault("records", {"runs": 0, "bytes": 0})
    kept = report["kept"]
    tidied = 0
    covered_names = (RETIRED_MAILBOX,) + PACKED
    for run, item in state.get("life", {}).get("runs", {}).items():
        if tidied >= RECORD_LIMIT:
            break
        if (run in keep or item.get("status") != "completed"
                or now - item.get("ended_at", now) < RECORD_SECONDS or not re.fullmatch(r"[0-9a-f]{32}", run)):
            continue
        folder = private / run
        if folder.is_symlink() or not folder.is_dir():
            continue
        names = [name for name in SPENT + covered_names
                 if (folder / name).exists() or (folder / name).is_symlink()]
        if not names:
            continue
        if (folder / RECORDS_KEPT).exists():
            key = "records kept: the archive did not cover them (see records-kept.json)"
            kept[key] = kept.get(key, 0) + 1
            continue
        tidied += 1
        archive = archive_dir_for(folder)
        packed = False
        verified = False
        try:
            if any(name in covered_names for name in names):
                for name in PACKED_TRANSCRIPTS:
                    path = folder / name
                    if name in names and (path.is_symlink() or not path.is_file()):
                        raise ValueError("packed transcript is not a regular file")
                published = (archive / LOCATOR_NAME).is_file() or archive.is_symlink()
                if not published and RETIRED_MAILBOX in names:
                    raise ValueError("retired mailbox has no published archive")
                if not published and not has_sources(folder):
                    packed = True                 # only empty folders: nothing to keep
                elif not published and not apply:
                    packed = True                 # a dry run reports what apply would remove once packed
                else:
                    if not published:
                        migrate_closed_run(folder)    # verifies every entry, accounting and a receipt first
                    verified = packed = _archive_covers(folder, archive)
                    if not packed and apply:
                        write_private(folder / RECORDS_KEPT, {"at": now, "reason": "archive does not cover these files"})
        except (OSError, ValueError) as error:
            if apply:
                write_private(folder / RECORDS_KEPT, {"at": now, "reason": f"{type(error).__name__}: {error}"[:500]})
            key = "records not packed: archive could not be made or verified"
            kept[key] = kept.get(key, 0) + 1
        try:
            for name in names:
                if name in covered_names and not packed:
                    continue
                path = folder / name
                size = 0 if path.is_symlink() else _size(path) if path.is_dir() else path.stat().st_size
                if apply:
                    if name == "mailbox" and verified and path.is_dir():
                        # Readers switch to the verified archive before any receipt is unlinked.
                        path = path.rename(folder / RETIRED_MAILBOX)
                    if path.is_dir() and not path.is_symlink():
                        _remove(path)
                    else:
                        path.unlink()
                report["records"]["bytes"] += size
                report["bytes"] += size
        except OSError:
            key = "records only partly removed"
            kept[key] = kept.get(key, 0) + 1
            continue
        report["records"]["runs"] += 1


# --- Bounded run retention (copy-trial slice of keep-only-what-the-house-reads) ---
# Dry-run-first helpers that operate only on an explicitly passed private root
# and run map. Nothing here touches live data: callers pass disposable copies
# (or state read from the Record) and choose whether to report or apply.
# Read-only commands mirror house/mailbox.py: MUTATIONS is ALLOWED minus these.
READONLY_COMMANDS = frozenset({"status", "rules", "verify", "read", "digest",
                               "lens", "wait", "receipt", "lesson"})
OPENCODE_FILES = ("opencode.db", "opencode.db-wal", "opencode.db-shm",
                  "opencode.db-journal")


def _command_of(item) -> str | None:
    if not isinstance(item, dict):
        return None
    request = item.get("request")
    if not isinstance(request, dict):
        return None
    argv = request.get("argv")
    if isinstance(argv, list) and argv and isinstance(argv[0], str):
        return argv[0]
    return None


def classify_envelope(item) -> tuple[str, str]:
    """Return ("strip", reason) or ("keep", reason) for one mailbox envelope.

    Only successful read-only responses lose their body. Mutations, errors,
    pending (crash-before-delivery, no response yet) and malformed envelopes
    are always kept byte for byte.
    """
    command = _command_of(item)
    response = item.get("response") if isinstance(item, dict) else None
    if not isinstance(response, dict):
        return "keep", "no response yet (re-executable); keep"
    if response.get("ok") is not True or "result" not in response:
        return "keep", "mutation or error receipt; keep"
    if command not in READONLY_COMMANDS:
        return "keep", "state-changing command; keep"
    if command is None:
        return "keep", "unreadable envelope; keep"
    return "strip", "successful read-only body; safe to thin"


def _stub_bytes(item: dict) -> tuple[dict, int, int]:
    """Return (thinned envelope, bytes_before, bytes_after)."""
    before = len(json.dumps(item, sort_keys=True, allow_nan=False).encode())
    response = item["response"]
    result = response.get("result")
    result_raw = json.dumps(result, sort_keys=True, allow_nan=False).encode()
    stub = dict(item)
    stub_response = {k: v for k, v in response.items() if k != "result"}
    stub_response.update({
        "omitted_read_body": True,
        "result_bytes": len(result_raw),
        "result_sha256": hashlib.sha256(result_raw).hexdigest(),
    })
    stub["response"] = stub_response
    after = len(json.dumps(stub, sort_keys=True, allow_nan=False).encode())
    return stub, before, after


def thin_envelope(item: dict) -> tuple[dict, int, int]:
    """Strip one successful read-only body; keep timing, request and hashes."""
    kind, _ = classify_envelope(item)
    if kind != "strip":
        raw = len(json.dumps(item, sort_keys=True, allow_nan=False).encode())
        return item, raw, raw
    return _stub_bytes(item)


def _mailbox_files(folder: Path) -> list[Path]:
    mailbox = folder / "mailbox"
    if not mailbox.is_dir() or mailbox.is_symlink():
        return []
    try:
        from .mailbox import ID
    except (ImportError, ValueError):
        pattern = re.compile(r"[0-9a-f]{64}")
    else:
        pattern = ID
    out = []
    try:
        for name in sorted(mailbox.iterdir()):
            if name.is_file() and not name.is_symlink() and pattern.fullmatch(name.stem or ""):
                out.append(name)
    except OSError:
        return []
    return out


def _file_bytes(path: Path) -> int:
    try:
        if path.is_dir() and not path.is_symlink():
            return _size(path)
        return 0 if path.is_symlink() else path.stat().st_size
    except OSError:
        return 0


def _study_copy_bytes(private: Path) -> tuple[int, int]:
    """Measure the held source and published scratch without following aliases."""
    from .mailbox import directory, read_json
    from .study_copy_approval import APPROVAL_FILE, JSON_LIMIT, scratch_slot, standalone_source

    seen: set[tuple[int, int]] = set()

    def tree_bytes(path: Path) -> int:
        total = 0
        try:
            if path.resolve(strict=True) != path:
                return 0
            for _, _, files, fd in os.fwalk(path, follow_symlinks=False):
                for name in files:
                    try:
                        item = os.stat(name, dir_fd=fd, follow_symlinks=False)
                    except OSError:
                        continue
                    identity = (item.st_dev, item.st_ino)
                    if stat.S_ISREG(item.st_mode) and identity not in seen:
                        seen.add(identity)
                        total += item.st_size
        except (OSError, RuntimeError):
            pass
        return total

    held = 0
    try:
        with directory(private.parent, private.name) as fd:
            config = read_json(fd, APPROVAL_FILE, JSON_LIMIT)
        held = tree_bytes(standalone_source(Path(config["source"])))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        pass
    # The published copy still takes space after the approval expires or is removed.
    provisioned = tree_bytes(scratch_slot(private.parent.resolve()) / "study-copy")
    return held, provisioned


def _failed_hold() -> set[str]:
    try:
        from .maintenance import FAILED_ATTEMPTS
    except (ImportError, ValueError):
        return set()
    return {proof.run for proof in FAILED_ATTEMPTS.values()}


def _has_run_folder(private: Path, run: str) -> bool:
    if not re.fullmatch(r"[0-9a-f]{32}", run):
        return False
    folder = private / run
    return not folder.is_symlink() and folder.is_dir()


def _eligible_runs(state: dict, private: Path, now: float, record_seconds: int,
                   held: set[str]) -> dict[str, dict]:
    """Successful, old enough, unheld runs that own a private folder."""
    runs = (state.get("life", {}) or {}).get("runs", {}) if isinstance(state, dict) else {}
    out = {}
    for run, item in runs.items():
        if run in held or not isinstance(item, dict) or not _has_run_folder(private, run):
            continue
        # Every recorded run-finish outcome has status "completed".
        if item.get("status") != "completed" or item.get("outcome") != "success":
            continue
        ended = item.get("ended_at")
        if not isinstance(ended, (int, float)) or not ended == ended:
            continue
        if now - ended < record_seconds:
            continue
        out[str(run)] = item
    return out


def retention_report(state: dict, private: Path, *, now: float | None = None,
                     record_seconds: int = RECORD_SECONDS,
                     held: set[str] | None = None) -> dict:
    """Dry-run byte budget for closed runs and retained study copies. Never writes."""
    now = time.time() if now is None else float(now)
    held = _failed_hold() if held is None else set(held)
    private = Path(private)
    eligible = _eligible_runs(state, private, now, record_seconds, held)
    runs_out: dict[str, dict] = {}
    total = reclaim = 0
    for run in sorted(eligible):
        folder = private / run
        envelopes, thin_bytes, keep_bytes = [], 0, 0
        for path in _mailbox_files(folder):
            try:
                item = json.loads(path.read_bytes())
            except (OSError, ValueError):
                keep_bytes += _file_bytes(path)
                envelopes.append({"key": path.stem, "action": "keep",
                                  "reason": "unreadable; keep"})
                continue
            kind, reason = classify_envelope(item)
            _, before, after = thin_envelope(item) if kind == "strip" else (item, _file_bytes(path), _file_bytes(path))
            envelopes.append({"key": path.stem, "action": kind, "reason": reason,
                              "before": before, "after": after})
            if kind == "strip":
                thin_bytes += before - after
            else:
                keep_bytes += before
        opencode_bytes = sum(_file_bytes(folder / n) for n in OPENCODE_FILES
                             if (folder / n).exists() or (folder / n).is_symlink())
        stdout_bytes = _file_bytes(folder / "stdout.jsonl")
        reclaimable = thin_bytes + opencode_bytes + stdout_bytes
        total += sum(e.get("before", 0) for e in envelopes) + opencode_bytes + stdout_bytes
        reclaim += reclaimable
        runs_out[run] = {"envelopes": envelopes, "thin_savings": thin_bytes,
                         "keep_bytes": keep_bytes, "opencode_bytes": opencode_bytes,
                         "stdout_bytes": stdout_bytes, "reclaimable_bytes": reclaimable}
    held_bytes, provisioned_bytes = _study_copy_bytes(private)
    return {"applied": False, "held_runs": sorted(run for run in held if _has_run_folder(private, run)),
            "runs": runs_out, "total_bytes": total + held_bytes + provisioned_bytes,
            "reclaimable_bytes": reclaim, "held_study_copy_bytes": held_bytes,
            "provisioned_study_copy_bytes": provisioned_bytes}


def apply_retention(state: dict, private: Path, *, now: float | None = None,
                    record_seconds: int = RECORD_SECONDS,
                    held: set[str] | None = None) -> dict:
    """Thin read-only bodies and reclaim spent copies for eligible runs only.

    Only old successful runs without a hold are eligible. Mutation and
    error envelopes are rewritten never; only successful read-only bodies are
    replaced (atomic same-dir replace) and only closed clean copies removed.
    """
    now = time.time() if now is None else float(now)
    held = _failed_hold() if held is None else set(held)
    private = Path(private)
    report = retention_report(state, private, now=now,
                              record_seconds=record_seconds, held=held)
    report["applied"] = True
    eligible = _eligible_runs(state, private, now, record_seconds, held)
    from . import mailbox

    limit = mailbox.MAX_RESPONSE + mailbox.MAX_REQUEST
    applied = 0
    for run in eligible:
        folder = private / run
        paths = _mailbox_files(folder)
        if paths:
            try:
                with mailbox.directory(folder, "mailbox") as receipts:
                    for path in paths:
                        try:
                            item = mailbox.read_json(receipts, path.name, limit)
                            if classify_envelope(item)[0] == "strip":
                                stub, _, _ = thin_envelope(item)
                                mailbox.write_json(receipts, path.name, stub, limit)
                                applied += 1
                        except (OSError, ValueError):
                            continue
            except OSError:
                pass
        for name in [*OPENCODE_FILES, "stdout.jsonl"]:
            target = folder / name
            try:
                if target.is_symlink():
                    target.unlink()
                elif target.is_file():
                    target.unlink()
            except OSError:
                pass
    report["thin_applied"] = applied
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--apply", action="store_true", help="remove what the report lists")
    parser.add_argument("--budget", action="store_true",
                        help="dry-run retention byte budget; never writes")
    parser.add_argument("--pack", action="store_true",
                        help="non-pruning geometric pack, MIDX, and commit-graph upkeep (dry-run without --apply)")
    args = parser.parse_args()
    if args.budget:
        try:
            record = Record(args.repo)
            state = record.read_state()
        except (OSError, ValueError) as error:
            print(f"housekeeping: {error}", file=sys.stderr)
            return 2
        budget = retention_report(state, record.common / "house-home")
        print(json.dumps({"applied": False, "runs": len(budget["runs"]),
                          "total_bytes": budget["total_bytes"],
                          "reclaimable_bytes": budget["reclaimable_bytes"],
                          "held_study_copy_bytes": budget["held_study_copy_bytes"],
                          "provisioned_study_copy_bytes": budget["provisioned_study_copy_bytes"],
                          "held_runs": budget["held_runs"]}, indent=2))
        return 0
    if args.pack:
        try:
            report = incremental_pack_upkeep(Record(args.repo), apply=args.apply)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print(f"housekeeping: {error}", file=sys.stderr)
            return 2
        print(json.dumps(report, indent=2))
        return 0
    try:
        report = sweep(Record(args.repo), apply=args.apply)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"housekeeping: {error}", file=sys.stderr)
        return 2
    print(json.dumps({"applied": report["applied"], "rooms": len(report["rooms"]),
                      "integration_checkouts": len(report["checkouts"]),
                      "checkpoints": report["checkpoints"],
                      "jobs": report["jobs"],
                      "runtimes": report["runtimes"],
                      "packs": report["packs"],
                      "gigabytes": round(report["bytes"] / 1e9, 2), "kept": report["kept"],
                      **({"skipped": report["skipped"]} if "skipped" in report else {})}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
