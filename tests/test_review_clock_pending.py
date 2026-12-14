"""Pending review list from disposable journal-state projections."""

import unittest

from scripts.review_clock_pending import measure_pending

HOUR = 3600


def fixture_state():
    return {"at": 7 * HOUR, "sequence": 120, "tasks": {}, "life": {"requests": {}, "runs": {}}}


def assignment(state, request, seq, hour, **review):
    row = {"help_request": request, "started_sequence": seq, "started_at": hour * HOUR}
    if review:
        row["review"] = {"target": f"builder-{request}", **review}
    state["life"]["runs"][f"reviewer-{seq}"] = row


class ReviewClockPendingTests(unittest.TestCase):
    def test_empty_state_has_no_pending(self):
        state = fixture_state()
        result = measure_pending(state)
        self.assertEqual(result["total"], 0)
        self.assertEqual(result["pending"], 0)
        self.assertEqual(result["pending_rows"], [])

    def test_only_pending_sorted_by_wait(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "old-pending": {"review_run": "builder-old", "status": "assigned"},
            "new-pending": {"review_run": "builder-new", "status": "assigned"},
            "decided": {"review_run": "builder-done", "status": "resolved", "resolved_at": 3 * HOUR},
            "expired": {"review_run": "builder-expired", "status": "expired", "expired_at": 5 * HOUR},
        }
        assignment(state, "old-pending", 10, 1)
        assignment(state, "new-pending", 20, 5)
        assignment(state, "decided", 30, 2, outcome="approved", decided_at=3 * HOUR)
        assignment(state, "expired", 40, 2, deadline=3 * HOUR, expired_at=5 * HOUR)

        result = measure_pending(state)
        self.assertEqual(result["total"], 4)
        self.assertEqual(result["pending"], 2)
        self.assertEqual([row["request"] for row in result["pending_rows"]],
                         ["old-pending", "new-pending"])
        self.assertEqual(result["pending_rows"][0]["wait_hours"], 6.0)
        self.assertEqual(result["pending_rows"][1]["wait_hours"], 2.0)

    def test_reassignment_keeps_first_wait(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "reassigned": {"review_run": "builder-reassigned", "status": "pending"},
        }
        assignment(state, "reassigned", 20, 2, expired_at=3 * HOUR)
        assignment(state, "reassigned", 80, 5, expired_at=6 * HOUR)

        result = measure_pending(state)
        self.assertEqual(result["pending"], 1)
        self.assertEqual(result["pending_rows"][0]["wait_hours"], 5.0)
        self.assertEqual(result["pending_rows"][0]["assignment_sequences"], [20, 80])

    def test_after_sequence_filters_window(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "early": {"review_run": "builder-early", "status": "assigned"},
            "late": {"review_run": "builder-late", "status": "assigned"},
        }
        assignment(state, "early", 10, 1)
        assignment(state, "late", 50, 3)

        result = measure_pending(state, after_sequence=10)
        self.assertEqual([row["request"] for row in result["pending_rows"]], ["late"])


if __name__ == "__main__":
    unittest.main()
