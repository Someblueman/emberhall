"""The integration planner scopes only committed single-script edits."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from house.integrate import check_plan
from house.testrun import SUITE_ARGS


HALL = "site/hall-in-words.js"
DOM = "site/dom-patch.js"
FOUNDATION = "foundation", [[sys.executable, *SUITE_ARGS]]


class IntegrationScopeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="house-integration-scope-")
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Integration scope test")
        self.git("config", "user.email", "test@local")
        self.git("config", "core.fileMode", "true")
        self.write("README.md", "Emberhall\n")
        self.without_hall = self.commit("Baseline without the Hall script")
        self.hall = self.write(HALL, "const hall = 1;\n")
        self.dom = self.write(DOM, "const dom = 1;\n")
        self.base = self.commit("Baseline with the Hall and dom-patch scripts")

    def git(self, *args):
        result = subprocess.run(["git", *args], cwd=self.repo, capture_output=True,
                                text=True, check=True)
        return result.stdout.strip()

    def write(self, path, text):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target

    def commit(self, message):
        self.git("add", "-A")
        self.git("-c", "commit.gpgsign=false", "commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def test_committed_edit_selects_syntax_and_behavior_checks(self):
        self.hall.write_text("const hall = 2;\n", encoding="utf-8")
        head = self.commit("Edit the Hall script")
        self.assertEqual(check_plan(self.repo, self.base, head), ("site:hall-in-words", [
            ["node", "--check", HALL],
            [sys.executable, "-m", "unittest", "-v", "tests.test_hall_in_words"],
        ]))

    def test_dom_patch_edit_selects_syntax_and_behavior_checks(self):
        self.dom.write_text("const dom = 2;\n", encoding="utf-8")
        head = self.commit("Edit the dom-patch script")
        self.assertEqual(check_plan(self.repo, self.base, head), ("site:dom-patch", [
            ["node", "--check", DOM],
            [sys.executable, "-m", "unittest", "-v", "tests.test_dom_patch"],
        ]))

    def test_two_mapped_edits_keep_foundation(self):
        self.hall.write_text("const hall = 2;\n", encoding="utf-8")
        self.dom.write_text("const dom = 2;\n", encoding="utf-8")
        head = self.commit("Edit both mapped scripts")
        self.assertEqual(check_plan(self.repo, self.base, head), FOUNDATION)

    def test_unknown_runtime_and_mixed_changes_keep_foundation(self):
        self.write("site/another-room.js", "const room = 1;\n")
        unmapped = self.commit("Edit an unmapped room")
        self.assertEqual(check_plan(self.repo, self.base, unmapped), FOUNDATION)
        self.hall.write_text("const hall = 2;\n", encoding="utf-8")
        mixed = self.commit("Edit the Hall alongside the unmapped room")
        self.assertEqual(check_plan(self.repo, self.base, mixed), FOUNDATION)
        self.write("house/runtime.py", "VERSION = 1\n")
        runtime = self.commit("Edit the runtime")
        self.assertEqual(check_plan(self.repo, mixed, runtime), FOUNDATION)

    def test_structural_changes_and_no_edit_keep_foundation(self):
        self.assertEqual(check_plan(self.repo, self.base, self.base), FOUNDATION)
        self.assertEqual(check_plan(self.repo, self.without_hall, self.base), FOUNDATION)
        self.hall.chmod(0o755)
        executable = self.commit("Make the Hall script executable")
        self.assertEqual(check_plan(self.repo, self.base, executable), FOUNDATION)
        self.hall.unlink()
        deleted = self.commit("Delete the Hall script")
        self.assertEqual(check_plan(self.repo, self.base, deleted), FOUNDATION)
        self.hall.symlink_to("../README.md")
        symlink = self.commit("Replace the Hall script with a link")
        self.assertEqual(check_plan(self.repo, self.base, symlink), FOUNDATION)
