"""Attempt-level lease ends over disposable journal-state projections."""

import unittest

from house.review_clock_attempts import attempt_ends


HOUR = 3600


def fixture_state():
    return {"at": 7 * HOUR, "sequence": 120, "tasks": {}, "life": {"requests": {}, "runs": {}}}


def assignment(state, request, seq, hour, **review):
    row = {"help_request": request, "started_sequence": seq, "started_at": hour * HOUR}
    if review:
        row["review"] = {"target": f"builder-{request}", **review}
    state["life"]["runs"][f"reviewer-{seq}"] = row


class ReviewClockAttemptsTests(unittest.TestCase):
    def test_counts_decided_expired_and_pending_attempts(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "mixed": {"review_run": "builder-mixed", "status": "pending"},
            "done": {"review_run": "builder-done", "status": "resolved", "resolved_at": 3 * HOUR},
            "gone": {"review_run": "builder-gone", "status": "pending"},
        }
        assignment(state, "mixed", 10, 1, target="builder-mixed", expired_at=2 * HOUR)
        assignment(state, "mixed", 20, 2, target="builder-mixed", deadline=10 * HOUR)
        assignment(state, "done", 30, 1, outcome="approved", target="builder-done", decided_at=3 * HOUR)
        assignment(state, "gone", 40, 1, target="builder-gone", expired_at=2 * HOUR)

        report = attempt_ends(state)
        self.assertEqual((report["total"], report["attempts"]), (3, 4))
        self.assertEqual((report["decided"], report["expired"], report["pending"]), (1, 2, 1))
        self.assertEqual(report["settled_attempts"], 3)

    def test_expired_attempt_is_visible_when_request_stays_pending(self):
        # A request stays pending after a leased attempt records an expiry on
        # reviewer exit; the attempt counter must still show the ended lease.
        state = fixture_state()
        state["life"]["requests"] = {"stopped": {"review_run": "builder-stopped", "status": "assigned"}}
        assignment(state, "stopped", 10, 1, target="builder-stopped", expired_at=2 * HOUR)
        assignment(state, "stopped", 50, 4, target="builder-stopped", deadline=10 * HOUR)

        report = attempt_ends(state)
        self.assertEqual(report["expired"], 1)
        self.assertEqual(report["pending"], 1)
        self.assertEqual(report["settled_attempts"], 1)
        rows = {row["request"]: row["attempts"] for row in report["window"]}
        self.assertEqual([a["outcome"] for a in rows["stopped"]], ["expired", "pending"])

    def test_overdue_and_double_end_are_named(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "late": {"review_run": "builder-late", "status": "assigned"},
            "both": {"review_run": "builder-both", "status": "resolved", "resolved_at": 3 * HOUR},
        }
        assignment(state, "late", 10, 1, target="builder-late", deadline=2 * HOUR)
        assignment(state, "both", 20, 1, outcome="approved", target="builder-both",
                   decided_at=3 * HOUR, expired_at=2 * HOUR)

        report = attempt_ends(state)
        self.assertEqual((report["overdue"], report["double_end"]), (1, 1))
        self.assertEqual(report["decided"], 0)

    def test_ordinary_help_and_after_sequence_are_excluded(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "ordinary": {"status": "assigned"},
            "first": {"review_run": "builder-first", "status": "assigned"},
            "second": {"review_run": "builder-second", "status": "assigned"},
        }
        assignment(state, "ordinary", 30, 2)
        assignment(state, "first", 10, 1, target="builder-first", expired_at=2 * HOUR)
        assignment(state, "second", 20, 2, target="builder-second", deadline=10 * HOUR)

        report = attempt_ends(state, after_sequence=15)
        self.assertEqual([row["request"] for row in report["window"]], ["second"])
        self.assertEqual(report["attempts"], 1)
        self.assertEqual(report["pending"], 1)


if __name__ == "__main__":
    unittest.main()
