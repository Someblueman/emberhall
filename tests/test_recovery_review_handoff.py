import unittest

from scripts.recovery_review_handoff import PREFIX, TIMELINE_KINDS, measure, timeline


def event(sequence, at, kind, **data):
    return {"sequence": sequence, "at": at, "op": "life", "actor": "watch-keeper",
            "data": {"kind": kind, **data}}


def page(through, *events, has_more=False):
    return {"through": through, "has_more": has_more,
            "kinds": sorted(TIMELINE_KINDS), "events": list(events)}


class RecoveryReviewHandoffTests(unittest.TestCase):
    def setUp(self):
        self.start = event(1, 90, "run-start", run="copy", resident="author")
        self.finish = event(2, 100, "run-finish", run="copy")
        self.help = event(3, 107, "help", review_run="copy", request="request",
                          reason=PREFIX + "105.0. Review the copy.")
        self.decision = event(6, 116, "review-decided", run="review", target="copy",
                              reviewer="reader", outcome="approved")

    def test_exact_run_timeline_spanning_pages(self):
        unrelated = event(5, 112, "review-decided", run="other-review", target="other",
                          reviewer="reader", outcome="approved")
        result = timeline([page(4, self.start, self.finish, self.help, has_more=True),
                           page(8, unrelated, self.decision)])
        row, = result["marked_review_requests"]
        self.assertEqual(result["through"], 8)
        self.assertFalse(result["has_more"])
        self.assertEqual(row["delay_seconds"], 2)
        self.assertEqual(row["finish"], {"sequence": 2, "stopped_at": 100,
                                        "stop_to_publication_seconds": 5})
        self.assertEqual(row["decision"], {"sequence": 6, "decided_at": 116,
                                          "publication_to_decision_seconds": 11,
                                          "review_run": "review", "reviewer": "reader",
                                          "outcome": "approved"})

    def test_pending_and_self_decisions_never_supply_timing(self):
        pending = timeline([page(3, self.start, self.finish, self.help, has_more=True)])
        self.assertTrue(pending["has_more"])
        row, = pending["marked_review_requests"]
        self.assertEqual(row["decision"], {"issue": "decision after request not observed"})
        self.decision["data"]["reviewer"] = "author"
        row, = timeline([page(6, self.start, self.finish, self.help,
                              self.decision)])["marked_review_requests"]
        self.assertEqual(row["decision"]["issue"], "independent reviewer not established")
        self.assertNotIn("publication_to_decision_seconds", row["decision"])

    def test_missing_and_inconsistent_times_stay_visible(self):
        self.decision["at"] = 106
        row, = timeline([page(6, self.start, self.help, self.decision)])["marked_review_requests"]
        self.assertEqual(row["finish"], {"issue": "contribution finish not observed"})
        self.assertEqual(row["decision"]["issue"], "decision does not follow request")
        self.finish["at"] = 106
        row, = timeline([page(6, self.start, self.finish, self.help)])["marked_review_requests"]
        self.assertEqual(row["finish"]["issue"], "finish does not precede recovery")
        self.assertNotIn("stop_to_publication_seconds", row["finish"])

    def test_help_only_mode_and_invalid_continuation(self):
        ordinary = event(4, 109, "help", review_run="other", request="other-request", reason="Review")
        saved = page(4, self.help, ordinary)
        saved["kinds"] = ["life:help"]
        self.assertEqual(measure(saved), {
            "through": 4, "has_more": False, "unmarked_review_requests": 1,
            "marked_review_requests": [{"sequence": 3, "review_run": "copy", "request": "request",
                                        "published_at": 105.0, "requested_at": 107,
                                        "delay_seconds": 2.0, "issue": None}],
        })
        with self.assertRaisesRegex(ValueError, "must include"):
            timeline([saved])
        with self.assertRaisesRegex(ValueError, "events must be ordered"):
            timeline([page(4, self.help, has_more=True), page(6, self.help, self.decision)])
