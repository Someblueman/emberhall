"""Exercise retained and fresh invocations of the real disposable worker."""
import unittest

from scripts.mailbox_retained_worker_trial import REFUSAL, run_trial


class RetainedWorkerTrialTests(unittest.TestCase):
    def test_retained_worker_catches_up_and_rechecks_authority(self):
        report = run_trial(events=0)
        self.assertIs(report["fixture_only"], True)
        self.assertTrue(all(report["checks"].values()), report["checks"])
        initial = report["initial_events"]
        retained, fresh = report["retained"], report["fresh"]
        self.assertEqual([initial, 0, 1, 1], [job["independent_applies"] for job in retained])
        self.assertEqual([initial, initial, initial + 1, initial + 2],
                         [job["independent_applies"] for job in fresh])
        self.assertEqual([job["reply_sha256"] for job in fresh],
                         [job["reply_sha256"] for job in retained])
        self.assertEqual(REFUSAL, retained[-1]["reply_error"])
