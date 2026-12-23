"""Hourly journal summaries from completed coordinator ticks."""

import json
import unittest
from unittest.mock import Mock, patch

from house import coordinator_timing as timing, home, service_trace
from house.life import CONTROLLER
from tests.support import HouseCase


def span(name, elapsed, **details):
    return {"phase": name, "elapsed": elapsed, "failed": False, "parent": None} | details


class TimingMathTests(unittest.TestCase):
    def test_counts_percentiles_and_redaction(self):
        clock = Mock(return_value=1000)
        aggregate = timing.Timing(clock)
        run_id = "a" * 32
        for value in range(1, 21):
            batch = service_trace.Batch("b" * 64, "executing-archive")
            batch.spans = [
                span("tick", 2 * value),
                span("source_review", value, waiting_reviews=20 - value, failed=value == 1,
                     run=run_id, error="PRIVATE_ERROR", argv=["PRIVATE_ARG"],
                     path="PRIVATE_PATH", record_work={"private_counter": 5}),
                span("admission", 0, review_admissions=[{"run": run_id, "sequence": 81}]),
                span(run_id, 123),
            ]
            batch.dropped = value % 3
            batch.faulted = value % 2 == 0
            aggregate.observe(batch)

        clock.return_value = 4600
        _, text = aggregate.due()
        report = json.loads(text.removeprefix(timing.PREFIX))
        self.assertEqual(20, report["ticks"])
        self.assertEqual(21, report["dropped_spans"])
        self.assertEqual(10, report["faulted_traces"])
        self.assertEqual(20, report["review_admissions"])
        self.assertEqual({"max": 19, "last": 0}, report["waiting_reviews"])
        self.assertEqual("b" * 64, report["runtime_sha256"])
        self.assertEqual({"count": 20, "failed": 1, "total_seconds": 210,
                          "max_seconds": 20, "p50_seconds": 10, "p95_seconds": 19},
                         report["phases"]["source_review"])
        self.assertEqual({"count": 20, "failed": 0, "total_seconds": 420,
                          "max_seconds": 40, "p50_seconds": 20, "p95_seconds": 38},
                         report["tick_elapsed"])
        for private in (run_id, "PRIVATE_ERROR", "PRIVATE_ARG", "PRIVATE_PATH",
                        "private_counter", "sequence"):
            self.assertNotIn(private, text)

    def test_sample_limit_retains_exact_totals(self):
        window = timing.Timing().window
        batch = service_trace.Batch()
        batch.spans = [span("mailbox.service", 0.5), span("mailbox.service", 1.5, failed=True)]
        random = Mock()
        random.randrange.return_value = 0
        with patch.object(timing, "MAX_SAMPLES", 1):
            window.observe(batch, random)
        self.assertEqual([1.5], window.phases["mailbox.service"].samples)
        self.assertEqual({"count": 2, "failed": 1, "total_seconds": 2,
                          "max_seconds": 1.5, "p50_seconds": 1.5, "p95_seconds": 1.5},
                         window.phases["mailbox.service"].report())
        random.randrange.assert_called_once_with(2)

    def test_size_cap_pools_omitted_phases_in_total_time_order(self):
        names = [f"test.phase.{i:03}" for i in range(200)]
        aggregate = timing.Timing(lambda: 1000)
        batch = service_trace.Batch()
        batch.spans = [span(name, i + 1, failed=True) for i, name in enumerate(names)]
        with patch.object(timing, "PHASE_NAMES", frozenset(names)):
            aggregate.observe(batch)
        encoded = aggregate.window.encode(4600)
        self.assertLess(len((timing.PREFIX + encoded).encode()), 8000)
        report = json.loads(encoded)
        self.assertNotIn("runtime_sha256", report)
        self.assertNotIn("waiting_reviews", report)
        phases = report["phases"]
        other = phases.pop("other")
        omitted = len(names) - len(phases)
        self.assertGreater(omitted, 0)
        self.assertIn(names[-1], phases)
        self.assertEqual(set(names[omitted:]), phases.keys())
        self.assertEqual({"count": omitted, "failed": omitted, "phase_count": omitted,
                          "total_seconds": sum(range(1, omitted + 1)), "max_seconds": omitted}, other)

    def test_source_review_discovery_phase_is_allowlisted_and_redacted(self):
        self.assertIn("source_review.discovery", timing.PHASE_NAMES)
        clock = Mock(return_value=1000)
        aggregate = timing.Timing(clock)
        run_id = "c" * 32
        for value in range(1, 11):
            batch = service_trace.Batch("d" * 64, "executing-archive")
            batch.spans = [
                span("tick", 4 * value),
                span("source_review", 2 * value, waiting_reviews=1),
                span("source_review.discovery", value * 0.1, parent=1,
                     failed=value == 1, run=run_id, error="PRIVATE_SCAN_ERR",
                     path=f"/private/{run_id}/contribution.json",
                     argv=["PRIVATE_ARG"], record_work={"private_reads": 9}),
            ]
            aggregate.observe(batch)

        clock.return_value = 4600
        _, text = aggregate.due()
        report = json.loads(text.removeprefix(timing.PREFIX))
        self.assertEqual(
            {"count": 10, "failed": 1, "total_seconds": 5.5,
             "max_seconds": 1.0, "p50_seconds": 0.5, "p95_seconds": 1.0},
            report["phases"]["source_review.discovery"],
        )
        for private in (run_id, "PRIVATE_SCAN_ERR", "contribution.json",
                        "PRIVATE_ARG", "private_reads"):
            self.assertNotIn(private, text)

    def test_source_review_and_discovery_exclude_nested_preemption_spans(self):
        clock = Mock(return_value=1000)
        aggregate = timing.Timing(clock)

        # Tick 1: light mailbox sweep (4.6s) with nested mailbox.service (4.55s) inside discovery.
        batch1 = service_trace.Batch("e" * 64, "executing-archive")
        batch1.spans = [
            span("tick", 10.0, id=0, parent=None),
            span("reap", 3.0, id=1, parent=0),
            span("service_mailboxes.light", 1.2, id=2, parent=1),
            span("source_review", 5.5, id=3, parent=0, waiting_reviews=1),
            span("source_review.discovery", 5.0, id=4, parent=3),
            span("service_mailboxes.light", 4.6, id=5, parent=4),
            span("mailbox.service", 4.55, id=6, parent=5),
        ]
        aggregate.observe(batch1)

        # Tick 2: action_workers preemption (2.0s) nested inside discovery.
        batch2 = service_trace.Batch("e" * 64, "executing-archive")
        batch2.spans = [
            span("tick", 6.0, id=0, parent=None),
            span("source_review", 2.8, id=1, parent=0, waiting_reviews=1),
            span("source_review.discovery", 2.3, id=2, parent=1),
            span("action_workers", 2.0, id=3, parent=2),
        ]
        aggregate.observe(batch2)

        clock.return_value = 4600
        _, text = aggregate.due()
        report = json.loads(text.removeprefix(timing.PREFIX))

        # Discovery excludes nested light-mailbox (4.6s) and action_workers (2.0s) time:
        # tick 1 -> 0.4s, tick 2 -> 0.3s, total = 0.7s.
        self.assertAlmostEqual(0.7, report["phases"]["source_review.discovery"]["total_seconds"], places=6)
        self.assertAlmostEqual(0.4, report["phases"]["source_review.discovery"]["max_seconds"], places=6)
        # source_review also excludes those nested preemptions:
        # tick 1 -> 0.9s, tick 2 -> 0.8s, total = 1.7s.
        self.assertAlmostEqual(1.7, report["phases"]["source_review"]["total_seconds"], places=6)
        self.assertAlmostEqual(0.9, report["phases"]["source_review"]["max_seconds"], places=6)
        # Preemption phases and tick_elapsed preserve full wall-clock measurements.
        self.assertAlmostEqual(5.8, report["phases"]["service_mailboxes.light"]["total_seconds"], places=6)
        self.assertAlmostEqual(2.0, report["phases"]["action_workers"]["total_seconds"], places=6)
        self.assertAlmostEqual(16.0, report["tick_elapsed"]["total_seconds"], places=6)
        # Unrelated phases (reap) remain unchanged.
        self.assertAlmostEqual(3.0, report["phases"]["reap"]["total_seconds"], places=6)


class CoordinatorTimingTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record.append("arrive", CONTROLLER, {"name": "Watch keeper"})
        self.runtime = self.root / "fixture.pyz"
        self.runtime.write_bytes(b"Timing test runtime")
        self.coordinator = home.Coordinator(self.record, self.runtime)
        self.clock = Mock(return_value=1000)
        self.coordinator._coordinator_timing = timing.Timing(self.clock)

    def tick(self, at):
        self.clock.return_value = at
        with (patch.object(self.coordinator, "reap", return_value=[]),
              patch.object(self.coordinator, "resolve_completed_help"),
              patch.object(self.coordinator, "poll_action_workers"),
              patch("house.study_copy_command.retire")):
            self.assertEqual({"started": [], "finished": [], "active": []},
                             self.coordinator.tick(start=False, poll=False))

    def reports(self):
        return [(event, json.loads(event["data"]["text"][len(timing.PREFIX):]))
                for event in self.record.read()[1]
                if event["op"] == "say" and event["data"]["text"].startswith(timing.PREFIX)]

    def test_rolls_over_at_one_hour_even_when_private_trace_write_fails(self):
        self.tick(1000)
        self.tick(4599)
        self.assertEqual([], self.reports())
        with patch.object(service_trace.Batch, "save", side_effect=OSError("fixture disk error")):
            self.tick(4600)
        [(event, first)] = self.reports()
        self.assertEqual(CONTROLLER, event["actor"])
        self.assertEqual((1000, 4600, 3), (first["window_start"], first["window_end"], first["ticks"]))
        self.assertEqual(3, first["phases"]["reap"]["count"])
        self.assertEqual(self.coordinator._service_trace_runtime_sha256, first["runtime_sha256"])
        self.tick(8199)
        self.assertEqual(1, len(self.reports()))
        self.tick(8200)
        second = self.reports()[1][1]
        self.assertEqual((4600, 8200, 2), (second["window_start"], second["window_end"], second["ticks"]))

    def test_append_failure_retries_exact_payload_and_preserves_later_ticks(self):
        self.tick(1000)
        real_append = self.record.append
        with patch.object(self.record, "append", side_effect=OSError("before append")) as append:
            self.tick(4600)
            self.assertEqual([], self.reports())
            append.side_effect = real_append
            self.tick(4601)
            self.assertEqual(2, append.call_count)
            self.assertEqual(*append.call_args_list)

        [(event, report)] = self.reports()
        self.assertEqual("home-coordinator-timing-1000000000", event["id"])
        self.assertEqual(2, report["ticks"])
        self.tick(8200)
        self.assertEqual(2, self.reports()[1][1]["ticks"])

    def test_lost_append_receipt_and_reconstructed_window_do_not_duplicate(self):
        def lose_receipt(*args):
            real_append(*args)
            raise OSError("after append")

        real_append = self.record.append
        with patch.object(self.record, "append", side_effect=lose_receipt) as append:
            self.tick(4600)
            self.tick(4601)
            append.assert_called_once()
        [(event, original)] = self.reports()

        self.clock.return_value = 1000
        self.coordinator._coordinator_timing = timing.Timing(self.clock)
        self.tick(2000)
        with patch.object(self.record, "append", wraps=real_append) as append:
            self.tick(4602)
            append.assert_not_called()
        self.assertEqual([(event, original)], self.reports())

    def test_published_window_separates_source_review_discovery_from_eligibility_time(self):
        import time as real_time
        from house import source_delivery
        from house.review_probe_cache import ProbeCache

        run_id = "e" * 32
        folder = self.coordinator.private / run_id
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "contribution.json").write_text(json.dumps({
            "status": "pending-review", "commit": "f" * 40, "base": "1" * 40,
            "paths": ["house/home.py"],
        }))
        self.record.append("life", CONTROLLER, {"kind": "room", "room": "study", "name": "Study"})

        def slow_sweep(record, private, state=None):
            real_time.sleep(0.05)
            return False

        def run_tick(at):
            self.clock.return_value = at
            with (patch.object(home, "_TERMINAL_RECEIPTS", ProbeCache()),
                  patch.object(self.coordinator, "reap", return_value=[]),
                  patch.object(self.coordinator, "resolve_completed_help"),
                  patch.object(self.coordinator, "renovate", return_value=False),
                  patch.object(self.coordinator, "observe_allowance"),
                  patch.object(self.coordinator, "disk_low", return_value=True),
                  patch.object(self.coordinator, "swap_high"),
                  patch.object(self.coordinator, "poll_action_workers"),
                  patch("house.study_copy_command.retire"),
                  patch.object(source_delivery, "enabled", return_value=True),
                  patch.object(source_delivery, "sweep_expired_reviews", side_effect=slow_sweep),
                  patch.object(source_delivery, "close_never_taken_reviews", return_value=False),
                  patch.object(source_delivery, "integration_inflight", return_value=False),
                  patch.object(source_delivery, "deferred_reviews", return_value={}),
                  patch("house.providers.review_queue_changed", return_value=True),
                  patch("house.providers.help_backoff_changed", return_value=True),
                  patch("house.staffing.review_slots", return_value=1),
                  patch.object(source_delivery, "close_pending_present_review", return_value=False)):
                self.coordinator.tick(start=True, poll=False)

        run_tick(1000)
        run_tick(4600)
        err_file = self.coordinator.private / "source-review-error.json"
        self.assertFalse(err_file.exists(), err_file.read_text() if err_file.exists() else "")
        [(event, report)] = self.reports()
        text = event["data"]["text"]
        self.assertIn("source_review", report["phases"])
        self.assertIn("source_review.discovery", report["phases"])
        sr = report["phases"]["source_review"]
        disc = report["phases"]["source_review.discovery"]
        self.assertEqual(2, sr["count"])
        self.assertEqual(0, sr["failed"])
        self.assertEqual(2, disc["count"])
        self.assertEqual(0, disc["failed"])
        for key in ("total_seconds", "max_seconds", "p50_seconds", "p95_seconds"):
            self.assertIn(key, disc)
            self.assertGreaterEqual(disc[key], 0.0)
        # Eligibility/decision delay (2 * 0.05s) stays in source_review, outside discovery.
        self.assertGreaterEqual(sr["total_seconds"] - disc["total_seconds"], 0.08)
        self.assertNotIn(run_id, text)
        self.assertNotIn("contribution.json", text)

    def test_published_window_isolates_discovery_from_mid_scan_light_mailbox_sweep(self):
        import time as real_time
        from house import review_discovery, source_delivery
        from house.review_probe_cache import ProbeCache

        total = review_discovery.PROGRESS_STRIDE + 4
        for idx in range(total):
            (self.coordinator.private / f"{idx:032x}").mkdir(parents=True, exist_ok=True)
        self.record.append("life", CONTROLLER, {"kind": "room", "room": "study", "name": "Study"})
        self.coordinator.running["b" * 32] = home.Running(
            process=None, run="b" * 32, last_activity=0.0, sizes=(0, 0), pgid=0,
        )

        sweep_intervals = []

        def slow_light_mailbox(*args, **kwargs):
            start = real_time.time()
            real_time.sleep(0.12)
            sweep_intervals.append((start, real_time.time()))

        def run_tick(at):
            self.clock.return_value = at
            self.coordinator.next_light_mailbox = 0.0
            with (patch.object(home, "_TERMINAL_RECEIPTS", ProbeCache()),
                  patch.object(self.coordinator, "reap", return_value=[]),
                  patch.object(self.coordinator, "resolve_completed_help"),
                  patch.object(self.coordinator, "renovate", return_value=False),
                  patch.object(self.coordinator, "observe_allowance"),
                  patch.object(self.coordinator, "disk_low", return_value=True),
                  patch.object(self.coordinator, "swap_high"),
                  patch.object(self.coordinator, "service_mailboxes"),
                  patch.object(self.coordinator, "poll_action_workers"),
                  patch.object(home.mailbox, "service", side_effect=slow_light_mailbox),
                  patch("house.study_copy_command.retire"),
                  patch.object(source_delivery, "enabled", return_value=True),
                  patch.object(source_delivery, "sweep_expired_reviews", return_value=False),
                  patch.object(source_delivery, "close_never_taken_reviews", return_value=False),
                  patch.object(source_delivery, "integration_inflight", return_value=False),
                  patch.object(source_delivery, "deferred_reviews", return_value={}),
                  patch("house.providers.review_queue_changed", return_value=True),
                  patch("house.providers.help_backoff_changed", return_value=True),
                  patch("house.staffing.review_slots", return_value=1),
                  patch.object(source_delivery, "close_pending_present_review", return_value=False)):
                self.coordinator._review_discovery().hint_full_scan()
                self.coordinator.tick(start=True, poll=False)

        run_tick(1000)
        run_tick(4600)
        [(event, report)] = self.reports()
        self.assertIn("service_mailboxes.light", report["phases"])
        self.assertIn("source_review.discovery", report["phases"])
        light = report["phases"]["service_mailboxes.light"]
        disc = report["phases"]["source_review.discovery"]
        self.assertGreaterEqual(light["total_seconds"], 0.20)
        self.assertEqual(2, disc["count"])
        self.assertEqual(0, disc["failed"])
        self.assertEqual(2, len(sweep_intervals))

        # The private trace is inclusive. The published window deducts the
        # enclosing light mailbox span from each discovery duration.
        trace_files = sorted(self.coordinator.private.glob("coordinator-phases-*.json"))
        self.assertEqual(2, len(trace_files))
        adjusted = []
        for trace_file, (start, end) in zip(trace_files, sweep_intervals):
            spans = json.loads(trace_file.read_text())["spans"]
            for span in spans:
                self.assertAlmostEqual(span["elapsed"], span["end"] - span["start"], places=6)
            [discovery] = [span for span in spans if span["phase"] == "source_review.discovery"]
            [sweep] = [span for span in spans if span["phase"] == "service_mailboxes.light"]
            self.assertLessEqual(discovery["wall_start"], sweep["wall_start"])
            self.assertLessEqual(sweep["wall_start"], start)
            self.assertLessEqual(end, sweep["wall_end"])
            self.assertLessEqual(sweep["wall_end"], discovery["wall_end"])
            adjusted.append(discovery["elapsed"] - sweep["elapsed"])

        self.assertEqual(round(sum(adjusted), 6), disc["total_seconds"])
        self.assertEqual(round(max(adjusted), 6), disc["max_seconds"])
        for key in ("p50_seconds", "p95_seconds"):
            self.assertGreaterEqual(disc[key], 0.0)
