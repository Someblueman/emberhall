"""Tests for the read-only warm-mailbox coordinator capture adapter."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "warm_mailbox_coordinator_capture.py"
RETAINED_COUNTER_TRIAL = ROOT / "research" / "trials" / "warm-mailbox-installed-counter-trial.json"

RUN_A = "a" * 32
RUN_B = "b" * 32
RUNTIME_A = "1" * 64
RUNTIME_B = "2" * 64


def load_module():
    spec = importlib.util.spec_from_file_location("warm_mailbox_coordinator_capture", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def key_for(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def argv_sha(argv: list[str]) -> str:
    return hashlib.sha256(json.dumps(argv, separators=(",", ":")).encode()).hexdigest()


def make_work(reads=1, refs=4, replays=0, appends=0):
    return {
        "read_calls": reads,
        "ref_checks": refs,
        "replay_apply_attempts": replays,
        "append_apply_attempts": appends,
    }


def make_batch(
    *,
    pid: int = 4200,
    tick: int = 10,
    wall_start: float = 1796200000.0,
    monotonic_start: float = 1000.0,
    elapsed: float = 2.0,
    spans: list[dict] | None = None,
    dropped: int = 0,
    trace_faulted: bool = False,
) -> dict:
    if spans is None:
        spans = [
            {
                "id": 0,
                "parent": None,
                "phase": "tick",
                "start": 0.0,
                "end": elapsed,
                "wall_start": wall_start,
                "wall_end": wall_start + elapsed,
                "elapsed": elapsed,
                "failed": False,
                "record_work": make_work(reads=3, refs=12, replays=0, appends=0),
            },
            {
                "id": 1,
                "parent": 0,
                "phase": "reap",
                "start": 0.05,
                "end": 0.50,
                "wall_start": wall_start + 0.05,
                "wall_end": wall_start + 0.50,
                "elapsed": 0.45,
                "failed": False,
                "record_work": make_work(reads=1, refs=4, replays=0, appends=0),
            },
            {
                "id": 2,
                "parent": 1,
                "phase": "service_mailboxes",
                "start": 0.10,
                "end": 0.40,
                "wall_start": wall_start + 0.10,
                "wall_end": wall_start + 0.40,
                "elapsed": 0.30,
                "failed": False,
                "record_work": make_work(reads=1, refs=4, replays=0, appends=0),
            },
            {
                "id": 3,
                "parent": 2,
                "phase": "mailbox.service",
                "run": RUN_A,
                "start": 0.12,
                "end": 0.38,
                "wall_start": wall_start + 0.12,
                "wall_end": wall_start + 0.38,
                "elapsed": 0.26,
                "failed": False,
                "record_work": make_work(reads=1, refs=4, replays=0, appends=0),
            },
            {
                "id": 4,
                "parent": 0,
                "phase": "allowance",
                "start": 0.55,
                "end": 0.70,
                "wall_start": wall_start + 0.55,
                "wall_end": wall_start + 0.70,
                "elapsed": 0.15,
                "failed": False,
                "record_work": make_work(reads=0, refs=0, replays=0, appends=0),
            },
            {
                "id": 5,
                "parent": 0,
                "phase": "inbox",
                "start": 0.75,
                "end": 1.40,
                "wall_start": wall_start + 0.75,
                "wall_end": wall_start + 1.40,
                "elapsed": 0.65,
                "failed": False,
                "record_work": make_work(reads=1, refs=4, replays=0, appends=0),
            },
            {
                "id": 6,
                "parent": 0,
                "phase": "service_mailboxes",
                "start": 1.45,
                "end": 1.90,
                "wall_start": wall_start + 1.45,
                "wall_end": wall_start + 1.90,
                "elapsed": 0.45,
                "failed": False,
                "record_work": make_work(reads=1, refs=4, replays=0, appends=0),
            },
            {
                "id": 7,
                "parent": 6,
                "phase": "mailbox.service",
                "run": RUN_A,
                "start": 1.50,
                "end": 1.85,
                "wall_start": wall_start + 1.50,
                "wall_end": wall_start + 1.85,
                "elapsed": 0.35,
                "failed": False,
                "record_work": make_work(reads=1, refs=4, replays=0, appends=0),
            },
        ]
    return {
        "format": "house-coordinator-phase-v1",
        "pid": pid,
        "tick": tick,
        "wall_start": wall_start,
        "wall_end": wall_start + elapsed,
        "monotonic_start": monotonic_start,
        "elapsed": elapsed,
        "dropped": dropped,
        "trace_faulted": trace_faulted,
        "spans": spans,
    }


def make_read_receipt(
    *,
    label: str = "req-1",
    run: str = RUN_A,
    after: int = 78800,
    queued_at: float = 1796200000.08,
    first_seen: float = 1796200000.15,
    response_ready_at: float = 1796200000.32,
    wall_seconds: float | None = 0.35,
    ok: bool = True,
    events: int = 0,
    latest: int | None = None,
) -> dict:
    if latest is None:
        latest = after + events
    row = {
        "request_key": key_for(label),
        "run": run,
        "command": "read",
        "ok": ok,
        "after": after,
        "limit": 1,
        "events": events,
        "through": after + events,
        "latest": latest,
        "has_more": False,
        "queued_at": queued_at,
        "first_seen": first_seen,
        "response_ready_at": response_ready_at,
    }
    if wall_seconds is not None:
        row["wall_seconds"] = wall_seconds
    return row


def make_worker_attempt(
    *,
    label: str = "worker-1",
    run: str = RUN_A,
    runtime_sha256: str = RUNTIME_A,
    argv: list[str] | None = None,
    pid: int = 9901,
    created_at: float = 1796200000.20,
    started_at: float = 1796200000.25,
    finished_at: float = 1796200001.60,
    status: str = "done",
    action_ok: bool = True,
    runtime_verified: bool = True,
    record_work: dict | None = None,
    include_observation: bool = True,
    duplicate_of: str | None = None,
) -> dict:
    if argv is None:
        argv = ["read-site", "head.json", "--as", "resident-secret-token", "--request", "r1"]
    req_key = key_for(label)
    requestid = f"mailbox-{run}-{req_key}"
    job_id = hashlib.sha256(requestid.encode()).hexdigest()
    sig = argv_sha(argv)
    result_body = {"status": 200, "secret_payload": "MUST_NOT_LEAK_PAYLOAD"}
    result = {"ok": action_ok, "result": result_body} if action_ok else {"ok": False, "error": "SECRET_ERROR_BODY"}
    response = (
        {"id": req_key, "sha256": sig, "ok": True, "result": result_body}
        if action_ok
        else {"id": req_key, "sha256": sig, "ok": False, "error": "SECRET_ERROR_BODY"}
    )
    job = {
        "id": job_id,
        "run": run,
        "resident": "resident-secret-identity",
        "argv": argv,
        "requestid": requestid,
        "runtime": "/private/secret/host/path/runtime.pyz",
        "runtime_sha256": runtime_sha256,
        "status": status,
        "created_at": created_at,
        "started_at": started_at,
        "finished_at": finished_at,
        "pgid": pid,
    }
    if duplicate_of is not None:
        job["duplicate_of"] = duplicate_of
    obs = None
    if include_observation:
        obs = {
            "format": "house-worker-record-work-v1",
            "job": job_id,
            "pid": pid,
            "started_at": started_at,
            "runtime_sha256": runtime_sha256,
            "runtime_verified": runtime_verified,
            "action_ok": action_ok,
            "record_work": make_work(reads=2, refs=4, replays=5, appends=0) if record_work is None else record_work,
        }
    return {
        "request": {"version": 1, "id": req_key, "argv": argv},
        "response": response,
        "job": job,
        "result": result,
        "observation": obs,
    }


def make_valid_bundle(
    *,
    runtime_sha256: str = RUNTIME_A,
    after: int = 78800,
    journal_head: str | None = None,
    events_sha256: str | None = None,
) -> dict:
    batch1 = make_batch(tick=10, wall_start=1796200000.0, monotonic_start=1000.0, elapsed=2.0)
    batch2 = make_batch(
        tick=11,
        wall_start=1796200003.0,
        monotonic_start=1003.0,
        elapsed=1.0,
        spans=[
            {
                "id": 0,
                "parent": None,
                "phase": "tick",
                "start": 0.0,
                "end": 1.0,
                "wall_start": 1796200003.0,
                "wall_end": 1796200004.0,
                "elapsed": 1.0,
                "failed": False,
                "record_work": make_work(reads=0, refs=1, replays=0, appends=0),
            },
            {
                "id": 1,
                "parent": 0,
                "phase": "reap",
                "start": 0.05,
                "end": 0.40,
                "wall_start": 1796200003.05,
                "wall_end": 1796200003.40,
                "elapsed": 0.35,
                "failed": False,
                "record_work": make_work(reads=0, refs=1, replays=0, appends=0),
            },
            {
                "id": 2,
                "parent": 1,
                "phase": "action_workers",
                "start": 0.10,
                "end": 0.30,
                "wall_start": 1796200003.10,
                "wall_end": 1796200003.30,
                "elapsed": 0.20,
                "failed": False,
                "record_work": make_work(reads=0, refs=1, replays=0, appends=0),
            },
        ],
    )
    receipt1 = make_read_receipt(
        label="req-1",
        after=after,
        queued_at=1796200000.08,
        first_seen=1796200000.15,
        response_ready_at=1796200000.32,
        wall_seconds=0.35,
    )
    receipt2 = make_read_receipt(
        label="req-2",
        after=after,
        queued_at=1796200000.90,  # queued during inbox phase (0.75..1.40)
        first_seen=1796200001.55,  # served in mailbox.service span 7 (1.50..1.85)
        response_ready_at=1796200001.78,
        wall_seconds=0.95,
    )
    installation = {
        "runtime_sha256": runtime_sha256,
        "sequence": 77007,
        "modules": {
            "house/service_trace.py": "3" * 64,
            "house/mailbox_jobs.py": "4" * 64,
        },
    }
    if journal_head is not None:
        installation["journal_head"] = journal_head
    if events_sha256 is not None:
        installation["events_sha256"] = events_sha256
    return {
        "version": 1,
        "installation": installation,
        "run": RUN_A,
        "after": after,
        "batches": [batch1, batch2],
        "receipts": [receipt1, receipt2],
        "workers": [make_worker_attempt(runtime_sha256=runtime_sha256)],
    }


class WarmMailboxCoordinatorCaptureTests(unittest.TestCase):
    def test_joins_complete_ticks_receipts_and_workers_with_redaction(self):
        mod = load_module()
        bundle = make_valid_bundle()
        report = mod.analyze_bundle(bundle)

        self.assertTrue(report["coverage_pass"])
        self.assertTrue(report["tick_coverage_complete"])
        self.assertTrue(report["worker_coverage_complete"])
        self.assertEqual(report["coverage_gaps"], [])
        self.assertFalse(report["live_acceptance"])
        self.assertFalse(report["milestone_acceptance"])
        self.assertIsNone(report["whole_system_zero_replay"])

        # Actual tick boundaries and inter-tick cadence.
        self.assertEqual(len(report["ticks"]), 2)
        self.assertEqual(report["ticks"][0]["tick"], 10)
        self.assertIsNone(report["ticks"][0]["inter_tick_gap_seconds"])
        self.assertEqual(report["ticks"][1]["tick"], 11)
        self.assertAlmostEqual(report["ticks"][1]["inter_tick_gap_seconds"], 1.0, places=6)
        self.assertTrue(report["ticks"][1]["consecutive_from_previous"])

        # Queued requests joined to ticks and phases (including allowance phase support).
        self.assertEqual(len(report["requests"]), 2)
        req1, req2 = report["requests"]
        self.assertEqual(req1["served_in_tick"], 10)
        self.assertEqual(req1["counter_status"], "exclusive")
        self.assertEqual(req2["served_in_tick"], 10)
        self.assertEqual(req2["counter_status"], "exclusive")
        self.assertTrue(req2["served_before_next_work_phase"])
        self.assertIn("inbox", req2["queue_occupancy"]["by_phase_seconds"])
        self.assertGreater(req2["queue_occupancy"]["by_phase_seconds"]["inbox"], 0.45)

        # Process-separated deltas: coordinator and worker stay distinct.
        self.assertTrue(report["process_deltas"]["coordinator"]["unchanged_read_spans_zero_apply"])
        workers = report["process_deltas"]["workers"]
        self.assertEqual(len(workers), 1)
        self.assertEqual(workers[0]["status"], "observed")
        self.assertEqual(workers[0]["command"], "read-site")
        self.assertEqual(workers[0]["record_work"]["replay_apply_attempts"], 5)
        self.assertEqual(workers[0]["overlapping_ticks"], [10])
        self.assertFalse(report["process_deltas"]["all_observed_workers_zero_apply"])

        # Strict redaction: no payload, secret token, error text, or host path leaks.
        serialized = json.dumps(report)
        for forbidden in (
            "MUST_NOT_LEAK_PAYLOAD",
            "resident-secret-token",
            "resident-secret-identity",
            "/private/secret/host/path",
            "SECRET_ERROR_BODY",
        ):
            self.assertNotIn(forbidden, serialized)

        # Source gaps explicitly preserved.
        gap_ids = {g["field"] for g in report["source_gaps"]}
        self.assertIn("tick_schedule_deadline", gap_ids)
        self.assertIn("all_room_pending_queue_depth", gap_ids)
        self.assertIn("resident_trace_export_channel", gap_ids)
        self.assertIn("worker_process_all_record_and_refusal_counters", gap_ids)
        self.assertIn("receipt_journal_head_and_authority_parity", gap_ids)

    def test_fails_closed_when_worker_coverage_is_missing(self):
        mod = load_module()
        bundle = make_valid_bundle()
        bundle["workers"] = []
        report = mod.analyze_bundle(bundle)

        self.assertFalse(report["coverage_pass"])
        self.assertTrue(report["tick_coverage_complete"])
        self.assertFalse(report["worker_coverage_complete"])
        self.assertTrue(any("worker" in gap for gap in report["coverage_gaps"]))

    def test_fails_closed_when_worker_observation_is_missing_or_unavailable(self):
        mod = load_module()
        bundle = make_valid_bundle()
        bundle["workers"] = [make_worker_attempt(include_observation=False)]
        report = mod.analyze_bundle(bundle)

        self.assertFalse(report["coverage_pass"])
        self.assertFalse(report["worker_coverage_complete"])
        self.assertEqual(report["process_deltas"]["workers"][0]["status"], "unavailable")
        self.assertEqual(report["process_deltas"]["workers"][0]["reason"], "missing observation")

    def test_fails_closed_when_tick_sequence_has_missing_tick_gap(self):
        mod = load_module()
        bundle = make_valid_bundle()
        bundle["batches"][1]["tick"] = 13  # ticks 11 and 12 missing
        report = mod.analyze_bundle(bundle)

        self.assertFalse(report["coverage_pass"])
        self.assertFalse(report["tick_coverage_complete"])
        self.assertEqual(report["missing_tick_numbers"], [11, 12])
        self.assertTrue(any("missing tick" in gap for gap in report["coverage_gaps"]))

    def test_fails_closed_when_request_queued_before_captured_ticks_uncovered(self):
        mod = load_module()
        bundle = make_valid_bundle()
        # Queue request 2 seconds before tick 10 starts -> uncovered queue wait.
        bundle["receipts"][0]["queued_at"] = 1796199998.0
        bundle["receipts"][0]["wall_seconds"] = 3.0
        report = mod.analyze_bundle(bundle)

        self.assertFalse(report["coverage_pass"])
        self.assertFalse(report["tick_coverage_complete"])
        self.assertGreater(report["requests"][0]["queue_occupancy"]["by_phase_seconds"].get("uncovered", 0.0), 1.9)

    def test_fails_closed_when_receipt_has_no_containing_service_span(self):
        mod = load_module()
        bundle = make_valid_bundle()
        # Move receipt1 outside span 3 (0.12..0.38).
        bundle["receipts"][0]["first_seen"] = 1796200000.55
        bundle["receipts"][0]["response_ready_at"] = 1796200000.65
        bundle["receipts"][0]["wall_seconds"] = 0.70
        report = mod.analyze_bundle(bundle)

        self.assertFalse(report["coverage_pass"])
        self.assertFalse(report["tick_coverage_complete"])
        self.assertIsNone(report["requests"][0]["served_in_tick"])
        self.assertEqual(report["requests"][0]["counter_status"], "unavailable")

    def test_fails_closed_on_dropped_spans_or_trace_fault(self):
        mod = load_module()
        bundle = make_valid_bundle()
        bundle["batches"][0]["dropped"] = 1
        with self.assertRaises(ValueError):
            mod.analyze_bundle(bundle)

        bundle2 = make_valid_bundle()
        bundle2["batches"][0]["trace_faulted"] = True
        with self.assertRaises(ValueError):
            mod.analyze_bundle(bundle2)

    def test_rejects_pid_change_clock_discontinuity_and_counter_violation(self):
        mod = load_module()

        # PID change across ticks
        b_pid = make_valid_bundle()
        b_pid["batches"][1]["pid"] = 9999
        with self.assertRaises(ValueError):
            mod.analyze_bundle(b_pid)

        # Monotonic vs wall clock discontinuity between ticks
        b_clk = make_valid_bundle()
        b_clk["batches"][1]["monotonic_start"] = 1010.0  # wall moved +3s, monotonic +10s
        with self.assertRaises(ValueError):
            mod.analyze_bundle(b_clk)

        # Child counter exceeds parent
        b_cnt = make_valid_bundle()
        b_cnt["batches"][0]["spans"][3]["record_work"]["read_calls"] = 99
        with self.assertRaises(ValueError):
            mod.analyze_bundle(b_cnt)

    def test_preserves_failed_phase_and_withholds_coverage_pass(self):
        mod = load_module()
        bundle = make_valid_bundle()
        bundle["batches"][0]["spans"][5]["failed"] = True  # inbox failed
        report = mod.analyze_bundle(bundle)

        self.assertFalse(report["coverage_pass"])
        self.assertEqual(len(report["failed_spans"]), 1)
        self.assertEqual(report["failed_spans"][0]["phase"], "inbox")
        self.assertGreater(report["requests"][1]["queue_occupancy"]["by_phase_seconds"].get("failed", 0.0), 0.4)

    def test_failed_action_worker_retained_separately_and_fails_closed(self):
        mod = load_module()
        bundle = make_valid_bundle()
        bundle["workers"] = [
            make_worker_attempt(
                action_ok=False,
                record_work=make_work(reads=1, refs=2, replays=0, appends=0),
            )
        ]
        report = mod.analyze_bundle(bundle)

        self.assertFalse(report["coverage_pass"])
        self.assertFalse(report["worker_coverage_complete"])
        worker = report["process_deltas"]["workers"][0]
        self.assertEqual(worker["status"], "observed_failed_action")
        self.assertEqual(worker["record_work"]["append_apply_attempts"], 0)
        self.assertNotIn("SECRET_ERROR_BODY", json.dumps(report))

    def test_private_directory_read_only_ingestion_and_redaction(self):
        mod = load_module()
        bundle = make_valid_bundle()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Write coordinator-phases-*.json
            for idx, batch in enumerate(bundle["batches"]):
                (root / f"coordinator-phases-{idx}.json").write_text(json.dumps(batch))
            # Write private receipts with raw payloads
            mbox = root / RUN_A / "mailbox"
            mbox.mkdir(parents=True)
            for idx, rec in enumerate(bundle["receipts"]):
                argv = ["read", "--as", "resident-secret-identity", "--after", str(rec["after"]), "--limit", "1"]
                sig = argv_sha(argv)
                raw_receipt = {
                    "sha256": sig,
                    "request": {"version": 1, "id": rec["request_key"], "argv": argv},
                    "queued_at": rec["queued_at"],
                    "first_seen": rec["first_seen"],
                    "response_ready_at": rec["response_ready_at"],
                    "response": {
                        "id": rec["request_key"],
                        "sha256": sig,
                        "ok": True,
                        "result": {
                            "events": [],
                            "through": rec["through"],
                            "latest": rec["latest"],
                            "has_more": False,
                            "secret_note": "PRIVATE_EVENT_PAYLOAD",
                        },
                    },
                }
                (mbox / f"{rec['request_key']}.json").write_text(json.dumps(raw_receipt))
            # Write worker job files
            attempt = bundle["workers"][0]
            job_dir = root / "jobs" / attempt["job"]["id"]
            job_dir.mkdir(parents=True)
            (job_dir / "job.json").write_text(json.dumps(attempt["job"]))
            (job_dir / "result.json").write_text(json.dumps(attempt["result"]))
            (job_dir / "record-work.json").write_text(json.dumps(attempt["observation"]))

            captured = mod.load_private_capture(
                root,
                run=RUN_A,
                runtime_sha256=RUNTIME_A,
                after=78800,
                installation=bundle["installation"],
            )
            report = mod.analyze_bundle(captured)
            self.assertTrue(report["coverage_pass"])
            self.assertEqual(len(report["ticks"]), 2)
            self.assertEqual(len(report["requests"]), 2)
            self.assertEqual(len(report["process_deltas"]["workers"]), 1)
            serialized = json.dumps(report)
            self.assertNotIn("PRIVATE_EVENT_PAYLOAD", serialized)
            self.assertNotIn("MUST_NOT_LEAK_PAYLOAD", serialized)
            self.assertNotIn(str(root), serialized)

    def test_private_directory_rejects_symlink_trace_file(self):
        mod = load_module()
        bundle = make_valid_bundle()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "outside.json"
            target.write_text(json.dumps(bundle["batches"][0]))
            os.symlink(target, root / "coordinator-phases-0.json")
            with self.assertRaises(ValueError):
                mod.load_private_capture(
                    root,
                    run=RUN_A,
                    runtime_sha256=RUNTIME_A,
                    after=78800,
                    installation=bundle["installation"],
                )

    def test_matched_workload_comparison_passes_only_with_matching_history_and_boundaries(self):
        mod = load_module()
        head = "9" * 64
        ev_sha = "8" * 64
        base_bundle = make_valid_bundle(runtime_sha256=RUNTIME_A, journal_head=head, events_sha256=ev_sha)
        curr_bundle = make_valid_bundle(runtime_sha256=RUNTIME_B, journal_head=head, events_sha256=ev_sha)
        # Baseline is serial/slower (higher queue wait, still matched pending workload at tick boundary).
        base_bundle["receipts"][0]["wall_seconds"] = 1.40
        base_bundle["receipts"][1]["wall_seconds"] = 2.00

        base_report = mod.analyze_bundle(base_bundle)
        curr_report = mod.analyze_bundle(curr_bundle)
        comp = mod.compare_captures(base_report, curr_report)

        self.assertTrue(comp["matched_workload"])
        self.assertTrue(comp["comparable"])
        self.assertEqual(comp["reasons"], [])
        self.assertFalse(comp["milestone_acceptance"])
        self.assertIsNotNone(comp["wall_median_ratio"])

        # Missing journal_head / events_sha256 fails closed!
        no_hist_curr = mod.analyze_bundle(make_valid_bundle(runtime_sha256=RUNTIME_B))
        comp_missing = mod.compare_captures(base_report, no_hist_curr)
        self.assertFalse(comp_missing["comparable"])
        self.assertIsNone(comp_missing["wall_median_ratio"])
        self.assertTrue(any("journal_head" in r or "events_sha256" in r for r in comp_missing["reasons"]))

        # Mismatched pending workload at tick boundaries fails closed!
        shifted_bundle = make_valid_bundle(runtime_sha256=RUNTIME_B, journal_head=head, events_sha256=ev_sha)
        # Move req-1 to be queued BEFORE tick 10 start? No, move req-2 to tick 11 instead of tick 10.
        shifted_bundle["receipts"] = [shifted_bundle["receipts"][0]]
        # Adjust span 7 so no unaccounted read
        shifted_bundle["batches"][0]["spans"][7]["record_work"] = make_work(reads=0, refs=1, replays=0, appends=0)
        shifted_report = mod.analyze_bundle(shifted_bundle)
        comp_diff = mod.compare_captures(base_report, shifted_report)
        self.assertFalse(comp_diff["matched_workload"])
        self.assertFalse(comp_diff["comparable"])

    def test_comparison_requires_matching_successful_read_pages(self):
        mod = load_module()
        history = {"journal_head": "9" * 64, "events_sha256": "8" * 64}
        baseline = make_valid_bundle(**history)
        baseline["receipts"][1]["limit"] = 2
        base_report = mod.analyze_bundle(baseline)

        for changes in (
            [{"after": 78799, "events": 1}, {}],
            [{"limit": 2}, {"limit": 1}],
            [{"ok": False}, {}],
            [{"latest": 78801, "has_more": True}, {}],
            [{}, {}],
        ):
            with self.subTest(changes=changes):
                current = make_valid_bundle(**history)
                current["receipts"][1]["limit"] = 2
                for receipt, change in zip(current["receipts"], changes):
                    receipt.update(change)
                    if not receipt["ok"]:
                        for field in ("after", "limit", "events", "through", "latest", "has_more"):
                            del receipt[field]
                comparison = mod.compare_captures(base_report, mod.analyze_bundle(current))
                if any(changes):
                    self.assertFalse(comparison["matched_workload"])
                    self.assertFalse(comparison["comparable"])
                    for duration in ("wall", "queue", "service"):
                        self.assertIsNone(comparison[f"{duration}_median_ratio"])
                else:
                    self.assertTrue(comparison["comparable"])
                    self.assertEqual(comparison["wall_median_ratio"], 1.0)

        baseline["receipts"][0]["ok"] = False
        failed_report = mod.analyze_bundle(baseline)
        self.assertIsNone(mod.compare_captures(failed_report, failed_report)["wall_median_ratio"])

    def test_read_receipts_keep_effective_cursor_and_limit(self):
        mod = load_module()
        row = make_read_receipt()
        for flags, expected_limit in (([], 50), (["--limit", "1", "--lim=2"], 2)):
            with self.subTest(flags=flags):
                argv = ["read", "--as", "resident-private", *flags]
                raw = {
                    "sha256": argv_sha(argv),
                    "request": {"version": 1, "id": row["request_key"], "argv": argv},
                    "queued_at": row["queued_at"],
                    "first_seen": row["first_seen"],
                    "response_ready_at": row["response_ready_at"],
                    "response": {
                        "id": row["request_key"],
                        "ok": True,
                        "result": {"events": [{}, {}], "through": 78802, "latest": 78803, "has_more": True},
                    },
                }
                receipt = mod.sanitize_raw_receipt(raw, run=RUN_A)
                self.assertEqual(receipt["after"], 78800)
                self.assertEqual(receipt["limit"], expected_limit)

    def test_accepts_retained_installed_counter_trial_and_fails_closed_for_missing_workers(self):
        mod = load_module()
        self.assertTrue(RETAINED_COUNTER_TRIAL.is_file())
        raw = json.loads(RETAINED_COUNTER_TRIAL.read_text())
        report = mod.analyze_bundle(raw)

        # Retained counter trial has real coordinator trace & 3 unchanged reads, but no workers.
        self.assertEqual(len(report["ticks"]), 1)
        self.assertEqual(len(report["requests"]), 3)
        self.assertTrue(report["process_deltas"]["coordinator"]["unchanged_read_spans_zero_apply"])
        self.assertFalse(report["worker_coverage_complete"])
        self.assertFalse(report["coverage_pass"])
        self.assertTrue(any("worker" in g for g in report["coverage_gaps"]))

    def test_cli_exit_codes_and_atomic_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            complete_path = root / "complete.json"
            complete_path.write_text(json.dumps(make_valid_bundle()))
            out_ok = root / "out-ok.json"

            proc = subprocess.run(
                [sys.executable, str(SCRIPT), "--bundle", str(complete_path), "--output", str(out_ok)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            summary = json.loads(proc.stdout)
            self.assertTrue(summary["coverage_pass"])
            self.assertFalse(summary["live_acceptance"])
            self.assertTrue(out_ok.is_file())

            # Refuses overwriting existing output (exit 2).
            proc_dup = subprocess.run(
                [sys.executable, str(SCRIPT), "--bundle", str(complete_path), "--output", str(out_ok)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_dup.returncode, 2)

            # Valid bundle missing workers exits 1 (fail-closed) and writes diagnostic report.
            incomplete = make_valid_bundle()
            incomplete["workers"] = []
            incomplete_path = root / "incomplete.json"
            incomplete_path.write_text(json.dumps(incomplete))
            out_inc = root / "out-inc.json"
            proc_inc = subprocess.run(
                [sys.executable, str(SCRIPT), "--bundle", str(incomplete_path), "--output", str(out_inc)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_inc.returncode, 1, proc_inc.stderr)
            self.assertTrue(out_inc.is_file())
            self.assertFalse(json.loads(proc_inc.stdout)["coverage_pass"])

            # Retained trial via CLI exits 1 (missing worker coverage) without mutating anything.
            out_ret = root / "out-ret.json"
            proc_ret = subprocess.run(
                [sys.executable, str(SCRIPT), "--bundle", str(RETAINED_COUNTER_TRIAL), "--output", str(out_ret)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_ret.returncode, 1, proc_ret.stderr)

    def test_detects_missed_next_work_phase_and_unaccounted_service_reads(self):
        mod = load_module()
        # Case 1: req-2 queued during allowance (0.55..0.70), skipped past inbox (0.75..1.40), served at 1.55.
        bundle = make_valid_bundle()
        bundle["receipts"][1]["queued_at"] = 1796200000.60
        bundle["receipts"][1]["wall_seconds"] = 1.25
        report = mod.analyze_bundle(bundle)
        self.assertFalse(report["requests"][1]["served_before_next_work_phase"])
        self.assertEqual(report["cadence"]["missed_next_work_phase_count"], 1)

        # Case 2: own-room mailbox.service span 7 reports read_calls=1 but no receipt matches it.
        unaccounted = make_valid_bundle()
        unaccounted["receipts"] = [unaccounted["receipts"][0]]
        report2 = mod.analyze_bundle(unaccounted)
        self.assertFalse(report2["tick_coverage_complete"])
        self.assertFalse(report2["coverage_pass"])
        self.assertEqual(report2["unaccounted_service_spans"], ["4200:10:7"])

    def test_rejects_duplicate_json_keys_nonfinite_constants_and_symlink_job_dir(self):
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dup = root / "dup.json"
            dup.write_text('{"version": 1, "version": 1}')
            out1 = root / "out1.json"
            p1 = subprocess.run(
                [sys.executable, str(SCRIPT), "--bundle", str(dup), "--output", str(out1)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p1.returncode, 2)
            self.assertNotIn(str(root), p1.stderr)

            nan_file = root / "nan.json"
            nan_file.write_text('{"version": NaN}')
            out2 = root / "out2.json"
            p2 = subprocess.run(
                [sys.executable, str(SCRIPT), "--bundle", str(nan_file), "--output", str(out2)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p2.returncode, 2)
            self.assertNotIn(str(root), p2.stderr)

            # Symlinked job directory fails closed.
            jobs = root / "jobs"
            jobs.mkdir()
            target = root / "real-job"
            target.mkdir()
            os.symlink(target, jobs / ("f" * 64))
            with self.assertRaises(ValueError):
                mod.load_private_capture(
                    root,
                    run=RUN_A,
                    runtime_sha256=RUNTIME_A,
                    after=78800,
                    installation=make_valid_bundle()["installation"],
                )

    def test_cli_private_dir_and_baseline_modes(self):
        head = "9" * 64
        ev_sha = "8" * 64
        base_bundle = make_valid_bundle(runtime_sha256=RUNTIME_A, journal_head=head, events_sha256=ev_sha)
        curr_bundle = make_valid_bundle(runtime_sha256=RUNTIME_B, journal_head=head, events_sha256=ev_sha)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # CLI --baseline matched comparison returns 0 when comparable.
            b_path = root / "base.json"
            c_path = root / "curr.json"
            b_path.write_text(json.dumps(base_bundle))
            c_path.write_text(json.dumps(curr_bundle))
            out_cmp = root / "cmp.json"
            proc_cmp = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--bundle",
                    str(c_path),
                    "--baseline",
                    str(b_path),
                    "--output",
                    str(out_cmp),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_cmp.returncode, 0, proc_cmp.stderr)
            summary = json.loads(proc_cmp.stdout)
            self.assertTrue(summary["comparable"])
            self.assertTrue(summary["matched_workload"])
            saved = json.loads(out_cmp.read_text())
            self.assertTrue(saved["comparison"]["current_overlap_observed"])

            # CLI --private-dir mode returns 0 and redacts private payloads.
            priv = root / "private"
            priv.mkdir()
            for idx, batch in enumerate(curr_bundle["batches"]):
                (priv / f"coordinator-phases-{idx}.json").write_text(json.dumps(batch))
            mbox = priv / RUN_A / "mailbox"
            mbox.mkdir(parents=True)
            for rec in curr_bundle["receipts"]:
                argv = ["read", "--as", "resident-secret", "--after", str(rec["after"]), "--limit", "1"]
                sig = argv_sha(argv)
                (mbox / f"{rec['request_key']}.json").write_text(
                    json.dumps(
                        {
                            "sha256": sig,
                            "request": {"version": 1, "id": rec["request_key"], "argv": argv},
                            "queued_at": rec["queued_at"],
                            "first_seen": rec["first_seen"],
                            "response_ready_at": rec["response_ready_at"],
                            "response": {
                                "id": rec["request_key"],
                                "sha256": sig,
                                "ok": True,
                                "result": {"events": [], "through": rec["through"], "latest": rec["latest"], "has_more": False},
                            },
                        }
                    )
                )
            attempt = curr_bundle["workers"][0]
            jdir = priv / "jobs" / attempt["job"]["id"]
            jdir.mkdir(parents=True)
            (jdir / "job.json").write_text(json.dumps(attempt["job"]))
            (jdir / "result.json").write_text(json.dumps(attempt["result"]))
            (jdir / "record-work.json").write_text(json.dumps(attempt["observation"]))
            inst_path = root / "inst.json"
            inst_path.write_text(json.dumps(curr_bundle["installation"]))
            out_priv = root / "out-priv.json"

            proc_priv = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--private-dir",
                    str(priv),
                    "--run",
                    RUN_A,
                    "--runtime-sha256",
                    RUNTIME_B,
                    "--after",
                    "78800",
                    "--installation",
                    str(inst_path),
                    "--output",
                    str(out_priv),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_priv.returncode, 0, proc_priv.stderr)
            self.assertNotIn("MUST_NOT_LEAK_PAYLOAD", out_priv.read_text())
            self.assertNotIn(str(priv), out_priv.read_text())


if __name__ == "__main__":
    unittest.main()
