import unittest

from house.review_clock_status import check_exactly_one


class ReviewClockSameTimeDecisionsTests(unittest.TestCase):
    def test_distinct_assignments_with_equal_decision_times_are_counted(self):
        state = {
            "at": 40,
            "sequence": 50,
            "life": {
                "requests": {
                    "duplicate": {"review_run": "builder-a", "status": "resolved", "resolved_at": 30},
                    "paired": {"review_run": "builder-b", "status": "resolved", "resolved_at": 30},
                },
                "runs": {
                    "review-a": {"help_request": "duplicate", "started_sequence": 10,
                                 "review": {"outcome": "approved", "decided_at": 30}},
                    "review-b": {"help_request": "duplicate", "started_sequence": 20,
                                 "review": {"outcome": "rejected", "decided_at": 30}},
                    "review-c": {"help_request": "paired", "started_sequence": 21,
                                 "review": {"outcome": "approved", "decided_at": 30}},
                },
            },
        }

        audit = check_exactly_one(state)

        self.assertFalse(audit["ok"])
        self.assertEqual(audit["settled_once"], 1)
        self.assertEqual([(item["request"], item["kind"]) for item in audit["violations"]],
                         [("duplicate", "double_decision")])
