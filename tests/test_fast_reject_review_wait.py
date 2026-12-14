import json
import tempfile
import unittest
from pathlib import Path

from scripts.fast_reject_review_wait import comparison, load_pages, measure


class ReviewWaitTest(unittest.TestCase):
    def setUp(self):
        self.events = {}

    def add(self, op, actor, **data):
        sequence = len(self.events) + 1
        self.events[sequence] = {"sequence": sequence, "op": op, "actor": actor, "data": data}
        return sequence

    def life(self, kind, **data):
        return self.add("life", "watch-keeper", kind=kind, **data)

    def start(self, run):
        return self.life("run-start", run=run, help_request=f"source-review-{run}")

    def finish(self, run):
        return self.life("run-finish", run=run)

    def say(self, actor, prefix, **data):
        return self.add("say", actor, text=prefix + " " + json.dumps(data))

    def reject(self, run, *, wait=None, voluntary=0, unmeasured=0, receipt_actor="reviewer",
               **request_timing):
        self.life("review-decided", run=run, outcome="rejected", reviewer="reviewer", target=f"target-{run}")
        self.say(receipt_actor, "house-integration-v1", run=f"target-{run}",
                 status="rejected", review_assignment=run)
        if wait is not None:
            self.say("watch-keeper", "house-mailbox-time-v1", run=run,
                     mailbox_seconds=wait, voluntary_seconds=voluntary,
                     measured_requests=1, unmeasured_requests=unmeasured, **request_timing)
        return self.finish(run)

    def rejection_timing(self, *, seconds=0, successful=0, failed=0, unfinished=0, unmeasured=0):
        return dict(rejection_seconds=seconds, rejection_successful_requests=successful,
                    rejection_failed_requests=failed, rejection_unfinished_requests=unfinished,
                    rejection_unmeasured_requests=unmeasured)

    def test_finish_order_and_typed_outcomes_define_the_cohort(self):
        self.start("slow")
        self.start("fast")
        first = self.reject("fast", wait=130, voluntary=30)
        self.add("task", "resident", task="review-task", review_run="target")
        self.life("run-start", run="expired", task="review-task")
        self.life("review-expired", run="expired")
        second = self.finish("expired")
        self.reject("slow", wait=300)
        report = measure(self.events, (first, len(self.events)), 2)
        self.assertEqual(report["cohort_finish_sequences"], [first, second])
        self.assertEqual(report["eligible_finishes"], 3)
        self.assertEqual(report["outcomes"], {"rejected": 1, "expired": 1})
        self.assertEqual(report["matched_rejection_receipts"], 1)
        self.assertEqual(report["median_reject_nonvoluntary_mailbox_seconds"], 100)

    def test_after_excludes_reviews_started_before_or_at_installation(self):
        self.start("old")
        installed = self.start("same-event")
        first = self.reject("old", wait=2000)
        self.reject("same-event", wait=2000)
        self.start("new")
        last = self.reject("new", wait=70)
        report = measure(self.events, (first, last), 1, installed_at=installed)
        self.assertEqual(report["excluded_preinstall_finishes"], 2)
        self.assertEqual(report["cohort_finish_sequences"], [last])
        self.assertTrue(report["cohort_complete"])

    def test_missing_and_partial_timing_are_visible_and_do_not_become_zero(self):
        self.start("partial")
        self.reject("partial", wait=32, unmeasured=1, receipt_actor="someone-else")
        self.start("missing")
        self.say("resident", "house-mailbox-time-v1", run="missing", measured_requests=1,
                 mailbox_seconds=0, voluntary_seconds=0)
        self.reject("missing")
        report = measure(self.events, (1, len(self.events)), 2)
        self.assertEqual(report["matched_rejection_receipts"], 1)
        self.assertEqual(report["missing_reject_waits"], 1)
        self.assertEqual(report["partial_reject_waits"], 1)
        self.assertEqual(report["median_reject_nonvoluntary_mailbox_seconds"], 32)
        self.assertIsNone(comparison(report, report))

    def test_after_uses_only_outcomes_recorded_by_the_window_end(self):
        self.start("late-expiry")
        last = self.finish("late-expiry")
        expiry = self.life("review-expired", run="late-expiry")
        self.assertEqual(measure(self.events, (1, last), 1)["outcomes"], {"no_recorded_outcome": 1})
        self.assertEqual(measure(self.events, (1, expiry), 1)["outcomes"], {"expired": 1})

    def test_journal_gaps_and_unseen_starts_prevent_a_completed_comparison(self):
        self.start("review")
        last = self.reject("review", wait=30)
        self.assertFalse(measure(self.events, (1, last), 2)["cohort_complete"])
        no_start = {sequence: event for sequence, event in self.events.items() if sequence > 1}
        report = measure(no_start, (2, last), 1)
        self.assertFalse(report["cohort_complete"])
        self.assertEqual(report["missing_run_starts_at_finishes"], [last])
        del no_start[3]
        with self.assertRaisesRegex(ValueError, "missing journal event 3"):
            measure(no_start, (2, last), 1)

    def test_comparison_computes_observed_targets_only_for_completed_cohorts(self):
        self.start("old")
        old_end = self.reject("old", wait=500)
        new_start = self.start("new")
        new_end = self.reject("new", wait=100)
        before = measure(self.events, (1, old_end), 1)
        after = measure(self.events, (new_start, new_end), 1)
        self.assertEqual(comparison(before, after), {"observed_reduction_percent": 80,
                         "observed_under_120_seconds": True,
                         "observed_at_least_75_percent_lower": True})

    def test_comparison_requires_a_matching_receipt_for_each_rejection(self):
        self.start("old")
        old_end = self.reject("old", wait=500)
        new_start = self.start("new")
        new_end = self.reject("new", wait=100, receipt_actor="someone-else")

        before = measure(self.events, (1, old_end), 1)
        after = measure(self.events, (new_start, new_end), 1)
        self.assertTrue(after["cohort_complete"])
        self.assertEqual(after["outcomes"], {"rejected": 1})
        self.assertEqual(after["matched_rejection_receipts"], 0)
        self.assertEqual(after["median_reject_nonvoluntary_mailbox_seconds"], 100)
        self.assertIsNone(comparison(before, after))

    def test_explicit_request_wait_uses_the_whole_cohort_and_keeps_incomplete_requests_visible(self):
        self.start("rejected")
        self.reject("rejected", wait=70, **self.rejection_timing(seconds=10, successful=1))
        self.start("expired")
        self.life("review-expired", run="expired")
        self.say("watch-keeper", "house-mailbox-time-v1", run="expired",
                 **self.rejection_timing(seconds=30, failed=1, unfinished=1))
        self.finish("expired")
        self.start("unmeasured")
        self.say("watch-keeper", "house-mailbox-time-v1", run="unmeasured",
                 **self.rejection_timing(unmeasured=1))
        self.finish("unmeasured")
        self.start("no-request")
        self.say("watch-keeper", "house-mailbox-time-v1", run="no-request", **self.rejection_timing())
        last = self.finish("no-request")

        report = measure(self.events, (1, last), 4)
        self.assertEqual(report["median_reject_nonvoluntary_mailbox_seconds"], 70)
        self.assertEqual(report["explicit_rejection_wait"], {
            "runs_with_observation": 4,
            "runs_without_observation": 0,
            "request_counts": {"successful": 1, "failed": 1, "unfinished": 1, "unmeasured": 1},
            "runs_with_incomplete_requests_by_outcome": {"expired": 1, "no_recorded_outcome": 1},
            "timed_runs": 2,
            "min_seconds": 10,
            "median_seconds": 20,
            "max_seconds": 30,
        })

    def test_old_or_invalid_request_fields_do_not_alter_the_baseline_or_add_zero_waits(self):
        self.start("legacy")
        self.reject("legacy", wait=500)
        self.start("invalid")
        self.reject("invalid", wait=300, **self.rejection_timing(successful=True))
        self.start("untrusted")
        self.say("resident", "house-mailbox-time-v1", run="untrusted",
                 **self.rejection_timing(successful=1))
        last = self.finish("untrusted")

        report = measure(self.events, (1, last), 3)
        self.assertEqual(report["median_reject_nonvoluntary_mailbox_seconds"], 400)
        self.assertEqual(report["explicit_rejection_wait"]["runs_without_observation"], 3)
        self.assertEqual(report["explicit_rejection_wait"]["timed_runs"], 0)
        self.assertIsNone(report["explicit_rejection_wait"]["median_seconds"])

    def test_overlapping_pages_must_agree(self):
        self.start("review")
        with tempfile.TemporaryDirectory() as directory:
            first, second = (Path(directory) / name for name in ("first.json", "second.json"))
            first.write_text(json.dumps({"events": [self.events[1]]}), encoding="utf-8")
            second.write_text(first.read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(load_pages([first, second]), self.events)
            self.events[1]["data"]["run"] = "different"
            second.write_text(json.dumps({"events": [self.events[1]]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "conflicting events at sequence 1"):
                load_pages([first, second])
