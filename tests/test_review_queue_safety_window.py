from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from house.life import CONTROLLER
from scripts.review_queue_live_comparison import compare
from scripts.review_queue_safety_window import export_safety_window


ARCHIVE = "a" * 64
REVIEWER = "1" * 32
SECOND_REVIEWER = "2" * 32


def life(kind, at, **data):
    return {"op": "life", "actor": CONTROLLER, "at": at, "data": {"kind": kind, **data}}


def capture(*observations, archive=ARCHIVE):
    return SimpleNamespace(
        runtime_sha256=archive,
        process=SimpleNamespace(runtime_sha256=archive),
        runtime_embedded=True,
        runtime_binding="executing-archive",
        review_admissions=tuple(SimpleNamespace(sequence=seq, run=run, readable=readable)
                                for seq, run, readable in observations),
    )


def journal(*, close_after_stop=False):
    events = [life("run-start", 10, run=REVIEWER, help_request="first"),
              life("run-start", 11, run=SECOND_REVIEWER, help_request="second")]
    stop = life("run-finish", 12, run=REVIEWER)
    close = life("help-resolved", 12, request="first")
    events.extend([stop, close] if close_after_stop else [close, stop])
    state = {
        "sequence": len(events),
        "life": {
            "requests": {"first": {"review_run": "source"}, "second": {"review_run": "other"}},
            "runs": {REVIEWER: {"review": {"target": "source", "deadline": 20}},
                     SECOND_REVIEWER: {"review": {"target": "other", "deadline": 21}}},
        },
        "tasks": {},
    }
    record = Mock()
    record.read.side_effect = [(state, events, "verified-head")]
    return record


class ReviewQueueSafetyWindowTests(unittest.TestCase):
    def test_complete_export_checks_both_counts_at_one_verified_head(self):
        record = journal(close_after_stop=True)
        sample = capture((1, REVIEWER, True), (2, SECOND_REVIEWER, True))
        result = export_safety_window(record, 1, 4, [sample], runtime_sha256=ARCHIVE)
        self.assertEqual(result["safety"], {"complete": True, "unreadable_reviews_admitted": 0,
                                            "assigned_reviews_closed_early": 0})
        self.assertEqual(result["runtime_sha256"], ARCHIVE)
        for witness in (result, result["admission"], result["closure"]):
            self.assertEqual(witness["journal_head"], "verified-head")
            self.assertEqual(witness["window"], [1, 4])
        self.assertEqual(result["admission"]["review_starts_observed"], 2)
        self.assertEqual(result["closure"]["closure_events_observed"], 1)
        record.read.assert_called_once_with()

    def test_missing_admission_keeps_safety_incomplete_and_preserves_early_close(self):
        sample = capture((2, SECOND_REVIEWER, True))
        result = export_safety_window(journal(), 1, 4, [sample], runtime_sha256=ARCHIVE)
        self.assertEqual(result["safety"], {"complete": False, "unreadable_reviews_admitted": None,
                                            "assigned_reviews_closed_early": 1})
        self.assertEqual(result["admission"]["missing_sequences"], [1])
        self.assertEqual(result["closure"]["violation_sequences"], [3])

    def test_comparison_receives_an_unreadable_admission_in_the_selected_window(self):
        sample = capture((2, SECOND_REVIEWER, False))
        result = export_safety_window(journal(close_after_stop=True), 2, 4, [sample],
                                      runtime_sha256=ARCHIVE)
        report = compare((None, {}, {"window": [1, 1]}),
                         ({"safety": result["safety"]}, {}, {"window": result["window"]}))
        self.assertEqual(result["admission"]["violation_sequences"], [2])
        self.assertTrue(result["safety"]["complete"])
        self.assertEqual(report["safety"]["unreadable_reviews_admitted"], 1)
        self.assertEqual(report["verdict"], "fail")

    def test_capture_bound_to_another_archive_cannot_export_safety(self):
        with self.assertRaisesRegex(ValueError, "not bound to the installed archive"):
            export_safety_window(journal(), 1, 4, [capture(archive="b" * 64)], runtime_sha256=ARCHIVE)
