"""Matched two-arm staged worker acceptance trial for the installed active-job index.

Exercises the installed house/mailbox_jobs.py (commit ec683aa7, renovation-install
seq 190283) on disposable real-Git house repositories starting at 1,000 finished
job directories and growing finished history across a 24-tick worker run:
  - action_workers ticks (mailbox_jobs.tick)
  - enqueue / complete lifecycles with growing finished history
  - pending_inspection polls
  - unfinished_changes (sleep) checks
  - result() jobs_ahead counts
  - pending_publish duplicate suppression and repair_duplicate (active & stale owner)
  - unhinted out-of-band job discovery via periodic audit (ACTIVE_AUDIT_SECONDS)
  - cold-process restart recovery via mailbox_jobs.recover()

Compares baseline full-directory scans (mailbox_jobs.jobs) against the installed
bounded active-job index (mailbox_jobs.active_jobs) across matched arrivals.

Run:
    python3 evidence/native-residents/active-job-index-staged-worker-accept-20261225.py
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
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from house import mailbox_jobs
from house.record import Record


def _git(repo: Path, *args: str) -> None:
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        env=env,
    )


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class _FakeChild:
    """Deterministic handle matching subprocess.Popen.poll()/wait() for staged worker runs."""

    def __init__(self) -> None:
        self.returncode: int | None = None

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        if self.returncode is None:
            self.returncode = 0
        return self.returncode


def build_disposable_house(finished_count: int = 1000) -> dict:
    temp = Path(tempfile.mkdtemp(prefix="active-job-worker-accept-"))
    subprocess.run(["git", "init", "-q", str(temp)], check=True, capture_output=True)
    _git(temp, "config", "user.email", "trial@example.invalid")
    _git(temp, "config", "user.name", "Trial")
    _git(temp, "config", "commit.gpgsign", "false")
    _git(temp, "config", "gpg.format", "openpgp")
    (temp / "seed.txt").write_text("seed\n")
    _git(temp, "add", "seed.txt")
    _git(temp, "commit", "-qm", "seed")
    base_head = subprocess.run(
        ["git", "-C", str(temp), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1"},
    ).stdout.strip()

    record = Record(temp)
    record.found("TrialHouse", "Keep trial work bounded.")
    record.append("arrive", "watch-keeper", {"name": "Watch keeper"}, "trial-arrive-wk")
    run_id = "1" * 32
    workspace = temp / ".house-residents" / run_id
    workspace.mkdir(parents=True, exist_ok=True)
    record.append(
        "life",
        "watch-keeper",
        {
            "kind": "run-start",
            "run": run_id,
            "resident": "alice",
            "agent": "codex",
            "model": "gpt-6.1-sol",
            "source_head": base_head,
            "workspace": f"residents/{run_id}",
            "policy_revision": "staged-trial-policy",
            "mode": "work",
        },
        f"trial-run-start-{run_id}",
    )
    record.append(
        "life",
        "watch-keeper",
        {"kind": "run-launched", "run": run_id, "pgid": os.getpid()},
        f"trial-run-launched-{run_id}",
    )
    record.append("arrive", "alice", {"name": "Alice"}, "trial-arrive-alice")

    runtime = record.common / "house-home" / "trial-runtime.pyz"
    runtime.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with zipfile.ZipFile(runtime, "w") as archive:
        for py in sorted((ROOT / "house").glob("*.py")):
            archive.writestr("house/" + py.name, py.read_bytes())
    runtime_sha = _sha256_bytes(runtime.read_bytes())
    record._mailbox_runtime = runtime

    jobs_root = record.common / "house-home" / "jobs"
    jobs_root.mkdir(mode=0o700, parents=True, exist_ok=True)

    base_time = time.time() - 7200.0
    initial_finished: dict[str, tuple[float, str]] = {}
    for idx in range(finished_count):
        req_id = f"trial-done-{idx:04d}"
        job_id = hashlib.sha256(req_id.encode()).hexdigest()
        folder = jobs_root / job_id
        folder.mkdir(mode=0o700, exist_ok=True)
        finished_at = round(base_time + idx * 0.05 + 0.5, 6)
        job_payload = {
            "id": job_id,
            "run": run_id,
            "resident": "alice",
            "argv": ["integrate", f"done-target-{idx:04d}", "--as", "alice", "--inspect"],
            "requestid": req_id,
            "runtime": str(runtime),
            "runtime_sha256": runtime_sha,
            "status": "done",
            "created_at": round(base_time + idx * 0.05, 6),
            "finished_at": finished_at,
        }
        result_payload = {
            "ok": True,
            "result": {"status": "inspection", "target": f"done-target-{idx:04d}", "idx": idx},
        }
        mailbox_jobs.write(folder / "job.json", job_payload)
        mailbox_jobs.write(folder / "result.json", result_payload)
        initial_finished[job_id] = (finished_at, _sha256_bytes((folder / "result.json").read_bytes()))

    # Two initial active jobs matching the brief's 1,000 done + 2 active starting state.
    now = time.time()
    init_running_id = hashlib.sha256(b"init-running-inspect").hexdigest()
    init_queued_id = hashlib.sha256(b"init-queued-inspect").hexdigest()

    running_dir = jobs_root / init_running_id
    running_dir.mkdir(mode=0o700, exist_ok=True)
    mailbox_jobs.write(
        running_dir / "job.json",
        {
            "id": init_running_id,
            "run": run_id,
            "resident": "alice",
            "argv": ["integrate", "target-init-00", "--as", "alice", "--inspect"],
            "requestid": "init-running-inspect",
            "runtime": str(runtime),
            "runtime_sha256": runtime_sha,
            "status": "running",
            "created_at": now - 40.0,
            "started_at": now - 35.0,
            "pgid": os.getpid(),
            "slot": "inspection.lock",
        },
    )

    queued_dir = jobs_root / init_queued_id
    queued_dir.mkdir(mode=0o700, exist_ok=True)
    mailbox_jobs.write(
        queued_dir / "job.json",
        {
            "id": init_queued_id,
            "run": run_id,
            "resident": "alice",
            "argv": ["integrate", "target-init-01", "--as", "alice", "--inspect"],
            "requestid": "init-queued-inspect",
            "runtime": str(runtime),
            "runtime_sha256": runtime_sha,
            "status": "queued",
            "created_at": now - 20.0,
        },
    )

    return {
        "temp": temp,
        "record": record,
        "run_id": run_id,
        "runtime": runtime,
        "runtime_sha": runtime_sha,
        "jobs_root": jobs_root,
        "initial_finished": initial_finished,
        "init_running_id": init_running_id,
        "init_queued_id": init_queued_id,
    }


def run_arm(mode: str, *, finished_count: int = 1000, ticks: int = 24) -> dict:
    """Execute the 24-tick growing-history worker run under 'baseline' or 'installed'."""
    env = build_disposable_house(finished_count)
    temp: Path = env["temp"]
    record: Record = env["record"]
    run_id: str = env["run_id"]
    jobs_root: Path = env["jobs_root"]
    initial_finished: dict[str, tuple[float, str]] = env["initial_finished"]
    init_running_id: str = env["init_running_id"]
    init_queued_id: str = env["init_queued_id"]

    try:
        # Attach a deterministic live handle for the initial running job.
        init_child = _FakeChild()
        record._mailbox_processes = {init_running_id: init_child}
        active_handles: dict[str, tuple[_FakeChild, int, dict]] = {
            init_running_id: (init_child, 2, mailbox_jobs.read(jobs_root / init_running_id / "job.json"))
        }

        if mode == "baseline":
            # Warm baseline full-scan cache once (steady-state warm coordinator).
            mailbox_jobs.jobs(record)
        else:
            # Startup seed matching Coordinator.recover() / first active_jobs() call.
            mailbox_jobs.rebuild_active_index(record)
            mailbox_jobs.active_jobs(record)

        real_directory = mailbox_jobs.directory
        real_scandir = os.scandir
        counters = {"directory_opens": 0, "scandir_calls": 0}

        def counting_directory(path, *args, **kwargs):
            counters["directory_opens"] += 1
            return real_directory(path, *args, **kwargs)

        def counting_scandir(*args, **kwargs):
            counters["scandir_calls"] += 1
            return real_scandir(*args, **kwargs)

        dispatches: list[dict] = []
        dispatch_counts: dict[str, int] = {}
        max_concurrent_by_lane: dict[str, int] = {}
        pending_inspect_trace: list[str | None] = []
        unfinished_changes_trace: list[list[str]] = []
        jobs_ahead_trace: list[tuple[int, str, int | None]] = []
        duplicate_checks: dict[str, object] = {}

        current_tick = {"value": 0}

        def simulated_launch(rec: Record, item: dict, lock_path: Path, processes: dict) -> bool:
            busy_slots = {
                meta.get("slot")
                for jid, (ch, _, meta) in active_handles.items()
                if ch.poll() is None and meta.get("status") == "running"
            }
            if lock_path.name in busy_slots:
                return False
            child = _FakeChild()
            item.update(
                status="running",
                pgid=os.getpid(),
                started_at=time.time(),
                slot=lock_path.name,
            )
            mailbox_jobs._register_active(rec, item["id"])
            mailbox_jobs.write(jobs_root / item["id"] / "job.json", item)
            processes[item["id"]] = child
            rec._mailbox_processes = processes
            job_lane = mailbox_jobs.lane(rec, item)
            # Worker-lane publish jobs run for 2 ticks so duplicate & unfinished_changes overlap;
            # inspection jobs complete on the next tick.
            duration = 2 if job_lane == "worker" else 1
            active_handles[item["id"]] = (child, current_tick["value"] + duration, dict(item))
            dispatches.append(
                {
                    "tick": current_tick["value"],
                    "requestid": item["requestid"],
                    "lane": job_lane,
                }
            )
            dispatch_counts[item["id"]] = dispatch_counts.get(item["id"], 0) + 1
            return True

        tick_samples: list[float] = []
        poll_samples: list[float] = []
        per_tick_opens: list[int] = []
        per_tick_scandirs: list[int] = []
        enqueued_expected_single_run: set[str] = {init_queued_id}
        finished_new_jobs: set[str] = set()
        tracked_queued_for_ahead: list[str] = [init_queued_id]

        jobs_patch = (
            patch.object(mailbox_jobs, "jobs", wraps=mailbox_jobs._ORIGINAL_JOBS)
            if mode == "baseline"
            else patch.object(mailbox_jobs, "jobs", mailbox_jobs._ORIGINAL_JOBS)
        )

        with jobs_patch, \
                patch.object(mailbox_jobs, "directory", side_effect=counting_directory), \
                patch("house.mailbox_jobs.os.scandir", side_effect=counting_scandir), \
                patch.object(mailbox_jobs, "launch", side_effect=simulated_launch):
            for t in range(ticks):
                current_tick["value"] = t

                # Finish any running simulated jobs scheduled to complete at tick t.
                for jid, (child, done_tick, meta) in list(active_handles.items()):
                    if done_tick <= t and child.poll() is None:
                        mailbox_jobs.complete(
                            record,
                            meta,
                            {"ok": True, "result": {"completed_tick": t, "requestid": meta["requestid"]}},
                        )
                        child.returncode = 0
                        finished_new_jobs.add(jid)

                # Dynamic arrivals growing finished history across ticks.
                if t == 1:
                    for k in range(1, 5):
                        req = f"dyn-inspect-{k}"
                        jid = mailbox_jobs.enqueue(
                            record,
                            run_id,
                            ["integrate", f"target-i{k}", "--as", "alice", "--inspect"],
                            req,
                        )
                        enqueued_expected_single_run.add(jid)
                        tracked_queued_for_ahead.append(jid)
                elif t == 3:
                    pub1 = mailbox_jobs.enqueue(
                        record,
                        run_id,
                        ["integrate", "target-pub-dup", "--as", "alice", "--publish"],
                        "dyn-pub-dup-1",
                    )
                    enqueued_expected_single_run.add(pub1)
                    # Equivalent duplicate publish must be answered in-progress immediately.
                    pub1_dup = mailbox_jobs.enqueue(
                        record,
                        run_id,
                        ["integrate", "target-pub-dup", "--as", "alice", "--publish"],
                        "dyn-pub-dup-2",
                    )
                    dup_res = mailbox_jobs.result(record, pub1_dup)
                    duplicate_checks["enqueue_duplicate_publish"] = (
                        dup_res.get("ok") is True
                        and dup_res["result"].get("status") == "in-progress"
                        and dup_res["result"].get("existing_job") == pub1
                    )
                    pub2 = mailbox_jobs.enqueue(
                        record,
                        run_id,
                        ["integrate", "target-pub-2", "--as", "alice", "--publish"],
                        "dyn-pub-2",
                    )
                    enqueued_expected_single_run.add(pub2)
                    tracked_queued_for_ahead.append(pub2)
                elif t == 6:
                    # Test repair_duplicate: (a) active owner still running/queued -> returns True, marks done.
                    owner_active = mailbox_jobs.enqueue(
                        record,
                        run_id,
                        ["integrate", "target-repair-active", "--as", "alice", "--publish"],
                        "dyn-repair-owner-active",
                    )
                    enqueued_expected_single_run.add(owner_active)
                    interrupted_dup_id = hashlib.sha256(b"dyn-repair-dup-active").hexdigest()
                    dup_dir = jobs_root / interrupted_dup_id
                    dup_dir.mkdir(mode=0o700, exist_ok=True)
                    interrupted_item = {
                        "id": interrupted_dup_id,
                        "run": run_id,
                        "resident": "alice",
                        "argv": ["integrate", "target-repair-active", "--as", "alice", "--publish"],
                        "requestid": "dyn-repair-dup-active",
                        "runtime": str(env["runtime"]),
                        "runtime_sha256": env["runtime_sha"],
                        "status": "queued",
                        "created_at": time.time() + 1.0,
                        "duplicate_of": owner_active,
                    }
                    mailbox_jobs._register_active(record, interrupted_dup_id)
                    mailbox_jobs.write(dup_dir / "job.json", interrupted_item)
                    repaired_active = mailbox_jobs.repair_duplicate(record, interrupted_item)
                    duplicate_checks["repair_duplicate_active_owner"] = (
                        repaired_active is True
                        and mailbox_jobs.read(dup_dir / "job.json")["status"] == "done"
                    )

                    # (b) stale owner already finished with result.json -> returns False, reopens queued.
                    stale_owner_id = next(iter(initial_finished))
                    stale_dup_id = hashlib.sha256(b"dyn-repair-dup-stale").hexdigest()
                    stale_dir = jobs_root / stale_dup_id
                    stale_dir.mkdir(mode=0o700, exist_ok=True)
                    stale_item = {
                        "id": stale_dup_id,
                        "run": run_id,
                        "resident": "alice",
                        "argv": ["integrate", "target-repair-stale", "--as", "alice", "--publish"],
                        "requestid": "dyn-repair-dup-stale",
                        "runtime": str(env["runtime"]),
                        "runtime_sha256": env["runtime_sha"],
                        "status": "done",
                        "created_at": time.time() + 2.0,
                        "finished_at": time.time() + 2.5,
                        "duplicate_of": stale_owner_id,
                    }
                    mailbox_jobs.write(stale_dir / "job.json", stale_item)
                    reopened = mailbox_jobs.repair_duplicate(record, stale_item)
                    duplicate_checks["repair_duplicate_stale_reopen"] = (
                        reopened is False
                        and mailbox_jobs.read(stale_dir / "job.json")["status"] == "queued"
                    )
                    enqueued_expected_single_run.add(stale_dup_id)
                elif t == 10:
                    for k in (5, 6):
                        jid = mailbox_jobs.enqueue(
                            record,
                            run_id,
                            ["integrate", f"target-i{k}", "--as", "alice", "--inspect"],
                            f"dyn-inspect-{k}",
                        )
                        enqueued_expected_single_run.add(jid)
                    jid_c = mailbox_jobs.enqueue(
                        record,
                        run_id,
                        ["council", "--as", "alice", "status"],
                        "dyn-council-1",
                    )
                    enqueued_expected_single_run.add(jid_c)
                    jid_p = mailbox_jobs.enqueue(
                        record,
                        run_id,
                        ["integrate", "target-pub-3", "--as", "alice", "--publish"],
                        "dyn-pub-3",
                    )
                    enqueued_expected_single_run.add(jid_p)
                elif t == 14:
                    for k in (7, 8):
                        jid = mailbox_jobs.enqueue(
                            record,
                            run_id,
                            ["integrate", f"target-i{k}", "--as", "alice", "--inspect"],
                            f"dyn-inspect-{k}",
                        )
                        enqueued_expected_single_run.add(jid)
                    jid_p = mailbox_jobs.enqueue(
                        record,
                        run_id,
                        ["integrate", "target-pub-4", "--as", "alice", "--publish"],
                        "dyn-pub-4",
                    )
                    enqueued_expected_single_run.add(jid_p)

                opens_before = counters["directory_opens"]
                scandirs_before = counters["scandir_calls"]

                poll_t0 = time.perf_counter()
                tick_t0 = time.perf_counter()
                mailbox_jobs.tick(record)
                tick_elapsed = time.perf_counter() - tick_t0

                # Track max concurrent active jobs per lane.
                lane_counts: dict[str, int] = {}
                for jid, (child, _, meta) in active_handles.items():
                    if child.poll() is None and meta.get("status") == "running":
                        ln = mailbox_jobs.lane(record, meta)
                        lane_counts[ln] = lane_counts.get(ln, 0) + 1
                for ln, count in lane_counts.items():
                    max_concurrent_by_lane[ln] = max(max_concurrent_by_lane.get(ln, 0), count)

                # Pending inspection poll & sleep unfinished_changes check.
                pend_id = mailbox_jobs.pending_inspection(
                    record, run_id, "alice", ["integrate", "target-i1", "--as", "alice", "--inspect"]
                )
                pending_inspect_trace.append(pend_id)
                unfinished = mailbox_jobs.unfinished_changes(record, run_id)
                unfinished_changes_trace.append(sorted(item["requestid"] for item in unfinished))

                # Check jobs_ahead via result() on any currently queued tracked job.
                for qid in tracked_queued_for_ahead:
                    qmeta = mailbox_jobs.read(jobs_root / qid / "job.json")
                    if qmeta["status"] == "queued":
                        qmeta_old = dict(qmeta, created_at=time.time() - mailbox_jobs.INSPECT_REPLY_SECONDS - 5.0)
                        # Only inspect jobs return queue-wait with jobs_ahead when past threshold;
                        # check without mutating disk by probing result() directly on inspect jobs.
                        if "--inspect" in qmeta["argv"]:
                            orig_created = qmeta["created_at"]
                            qmeta["created_at"] = qmeta_old["created_at"]
                            mailbox_jobs.write(jobs_root / qid / "job.json", qmeta)
                            res = mailbox_jobs.result(record, qid)
                            qmeta["created_at"] = orig_created
                            mailbox_jobs.write(jobs_root / qid / "job.json", qmeta)
                            ahead = res["result"].get("jobs_ahead") if isinstance(res, dict) and isinstance(res.get("result"), dict) else None
                            jobs_ahead_trace.append((t, qmeta["requestid"], ahead))
                            break

                poll_elapsed = time.perf_counter() - poll_t0
                tick_samples.append(tick_elapsed)
                poll_samples.append(poll_elapsed)
                per_tick_opens.append(counters["directory_opens"] - opens_before)
                per_tick_scandirs.append(counters["scandir_calls"] - scandirs_before)

        # Drain any remaining running simulated jobs at the end of the 24 ticks.
        for jid, (child, _, meta) in list(active_handles.items()):
            if child.poll() is None:
                mailbox_jobs.complete(
                    record,
                    meta,
                    {"ok": True, "result": {"completed_tick": ticks, "requestid": meta["requestid"]}},
                )
                child.returncode = 0
                finished_new_jobs.add(jid)

        # Verify all 1,000 initial finished jobs stayed finished, untouched, and never re-dispatched.
        initial_finished_intact = True
        for jid, (orig_finished_at, orig_result_sha) in initial_finished.items():
            if dispatch_counts.get(jid, 0) != 0:
                initial_finished_intact = False
                break
            meta = mailbox_jobs.read(jobs_root / jid / "job.json")
            res_sha = _sha256_bytes((jobs_root / jid / "result.json").read_bytes())
            if meta.get("status") != "done" or meta.get("finished_at") != orig_finished_at or res_sha != orig_result_sha:
                initial_finished_intact = False
                break

        # Verify every newly enqueued non-duplicate job ran exactly once and stayed finished.
        new_jobs_once_and_done = all(
            dispatch_counts.get(jid, 0) == 1
            and mailbox_jobs.read(jobs_root / jid / "job.json")["status"] == "done"
            for jid in enqueued_expected_single_run
        )

        # Snapshot 24-tick dispatches and finished counts before installed-only post-loop checks.
        loop_dispatches = list(dispatches)
        finished_after_loop = sum(
            1
            for entry in os.scandir(jobs_root)
            if entry.is_dir() and (Path(entry.path) / "job.json").exists()
            and mailbox_jobs.read(Path(entry.path) / "job.json").get("status") == "done"
        )

        # Extra installed-only lifecycle checks: unhinted external audit & cold restart recovery.
        external_audit_ok = None
        restart_recovery_ok = None
        restart_post_tick_scandirs = None
        if mode == "installed":
            ext_req = "trial-external-unhinted"
            ext_id = hashlib.sha256(ext_req.encode()).hexdigest()
            ext_dir = jobs_root / ext_id
            ext_dir.mkdir(mode=0o700, exist_ok=True)
            mailbox_jobs.write(
                ext_dir / "job.json",
                {
                    "id": ext_id,
                    "run": run_id,
                    "resident": "alice",
                    "argv": ["integrate", "target-ext-audit", "--as", "alice", "--inspect"],
                    "requestid": ext_req,
                    "runtime": str(env["runtime"]),
                    "runtime_sha256": env["runtime_sha"],
                    "status": "queued",
                    "created_at": time.time(),
                },
            )
            with patch.object(mailbox_jobs, "launch", side_effect=simulated_launch):
                mailbox_jobs.tick(record)
                invisible_before_audit = dispatch_counts.get(ext_id, 0) == 0
                record._mailbox_active_audit_at -= mailbox_jobs.ACTIVE_AUDIT_SECONDS
                mailbox_jobs.tick(record)
                discovered_on_audit = dispatch_counts.get(ext_id, 0) == 1
            # Complete the discovered job so finished history grows again.
            if ext_id in active_handles and active_handles[ext_id][0].poll() is None:
                mailbox_jobs.complete(
                    record,
                    active_handles[ext_id][2],
                    {"ok": True, "result": {"completed": "ext-audit"}},
                )
                active_handles[ext_id][0].returncode = 0
            external_audit_ok = (
                invisible_before_audit
                and discovered_on_audit
                and mailbox_jobs.read(ext_dir / "job.json")["status"] == "done"
            )

            # Cold-process restart recovery: 1 queued job + 1 interrupted running job + 1,015+ done jobs.
            rst_queued_id = hashlib.sha256(b"restart-pending-queued").hexdigest()
            rst_qdir = jobs_root / rst_queued_id
            rst_qdir.mkdir(mode=0o700, exist_ok=True)
            mailbox_jobs.write(
                rst_qdir / "job.json",
                {
                    "id": rst_queued_id,
                    "run": run_id,
                    "resident": "alice",
                    "argv": ["integrate", "target-restart-q", "--as", "alice", "--inspect"],
                    "requestid": "restart-pending-queued",
                    "runtime": str(env["runtime"]),
                    "runtime_sha256": env["runtime_sha"],
                    "status": "queued",
                    "created_at": time.time(),
                },
            )
            rst_run_id = hashlib.sha256(b"restart-interrupted-running").hexdigest()
            rst_rdir = jobs_root / rst_run_id
            rst_rdir.mkdir(mode=0o700, exist_ok=True)
            mailbox_jobs.write(
                rst_rdir / "job.json",
                {
                    "id": rst_run_id,
                    "run": run_id,
                    "resident": "alice",
                    "argv": ["integrate", "target-restart-r", "--as", "alice", "--inspect"],
                    "requestid": "restart-interrupted-running",
                    "runtime": str(env["runtime"]),
                    "runtime_sha256": env["runtime_sha"],
                    "status": "running",
                    "created_at": time.time() - 10.0,
                    "started_at": time.time() - 5.0,
                    "pgid": 0,
                },
            )

            fresh = Record(temp)
            fresh._mailbox_runtime = env["runtime"]
            mailbox_jobs.recover(fresh)
            recovered_active = mailbox_jobs.active_jobs(fresh)
            recovered_ids = {item["id"] for item in recovered_active}
            interrupted_now_done = mailbox_jobs.read(rst_rdir / "job.json")["status"] == "done"
            no_finished_cached = getattr(fresh, "_mailbox_job_cache", {}) == {}

            post_restart_scandirs = 0

            def count_restart_scandir(*args, **kwargs):
                nonlocal post_restart_scandirs
                post_restart_scandirs += 1
                return real_scandir(*args, **kwargs)

            with patch("house.mailbox_jobs.os.scandir", side_effect=count_restart_scandir), \
                    patch.object(mailbox_jobs, "launch", side_effect=simulated_launch):
                mailbox_jobs.tick(fresh)
            restart_post_tick_scandirs = post_restart_scandirs
            restarted_dispatched = dispatch_counts.get(rst_queued_id, 0) == 1
            # Re-verify all 1,000 initial finished jobs stayed finished even after recover() + tick().
            post_restart_finished_intact = all(
                dispatch_counts.get(jid, 0) == 0
                and mailbox_jobs.read(jobs_root / jid / "job.json")["status"] == "done"
                for jid in initial_finished
            )
            restart_recovery_ok = (
                recovered_ids == {rst_queued_id}
                and interrupted_now_done
                and no_finished_cached
                and restarted_dispatched
                and post_restart_scandirs == 0
                and post_restart_finished_intact
            )

        total_finished_dirs = sum(
            1
            for entry in os.scandir(jobs_root)
            if entry.is_dir() and (Path(entry.path) / "job.json").exists()
            and mailbox_jobs.read(Path(entry.path) / "job.json").get("status") == "done"
        )

        return {
            "mode": mode,
            "ticks": ticks,
            "initial_finished_jobs": finished_count,
            "finished_after_loop": finished_after_loop,
            "final_finished_jobs": total_finished_dirs,
            "tick_total_seconds": round(sum(tick_samples), 6),
            "tick_p50_seconds": round(statistics.median(tick_samples), 6),
            "tick_max_seconds": round(max(tick_samples), 6),
            "poll_total_seconds": round(sum(poll_samples), 6),
            "poll_p50_seconds": round(statistics.median(poll_samples), 6),
            "directory_opens": counters["directory_opens"],
            "scandir_calls": counters["scandir_calls"],
            "early_ticks_opens": sum(per_tick_opens[:6]),
            "late_ticks_opens": sum(per_tick_opens[-6:]),
            "max_concurrent_by_lane": max_concurrent_by_lane,
            "dispatches": loop_dispatches,
            "pending_inspect_trace": pending_inspect_trace,
            "unfinished_changes_trace": unfinished_changes_trace,
            "jobs_ahead_trace": jobs_ahead_trace,
            "duplicate_checks": duplicate_checks,
            "initial_finished_intact": initial_finished_intact,
            "new_jobs_once_and_done": new_jobs_once_and_done,
            "external_audit_ok": external_audit_ok,
            "restart_recovery_ok": restart_recovery_ok,
            "restart_post_tick_scandirs": restart_post_tick_scandirs,
        }
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def main() -> int:
    baseline = run_arm("baseline", finished_count=1000, ticks=24)
    installed = run_arm("installed", finished_count=1000, ticks=24)

    tick_time_cut_pct = round(
        (1.0 - installed["tick_total_seconds"] / baseline["tick_total_seconds"]) * 100.0, 2
    )
    tick_p50_cut_pct = round(
        (1.0 - installed["tick_p50_seconds"] / baseline["tick_p50_seconds"]) * 100.0, 2
    )
    poll_time_cut_pct = round(
        (1.0 - installed["poll_total_seconds"] / baseline["poll_total_seconds"]) * 100.0, 2
    )
    opens_cut_pct = round(
        (1.0 - installed["directory_opens"] / baseline["directory_opens"]) * 100.0, 2
    )
    scandir_cut_pct = round(
        (1.0 - installed["scandir_calls"] / baseline["scandir_calls"]) * 100.0, 2
    )

    checks = {
        "dispatch_order_identical": baseline["dispatches"] == installed["dispatches"],
        "lane_limits_respected": (
            installed["max_concurrent_by_lane"].get("inspection", 0) <= mailbox_jobs.LEGACY_INSPECTION_SLOTS
            and installed["max_concurrent_by_lane"].get("worker", 0) <= mailbox_jobs.SLOTS["worker"]
            and baseline["max_concurrent_by_lane"] == installed["max_concurrent_by_lane"]
        ),
        "pending_inspect_identical": baseline["pending_inspect_trace"] == installed["pending_inspect_trace"],
        "unfinished_changes_identical": (
            baseline["unfinished_changes_trace"] == installed["unfinished_changes_trace"]
            and any(bool(row) for row in installed["unfinished_changes_trace"])
        ),
        "jobs_ahead_identical": (
            baseline["jobs_ahead_trace"] == installed["jobs_ahead_trace"]
            and len(installed["jobs_ahead_trace"]) >= 1
            and any(ahead is not None and ahead >= 1 for _, _, ahead in installed["jobs_ahead_trace"])
        ),
        "duplicate_detection_identical": (
            baseline["duplicate_checks"] == installed["duplicate_checks"]
            and all(installed["duplicate_checks"].values())
        ),
        "finished_jobs_stay_finished": (
            baseline["initial_finished_intact"]
            and installed["initial_finished_intact"]
            and baseline["new_jobs_once_and_done"]
            and installed["new_jobs_once_and_done"]
            and installed["final_finished_jobs"] > installed["initial_finished_jobs"]
        ),
        "external_audit_recovery_ok": bool(installed["external_audit_ok"]),
        "restart_recovery_ok": bool(installed["restart_recovery_ok"]),
        "tick_reduction_meets_85pct_bar": tick_time_cut_pct >= 85.0,
        "poll_reduction_meets_85pct_bar": poll_time_cut_pct >= 85.0,
        "opens_reduction_meets_95pct_bar": opens_cut_pct >= 95.0,
    }

    summary = {
        "baseline": {
            k: v
            for k, v in baseline.items()
            if k not in ("dispatches", "pending_inspect_trace", "unfinished_changes_trace", "jobs_ahead_trace")
        },
        "installed": {
            k: v
            for k, v in installed.items()
            if k not in ("dispatches", "pending_inspect_trace", "unfinished_changes_trace", "jobs_ahead_trace")
        },
        "dispatch_count": len(installed["dispatches"]),
        "jobs_ahead_samples": installed["jobs_ahead_trace"],
        "reductions": {
            "tick_total_pct": tick_time_cut_pct,
            "tick_p50_pct": tick_p50_cut_pct,
            "poll_total_pct": poll_time_cut_pct,
            "directory_opens_pct": opens_cut_pct,
            "scandir_calls_pct": scandir_cut_pct,
        },
        "checks": checks,
        "passed": all(checks.values()),
    }
    print(json.dumps(summary, indent=2))
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
