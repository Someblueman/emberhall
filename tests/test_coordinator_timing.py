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
