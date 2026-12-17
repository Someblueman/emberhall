from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from house.integrate import FULL_REPEAT_NOTE
from scripts.verification_receipt_notice_scan import (
    COMPARISON_KINDS, NOTICE_KIND, PREFIX, scan, scan_with_review_costs, window_events,
)
from scripts.verification_review_cohorts import compare as compare_cohorts
from scripts.verification_review_cost import FILTERS, measure


def notice(sequence, result):
    return {"sequence": sequence, "op": "say",
            "data": {"text": PREFIX + json.dumps(result)}}


def checkout_notice(sequence, result, checkout):
    event = notice(sequence, dict(result, actor="reviewer"))
    event["actor"] = "reviewer"
    event["data"]["verification_test_checkout"] = checkout * 64
    return event


def review_event(sequence, run, kind, **data):
    return {"sequence": sequence, "op": "life", "actor": "watch-keeper",
            "data": dict(data, run=run, kind=kind)}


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

    def publication_window(self, *, repeat_note=FULL_REPEAT_NOTE):
        control = dict(self.full, run="control",
                       verification=dict(self.full["verification"], review_assignment="review-a"))
        repeat = dict(control, status="integrated",
                      verification=dict(control["verification"], digest="f" * 64,
                                        output_sha256="0" * 64, note=repeat_note))
        full = dict(self.full, verification=dict(self.full["verification"], review_assignment="review-b"))
        reuse = dict(self.reuse, status="integrated",
                     verification=dict(self.reuse["verification"], review_assignment="review-b"))
        return [
            review_event(1, "review-a", "run-start", mode="review", agent="codex", model="sol"),
            checkout_notice(2, control, "1"),
            checkout_notice(3, repeat, "2"),
            review_event(4, "review-a", "review-decided", target="control", outcome="approved"),
            review_event(5, "review-a", "run-finish", elapsed_seconds=100,
                         usage={"input_tokens": 1000, "output_tokens": 40}),
            review_event(6, "review-b", "run-start", mode="review", agent="codex", model="sol"),
            checkout_notice(7, full, "3"),
            notice(8, dict(reuse, status="reviewed")),
            checkout_notice(9, reuse, "4"),
            review_event(10, "review-b", "review-decided", target="trial", outcome="approved"),
            review_event(11, "review-b", "run-finish", elapsed_seconds=65, usage={"input_tokens": 870}),
        ]

    def test_combined_read_matches_separately_assembled_cohorts(self):
        events = self.publication_window()
        kinds = (NOTICE_KIND, *FILTERS)
        fetch = Mock(return_value={"through": 11, "latest": 11, "kinds": list(kinds), "events": events})
        report = scan_with_review_costs(
            window_events(0, 11, fetch, kinds), after=0, through=11, report_after=5)
        fetch.assert_called_once_with(0)

        cost_page = {"through": 11, "latest": 11, "has_more": False, "kinds": list(FILTERS),
                     "events": [event for event in events if event["op"] == "life"]}
        costs = measure(0, 11, lambda _: cost_page, include_contribution=True)
        expected = compare_cohorts([
            {"full": events[1], "publication": events[2]},
            {"full": events[6], "publication": events[8]},
        ], [costs])
        self.assertEqual(report["full_repeat_leads"], [])
        self.assertEqual(report["whole_review_comparison"], {
            "after_exclusive": 0, "through_inclusive": 11, "verified_publication_pairs": 2, **expected,
        })
        group, = expected["groups"]
        self.assertEqual(group["median_deltas_reuse_minus_full_repeat"],
                         {"elapsed_seconds": -35, "input_tokens": -130})

    def test_combined_read_keeps_fallback_leads_out_of_cost_comparison(self):
        events = self.publication_window(repeat_note="spot-check failed: run the full checks")
        report = scan_with_review_costs(events, after=0, through=11, report_after=0)
        self.assertEqual(report["full_repeat_leads"], [{
            "run": "control", "full_sequence": 2, "publication_sequence": 3,
        }])
        comparison = report["whole_review_comparison"]
        self.assertEqual(comparison["verified_publication_pairs"], 2)
        self.assertEqual(comparison["excluded"], {"full_repeat_not_requested": 1})
        group, = comparison["groups"]
        self.assertEqual(group["median_deltas_reuse_minus_full_repeat"], {})

    def test_combined_read_needs_a_trusted_publication_and_completed_cost(self):
        for missing in ("checkout", "finish"):
            with self.subTest(missing=missing):
                events = self.publication_window()
                if missing == "checkout":
                    del events[8]["data"]["verification_test_checkout"]
                else:
                    events.pop()
                report = scan_with_review_costs(events, after=0, through=11, report_after=0)
                comparison = report["whole_review_comparison"]
                group, = comparison["groups"]
                self.assertEqual(group["median_deltas_reuse_minus_full_repeat"], {})
                self.assertEqual(comparison["verified_publication_pairs"], 1 if missing == "checkout" else 2)
                self.assertEqual(comparison["excluded"], {} if missing == "checkout" else {"no_completed_decision": 1})

    def test_combined_read_identifies_admission_missing_from_cost_context(self):
        events = self.publication_window()
        report = scan_with_review_costs(events[6:], after=6, through=11, report_after=8)
        comparison = report["whole_review_comparison"]
        self.assertEqual(comparison["verified_publication_pairs"], 1)
        self.assertEqual(comparison["excluded"], {"missing_review_admission": 1})
        self.assertEqual(comparison["missing_review_admissions"], ["review-b"])

        report = scan_with_review_costs(events[5:], after=5, through=11, report_after=8)
        comparison = report["whole_review_comparison"]
        self.assertEqual(comparison["excluded"], {})
        self.assertEqual(comparison["missing_review_admissions"], [])
        group, = comparison["groups"]
        self.assertEqual(group["receipt_reuse"]["finished"], 1)
        self.assertEqual(group["receipt_reuse"]["tokens"]["input_tokens"]["median"], 870)

    def pending_control_window(self, *, repeat_note="full fallback"):
        full = dict(self.full, run="pending",
                    verification=dict(self.full["verification"], review_assignment="review-c"))
        return self.publication_window(repeat_note=repeat_note) + [
            review_event(12, "review-c", "run-start", mode="review", agent="codex", model="sol"),
            checkout_notice(13, full, "5"),
        ]

    def test_combined_read_identifies_a_matching_pending_control_in_the_same_pages(self):
        events = self.pending_control_window()
        events.append(review_event(14, "review-c", "review-expired"))
        fetch = Mock(return_value={"through": 14, "latest": 14, "kinds": list(COMPARISON_KINDS), "events": events})
        report = scan_with_review_costs(window_events(0, 13, fetch, COMPARISON_KINDS),
                                        after=0, through=13, report_after=11)
        fetch.assert_called_once_with(0)
        self.assertEqual(report["pending_full_repeat_leads"], [{
            "run": "pending", "full_sequence": 13, "review_run": "review-c", "review_start_sequence": 12,
            "route": "codex/sol", "test_scope": "house", "receipt_reuse_decision_sequences": [10],
        }])
        self.assertEqual(report["whole_review_comparison"]["groups"][0]["median_deltas_reuse_minus_full_repeat"], {})

    def test_pending_control_requires_checkout_route_scope_and_ordered_commands(self):
        plan = [["python3", "-m", "unittest", "tests.test_a"], ["python3", "-m", "unittest", "tests.test_b"]]
        self.full["test_commands"] = self.reuse["test_commands"] = plan
        for field, value in (("test_scope", "project"), ("test_commands", list(reversed(plan)))):
            with self.subTest(field=field):
                events = self.pending_control_window()
                result = json.loads(events[-1]["data"]["text"].removeprefix(PREFIX))
                events[-1] = checkout_notice(13, dict(result, **{field: value}), "5")
                report = scan_with_review_costs(events, after=0, through=13, report_after=0)
                self.assertEqual(report["pending_full_repeat_leads"], [])

        for field in ("checkout", "route"):
            with self.subTest(field=field):
                events = self.pending_control_window()
                if field == "checkout":
                    del events[-1]["data"]["verification_test_checkout"]
                else:
                    events[-2]["data"]["model"] = "another"
                report = scan_with_review_costs(events, after=0, through=13, report_after=0)
                self.assertEqual(report["pending_full_repeat_leads"], [])

    def test_pending_control_excludes_ended_reviews_and_cohorts_with_a_control(self):
        closing_events = (
            review_event(14, "review-c", "review-expired"),
            review_event(14, "review-c", "run-finish", elapsed_seconds=10, usage={}),
            review_event(14, "another-review", "review-decided", target="pending", outcome="approved"),
            checkout_notice(14, dict(self.reuse, run="pending", status="integrated", test_commands=[["other"]]), "6"),
        )
        for closing in closing_events:
            with self.subTest(closing=closing["op"], kind=closing["data"].get("kind")):
                report = scan_with_review_costs(self.pending_control_window() + [closing],
                                                after=0, through=14, report_after=0)
                self.assertEqual(report["pending_full_repeat_leads"], [])

        report = scan_with_review_costs(self.pending_control_window(repeat_note=FULL_REPEAT_NOTE),
                                        after=0, through=13, report_after=0)
        self.assertEqual(report["pending_full_repeat_leads"], [])

    def test_pending_control_requires_the_full_test_and_publication_in_one_assignment(self):
        events = [dict(event, sequence=event["sequence"] + 1) for event in self.pending_control_window()]
        initial = dict(self.full, verification=dict(self.full["verification"], review_assignment="earlier"))
        events[6] = checkout_notice(8, initial, "3")
        events.insert(0, review_event(1, "earlier", "run-start", mode="review", agent="codex", model="sol"))
        report = scan_with_review_costs(events, after=0, through=14, report_after=0)
        reuse_group = next(group for group in report["whole_review_comparison"]["groups"]
                           if group["receipt_reuse"]["finished"])
        self.assertFalse(reuse_group["initial_full_in_publication_review"])
        self.assertEqual(report["pending_full_repeat_leads"], [])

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
