import copy
import unittest

from scripts import mailbox_shared_process_window as fixture


class SharedWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.capture = fixture.run_fixture(2, 2, 10, "35ad0bb6", "HEAD")

    def amended_report(self, amend):
        trials = copy.deepcopy(self.capture["trials"])
        amend(trials[0])
        return fixture.summarize(self.capture["seed"], trials, 2, 10)

    def test_real_archives_match_under_shared_load(self):
        comparison = self.capture["comparison"]
        self.assertIsNotNone(comparison, self.capture["faults"])
        for side in comparison["sides"].values():
            self.assertEqual(side["completed_ticks"], 8)
            self.assertEqual(side["mailbox_identity_refusals"], 2)
            self.assertEqual(side["worker_identity_refusals"], 2)
            self.assertGreaterEqual(side["inline_wait_median_seconds"], 0)
            self.assertGreaterEqual(side["action_wait_median_seconds"], 0)

    def test_missing_reader_observations_suppress_outputs(self):
        def drop_worker(row):
            row["workers"][fixture.SUCCESS]["all_readers"] = None

        for amend in (drop_worker, lambda row: row.update(coordinator=None)):
            with self.subTest(amend=amend):
                report = self.amended_report(amend)
                self.assertIsNone(report["comparison"])
                self.assertIn("observation", report["faults"][0])

    def test_missing_worker_overlap_suppresses_outputs(self):
        def move_worker(row):
            row["workers"][fixture.SUCCESS]["executed"] = row["ticks"][1]["window"][1]

        report = self.amended_report(move_worker)
        self.assertIsNone(report["comparison"])
        self.assertIn("overlap", report["faults"][0])

    def test_missing_request_timing_suppresses_outputs(self):
        report = self.amended_report(lambda row: row["requests"]["during-2"].update(wait=None))
        self.assertIsNone(report["comparison"])
        self.assertIn("timing", report["faults"][0])

    def test_changed_pending_load_suppresses_outputs(self):
        report = self.amended_report(lambda row: row["ticks"][3]["pending"].append("extra request"))
        self.assertIsNone(report["comparison"])
        self.assertIn("workload", report["faults"][0])

    def test_unrelated_worker_refusal_suppresses_outputs(self):
        def replace_reason(row):
            row["workers"][fixture.REFUSAL]["error"] = "unrelated failure"

        report = self.amended_report(replace_reason)
        self.assertIsNone(report["comparison"])
        self.assertIn("identity refusal", report["faults"][0])
