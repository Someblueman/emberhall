#!/usr/bin/env python3
"""Executable real-Git 60-poll staged trial for off-thread inbox polling.

Compares pre-change synchronous GitHub polling against the gated off-thread
inbox worker on two fresh temporary Git-backed houses using a fake `gh` binary
with a 2-second round-trip delay (1.0 s per `gh api` call). Also serves as a
reusable fixture (`make_record`, `make_fake_gh`) for post-install archive checks.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from house import inbox, inbox_worker  # noqa: E402
from house.council import OWNER_ID, REPOSITORY  # noqa: E402
from house.life import CONTROLLER  # noqa: E402
from house.record import Record  # noqa: E402


def make_record(root: Path) -> Record:
    repo = root / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Trial"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "trial@example.invalid"], check=True)
    (repo / "README.md").write_text("trial\n")
    subprocess.run(["git", "-C", str(repo), "add", "README.md"], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", "commit", "-q", "-m", "init"], check=True)
    record = Record(repo)
    record.found("Trial", "Trial charter.")
    record.append("arrive", CONTROLLER, {"name": "Watch keeper"})
    return record


def make_fake_gh(bindir: Path, owner_id: int, *, delay: float = 1.0) -> Path:
    bindir.mkdir(parents=True, exist_ok=True)
    issues = json.dumps([[
        {
            "id": 1001, "number": 10, "title": "Owner bell",
            "user": {"id": owner_id}, "body": "please check status",
            "html_url": "https://github.com/Someblueman/emberhall/issues/10",
        },
        {
            "id": 1002, "number": 1, "title": "Control issue excluded",
            "user": {"id": owner_id}, "body": "control body",
            "html_url": "https://github.com/Someblueman/emberhall/issues/1",
        },
        {
            "id": 1003, "number": 11, "title": "PR excluded",
            "pull_request": {"url": "https://api.github.com/repos/x/y/pulls/11"},
            "user": {"id": owner_id}, "body": "pr body",
            "html_url": "https://github.com/Someblueman/emberhall/pull/11",
        },
        {
            "id": 1004, "number": 12, "title": "Stranger excluded",
            "user": {"id": owner_id + 999}, "body": "ignored",
            "html_url": "https://github.com/Someblueman/emberhall/issues/12",
        },
    ]])
    comments = json.dumps([[
        {
            "id": 2001, "user": {"id": owner_id}, "body": "owner comment wake",
            "html_url": "https://github.com/Someblueman/emberhall/issues/10#issuecomment-2001",
        },
        {
            "id": 2002, "user": {"id": owner_id}, "body": "VETO proposal-1",
            "html_url": "https://github.com/Someblueman/emberhall/issues/10#issuecomment-2002",
        },
        {
            "id": 2003, "user": {"id": owner_id}, "body": "<!-- emberhall-notice id -->",
            "html_url": "https://github.com/Someblueman/emberhall/issues/10#issuecomment-2003",
        },
    ]])
    gh = bindir / "gh"
    sleep_line = f"sleep {delay}\n" if delay > 0 else ""
    gh.write_text(
        "#!/bin/sh\n"
        + sleep_line
        + "case \"$*\" in\n"
        + f"  *issues/comments*) printf '%s' {comments!r} ;;\n"
        + f"  *) printf '%s' {issues!r} ;;\n"
        + "esac\n"
    )
    gh.chmod(0o755)
    return gh


def sync_poll(record: Record) -> dict:
    """Pre-change synchronous inbox poll for matched baseline measurement."""
    state = record.read_state()
    previous = record.read_last_event(
        lambda event: event["op"] == "say" and event["actor"] == CONTROLLER
        and event["data"]["text"].startswith("house-inbox-v1 "))
    started = time.time()
    cursor = json.loads(previous["data"]["text"].split(" ", 1)[1])["checked_through"] if previous else started - 86400
    since = cursor - 60
    stamp = dt.datetime.fromtimestamp(since, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    issues = inbox.pages(f"repos/{REPOSITORY}/issues?state=all&since={stamp}&per_page=100")
    comments = inbox.pages(f"repos/{REPOSITORY}/issues/comments?since={stamp}&per_page=100")
    accepted = []
    known = state.get("life", {}).get("requests", {})
    for data in inbox.requests(issues, comments):
        if data["request"] not in known:
            record.append("life", CONTROLLER, data, data["request"])
            accepted.append(data["request"])
    if accepted or not previous or started - cursor >= 3600:
        record.append("say", CONTROLLER, {"text": "house-inbox-v1 " + json.dumps({
            "accepted": accepted, "checked_through": started})})
    return {"accepted": accepted}


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((p / 100.0) * (len(ordered) - 1)))))
    return ordered[idx]


def run_trial(polls: int = 60, delay: float = 1.0, cadence: float = 1.0) -> dict:
    with tempfile.TemporaryDirectory(prefix="inbox-worker-trial-") as tmp:
        root = Path(tmp)
        make_fake_gh(root / "bin", OWNER_ID, delay=delay)
        env_path = str(root / "bin") + os.pathsep + os.environ.get("PATH", "")

        # Arm 1: synchronous baseline
        sync_rec = make_record(root / "sync")
        sync_times: list[float] = []
        sync_accepted: list[str] = []
        with patch.dict(os.environ, {"PATH": env_path}):
            for _ in range(polls):
                t0 = time.perf_counter()
                res = sync_poll(sync_rec)
                sync_times.append(time.perf_counter() - t0)
                sync_accepted.extend(res["accepted"])

        # Arm 2: gated off-thread worker with denied process census
        worker_rec = make_record(root / "worker")
        worker_times: list[float] = []
        pickup_times: list[float] = []
        worker_accepted: list[str] = []
        captured_argvs: list[list[str]] = []
        real_popen = inbox_worker.subprocess.Popen

        def spy_popen(argv, **kwargs):
            if "--job" in argv:
                captured_argvs.append(list(argv))
            return real_popen(argv, **kwargs)

        with patch.dict(os.environ, {"PATH": env_path}), \
             patch.object(inbox_worker.subprocess, "Popen", side_effect=spy_popen), \
             patch.object(inbox_worker, "_members", side_effect=PermissionError("census denied")):
            for i in range(polls):
                t0 = time.perf_counter()
                res = inbox.poll(worker_rec)
                worker_times.append(time.perf_counter() - t0)
                worker_accepted.extend(res["accepted"])
                # Light local pickup probe between polls
                p0 = time.perf_counter()
                worker_rec.read_last_event(lambda e: e["op"] == "say")
                pickup_times.append((time.perf_counter() - p0) * 1000.0)
                if i + 1 < polls and cadence > 0:
                    time.sleep(cadence)
            # Drain any final in-flight worker cleanly
            state = inbox_worker.read_state(worker_rec)
            if state["status"] == "running":
                child = worker_rec._inbox_processes[state["job_id"]]
                child.wait(timeout=15)
                res = inbox.poll(worker_rec)
                worker_accepted.extend(res["accepted"])
            final_state = inbox_worker.read_state(worker_rec)

        privacy_ok = bool(captured_argvs) and all(
            all("journal" not in arg and "token" not in arg.lower() and "--gate" in argv
                for arg in argv)
            for argv in captured_argvs
        )
        sync_total = sum(sync_times)
        worker_total = sum(worker_times)
        reduction_pct = (1.0 - worker_total / sync_total) * 100.0 if sync_total > 0 else 0.0
        worker_receipt = worker_rec.read_last_event(
            lambda e: e["op"] == "say" and e["actor"] == CONTROLLER
            and e["data"]["text"].startswith("house-inbox-v1 "))
        return {
            "polls": polls,
            "gh_delay_per_call_s": delay,
            "baseline_total_s": round(sync_total, 4),
            "baseline_p50_s": round(statistics.median(sync_times), 4),
            "baseline_p95_s": round(percentile(sync_times, 95), 4),
            "worker_total_s": round(worker_total, 4),
            "worker_p50_ms": round(statistics.median(worker_times) * 1000.0, 3),
            "worker_p95_ms": round(percentile(worker_times, 95) * 1000.0, 3),
            "blocking_reduction_pct": round(reduction_pct, 2),
            "pickup_probe_p95_ms": round(percentile(pickup_times, 95), 3),
            "pickup_probe_max_ms": round(max(pickup_times), 3),
            "spawns": len(captured_argvs),
            "parity_match": sync_accepted == worker_accepted and len(worker_accepted) == 2,
            "accepted": worker_accepted,
            "worker_receipt_written": worker_receipt is not None,
            "final_status": final_state["status"],
            "privacy_ok": privacy_ok,
        }


if __name__ == "__main__":
    print(json.dumps(run_trial(), indent=2, sort_keys=True))
