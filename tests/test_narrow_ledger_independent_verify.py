"""Focused tests for the independent Narrow Ledger verifier."""

from __future__ import annotations

import unittest

from scripts import narrow_ledger_independent_verify as verify
from scripts import narrow_ledger_trial as trial


def _real_check_dict(*, events=(1, 38), peak=152_106, cold_final=460_509,
                     replayed=True):
    return {
        "hot_budget_bytes": trial.HOT_BUDGET,
        "original": {"events": events[0], "after": {"hot": 340, "cold": 1_585}},
        "final": {"events": events[1]},
        "rounds": [
            {"round": number, "peak_hot_after_write": peak,
             "after": {"hot": 340, "cold": cold}}
            for number, cold in ((1, 154_870), (2, 307_715), (3, cold_final))
        ],
        "cold_request_retry": {"replayed": replayed},
    }


class CheckTrialResultTests(unittest.TestCase):
    def test_counts_and_budget_derived_from_constants(self):
        original, final = verify._expected_trial_counts()
        self.assertEqual(original, 1)
        self.assertEqual(final, 1 + 1 + trial.ROUNDS * trial.EVENTS_PER_ROUND)
        self.assertEqual(verify.check_trial_result(_real_check_dict()), [])

    def test_wrong_event_count_fails(self):
        failures = verify.check_trial_result(_real_check_dict(events=(1, 37)))
        self.assertTrue(any("final cut" in failure for failure in failures))

    def test_peak_above_budget_fails(self):
        failures = verify.check_trial_result(
            _real_check_dict(peak=trial.HOT_BUDGET + 1))
        self.assertTrue(any("above the hot budget" in failure for failure in failures))

    def test_missing_replay_fails(self):
        failures = verify.check_trial_result(_real_check_dict(replayed=False))
        self.assertTrue(any("replay" in failure for failure in failures))


class EndToEndTests(unittest.TestCase):
    def test_verifier_passes_on_clean_fixture(self):
        verdict = verify.verify()
        self.assertEqual(verdict["failures"], [])
        self.assertTrue(verdict["ok"])
        self.assertEqual(verdict["trial"]["original_events"], 1)
        self.assertEqual(verdict["trial"]["final_events"], 38)
        self.assertLessEqual(verdict["trial"]["peak_hot_bytes"],
                             trial.HOT_BUDGET)
        self.assertEqual(verdict["growth"]["events"],
                         1 + 1 + verify.GROWTH_ROUNDS * verify.GROWTH_EVENTS_PER_ROUND)


if __name__ == "__main__":
    unittest.main()
