"""Exercise the expiry trial against a state replayed from disposable events."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from house import source_delivery
from house.life import CONTROLLER
from house.review_clock import DEFAULT_REVIEW_LEASE_SECONDS
from scripts import review_clock_disposable_trial as disposable
from tests import test_source_review


def trial_fixture():
    fixture = test_source_review.SourceReviewTests()
    fixture.setUp()
    fixture.enable()
    journal = fixture.h

    def life(kind, **data):
        journal.event("life", {"kind": kind, **data}, CONTROLLER)

    def finish(run):
        life("run-finish", run=run, outcome="success", exit_code=0, usage={}, elapsed_seconds=1)

    for index in range(31):
        target = f"source-{index}"
        run = f"review-{index}"
        request = f"request-{index}"
        fixture.prior.start(target)
        finish(target)
        life("help", request=request, review_run=target, reason="Review the contribution",
             lease_seconds=DEFAULT_REVIEW_LEASE_SECONDS)
        fixture.prior.start(run, mode="review", help_request=request)
        if index < 28:
            journal.now += 1800
            life("review-decided", run=run, reviewer=f"resident-{run}", target=target, outcome="approved")
            finish(run)
        elif index == 28:
            journal.now += DEFAULT_REVIEW_LEASE_SECONDS
            life("review-expired", run=run)
            finish(run)
    sweep_at = journal.now + DEFAULT_REVIEW_LEASE_SECONDS
    return journal.state, sweep_at


class DisposableReviewTrialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state, cls.sweep_at = trial_fixture()
        cls.observe_at = cls.sweep_at + 3600

    def test_real_sweep_settles_the_window_at_the_deadline(self):
        snapshot = deepcopy(self.state)
        for now in (self.sweep_at - 1, self.sweep_at):
            with patch.object(source_delivery, "time", SimpleNamespace(time=lambda: now)):
                if now < self.sweep_at:
                    self.assertEqual(source_delivery.require_review_before_deadline(
                        snapshot, "source-30", "resident-review-30"), "review-30")
                else:
                    with self.assertRaisesRegex(ValueError, "deadline reached"):
                        source_delivery.require_review_before_deadline(snapshot, "source-30", "resident-review-30")

        result = disposable.trial(snapshot, sweep_at=self.sweep_at, observe_at=self.observe_at)
        self.assertEqual(snapshot, self.state)
        self.assertTrue(result["passed"])
        self.assertEqual(result["recorded_expiries"], 2)
        self.assertEqual(result["repeat_recorded_expiries"], 0)

        before, after = result["before"], result["after"]
        self.assertEqual(before["settled_once"], 28)
        self.assertEqual(after["settled_once"], 30)
        self.assertEqual(before["violation_counts"]["overdue_unsettled"], 2)
        self.assertEqual(after["violation_counts"], dict.fromkeys(before["violation_counts"], 0))
        for report, expired, pending, wait in ((before, 1, 2, 18.5), (after, 3, 0, 16.5)):
            measures = report["measures"]
            self.assertEqual(measures["total"], 30)
            self.assertEqual(measures["decided"], 27)
            self.assertEqual(measures["expired"], expired)
            self.assertEqual(measures["pending"], pending)
            self.assertEqual(measures["share_without_decision"], 0.1)
            self.assertEqual(measures["median_hours_to_decision"], 0.5)
            self.assertEqual(measures["builder_wait_hours"], wait)
            self.assertEqual(measures["as_of_at"], self.observe_at)

    def test_a_review_without_a_recorded_deadline_fails_the_trial(self):
        snapshot = deepcopy(self.state)
        del snapshot["life"]["runs"]["review-30"]["review"]
        result = disposable.trial(snapshot, sweep_at=self.sweep_at, observe_at=self.observe_at)
        self.assertFalse(result["passed"])
        self.assertEqual(result["after"]["measures"]["pending"], 1)
        self.assertEqual(result["after"]["settled_once"], 29)

    def test_cli_reports_a_failing_trial_and_leaves_the_export_alone(self):
        with TemporaryDirectory() as directory:
            export = Path(directory) / "snapshot.json"
            original = json.dumps(self.state)
            export.write_text(original, encoding="utf-8")
            stdout = StringIO()
            with redirect_stdout(stdout):
                code = disposable.main([
                    str(export), "--sweep-at", str(self.sweep_at - 1),
                    "--observe-at", str(self.observe_at),
                ])
            result = json.loads(stdout.getvalue())
            self.assertEqual(code, 1)
            self.assertEqual(result["after"]["violation_counts"]["overdue_unsettled"], 2)
            self.assertEqual(export.read_text(encoding="utf-8"), original)
