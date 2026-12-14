"""Exercise both cohort inputs through the Review Clock comparison command."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from house.review_clock_status import measure
from tests.test_review_clock_measure import HOUR, assignment, fixture_state


LIVE_CUTOFF = 121956
BEFORE_CUTOFF = 118381
FROZEN_FINISH = {
    "sequence": 122760,
    "event": {
        "op": "finish",
        "data": {
            "task": "review-clock-before-first-assignment",
            "result": ("At journal cutoff 118381, all 30 source-review requests have verified first "
                       "assignments. 20 had no decision (66.67%), the 10 terminal receipts had a "
                       "median of 0.5739 hours from assignment, and total builder wait was "
                       "80.326 hours."),
        },
    },
}


def cohort_state(first_sequence, horizon, *, total=30, expired=0):
    state = fixture_state()
    state.update(sequence=horizon, at=3 * HOUR)
    for index in range(total):
        key = f"request-{index}"
        request = {"review_run": f"builder-{key}"}
        state["life"]["requests"][key] = request
        sequence = first_sequence + index
        if index < expired:
            request.update(status="expired", expired_at=2 * HOUR)
            assignment(state, key, sequence, 1)
        else:
            request.update(status="resolved", resolved_at=2 * HOUR)
            assignment(state, key, sequence, 1, decided_at=2 * HOUR)
    return state


class ReviewClockCompareTests(unittest.TestCase):
    def compare(self, before, after):
        with tempfile.TemporaryDirectory() as directory:
            before_path = Path(directory) / "before.json"
            after_path = Path(directory) / "after.json"
            before_path.write_text(json.dumps(before), encoding="utf-8")
            after_path.write_text(json.dumps(after), encoding="utf-8")
            process = subprocess.run(
                [sys.executable, "-m", "house.review_clock_compare", str(before_path),
                 str(after_path), "--after-sequence", str(LIVE_CUTOFF)],
                check=True, capture_output=True, text=True, timeout=10,
            )
        return json.loads(process.stdout)

    def test_cutoff_preserves_identical_frozen_cohort(self):
        before = cohort_state(BEFORE_CUTOFF - 30, BEFORE_CUTOFF)
        after = cohort_state(LIVE_CUTOFF + 1, LIVE_CUTOFF + 31)
        result = self.compare(before, after)
        self.assertEqual(result["before"]["total"], 30)
        self.assertEqual(result["after"]["total"], 30)
        self.assertTrue(result["gate_ready"])
        self.assertTrue(all(value == 0 for value in result["delta"].values()))

    def test_cutoff_excludes_old_assignments_from_partial_live_cohort(self):
        before = cohort_state(BEFORE_CUTOFF - 30, BEFORE_CUTOFF)
        after = cohort_state(LIVE_CUTOFF, LIVE_CUTOFF + 30)
        result = self.compare(before, after)
        self.assertEqual(result["before"]["total"], 30)
        self.assertEqual(result["after"]["total"], 29)
        self.assertFalse(result["gate_ready"])

    def test_preserves_measurement_in_original_finish_format(self):
        after = cohort_state(LIVE_CUTOFF + 1, LIVE_CUTOFF + 31)
        result = self.compare(FROZEN_FINISH, after)
        self.assertTrue(result["gate_ready"])
        self.assertEqual(result["before"], {
            "as_of_sequence": BEFORE_CUTOFF,
            "total": 30,
            "decided": 10,
            "share_without_decision": 0.6667,
            "median_hours_to_decision": 0.5739,
            "builder_wait_hours": 80.326,
        })
        self.assertEqual(result["delta"]["total"], 0)

    def test_accepts_saved_live_measurement_with_recorded_expiries(self):
        before = cohort_state(BEFORE_CUTOFF - 30, BEFORE_CUTOFF)
        after = measure(cohort_state(LIVE_CUTOFF + 1, LIVE_CUTOFF + 31, expired=20),
                        after_sequence=LIVE_CUTOFF)
        del after["window"]
        after["journal_head"] = "disposable"
        result = self.compare(before, after)
        self.assertTrue(result["gate_ready"])
        self.assertEqual(result["settled"], 30)
        self.assertEqual(result["after"]["expired"], 20)

    def test_gate_rejects_closed_request_without_decision_or_expiry(self):
        before = cohort_state(BEFORE_CUTOFF - 30, BEFORE_CUTOFF)
        after = cohort_state(LIVE_CUTOFF + 1, LIVE_CUTOFF + 31)
        del after["life"]["runs"][f"reviewer-{LIVE_CUTOFF + 1}"]["review"]
        result = self.compare(before, after)
        self.assertFalse(result["gate_ready"])
        self.assertEqual(result["settled"], 29)
        self.assertEqual(result["after"]["closed_without_decision"], 1)
