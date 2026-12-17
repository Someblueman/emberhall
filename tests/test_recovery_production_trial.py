"""Exercise provenance checks at the production recovery entry point."""

import json
from subprocess import CalledProcessError
from unittest.mock import patch

from house import home_work
from house.home import write_private
from house.integrate import inspect_contribution
from tests import test_home_contribution_recovery as recovery


class ProductionRecoveryTrial(recovery.MissingReviewCopyTests):
    def test_restores_exact_finished_bytes_for_independent_inspection(self):
        self.assertFalse(self.report.exists())
        self.assertTrue(self.recover())
        saved = json.loads(self.report.read_text())
        git = home_work.git
        self.assertEqual(git(self.room, "rev-parse", saved["commit"] + "^"), self.base)
        self.assertEqual(git(self.room, "show", saved["commit"] + ":source.txt"), "finished")
        with patch.object(self.record, "read_state", return_value=self.state):
            self.assertEqual(
                inspect_contribution(self.record, self.run, "reviewer")["paths"], ["source.txt"]
            )

    def test_refuses_rescue_workspace_for_another_run(self):
        path = self.folder / "preservation.json"
        saved = json.loads(path.read_text())
        saved["workspace"] = "residents/other-run"
        write_private(path, saved)
        with self.assertRaisesRegex(ValueError, "does not match the run"):
            self.recover()
        self.assertFalse(self.report.exists())

    def test_refuses_fingerprint_without_the_original_rescue_ref(self):
        path = self.folder / "preservation.json"
        saved = json.loads(path.read_text())
        saved["rescue"]["fingerprint"] = "0" * 64
        write_private(path, saved)
        with self.assertRaisesRegex(CalledProcessError, "refs/rescues/stopped"):
            self.recover()
        self.assertFalse(self.report.exists())

    def test_refuses_checkpoint_with_a_different_existing_parent(self):
        git = home_work.git
        identity = ("-c", "user.name=Test", "-c", "user.email=test@local",
                    "-c", "commit.gpgsign=false")
        git(self.room, "add", "source.txt")
        tree = git(self.room, "write-tree")
        original_tree = git(self.room, "rev-parse", self.base + "^{tree}")
        other = git(self.room, *identity, "commit-tree", original_tree, "-p", self.base,
                    "-m", "Different parent")
        candidate = git(self.room, *identity, "commit-tree", tree, "-p", other,
                        "-m", "Recovered bytes with wrong parent")
        git(self.room, "update-ref", "HEAD", candidate, self.base)
        saved = json.loads((self.folder / "preservation.json").read_text())
        write_private(self.folder / "contribution-recovery-pending.json", {
            "base": self.base, "fingerprint": saved["rescue"]["fingerprint"], "commit": candidate,
        })
        with self.assertRaisesRegex(ValueError, "recovery candidate parent changed"):
            self.recover()
        self.assertFalse(self.report.exists())
