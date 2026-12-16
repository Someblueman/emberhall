from copy import deepcopy
import json
import unittest

from scripts.verification_receipt_notice_scan import NOTICE_KIND, PREFIX, scan, window_events


def notice(sequence, result):
    return {"sequence": sequence, "op": "say",
            "data": {"text": PREFIX + json.dumps(result)}}


def checkout_notice(sequence, result, checkout):
    event = notice(sequence, dict(result, actor="reviewer"))
    event["actor"] = "reviewer"
    event["data"]["verification_test_checkout"] = checkout * 64
    return event


class VerificationNoticeScanTests(unittest.TestCase):
    def setUp(self):
        self.full = {
            "run": "trial", "base": "a" * 40, "contribution": "b" * 40,
            "status": "reviewed", "test_exit": 0, "test_scope": "house",
            "test_commands": [["python3", "-m", "unittest"]],
            "verification": {
                "mode": "full", "candidate_tree": "c" * 40, "digest": "d" * 64,
                "output_sha256": "e" * 64, "full_seconds": 12,
            },
        }
        self.reuse = deepcopy(self.full)
        self.reuse["verification"].update(mode="reuse", spot_check=["true"], spot_seconds=1)

    def test_pair_requires_matching_binding_and_prior_full_review(self):
        mismatch = dict(self.reuse, test_commands=[["other"]])
        report = scan([notice(1, self.reuse), notice(2, self.full), notice(3, mismatch),
                       notice(4, self.full), notice(5, self.reuse), notice(6, self.reuse)])

        self.assertEqual(report["leads"], [{"run": "trial", "full_sequence": 2, "reuse_sequence": 5}])
        self.assertEqual(report["full_notices"], 1)
        self.assertIn("trusted worker records", report["evidence"])

    def test_full_repeat_requires_matching_binding_and_distinct_checkouts(self):
        publication = deepcopy(self.full)
        publication["status"] = "integrated"
        publication["verification"].update(digest="f" * 64, output_sha256="0" * 64)
        mismatch = dict(publication, test_commands=[["other"]])
        events = [
            checkout_notice(1, self.full, "1"),
            checkout_notice(2, publication, "1"),
            checkout_notice(3, mismatch, "2"),
            notice(4, publication),
            checkout_notice(5, publication, "2"),
            checkout_notice(6, publication, "2"),
        ]
        expected = [{"run": "trial", "full_sequence": 1, "publication_sequence": 5}]

        self.assertEqual(scan(events, report_after=4)["full_repeat_leads"], expected)
        self.assertEqual(scan(events[:4])["full_repeat_leads"], [])
        self.assertEqual(scan(events, report_after=5)["full_repeat_leads"], [])

    def test_empty_filtered_page_advances_and_upper_bound_excludes_later_match(self):
        pages = {
            1: {"through": 2, "latest": 5, "kinds": [NOTICE_KIND], "events": []},
            2: {"through": 5, "latest": 5, "kinds": [NOTICE_KIND],
                "events": [notice(3, self.full), notice(5, self.reuse)]},
        }
        report = scan(window_events(1, 4, pages.__getitem__))
        self.assertEqual(report["full_notices"], 1)
        self.assertEqual(report["leads"], [])

    def test_mismatched_reuse_leaves_pending_lead_at_window_boundary(self):
        mismatch = dict(self.reuse, test_commands=[["other"]])
        pages = {
            99: {"through": 101, "latest": 102, "kinds": [NOTICE_KIND],
                 "events": [notice(100, self.full), notice(101, mismatch)]},
            101: {"through": 102, "latest": 102, "kinds": [NOTICE_KIND],
                  "events": [notice(102, self.reuse)]},
        }
        early = scan(window_events(99, 101, pages.__getitem__))
        self.assertEqual(early["leads"], [])
        self.assertEqual(early["pending_review_leads"], [{"run": "trial", "full_sequence": 100}])

        later = scan(window_events(99, 102, pages.__getitem__))
        self.assertEqual(later["pending_review_leads"], [])
        self.assertEqual(later["leads"], [
            {"run": "trial", "full_sequence": 100, "reuse_sequence": 102},
        ])

        split = scan(window_events(99, 102, pages.__getitem__), report_after=101)
        self.assertEqual(split["leads"], later["leads"])
        self.assertEqual(split["full_notices"], 0)
        self.assertEqual(split["full_check_reasons"], [])
        self.assertEqual(split["reuse_notices"], 1)
        self.assertEqual(split["pending_review_leads"], [])

    def test_context_tracks_pending_but_does_not_report_historical_activity(self):
        unsealed = dict(self.full, run="unsealed")
        del unsealed["verification"]
        pending = dict(self.full, run="pending")
        report = scan([
            notice(1, self.full), notice(2, self.reuse), notice(3, unsealed), notice(4, pending),
            notice(5, self.full), notice(6, self.reuse), notice(7, unsealed),
        ], report_after=4)

        self.assertEqual(report["full_notices"], 0)
        self.assertEqual(report["reuse_notices"], 0)
        self.assertEqual(report["unsealed_passing_notices"], {"count": 0, "first_sequence": None})
        self.assertEqual(report["leads"], [])
        self.assertEqual(report["pending_review_leads"], [{"run": "pending", "full_sequence": 4}])

    def test_reasons_count_distinct_full_notices_with_first_sequence(self):
        fallback = deepcopy(self.full)
        fallback["verification"]["note"] = "saved verification receipt is missing or unreadable"
        published = dict(fallback, status="integrated")
        report = scan([notice(1, self.full), notice(2, fallback), notice(3, fallback),
                       notice(4, published), notice(5, self.reuse)])

        self.assertEqual(report["full_check_reasons"], [
            {"reason": None, "count": 1, "first_sequence": 1},
            {"reason": fallback["verification"]["note"], "count": 2, "first_sequence": 2},
        ])
        self.assertEqual(report["full_notices"], 3)
        self.assertEqual(report["reuse_notices"], 1)

    def test_incomplete_page_fails_instead_of_reporting_no_pairs(self):
        page = {"through": 2, "latest": 2, "kinds": [NOTICE_KIND], "events": []}
        with self.assertRaisesRegex(ValueError, "does not cover"):
            scan(window_events(1, 3, lambda _: page))

    def test_unsealed_passing_notices_are_visible_without_becoming_leads(self):
        unsealed = dict(self.full)
        del unsealed["verification"]
        report = scan([
            notice(1, dict(unsealed, test_commands=[])),
            notice(2, dict(unsealed, status="tests-failed", test_exit=1)),
            notice(3, unsealed),
            notice(4, unsealed),
            notice(5, dict(unsealed, status="integrated")),
        ])
        self.assertEqual(report["unsealed_passing_notices"], {"count": 2, "first_sequence": 3})
        self.assertEqual(report["full_notices"], 0)
        self.assertEqual(report["pending_review_leads"], [])
        self.assertEqual(report["leads"], [])

    def test_pending_leads_track_latest_distinct_notices_in_the_window(self):
        rejected = {"run": "rejected", "status": "rejected"}
        pending = dict(self.full, run="pending")
        renewed = dict(pending, verification=dict(pending["verification"], full_seconds=10))
        report = scan([
            notice(1, pending),
            notice(2, dict(self.full, run="rejected")),
            notice(3, rejected),
            notice(4, dict(self.full, run="rejected")),
            notice(5, self.full),
            notice(6, dict(self.reuse, status="integrated")),
            notice(7, dict(self.full, run="direct", status="integrated")),
            notice(8, renewed),
            notice(9, dict(self.full, run="failed", test_exit=1)),
        ])

        self.assertEqual(report["pending_review_leads"], [{"run": "pending", "full_sequence": 8}])
        self.assertEqual(report["leads"], [{"run": "trial", "full_sequence": 5, "reuse_sequence": 6}])
