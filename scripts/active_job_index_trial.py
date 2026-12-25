"""Reproducible disposable real-Git trial for the bounded active-job index.

Creates a temporary Git repository and house Record populated with 1,000
completed job directories plus 2 active jobs (1 queued, 1 running), then
measures baseline full-directory scans (mailbox_jobs.jobs) against bounded
active-index scans (mailbox_jobs.active_jobs) across 20 scans and verifies
parity, restart recovery, audit discovery, and concurrent read/stat safety.

Run:
    python3 scripts/active_job_index_trial.py
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house import mailbox_jobs
from house.record import Record


def _git(root: Path, *args: str) -> None:
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        env=env,
    )


def build_disposable_house(finished_count: int = 1000) -> tuple[Path, Record, list[str]]:
    temp = Path(tempfile.mkdtemp(prefix="active-job-index-trial-"))
    subprocess.run(["git", "init", "-q", str(temp)], check=True, capture_output=True)
    _git(temp, "config", "user.email", "trial@example.invalid")
    _git(temp, "config", "user.name", "Trial")
    _git(temp, "config", "commit.gpgsign", "false")
    _git(temp, "config", "gpg.format", "openpgp")
    (temp / "seed.txt").write_text("seed\n")
    _git(temp, "add", "seed.txt")
    _git(temp, "commit", "-qm", "seed")

    record = Record(temp)
    record.found("TrialHouse", "Keep trial work bounded.")
    record.append("arrive", "alice", {"name": "Alice"}, "trial-arrive-alice")
    runtime = temp / "runtime.py"
    runtime.write_text("# trial runtime\n")
    record._mailbox_runtime = runtime

    jobs_root = record.common / "house-home" / "jobs"
    jobs_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    base_time = time.time() - 3600.0
    for index in range(finished_count):
        job_id = hashlib.sha256(f"trial-done-{index}".encode()).hexdigest()
        folder = jobs_root / job_id
        folder.mkdir(mode=0o700, exist_ok=True)
        mailbox_jobs.write(folder / "job.json", {
            "id": job_id,
            "run": "a" * 32,
            "resident": "alice",
            "argv": ["status", "--now", "--as", "alice"],
            "requestid": f"trial-done-{index}",
            "runtime": str(runtime),
            "runtime_sha256": hashlib.sha256(runtime.read_bytes()).hexdigest(),
            "status": "done",
            "created_at": base_time + index * 0.01,
            "finished_at": base_time + index * 0.01 + 0.5,
        })

    active_ids: list[str] = []
    specs = (
        ("active-running", "running", time.time() - 90.0, ["integrate", "run-a", "--as", "alice", "--inspect"]),
        ("active-queued", "queued", time.time() - 60.0, ["integrate", "run-b", "--as", "alice", "--inspect"]),
    )
    for req_id, status, created_at, argv in specs:
        job_id = hashlib.sha256(req_id.encode()).hexdigest()
        folder = jobs_root / job_id
        folder.mkdir(mode=0o700, exist_ok=True)
        item = {
            "id": job_id,
            "run": "b" * 32,
            "resident": "alice",
            "argv": argv,
            "requestid": req_id,
            "runtime": str(runtime),
            "runtime_sha256": hashlib.sha256(runtime.read_bytes()).hexdigest(),
            "status": status,
            "created_at": created_at,
        }
        if status == "running":
            item.update(pgid=os.getpid(), started_at=created_at + 1.0, slot="inspect.lock")
        mailbox_jobs.write(folder / "job.json", item)
        active_ids.append(job_id)

    return temp, record, active_ids


def measure_scans(record: Record, scan_fn, iterations: int = 20) -> dict:
    real_directory = mailbox_jobs.directory
    real_scandir = os.scandir
    dir_opens = 0
    scandirs = 0

    def counting_directory(path, *args, **kwargs):
        nonlocal dir_opens
        dir_opens += 1
        return real_directory(path, *args, **kwargs)

    def counting_scandir(*args, **kwargs):
        nonlocal scandirs
        scandirs += 1
        return real_scandir(*args, **kwargs)

    samples: list[float] = []
    last_items = []
    with patch.object(mailbox_jobs, "directory", side_effect=counting_directory), \
            patch("house.mailbox_jobs.os.scandir", side_effect=counting_scandir):
        for _ in range(iterations):
            t0 = time.perf_counter()
            last_items = scan_fn(record)
            samples.append(time.perf_counter() - t0)

    return {
        "iterations": iterations,
        "total_seconds": round(sum(samples), 6),
        "p50_seconds": round(statistics.median(samples), 6),
        "min_seconds": round(min(samples), 6),
        "max_seconds": round(max(samples), 6),
        "directory_opens": dir_opens,
        "scandir_calls": scandirs,
        "items": last_items,
    }


def main() -> int:
    finished_count = 1000
    iterations = 20
    temp, record, active_ids = build_disposable_house(finished_count)
    try:
        # Warm baseline cache once to match warm coordinator scans.
        mailbox_jobs.jobs(record)
        baseline = measure_scans(record, mailbox_jobs.jobs, iterations=iterations)

        # Seed active index once, then measure routine active scans.
        mailbox_jobs.rebuild_active_index(record)
        # Warm active stamp cache once.
        mailbox_jobs.active_jobs(record)
        active = measure_scans(record, mailbox_jobs.active_jobs, iterations=iterations)

        expected = sorted(
            [item for item in baseline["items"] if item["status"] != "done"],
            key=lambda item: (item["created_at"], item["id"]),
        )
        parity_order = (expected == active["items"])
        parity_lanes = (
            [mailbox_jobs.lane(record, item) for item in expected]
            == [mailbox_jobs.lane(record, item) for item in active["items"]]
        )
        queued_id = active_ids[1]
        queued_result = mailbox_jobs.result(record, queued_id)
        jobs_ahead_ok = bool(queued_result and queued_result.get("ok") and queued_result["result"]["jobs_ahead"] == 1)

        # Verify concurrent queued -> running transition during active read never caches stale queued.
        jobs_root = record.common / "house-home" / "jobs"
        real_read_json = mailbox_jobs.read_json
        raced = {"triggered": False}

        def race_hook(parent_fd, name, limit):
            value = real_read_json(parent_fd, name, limit)
            if not raced["triggered"] and name == "job.json" and value.get("id") == queued_id:
                raced["triggered"] = True
                updated = dict(value, status="running", pgid=os.getpid(), started_at=time.time())
                mailbox_jobs.write(jobs_root / queued_id / "job.json", updated)
            return value

        record._mailbox_active_cache.pop(queued_id, None)
        with patch.object(mailbox_jobs, "read_json", side_effect=race_hook):
            after_race = mailbox_jobs.active_jobs(record)
        after_race_cached = mailbox_jobs.active_jobs(record)
        race_ok = (
            raced["triggered"]
            and next(i for i in after_race if i["id"] == queued_id)["status"] == "running"
            and next(i for i in after_race_cached if i["id"] == queued_id)["status"] == "running"
        )

        # Verify external out-of-band job discovery via periodic audit.
        ext_id = hashlib.sha256(b"trial-external").hexdigest()
        ext_dir = jobs_root / ext_id
        ext_dir.mkdir(mode=0o700, exist_ok=True)
        mailbox_jobs.write(ext_dir / "job.json", {
            "id": ext_id,
            "run": "b" * 32,
            "resident": "alice",
            "argv": ["council", "--as", "alice", "status"],
            "requestid": "trial-external",
            "runtime": str(record._mailbox_runtime),
            "runtime_sha256": hashlib.sha256(record._mailbox_runtime.read_bytes()).hexdigest(),
            "status": "queued",
            "created_at": time.time(),
        })
        before_audit_ids = {item["id"] for item in mailbox_jobs.active_jobs(record)}
        record._mailbox_active_audit_at -= mailbox_jobs.ACTIVE_AUDIT_SECONDS
        after_audit_ids = {item["id"] for item in mailbox_jobs.active_jobs(record)}
        audit_ok = (ext_id not in before_audit_ids) and (ext_id in after_audit_ids)

        # Verify restart seeding on a fresh Record.
        fresh = Record(temp)
        fresh._mailbox_runtime = record._mailbox_runtime
        restarted_ids = {item["id"] for item in mailbox_jobs.active_jobs(fresh)}
        restart_ok = restarted_ids == set(active_ids) | {ext_id} and getattr(fresh, "_mailbox_job_cache", {}) == {}

        opens_reduction_pct = round(
            (1.0 - active["directory_opens"] / baseline["directory_opens"]) * 100.0, 2
        )
        time_reduction_pct = round(
            (1.0 - active["total_seconds"] / baseline["total_seconds"]) * 100.0, 2
        )

        report = {
            "finished_jobs": finished_count,
            "active_jobs": len(active_ids),
            "iterations": iterations,
            "baseline": {k: v for k, v in baseline.items() if k != "items"},
            "active_index": {k: v for k, v in active.items() if k != "items"},
            "opens_reduction_pct": opens_reduction_pct,
            "time_reduction_pct": time_reduction_pct,
            "checks": {
                "parity_order": parity_order,
                "parity_lanes": parity_lanes,
                "jobs_ahead_ok": jobs_ahead_ok,
                "concurrent_race_ok": race_ok,
                "periodic_audit_ok": audit_ok,
                "restart_recovery_ok": restart_ok,
            },
        }
        report["passed"] = (
            all(report["checks"].values())
            and opens_reduction_pct >= 95.0
            and time_reduction_pct >= 95.0
        )
        print(json.dumps(report, indent=2))
        return 0 if report["passed"] else 1
    finally:
        shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
