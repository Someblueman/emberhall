import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from house import record_work, service_trace
from house.life import CONTROLLER
from scripts.mailbox_installed_capture import Process, capture
from scripts.review_queue_admission_audit import audit


ARCHIVE = "a" * 64
REQUEST_REVIEW = "1" * 32
TASK_REVIEW = "2" * 32
ORDINARY = "3" * 32


def observation(seq, run, readable=True):
    return {"sequence": seq, "run": run, "readable": readable}


def start(run, **fields):
    return {"op": "life", "actor": CONTROLLER, "data": {"kind": "run-start", "run": run, **fields}}


class ReviewAdmissionAuditTests(unittest.TestCase):
    def setUp(self):
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.process = Process(os.getpid(), time.time(), ARCHIVE, Path(private.name))
        self.record = Mock()
        self.record.read.return_value = ({
            "sequence": 3,
            "life": {
                "requests": {"review": {"review_run": "source"}, "task-help": {"task": "legacy"}},
                "runs": {REQUEST_REVIEW: {}, TASK_REVIEW: {}, ORDINARY: {}},
            },
            "tasks": {"legacy": {"status": "done", "review_run": "other"}, "work": {"status": "done"}},
        }, [start(REQUEST_REVIEW, help_request="review"), start(ORDINARY, mode="review"),
            start(TASK_REVIEW, help_request="task-help", task="work")], "verified-head")

    def capture(self, entries=None, *, phase="admission", binding="executing-archive"):
        record = SimpleNamespace()
        record_work.initialize(record)
        owner = SimpleNamespace(private=self.process.private, record=record,
                                _service_trace_runtime_sha256=ARCHIVE,
                                _service_trace_runtime_binding=binding)

        @service_trace.traced("tick", batch=True)
        def tick(owner):
            with service_trace.phase(owner, phase):
                if entries is not None:
                    owner._service_trace.spans[-1]["review_admissions"] = entries
                else:
                    # Model a legacy writer: no admission observations key at all.
                    owner._service_trace.spans[-1].pop("review_admissions", None)

        tick(owner)
        return capture(lambda: self.process, ARCHIVE, 1, 1)

    def test_every_bound_review_has_a_readable_observation(self):
        sample = self.capture([observation(1, REQUEST_REVIEW), observation(3, TASK_REVIEW)])
        result = audit(self.record, 1, 3, [sample], runtime_sha256=ARCHIVE)
        self.assertEqual(result, {"journal_head": "verified-head", "window": [1, 3],
                                  "complete": True, "review_starts_observed": 2,
                                  "missing_sequences": [], "unreadable_reviews_admitted": 0,
                                  "violation_sequences": []})
        self.record.read.assert_called_once_with()

    def test_missing_observations_prevent_zero_but_preserve_a_violation(self):
        for readable, count in [(True, None), (False, 1)]:
            with self.subTest(readable=readable):
                sample = self.capture([observation(3, TASK_REVIEW, readable)])
                result = audit(self.record, 1, 3, [sample], runtime_sha256=ARCHIVE)
                self.assertFalse(result["complete"])
                self.assertEqual(result["missing_sequences"], [1])
                self.assertEqual(result["unreadable_reviews_admitted"], count)
                self.assertEqual(result["violation_sequences"], [] if readable else [3])

    def test_legacy_trace_and_observed_empty_window_are_distinct(self):
        legacy = audit(self.record, 2, 2, [self.capture()], runtime_sha256=ARCHIVE)
        self.assertFalse(legacy["complete"])
        self.assertIsNone(legacy["unreadable_reviews_admitted"])
        observed = audit(self.record, 2, 2, [self.capture([])], runtime_sha256=ARCHIVE)
        self.assertTrue(observed["complete"])
        self.assertEqual(0, observed["unreadable_reviews_admitted"])

    def test_wrong_run_ordinary_run_and_duplicate_evidence_are_rejected(self):
        for row in (observation(1, TASK_REVIEW), observation(2, ORDINARY)):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "does not match journal start"):
                audit(self.record, 1, 3, [self.capture([row])], runtime_sha256=ARCHIVE)
        sample = self.capture([observation(1, REQUEST_REVIEW)])
        with self.assertRaisesRegex(ValueError, "duplicate review admission at 1"):
            audit(self.record, 1, 3, [sample, sample], runtime_sha256=ARCHIVE)
        result = audit(self.record, 2, 2, [sample], runtime_sha256=ARCHIVE)
        self.assertEqual(0, result["review_starts_observed"])

    def test_missing_journal_range_or_different_runtime_cannot_certify(self):
        sample = self.capture([])
        with self.assertRaisesRegex(ValueError, "does not cover"):
            audit(self.record, 1, 4, [sample], runtime_sha256=ARCHIVE)
        with self.assertRaisesRegex(ValueError, "not bound to the installed archive"):
            audit(self.record, 1, 3, [sample], runtime_sha256="b" * 64)
        sample = self.capture([], binding="configured-runtime")
        with self.assertRaisesRegex(ValueError, "not bound to the installed archive"):
            audit(self.record, 1, 3, [sample], runtime_sha256=ARCHIVE)

    def test_malformed_trace_rows_and_wrong_phase_are_rejected(self):
        for row in (observation(True, REQUEST_REVIEW), observation(1, "short"),
                    observation(1, REQUEST_REVIEW, readable=1)):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "invalid review admission observation"):
                self.capture([row])
        with self.assertRaisesRegex(ValueError, "must belong to the tick's admission phase"):
            self.capture([], phase="source_review")


if __name__ == "__main__":
    unittest.main()
