"""Reproduce a stopped run with a verified rescue and no review copy."""
import hashlib
import json
import subprocess
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch

from house import home_work
from house.home import Coordinator
from house.home_work import git, room
from house.integrate import inspect_contribution, source
from house.life import CONTROLLER
from house.record import Record
from house.watch_recovery import capture, verify_rescue
from tests.support import HouseCase


class MissingReviewCopyTests(HouseCase):
    def stop_with_failed_save(self):
        (self.repo / "source.txt").write_text("base\n")
        git(self.repo, "add", "source.txt")
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@local",
             "-c", "commit.gpgsign=false", "commit", "-m", "Base",
             "--quiet"],
            cwd=self.repo, check=True, capture_output=True,
        )
        base = git(self.repo, "rev-parse", "HEAD")
        private = self.record.common / "house-home"
        run = "missing-review-copy"
        folder = private / run
        folder.mkdir(parents=True)
        workspace = room(self.record, private, run, base)
        (workspace / "source.txt").write_text("saved work\n")
        self.record.append("arrive", CONTROLLER, {"name": "Clock"})
        self.record.append("life", CONTROLLER, {
            "kind": "run-start", "run": run, "resident": "resident-fixture",
            "agent": "codex", "model": "gpt-6.1-sol", "source_head": base,
            "workspace": "residents/" + run, "policy_revision": "fixture",
            "mode": "work",
        })
        self.record.append("arrive", "resident-fixture", {"name": "Finch"})
        runtime = self.root / "inert-runtime.pyz"
        runtime.touch()
        coordinator = Coordinator(self.record, runtime)
        error = subprocess.CalledProcessError(1, "fixture-save")
        with patch("house.home_work.contribution", side_effect=error):
            coordinator.finish(run, {"outcome": "success", "exit_code": 0,
                                     "usage": {}, "elapsed_seconds": 1})
        return run, workspace, folder, base

    def test_verified_rescue_cannot_be_inspected_without_contribution_record(self):
        run, workspace, folder, base = self.stop_with_failed_save()
        saved = json.loads((folder / "preservation.json").read_text())
        self.assertEqual(saved["head"], base)
        self.assertTrue(verify_rescue(folder.parent, saved["rescue"], capture(Record(workspace))))
        self.assertEqual(json.loads((folder / "preservation-error.json").read_text()),
                         {"error": "CalledProcessError", "workspace_retained": True})
        self.assertEqual(self.record.read_state()["life"]["runs"][run]["status"], "completed")
        self.assertFalse((folder / "contribution.json").exists())
        with self.assertRaisesRegex(FileNotFoundError, r"contribution\.json"):
            inspect_contribution(self.record, run, "bob")


class RecoveryTimeAndRefusalTests(HouseCase):
    def build_fixture(self, run):
        (self.repo / "source.txt").write_text(f"base {run}\n")
        git(self.repo, "add", "source.txt")
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@local",
             "-c", "commit.gpgsign=false", "commit", "-m", "Base", "--quiet"],
            cwd=self.repo, check=True, capture_output=True,
        )
        base = git(self.repo, "rev-parse", "HEAD")
        private = self.record.common / "house-home"
        folder = private / run
        folder.mkdir(parents=True)
        workspace = home_work.room(self.record, private, run, base)
        (workspace / "source.txt").write_text("finished\n")
        (folder / "preservation.json").write_text(
            json.dumps(home_work.preserve(private, run, workspace)))
        stamp = hashlib.sha256((workspace / "source.txt").read_bytes()).hexdigest()
        item = {"status": "completed", "source_head": base, "resident": "author",
                "launched_sequence": 1, "ended_sequence": 3, "mode": "work"}
        state = {"life": {"runs": {run: item}},
                 "residents": {"reviewer": {"awake": True}, "author": {"awake": True}}}
        events = [{"op": "life"},
                  {"op": "finish", "actor": "author", "data": {
                      "task": "test-task", "artifacts": {"source.txt": {"sha256": stamp}}}}]
        (folder / "preservation-error.json").write_text(
            json.dumps({"workspace_retained": True, "error": "OSError"}))
        coordinator = SimpleNamespace(private=private, record=self.record,
                                      _review_copy_retry_at={})
        return private, folder, workspace, base, state, events, coordinator

    def test_recovered_source_binds_and_times_stop_to_first_lookup(self):
        private, folder, _workspace, base, state, events, coordinator = \
            self.build_fixture("timed")
        with patch.object(self.record, "read_state", return_value=state):
            start = monotonic()
            with self.assertRaises(FileNotFoundError):
                inspect_contribution(self.record, "timed", "reviewer")
            failed_lookup = monotonic() - start
            start = monotonic()
            with (patch.object(self.record, "read_events_slice",
                               side_effect=lambda start, end=None: (state, events[start:end], "")),
                  patch.object(home_work.time, "time", return_value=123_456)):
                Coordinator.recover_missing_review_copy(coordinator)
            report = inspect_contribution(self.record, "timed", "reviewer")
            recovery_and_lookup = monotonic() - start
            with self.assertRaisesRegex(ValueError, "different, awake"):
                source(self.record, "timed", "author")
        self.assertEqual(report["status"], "inspection")
        self.assertEqual(report["paths"], ["source.txt"])
        self.assertEqual(report["base"], base)
        saved = json.loads((folder / "contribution.json").read_text())
        self.assertEqual(saved["base"], base)
        self.assertNotEqual(saved["commit"], base)
        self.assertEqual(report["contribution"], saved["commit"])
        self.assertEqual(saved["recovered_at"], 123_456)
        self.assertEqual(report["recovered_at"], saved["recovered_at"])
        self.assertFalse(home_work.recover_contribution(
            self.record, private, "timed", state, events,
            wide_reports=False, private_review_notes=False))
        print(f"Recovery-time fixture: failed lookup {failed_lookup:.3f}s, "
              f"recovery and lookup {recovery_and_lookup:.3f}s")

    def test_recovery_refuses_incomplete_evidence(self):
        variants = ("fingerprint", "base", "retained")
        for variant in variants:
            with self.subTest(variant=variant):
                run = f"refuse-{variant}"
                private, folder, _workspace, base, state, events, coordinator = \
                    self.build_fixture(run)
                saved_path = folder / "preservation.json"
                saved = json.loads(saved_path.read_text())
                if variant == "fingerprint":
                    saved["rescue"]["fingerprint"] = "0" * 64
                    saved_path.write_text(json.dumps(saved))
                elif variant == "base":
                    state["life"]["runs"][run]["source_head"] = "0" * 40
                else:
                    (folder / "preservation-error.json").write_text(
                        json.dumps({"workspace_retained": False, "error": "OSError"}))
                with (patch.object(self.record, "read_state", return_value=state),
                      patch.object(self.record, "read_events_slice",
                                   side_effect=lambda start, end=None: (state, events[start:end], ""))):
                    Coordinator.recover_missing_review_copy(coordinator)
                self.assertFalse((folder / "contribution.json").exists())
                refusal = json.loads(
                    (folder / "contribution-recovery-refused.json").read_text())
                self.assertTrue(refusal["reason"])
                self.assertEqual(refusal["evidence"],
                                 hashlib.sha256(saved_path.read_bytes()).hexdigest())
