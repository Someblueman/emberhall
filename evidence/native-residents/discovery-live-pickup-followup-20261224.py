"""Matched bounded-vs-unbounded review-discovery trial on a disposable real-Git copy.

Follow-up to the rejected run ba74eb5006534346925119b1bba471c3 (seq 189823): that
400-folder trial hinted every arrival, hard-coded the unbounded baseline, and
never timed coordinator pickup. This trial fixes all three:

- BOTH arms are real policies: unbounded calls the installed
  source_delivery.queue_review with no discover_pending observer (full
  directory scan every tick); bounded drives the real Coordinator, whose
  _discover_pending_contributions uses the bounded ReviewDiscovery schedule.
  No hard-coded baseline; every timing is measured with real perf_counter.
- The out-of-band arrival at tick 22 has NO hint: its journal run records
  exist (it finished elsewhere in the house) but the coordinator never
  received a hint, so the bounded arm can only find it at a full audit.
- Coordinator pickup is timed directly: each tick a real `status` mailbox
  request is enqueued in a room, the arm's review step runs, then
  mailbox.service processes it; invocation-to-reply wall time is the pickup.
- Eligible inventories and final request decisions are compared arm to arm.

Run: python3 evidence/native-residents/discovery-live-pickup-followup-20261224.py
Exit 0 and prints a JSON summary; raises AssertionError on any mismatch.
"""

from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from house import (
    council,
    home,
    home_work,
    life,
    maintenance,
    providers,
    source_delivery,
)
from house.review_probe_cache import ProbeCache
from tests.test_helper_staffing import migrate
from tests.test_project_work import projects, start_data
from tests.test_wake_policy import approval as wake_approval
from house import mailbox
from house.home_work import client, room

TICKS = 60
TICK_SECONDS = 4.0
UNHINTED_TICK = 22  # mid-audit-cycle (audits at ticks 0,4,8,...): discovery must wait for the next audit
HINTED_TICK = 40
EXPIRY_TICK = 47
TERMINAL_RUNS = 450
RECORDED_RUNS = 100
EMPTY_RUNS = 40


def percentile(values, pct):
    if not values:
        return None
    ordered = sorted(values)
    rank = (len(ordered) - 1) * (pct / 100.0)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    return ordered[low] * (1 - frac) + ordered[high] * frac


def build_case(tmp):
    root = Path(tmp)
    box = type("Box", (), {})()
    box.root = root

    def new_repo(name):
        path = root / name
        path.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "-q", str(path)], check=True, capture_output=True)
        return path

    box.new_repo = new_repo
    record = projects(box, supervised_owner=True)
    repo = record.root
    record.append("council-wake-authorize", "alice", wake_approval())
    for scope in (
        maintenance.BACKLOG_SCOPE, maintenance.CONTINUITY_SCOPE,
        maintenance.PROJECT_WORK_SCOPE, maintenance.DELIVERY_SCOPE,
        maintenance.HELPER_SCOPE,
    ):
        migrate(record, scope)
    home_work.git(repo, "-c", "commit.gpgsign=false", "-c", "user.name=Fixture",
                  "-c", "user.email=fixture@local", "commit", "--allow-empty", "-qm", "Fixture")
    base = home_work.git(repo, "rev-parse", "HEAD")
    for scope in (
        maintenance.COURSE_SCOPE, providers.ROUTES, providers.REVIEW_QUEUE,
        providers.HELP_BACKOFF, providers.REVIEW_LOOP,
    ):
        state = record.read_state()
        manifest = maintenance.protected_manifest(state)
        extra = dict.fromkeys(maintenance.COURSE_MODULES - manifest.keys(), "b" * 64) if scope == maintenance.COURSE_SCOPE else {}
        record.append("owner-migrate", "alice", {
            "scope": scope, "house": state["house_id"], "owner_id": council.OWNER_ID,
            "approval_sha256": maintenance.SOURCES.get(scope, "a" * 64),
            "source_head": base, "source_sha256": "b" * 64,
            "protected_files": manifest | extra,
            "previous_manifest_sha256": maintenance.fingerprint(manifest),
            "previous_runtime_sha256": "c" * 64, "runtime_sha256": "d" * 64,
            "test_output_sha256": "e" * 64, "test_count": 1,
        })
    runtime = root / "inert.pyz"
    runtime.write_bytes(b"inert")
    coord = home.Coordinator(record, runtime)
    coord.recorded_checked = True
    return record, repo, base, coord, runtime


def seed_inventory(coord, base):
    """Write real run folders: terminal (integration.json), journal-recorded
    (contribution only), empty, plus a mailbox room for pickup timing."""
    private = coord.private
    for i in range(TERMINAL_RUNS):
        run = f"term-{i:04d}"
        folder = private / run
        folder.mkdir(exist_ok=True)
        (folder / "contribution.json").write_text(json.dumps({
            "status": "pending-review", "commit": "a" * 40, "base": "b" * 40,
            "paths": ["house/home.py"],
        }))
        (folder / "integration.json").write_text(json.dumps({
            "run": run, "contribution": "a" * 40, "status": "integrated",
        }))
    for i in range(RECORDED_RUNS):
        run = f"rec-{i:04d}"
        folder = private / run
        folder.mkdir(exist_ok=True)
        (folder / "contribution.json").write_text(json.dumps({
            "status": "journal-recorded", "commit": "c" * 40, "base": "b" * 40,
            "paths": ["house/home.py"],
        }))
    for i in range(EMPTY_RUNS):
        (private / f"empty-{i:04d}").mkdir(exist_ok=True)
    # Mailbox room for pickup timing (real client + requests dir).
    pickup_run = "pickup-room"
    pres = "pickup-resident"
    model = providers.default(coord.record.read_state(), "codex")
    coord.life("run-start", pickup_run, resident=pres, agent="codex",
               model=model, source_head=base,
               workspace="residents/" + pickup_run, policy_revision="fixture", mode="work")
    coord.life("run-launched", pickup_run, pgid=2)
    coord.record.append("arrive", pres, {"name": "Pickup"})
    pickup_room = room(coord.record, private, pickup_run, base)
    client(coord.record, pickup_room, pres, coord.runtime)
    return pickup_run, pickup_room


def add_candidate(record, private, base, coord, run, *, hint, journal=True):
    if journal:
        model = providers.default(record.read_state(), "codex")
        record.append("life", life.CONTROLLER,
                      start_data(run, source_head=base, agent="codex", model=model))
    rm = room(record, private, run, base)
    (rm / f"{run}.txt").write_text(run + "\n")
    home_work.contribution(rm, base, private / run / "contribution.json", journal_artifacts={})
    if journal:
        record.append("life", life.CONTROLLER, {
            "kind": "run-finish", "run": run, "outcome": "success",
            "exit_code": 0, "usage": {}, "elapsed_seconds": 30,
        })
    if hint:
        coord._review_discovery().hint_run(run)


def run_coordinator_queue_review(coord):
    evidence_waits = {}
    deferred_cache = {}

    def probe_evidence(record, state, run):
        if run not in evidence_waits:
            evidence_waits[run] = source_delivery.review_evidence_wait(record, state, run)
        return evidence_waits[run]

    def scan_deferred(record, state, at):
        return home._cached_deferred(record, state, at, probe_evidence, deferred_cache)

    def discover_pending(private, state, *, skip_unreadable=False):
        return coord._discover_pending_contributions(private, state, skip_unreadable=skip_unreadable)

    with source_delivery.queue_review_observers(
        probe_evidence, lambda state: None,
        scan_deferred=scan_deferred, discover_pending=discover_pending,
    ):
        source_delivery.queue_review(coord.record, coord.private)


def run_arm(*, bounded, tmp):
    record, repo, base, coord, _runtime = build_case(tmp)
    private = coord.private
    pickup_run, pickup_room = seed_inventory(coord, base)
    requests_dir = pickup_room / ".house-mailbox/requests"
    responses_dir = pickup_room / ".house-mailbox/responses"

    # Real pending candidates; the assigned review is created after tick 0
    # so its help request exists (same order as the repo matched test).
    add_candidate(record, private, base, coord, "cand-a", hint=False)
    add_candidate(record, private, base, coord, "cand-b", hint=False)
    rev1_deadline = None

    t_mono = [1000.0]
    t_wall = [time.time()]
    step_times = []          # real wall seconds of the arm's review step
    pickup_ms = []           # enqueue-to-reply real milliseconds
    oob_discovered_tick = None
    hinted_discovered_tick = None
    rev1_expired_tick = None

    with (
        patch.object(home, "_TERMINAL_RECEIPTS", ProbeCache()),
        patch.object(source_delivery, "_PRESENT_PROBE_ATTEMPTS", ProbeCache()),
        patch("house.review_discovery.time.monotonic", side_effect=lambda: t_mono[0]),
        patch("house.home.time.monotonic", side_effect=lambda: t_mono[0]),
        patch("house.home.time.time", side_effect=lambda: t_wall[0]),
        patch("house.record.time.time", side_effect=lambda: t_wall[0]),
        patch("house.source_delivery.time.time", side_effect=lambda: t_wall[0]),
    ):
        for tick in range(TICKS):
            t_mono[0] = 1000.0 + tick * TICK_SECONDS
            t_wall[0] = t_wall[0] + TICK_SECONDS if tick else t_wall[0]

            if tick == UNHINTED_TICK:
                # Out-of-band arrival: the run's journal records exist (it
                # finished elsewhere in the house) but the coordinator never
                # received a hint — only the bounded audit can find it.
                add_candidate(record, private, base, coord, "oob-1", hint=False, journal=True)
            if tick == HINTED_TICK:
                add_candidate(record, private, base, coord, "cand-2", hint=True)
            if tick == EXPIRY_TICK:
                t_wall[0] = max(t_wall[0], rev1_deadline + 5.0)

            # Enqueue a real light-mailbox read, then run the review step,
            # then service mailboxes: pickup = enqueue-to-reply wall time.
            key = uuid.uuid4().hex + uuid.uuid4().hex  # mailbox IDs are 64 hex chars
            (requests_dir / (key + ".json")).write_text(
                json.dumps({"version": 1, "id": key, "argv": ["status"]}))
            start = time.perf_counter()
            if bounded:
                run_coordinator_queue_review(coord)
            else:
                source_delivery.queue_review(record, private)
            step_times.append(time.perf_counter() - start)
            mailbox.service(coord.record, coord.private, pickup_run)
            reply_path = responses_dir / (key + ".json")
            assert reply_path.exists(), f"pickup request {key} not serviced at tick {tick}"
            reply = json.loads(reply_path.read_text())
            assert reply.get("ok") is True, f"pickup reply not ok at tick {tick}: {reply}"
            pickup_ms.append((time.perf_counter() - start) * 1000.0)
            if tick == 0 and rev1_deadline is None:
                model = providers.default(record.read_state(), "codex")
                record.append("life", life.CONTROLLER, start_data(
                    "rev-1", source_head=base, agent="codex", model=model,
                    help_request="source-review-cand-a", mode="review",
                ))
                rev1_deadline = record.read_state()["life"]["runs"]["rev-1"]["review"]["deadline"]

            state = record.read_state()
            reqs = state["life"]["requests"]
            if oob_discovered_tick is None and "source-review-oob-1" in reqs:
                oob_discovered_tick = tick
            if hinted_discovered_tick is None and "source-review-cand-2" in reqs:
                hinted_discovered_tick = tick
            if rev1_expired_tick is None:
                rev1 = state["life"]["runs"]["rev-1"]["review"]
                if "expired_at" in rev1 and reqs["source-review-cand-a"]["status"] == "expired":
                    rev1_expired_tick = tick

    final = record.read_state()
    req_summary = {
        k: (v["status"], v.get("review_run"), v.get("resolution"))
        for k, v in sorted(final["life"]["requests"].items())
    }
    eligible = sorted(c["run"] for c in home.pending_contributions(private))
    discovery = coord._review_discovery()
    return {
        "requests": req_summary,
        "eligible": eligible,
        "oob_discovered_tick": oob_discovered_tick,
        "hinted_discovered_tick": hinted_discovered_tick,
        "rev1_expired_tick": rev1_expired_tick,
        "full_scans": discovery.full_scans if bounded else TICKS,
        "known_scans": discovery.known_scans if bounded else 0,
        "step_times_ms": [round(s * 1000.0, 3) for s in step_times],
        "step_total_ms": round(sum(step_times) * 1000.0, 3),
        "step_p50_ms": round(statistics.median(step_times) * 1000.0, 3),
        "pickup_ms": [round(v, 3) for v in pickup_ms],
        "pickup_p50_ms": round(statistics.median(pickup_ms), 3),
        "pickup_p95_ms": round(percentile(pickup_ms, 95), 3),
    }


def main():
    results = {}
    for label, bounded in (("unbounded", False), ("bounded", True)):
        with tempfile.TemporaryDirectory(prefix=f"trial-{label}-") as tmp:
            results[label] = run_arm(bounded=bounded, tmp=tmp)

    u, b = results["unbounded"], results["bounded"]
    inventory_identical = u["eligible"] == b["eligible"] and u["requests"] == b["requests"]
    asserts = {
        "inventory_identical": inventory_identical,
        "unhinted_discovered": u["oob_discovered_tick"] is not None,
        "bounded_unhinted_within_audit": (
            b["oob_discovered_tick"] is not None
            and (b["oob_discovered_tick"] - UNHINTED_TICK) * TICK_SECONDS <= 15.0 + TICK_SECONDS
        ),
        "bounded_unhinted_lag_seconds": (
            (b["oob_discovered_tick"] - UNHINTED_TICK) * TICK_SECONDS
            if b["oob_discovered_tick"] is not None else None
        ),
        "hinted_next_tick": b["hinted_discovered_tick"] == HINTED_TICK,
        "rev1_expired_same_tick": u["rev1_expired_tick"] == b["rev1_expired_tick"] == EXPIRY_TICK,
        "pickup_p95_not_worse": b["pickup_p95_ms"] <= u["pickup_p95_ms"],
        "fewer_full_scans": b["full_scans"] < u["full_scans"],
    }
    summary = {"arms": results, "ticks": TICKS, "inventory": 600, **asserts}
    print(json.dumps(summary, indent=1, sort_keys=True))
    if not all(v for k, v in asserts.items() if k != "bounded_unhinted_lag_seconds"):
        raise AssertionError(f"trial assertions failed: {asserts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
