"""Reproduce a stopped run with a verified rescue and no review copy."""
import json
import subprocess
from unittest.mock import patch

from house.home import Coordinator
from house.home_work import git, room
from house.integrate import inspect_contribution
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
