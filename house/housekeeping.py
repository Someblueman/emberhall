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

    python3 -m house.housekeeping            # report what would be removed
    python3 -m house.housekeeping --apply    # remove it
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from . import home_work, providers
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
PACKED = ("mailbox", "logs", "stdout.jsonl", "stderr.log")
BACKFILL_LIMIT = 4
FINAL = {"integrated", "rejected", "conflict", "tests-failed"}
CANDIDATE = re.compile(r"integration-[0-9a-f]{32}")
PENDING_REVIEW = "contribution still awaits a final review"


def _git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=check, timeout=120)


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


def sweep(record: Record, private: Path | None = None, *, apply: bool = False,
          now: float | None = None, limit: int | None = None) -> dict:
    private = record.common / "house-home" if private is None else private
    now = time.time() if now is None else now
    report = {"rooms": [], "checkouts": [], "kept": {}, "bytes": 0, "applied": apply}
    with (private / "integration.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return report | {"skipped": "an integration is running"}
        state = record.read()[0]
        retained = providers.housekeeping_changed(state)
        backfills = BACKFILL_LIMIT
        jobs = open_jobs(private)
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
    if providers.housekeeping_changed(state):
        # Outside the integration lock: packing must never hold up a merge.
        with (private / "records.lock").open("a+b") as lock:
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return report
            tidy_records(state, private, now, report, apply=apply)
    return report


def _archive_covers(folder: Path, archive: Path) -> bool:
    """True when every packed file still in the run folder is in the verified archive, byte for byte."""
    from .mailbox_archive import list_entries, verify_archive
    if archive.is_symlink() or any((folder / name).is_symlink() for name in PACKED):
        return False
    verify_archive(archive)
    entries = {entry["name"]: entry for entry in list_entries(archive)}
    files = [(path, path.relative_to(folder).as_posix()) for name in ("mailbox", "logs") if (folder / name).is_dir()
             for path in sorted((folder / name).rglob("*")) if path.is_symlink() or path.is_file()]
    # A finished run's top-level logs are archived as logs/<name>; if logs/ has its own copy, both must agree.
    files += [(folder / name, "logs/" + name) for name in ("stdout.jsonl", "stderr.log") if (folder / name).exists()]
    for path, name in files:
        if path.is_symlink():
            return False
        data = path.read_bytes()
        entry = entries.get(name)
        if entry is None or entry["bytes"] != len(data) or entry["sha256"] != hashlib.sha256(data).hexdigest():
            return False
    return True


def tidy_records(state: dict, private: Path, now: float, report: dict, *, apply: bool) -> None:
    """Pack a finished run's mailbox and logs into its verified archive, then drop what nothing reads."""
    from .maintenance import FAILED_ATTEMPTS
    from .mailbox_archive import LOCATOR_NAME, archive_dir_for, collect_sources, migrate_closed_run
    from .home import write_private
    keep = {proof.run for proof in FAILED_ATTEMPTS.values()}    # owner-release evidence stays exactly as it is
    report.setdefault("records", {"runs": 0, "bytes": 0})
    kept = report["kept"]
    tidied = 0
    for run, item in state.get("life", {}).get("runs", {}).items():
        if tidied >= RECORD_LIMIT:
            break
        if (run in keep or item.get("status") != "completed"
                or now - item.get("ended_at", now) < RECORD_SECONDS or not re.fullmatch(r"[0-9a-f]{32}", run)):
            continue
        folder = private / run
        if folder.is_symlink() or not folder.is_dir():
            continue
        names = [name for name in SPENT + PACKED if (folder / name).exists() or (folder / name).is_symlink()]
        if not names:
            continue
        if (folder / RECORDS_KEPT).exists():
            key = "records kept: the archive did not cover them (see records-kept.json)"
            kept[key] = kept.get(key, 0) + 1
            continue
        tidied += 1
        archive = archive_dir_for(folder)
        packed = False
        try:
            if any(name in PACKED for name in names):
                published = (archive / LOCATOR_NAME).is_file() or archive.is_symlink()
                if not published and not collect_sources(folder):
                    packed = True                 # only empty folders: nothing to keep
                elif not published and not apply:
                    packed = True                 # a dry run reports what apply would remove once packed
                else:
                    if not published:
                        migrate_closed_run(folder)    # verifies every entry, accounting and a receipt first
                    packed = _archive_covers(folder, archive)
                    if not packed and apply:
                        write_private(folder / RECORDS_KEPT, {"at": now, "reason": "archive does not cover these files"})
        except (OSError, ValueError) as error:
            if apply:
                write_private(folder / RECORDS_KEPT, {"at": now, "reason": f"{type(error).__name__}: {error}"[:500]})
            key = "records not packed: archive could not be made or verified"
            kept[key] = kept.get(key, 0) + 1
        try:
            for name in names:
                if name in PACKED and not packed:
                    continue
                path = folder / name
                size = 0 if path.is_symlink() else _size(path) if path.is_dir() else path.stat().st_size
                if apply:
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--apply", action="store_true", help="remove what the report lists")
    args = parser.parse_args()
    try:
        report = sweep(Record(args.repo), apply=args.apply)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"housekeeping: {error}", file=sys.stderr)
        return 2
    print(json.dumps({"applied": report["applied"], "rooms": len(report["rooms"]),
                      "integration_checkouts": len(report["checkouts"]),
                      "gigabytes": round(report["bytes"] / 1e9, 2), "kept": report["kept"],
                      **({"skipped": report["skipped"]} if "skipped" in report else {})}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
