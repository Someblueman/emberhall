from dataclasses import replace
from pathlib import Path
import unittest
from unittest.mock import Mock

from scripts.mailbox_installed_capture import Capture, Process, ReceiptTiming, ReviewPhases
from scripts.review_queue_live_comparison import compare
from scripts.review_queue_pickup_runtime import bind_pickup_runtime
from tests.test_review_queue_live_comparison import arm


class ReviewQueuePickupRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.baseline = arm(1, 1)
        self.candidate = arm(101, 0.2)
        capture, samples, summary = self.candidate
        self.export = {
            "window": summary["window"], "verified_through": 200,
            "verified_head": "1" * 40, "pickup": capture["pickup"], "pickup_complete": True,
        }
        self.runs = {
            run: {"started_at": 110, "elapsed_seconds": 50, "ended_at": 165, "ended_sequence": 150}
            for run in samples
        }
        self.record = Mock()
        # The export still belongs to this journal after it has grown.
        self.record._verified_state.return_value = (
            {"life": {"runs": self.runs}}, ["0" * 40] * 199 + ["1" * 40, "2" * 40], "2" * 40,
        )
        runtime = capture["runtime_sha256"]
        process = Process(123, 100, runtime, Path("/fixture"))
        self.chunk = Capture(process, (), (), None, runtime, "executing-archive", True,
                             ReceiptTiming(0, 0, (), (), ()),
                             review_phases=(ReviewPhases(25, 170, 1, 1, 12),))

    def bind(self, *chunks):
        return bind_pickup_runtime(self.record, self.candidate, self.export, chunks)

    def test_preserves_pass_for_runs_covered_by_the_same_process(self):
        earlier = replace(self.chunk, review_phases=(ReviewPhases(24, 140, 1, 1, 12),))
        candidate = self.bind(earlier, self.chunk)
        witness = candidate[0]["pickup_runtime"]
        self.assertTrue(witness["complete"])
        self.assertEqual(170, witness["last_observed_at"])
        self.assertEqual({}, witness["outside_process"])
        self.assertEqual("pass", compare(self.baseline, candidate)["verdict"])

    def test_restart_crossover_cannot_produce_an_eighty_percent_pass(self):
        self.runs["run-00"]["started_at"] = 99
        self.runs["run-01"]["elapsed_seconds"] = 61
        self.assertEqual("pass", compare(self.baseline, self.candidate)["verdict"])

        candidate = self.bind(self.chunk)
        self.assertFalse(candidate[0]["complete"])
        self.assertEqual({
            "run-00": "run began before coordinator start",
            "run-01": "run extends beyond last coordinator observation",
        }, candidate[0]["pickup_runtime"]["outside_process"])
        self.assertEqual(20, len(candidate[0]["pickup"]))
        self.assertEqual("indeterminate", compare(self.baseline, candidate)["verdict"])

        self.candidate[0]["safety"]["assigned_reviews_closed_early"] = 1
        self.assertEqual("fail", compare(self.baseline, self.bind(self.chunk))["verdict"])

    def test_unknown_coverage_and_an_existing_gap_stay_incomplete(self):
        self.assertFalse(self.bind()[0]["complete"])
        self.export["pickup_complete"] = False
        self.assertFalse(self.bind(self.chunk)[0]["complete"])
        self.export["pickup_complete"] = True
        self.candidate[0]["complete"] = False
        bound = self.bind(self.chunk)[0]
        self.assertTrue(bound["pickup_runtime"]["complete"])
        self.assertFalse(bound["complete"])

    def test_rejects_incorrect_prefix_cohort_and_witness(self):
        with self.assertRaisesRegex(ValueError, "journal prefix"):
            bind_pickup_runtime(self.record, self.candidate,
                                {**self.export, "verified_head": "2" * 40}, (self.chunk,))
        with self.assertRaisesRegex(ValueError, "comparison cohort"):
            bind_pickup_runtime(self.record, self.candidate, {**self.export, "pickup": {}}, (self.chunk,))
        restarted = replace(self.chunk, process=replace(self.chunk.process, started_at=101))
        with self.assertRaisesRegex(ValueError, "coordinator instance changed"):
            self.bind(self.chunk, restarted)
        with self.assertRaisesRegex(ValueError, "executing archive"):
            self.bind(replace(self.chunk, runtime_binding="configured-runtime"))
        reversed_clock = replace(self.chunk, review_phases=(ReviewPhases(26, 169, 1, 1, 12),))
        with self.assertRaisesRegex(ValueError, "observation clock"):
            self.bind(self.chunk, reversed_clock)
