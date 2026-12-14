import json
import unittest
from unittest.mock import Mock

from house.life import CONTROLLER
from scripts.review_queue_closure_audit import audit


def life(kind, at, **data):
    return {"op": "life", "actor": CONTROLLER, "at": at, "data": {"kind": kind, **data}}


def terminal(at, mode="stale", target="source", actor=CONTROLLER):
    return {"op": "say", "actor": actor, "at": at, "id": f"source-review-{mode}-{target}",
            "data": {"text": "house-integration-v1 " + json.dumps({"run": target, "status": "rejected"})}}


class ReviewQueueClosureAuditTests(unittest.TestCase):
    def record(self, *events):
        record = Mock()
        record.read.return_value = ({
            "sequence": len(events),
            "life": {
                "requests": {"review-help": {"review_run": "source", "status": "resolved"},
                             "duplicate": {"review_run": "source", "status": "resolved"},
                             "ordinary": {"status": "resolved"}},
                "runs": {"reviewer": {"review": {"target": "source", "deadline": 20}},
                         "task-reviewer": {"review": {"target": "other", "deadline": 25}},
                         "legacy": {}},
            },
            "tasks": {"legacy-task": {"status": "done", "review_run": "source"}},
        }, events, "verified-head")
        return record

    def test_carried_assignment_and_distinct_closure_events(self):
        record = self.record(
            life("run-start", 10, run="reviewer", help_request="review-help"),
            life("help-resolved", 11, request="duplicate"),
            life("help-resolved", 12, request="review-help"),
            terminal(13),
            life("run-finish", 14, run="reviewer"),
        )
        self.assertEqual(audit(record, 2, 5), {
            "journal_head": "verified-head", "window": [2, 5], "review_assignments_observed": 1,
            "closure_events_observed": 3, "assigned_reviews_closed_early": 1,
            "violation_sequences": [3, 4],
        })
        record.read.assert_called_once_with()

    def test_same_time_decision_is_ordered_by_sequence(self):
        record = self.record(
            life("run-start", 9, run="reviewer", help_request="review-help"),
            life("run-start", 10, run="task-reviewer"),
            terminal(11, "present"),
            life("review-decided", 11, run="reviewer", target="source"),
            terminal(11, "present"),
            terminal(11, "present", target="other"),
        )
        result = audit(record, 1, 6)
        self.assertEqual(result["assigned_reviews_closed_early"], 2)
        self.assertEqual(result["violation_sequences"], [3, 6])

    def test_stopped_review_and_exact_deadline_are_eligible_for_cleanup(self):
        record = self.record(
            life("run-start", 10, run="reviewer", help_request="review-help"),
            life("run-start", 11, run="task-reviewer"),
            life("run-finish", 12, run="task-reviewer"),
            terminal(13, target="other"),
            terminal(14, actor="resident"),
            life("help-resolved", 14, request="ordinary"),
            terminal(20, "present"),
            life("review-expired", 20, run="reviewer"),
        )
        result = audit(record, 1, 8)
        self.assertEqual(result["closure_events_observed"], 3)
        self.assertEqual(result["assigned_reviews_closed_early"], 0)

    def test_early_expiry_and_legacy_task_assignment(self):
        record = self.record(
            life("run-start", 10, run="reviewer", help_request="review-help"),
            life("review-expired", 19, run="reviewer"),
            life("run-start", 20, run="legacy", task="legacy-task"),
            terminal(30),
        )
        result = audit(record, 1, 4)
        self.assertEqual(result["assigned_reviews_closed_early"], 2)
        self.assertEqual(result["violation_sequences"], [2, 4])

    def test_incomplete_window_and_mismatched_terminal_notice_refuse_zero(self):
        event = terminal(10)
        event["data"]["text"] = 'house-integration-v1 {"run":"wrong","status":"rejected"}'
        record = self.record(event)
        with self.assertRaisesRegex(ValueError, "does not cover"):
            audit(record, 1, 2)
        with self.assertRaisesRegex(ValueError, "invalid automatic review closure"):
            audit(record, 1, 1)


if __name__ == "__main__":
    unittest.main()
