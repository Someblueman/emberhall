import unittest
from unittest.mock import patch

from scripts.verification_review_cost import FILTERS, measure, read_page


def event(sequence, kind, run, **data):
    return {
        "sequence": sequence,
        "actor": "watch-keeper",
        "op": "life",
        "data": {"kind": kind, "run": run, **data},
    }


def start(sequence, run, mode="review", agent="codex", model="sol"):
    return event(sequence, "run-start", run, mode=mode, agent=agent, model=model)


def page(through, *events, latest=100):
    return {
        "through": through,
        "latest": latest,
        "has_more": through < latest,
        "kinds": list(FILTERS),
        "events": list(events),
    }


class VerificationReviewCostTests(unittest.TestCase):
    def test_matches_review_events_across_pages_and_clips_at_cutoff(self):
        forged = event(16, "review-decided", "waiting", outcome="approved") | {"actor": "resident"}
        pages = {
            10: page(18, start(11, "one"), start(12, "work", mode="work"),
                     event(13, "run-finish", "pre-window", elapsed_seconds=500, usage={}),
                     start(15, "waiting"), forged),
            18: page(20),
            20: page(35, event(23, "review-decided", "one", outcome="approved"),
                     event(24, "run-finish", "one", elapsed_seconds=90, usage={"input_tokens": 0}),
                     event(25, "run-finish", "work", elapsed_seconds=900, usage={"input_tokens": 7000}),
                     start(27, "two", agent="muse", model="spark"),
                     event(28, "run-finish", "two", elapsed_seconds=150, usage={"total_tokens": 80}),
                     event(33, "run-finish", "waiting", elapsed_seconds=15, usage={})),
        }

        report = measure(10, 30, pages.__getitem__, details=True)

        self.assertEqual([run["start"] for run in report["runs"]], [11, 15, 27])
        self.assertEqual(report["runs"][0]["decision"], 23)
        self.assertIsNone(report["runs"][1]["finish"])
        self.assertIsNone(report["runs"][1]["decision"])
        self.assertEqual(report["all"]["finished"], 2)
        self.assertEqual(report["all"]["unfinished"], 1)
        self.assertEqual(report["all"]["recorded_source_decisions"], 1)
        self.assertEqual(report["all"]["finished_without_recorded_source_decision"], 1)
        self.assertEqual(report["all"]["median_elapsed_minutes"], 2)
        self.assertEqual(report["all"]["tokens"]["input_tokens"], {
            "reported": 1, "missing": 1, "median": 0, "sum": 0,
        })
        self.assertEqual(report["by_route"]["muse/spark"]["tokens"]["total_tokens"]["sum"], 80)
        self.assertEqual(report["all"]["tokens"]["output_tokens"]["sum"], None)

    def test_complete_empty_window_reports_missing_measurement(self):
        report = measure(10, 11, lambda _: page(11, latest=11))

        self.assertEqual(report["all"]["admitted"], 0)
        self.assertIsNone(report["all"]["median_elapsed_minutes"])
        self.assertEqual(report["by_route"], {})
        self.assertNotIn("runs", report)

    def test_contribution_comes_from_the_verified_decision_only(self):
        forged = event(12, "review-decided", "one", target="forged",
                       outcome="approved") | {"actor": "resident"}
        verified = event(13, "review-decided", "one", target="source-one", outcome="approved")
        second_forged = forged | {"sequence": 16, "data": dict(forged["data"], run="two")}
        events = page(17, start(11, "one"), forged, verified,
                      event(14, "run-finish", "one", elapsed_seconds=60, usage={}),
                      start(15, "two"), second_forged)

        plain = measure(10, 17, lambda _: events, details=True)
        with_targets = measure(10, 17, lambda _: events, include_contribution=True)

        self.assertNotIn("includes_contribution", plain)
        self.assertNotIn("contribution", plain["runs"][0])
        self.assertNotIn("review_run", plain["runs"][0])
        self.assertIs(with_targets["includes_contribution"], True)
        self.assertEqual([run["review_run"] for run in with_targets["runs"]], ["one", "two"])
        self.assertEqual(with_targets["runs"][0]["contribution"], "source-one")
        self.assertNotIn("contribution", with_targets["runs"][1])
        self.assertEqual(with_targets["all"], plain["all"])

    def test_rejects_pages_without_full_window_or_expected_cursor(self):
        invalid_pages = (
            page(11, latest=11),
            page(10),
            page(13) | {"has_more": False},
            page(13, start(11, "first"), start(11, "duplicate")),
            page(13, start(14, "outside")),
            page(13) | {"kinds": ["life:run-start"]},
        )
        for invalid in invalid_pages:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                measure(10, 13, lambda _: invalid)

    @patch("scripts.verification_review_cost.subprocess.run")
    def test_reads_raw_filtered_pages_via_fixed_client(self, execute):
        execute.return_value = type("Reply", (), {"returncode": 0, "stdout": "{}"})()

        self.assertEqual(read_page("resident", 10), {})
        command = execute.call_args.args[0]
        self.assertTrue(command[0].endswith("/.house-client"))
        self.assertEqual(command[1:9], ["read", "--raw", "--as", "resident", "--after", "10", "--limit", "200"])
        self.assertEqual(command[9:], [f"--kind={kind}" for kind in FILTERS])
