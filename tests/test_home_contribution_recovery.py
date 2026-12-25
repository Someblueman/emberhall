"""Recovery from the controller's saved-rescue and failed-save records."""
import errno
import hashlib
import json
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch

from house import home_work
from house.home import Coordinator, REVIEW_COPY_STORAGE_RETRY_SECONDS, write_private
from house.integrate import inspect_contribution, source
from tests.support import HouseCase


class MissingReviewCopyTests(HouseCase):
    def setUp(self):
        super().setUp()
        git = home_work.git
        (self.repo / "source.txt").write_text("base\n")
        git(self.repo, "add", "source.txt")
        git(self.repo, "-c", "user.name=Test", "-c", "user.email=test@local",
            "-c", "commit.gpgsign=false", "commit", "-m", "Base")
        self.base = git(self.repo, "rev-parse", "HEAD")
        self.private = self.record.common / "house-home"
        self.coordinator = SimpleNamespace(private=self.private, record=self.record, _review_copy_retry_at={})
        self.run = "stopped"
        self.folder = self.private / self.run
        self.folder.mkdir(parents=True)
        self.room = home_work.room(self.record, self.private, self.run, self.base)
        self.changed = self.room / "source.txt"
        self.changed.write_text("finished\n")
        write_private(self.folder / "preservation.json",
                      home_work.preserve(self.private, self.run, self.room))
        self.report = self.folder / "contribution.json"
        stamp = hashlib.sha256(self.changed.read_bytes()).hexdigest()
        self.artifacts = {"source.txt": {"sha256": stamp}}
        self.item = {"status": "completed", "source_head": self.base, "resident": "author",
                     "launched_sequence": 1, "ended_sequence": 3, "mode": "work"}
        self.state = {"life": {"runs": {self.run: self.item}},
                      "residents": {"reviewer": {"awake": True}, "author": {"awake": True}}}
        self.events = [{"op": "life"}, {"op": "finish", "actor": "author", "data": {
            "task": "test-task", "artifacts": self.artifacts}}]
        with patch("house.home_work._commit_safe", side_effect=OSError("injected save failure")):
            with self.assertRaises(OSError):
                home_work.contribution(self.room, self.base, self.report,
                                       journal_artifacts=self.artifacts)
        write_private(self.folder / "preservation-error.json",
                      {"workspace_retained": True, "error": "OSError"})

        reader = patch.object(self.record, "read_events_slice", side_effect=self.bounded_events)
        reader.start()
        self.addCleanup(reader.stop)

    def bounded_events(self, start, end=None):
        return self.state, self.events[start:end], ""

    def recover(self):
        return home_work.recover_contribution(self.record, self.private, self.run,
                                              self.state, self.events, wide_reports=False,
                                              private_review_notes=False)

    def test_old_failure_and_recovered_independent_review_source(self):
        with patch.object(self.record, "read_state", return_value=self.state):
            start = monotonic()
            with self.assertRaises(FileNotFoundError):
                inspect_contribution(self.record, self.run, "reviewer")
            baseline = monotonic() - start
            start = monotonic()
            with (patch.object(self.record, "read_state", return_value=self.state),
                  patch.object(home_work.time, "time", return_value=123_456)):
                Coordinator.recover_missing_review_copy(self.coordinator)
            report = inspect_contribution(self.record, self.run, "reviewer")
            elapsed = monotonic() - start
            with self.assertRaisesRegex(ValueError, "different, awake"):
                source(self.record, self.run, "author")
        self.assertEqual(report["status"], "inspection")
        self.assertEqual(report["paths"], ["source.txt"])
        saved = json.loads((self.folder / "contribution.json").read_text())
        self.assertEqual(saved["recovered_at"], 123_456)
        self.assertEqual(report["recovered_at"], saved["recovered_at"])
        self.assertFalse(self.recover())
        self.assertTrue((self.folder / "preservation-error.json").exists())
        print(f"Missing-copy fixture: failed lookup {baseline:.3f}s, recovery and lookup {elapsed:.3f}s")

    def test_ordinary_inspection_has_no_recovery_time(self):
        self.recover()
        path = self.folder / "contribution.json"
        saved = json.loads(path.read_text())
        del saved["recovered_at"]
        write_private(path, saved)
        with patch.object(self.record, "read_state", return_value=self.state):
            report = inspect_contribution(self.record, self.run, "reviewer")
        self.assertNotIn("recovered_at", report)

    def test_changed_bytes(self):
        self.changed.write_text("different\n")
        with self.assertRaisesRegex(ValueError, "differs from the saved rescue"):
            self.recover()
        self.assertFalse(self.report.exists())

    def test_housekeeping_records_refusal_once_for_saved_evidence(self):
        self.changed.write_text("different\n")
        with patch.object(self.record, "read_state", return_value=self.state) as read:
            Coordinator.recover_missing_review_copy(self.coordinator)
            Coordinator.recover_missing_review_copy(self.coordinator)
        read.assert_called_once()
        refusal = json.loads((self.folder / "contribution-recovery-refused.json").read_text())
        self.assertIn("differs from the saved rescue", refusal["reason"])
        self.assertFalse(self.report.exists())

    def test_housekeeping_retries_after_recovery_report_runs_out_of_space(self):
        write = home_work.write_contribution

        def storage_full(path, body):
            if path == self.report:
                raise OSError(errno.ENOSPC, "injected storage exhaustion")
            write(path, body)

        with (patch.object(self.record, "read_state", return_value=self.state) as read,
              patch("house.home.time.monotonic", return_value=1000) as clock):
            with patch.object(home_work, "write_contribution", side_effect=storage_full):
                Coordinator.recover_missing_review_copy(self.coordinator)
            commit = home_work.git(self.room, "rev-parse", "HEAD")
            self.assertNotEqual(commit, self.base)
            self.assertFalse(self.report.exists())
            self.assertFalse((self.folder / "contribution-recovery-refused.json").exists())

            clock.return_value += REVIEW_COPY_STORAGE_RETRY_SECONDS - 1
            Coordinator.recover_missing_review_copy(self.coordinator)
            read.assert_called_once()
            self.assertFalse(self.report.exists())

            clock.return_value += 1
            Coordinator.recover_missing_review_copy(self.coordinator)
            self.assertEqual(read.call_count, 2)

        self.assertEqual(json.loads(self.report.read_text())["commit"], commit)
        with patch.object(self.record, "read_state", return_value=self.state):
            inspection = inspect_contribution(self.record, self.run, "reviewer")
        self.assertEqual(inspection["status"], "inspection")

    def test_wrong_base(self):
        self.item["source_head"] = "0" * 40
        with self.assertRaisesRegex(ValueError, "original base"):
            self.recover()
        self.assertFalse(self.report.exists())

    def test_missing_journal_finish_and_terminal_review(self):
        self.events.clear()
        with self.assertRaisesRegex(ValueError, "no immutable finished artifacts"):
            self.recover()
        write_private(self.folder / "integration.json", {"status": "rejected"})
        self.assertFalse(self.recover())
        self.assertFalse(self.report.exists())

    def test_mismatched_finished_artifact(self):
        self.artifacts["source.txt"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "differs from a finished artifact"):
            self.recover()
        self.assertFalse(self.report.exists())

    def test_restart_after_head_move_reuses_checkpoint_candidate(self):
        write = home_work.write_contribution

        def interrupt(path, body):
            if path == self.report:
                raise KeyboardInterrupt
            write(path, body)

        with patch("house.home_work.write_contribution", side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.recover()
        commit = home_work.git(self.room, "rev-parse", "HEAD")
        self.assertNotEqual(commit, self.base)
        self.assertFalse(self.report.exists())
        self.assertTrue(self.recover())
        self.assertEqual(json.loads(self.report.read_text())["commit"], commit)
