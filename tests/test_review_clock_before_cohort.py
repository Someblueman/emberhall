"""Before-cohort meter for the Review Clock, from journal events."""

import unittest
from unittest.mock import patch

from house.life import CONTROLLER
from house.review_clock_status import LEGACY_RECEIPT, measure
from scripts.review_clock_before_cohort import cohort
from tests.support import HouseCase
from tests.test_explorer_dispatch_home import configure
from tests import test_source_review


HOUR = 3600


def life_event(at, kind, **data):
    return {"at": at, "op": "life", "data": {"kind": kind, **data}}


class BeforeCohortTest(unittest.TestCase):
    def test_empty_input_reports_zero(self):
        self.assertEqual(
            cohort([]),
            {
                "total": 0,
                "decided": 0,
                "pending": 0,
                "closed_without_decision": 0,
                "share_without_decision": 0.0,
                "median_hours_to_decision": None,
                "builder_wait_hours": 0.0,
            },
        )

    def test_distinct_requests_for_one_contribution_count_separately_when_assigned(self):
        events = [
            life_event(0, "help", request="first", review_run="source"),
            life_event(0, "help", request="second", review_run="source"),
            life_event(0, "help", request="unassigned", review_run="other-source"),
            life_event(HOUR, "run-start", help_request="first"),
            life_event(2 * HOUR, "run-start", help_request="second"),
            life_event(3 * HOUR, "run-start", help_request="unknown"),
        ]
        report = cohort(events)
        self.assertEqual((report["total"], report["pending"], report["builder_wait_hours"]), (2, 2, 3.0))

    def test_task_linked_review_closes_without_independent_decision(self):
        events = [
            {"at": 0, "op": "task", "data": {"task": "check", "review_run": "source"}},
            life_event(0, "help", request="check-help", task="check"),
            life_event(HOUR, "run-start", help_request="check-help"),
            life_event(2 * HOUR, "help-resolved", request="check-help", reason=LEGACY_RECEIPT),
            life_event(3 * HOUR, "run-finish", run="unrelated"),
        ]
        report = cohort(events)
        self.assertEqual((report["total"], report["decided"], report["pending"],
                          report["closed_without_decision"], report["builder_wait_hours"]),
                         (1, 0, 0, 1, 1.0))

    def test_window_uses_first_assignment_order_including_equal_times(self):
        events = [
            life_event(0, "help", request="first", review_run="source-a"),
            life_event(0, "help", request="second", review_run="source-b"),
            life_event(0, "help", request="third", review_run="source-c"),
            life_event(HOUR, "run-start", help_request="third") | {"sequence": 5},
            life_event(HOUR, "run-start", help_request="second") | {"sequence": 4},
            life_event(HOUR, "run-start", help_request="first") | {"sequence": 6},
            life_event(2 * HOUR, "run-start", help_request="second"),
            life_event(3 * HOUR, "help-resolved", request="first", reason=LEGACY_RECEIPT),
        ]
        self.assertEqual(cohort(events, size=1)["decided"], 1)
        self.assertEqual(cohort(events, size=1)["median_hours_to_decision"], 2.0)


class BeforeCohortReplayTest(HouseCase):
    def test_legacy_replay_matches_state_meter_across_queue_delay_and_reassignment(self):
        fixture = configure(self, test_source_review.SourceReviewTests)
        start_at = self.record.read_state()["at"]

        def append(hour, data):
            with patch("house.record.time.time", return_value=start_at + hour * HOUR):
                self.record.append("life", CONTROLLER, data)

        def stop(hour, run):
            append(hour, {"kind": "run-finish", "run": run, "outcome": "success",
                          "exit_code": 0, "usage": {}, "elapsed_seconds": 1})

        append(0, fixture.prior.start_data("builder"))
        stop(1, "builder")
        append(2, {"kind": "help", "request": "review", "review_run": "builder", "reason": "Review"})
        append(4, fixture.prior.start_data("reviewer", help_request="review", mode="review"))
        stop(5, "reviewer")
        append(6, fixture.prior.start_data("replacement", help_request="review", mode="review"))
        append(7, {"kind": "help-resolved", "request": "review", "reason": LEGACY_RECEIPT})
        state, events, _ = self.record.read()
        report = cohort(events)
        live = measure(state)
        self.assertEqual(report, {key: live[key] for key in report})
        self.assertEqual((report["decided"], report["median_hours_to_decision"], report["builder_wait_hours"]),
                         (1, 3.0, 3.0))


if __name__ == "__main__":
    unittest.main()
