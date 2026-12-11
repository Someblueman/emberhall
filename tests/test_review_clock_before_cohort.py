"""Before-cohort meter for the Review Clock, from journal events."""
import unittest

from scripts.review_clock_before_cohort import cohort


def help_event(run, at):
    return {
        "at": float(at),
        "op": "life",
        "data": {"kind": "help", "request": f"source-review-{run}", "review_run": run},
    }


def resolved_event(run, at):
    return {
        "at": float(at),
        "op": "life",
        "data": {"kind": "help-resolved", "request": f"source-review-{run}"},
    }


class BeforeCohortTest(unittest.TestCase):
    def test_empty_input_reports_zero(self):
        self.assertEqual(
            cohort([]),
            {
                "total": 0,
                "decided": 0,
                "pending": 0,
                "share_without_decision": 0.0,
                "median_hours_to_decision": None,
                "builder_wait_hours": 0.0,
            },
        )

    def test_each_distinct_request_counts_once(self):
        events = [help_event("r1", 100.0), help_event("r1", 200.0), help_event("r2", 300.0)]
        result = cohort(events)
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["pending"], 2)
        # Earliest assignment kept: r1 accrues from 100, r2 from 300, horizon 300.
        self.assertEqual(result["builder_wait_hours"], round((200.0 + 0.0) / 3600.0, 4))

    def test_reassignment_keeps_first_assignment(self):
        events = [help_event("r1", 1000.0), help_event("r1", 9000.0), resolved_event("r1", 4600.0)]
        result = cohort(events)
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["decided"], 1)
        self.assertEqual(result["median_hours_to_decision"], 1.0)
        self.assertEqual(result["builder_wait_hours"], 1.0)

    def test_share_median_and_builder_wait(self):
        events = [
            help_event("r1", 0.0),
            help_event("r2", 0.0),
            help_event("r3", 0.0),
            resolved_event("r1", 3600.0),
            resolved_event("r2", 7200.0),
        ]
        result = cohort(events, size=30)
        self.assertEqual(result["pending"], 1)
        self.assertEqual(result["share_without_decision"], round(1 / 3, 4))
        self.assertEqual(result["median_hours_to_decision"], round(1.5, 4))
        # r1 waits 1h, r2 waits 2h, r3 accrues to horizon 7200 (2h).
        self.assertEqual(result["builder_wait_hours"], 5.0)

    def test_cohort_limited_to_last_assignments(self):
        events = [help_event(f"r{i}", float(i * 10)) for i in range(5)]
        result = cohort(events, size=3)
        self.assertEqual(result["total"], 3)


if __name__ == "__main__":
    unittest.main()
