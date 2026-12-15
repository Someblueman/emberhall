import unittest

from scripts.verification_review_compare import compare


def row(start, *, route="codex/sol", outcome="approved", seconds=120,
        usage=None):
    return {
        "start": start, "decision": start + 1, "finish": start + 2,
        "route": route, "decision_outcome": outcome,
        "elapsed_seconds": seconds, "usage": {} if usage is None else usage,
    }


def report(low, high, *rows):
    return {
        "after_exclusive": low, "through_inclusive": high,
        "all": {"admitted": len(rows)}, "runs": rows,
    }


class VerificationReviewCompareTests(unittest.TestCase):
    def test_matches_route_and_outcome_without_filling_missing_usage(self):
        before = report(0, 15, row(1, usage={"input_tokens": 100, "output_tokens": 60}),
                        row(4, outcome="rejected"), row(7) | {"finish": None})
        after = report(16, 30, row(17, seconds=60, usage={"input_tokens": 80}),
                       row(20, route="codex/terra"))
        result = compare(before, after, 16)
        self.assertEqual(result["excluded_unfinished_or_undecided"], {"before": 1, "after": 0})
        self.assertEqual([group["median_deltas"] for group in result["groups"]], [
            {"elapsed_minutes": -1, "input_tokens": -20}, {}, {},
        ])

    def test_matches_a_contribution_and_keeps_unrelated_costs_unpaired(self):
        before = report(0, 15, row(1) | {"contribution": "a"}, row(4) | {"contribution": "b"})
        after = report(16, 30, row(17, seconds=60) | {"contribution": "b"},
                       row(20, seconds=30) | {"contribution": "c"})
        result = compare(before | {"includes_contribution": True},
                         after | {"includes_contribution": True}, 16, by_contribution=True)

        groups = {group["contribution"]: group for group in result["groups"]}
        self.assertEqual(groups["a"]["median_deltas"], {})
        self.assertEqual(groups["b"]["median_deltas"], {"elapsed_minutes": -1})
        self.assertEqual(groups["b"]["decision_sequences"], {"before": [5], "after": [18]})
        self.assertEqual(groups["c"]["median_deltas"], {})

    def test_refuses_exports_without_contribution_evidence_in_optional_mode(self):
        before = report(0, 15, row(1))
        after = report(16, 30) | {"includes_contribution": True}
        with self.assertRaisesRegex(ValueError, "--include-contribution"):
            compare(before, after, 16, by_contribution=True)
        with self.assertRaisesRegex(ValueError, "missing contribution"):
            compare(before | {"includes_contribution": True}, after, 16, by_contribution=True)

    def test_refuses_mixed_windows_and_out_of_window_events(self):
        with self.assertRaisesRegex(ValueError, "straddle"):
            compare(report(0, 16), report(16, 30), 16)
        with self.assertRaisesRegex(ValueError, "finish outside"):
            compare(report(0, 15, row(14)), report(16, 30), 16)

    def test_refuses_incomplete_and_duplicate_admissions(self):
        before = report(0, 15, row(1))
        with self.assertRaisesRegex(ValueError, "export count"):
            compare(before | {"all": {"admitted": 2}}, report(16, 30), 16)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            compare(report(0, 15, row(1), row(1)), report(16, 30), 16)
