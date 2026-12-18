"""Replay source moves with actual commits and acceptance in disposable houses."""
import importlib
import os
import time
import unittest
from unittest.mock import patch

from house.home_work import git
from tests import test_integrate
from tests.support import HouseCase

integration = importlib.import_module("house.integrate")


@unittest.skipIf(os.environ.get("EMBERHALL_CANDIDATE_SANDBOX") == "1",
                     "host-only sandbox boundary fixture cannot nest macOS sandboxes")
class CombinationTests(HouseCase):

    def setUp(self):
        super().setUp()
        self.record.append("arrive", "watch-keeper", {"name": "Clock"})
        (self.repo / "tests").mkdir()
        (self.repo / "tests/test_document.py").write_text(
            "import pathlib, unittest\n"
            "class Document(unittest.TestCase):\n"
            " def test_document(self):\n"
            "  self.assertIn(pathlib.Path('document.txt').read_text(), ('base\\n', 'first\\n'))\n"
            "  self.assertFalse(pathlib.Path('break-check').exists())\n")
        (self.repo / "document.txt").write_text("base\n")
        self.base = self.commit("Initial source")
        self.private = self.record.common / "house-home"
        self.private.mkdir()

    candidate = test_integrate.IntegrationTests.candidate

    def commit(self, message):
        git(self.repo, "add", ".")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test",
            "-c", "user.email=test@local", "commit", "-m", message)
        return git(self.repo, "rev-parse", "HEAD")

    def replay(self, move, failure=None, implementation=integration, *, path="document.txt"):
        self.candidate("one", "first\n", path=path)
        tested_trees = []
        moved_heads = []
        actual_check = implementation.test_sandbox.run

        def check(command, *, cwd, **kwargs):
            tested_trees.append(git(cwd, "rev-parse", "HEAD^{tree}"))
            result = actual_check(command, cwd=cwd, **kwargs)
            if len(tested_trees) == 1:
                (self.repo / move).parent.mkdir(parents=True, exist_ok=True)
                (self.repo / move).write_text("unrelated source change\n")
                moved_heads.append(self.commit("First shared source move"))
            if len(tested_trees) == 2 and failure == "second move":
                (self.repo / "second-move").write_text("another change\n")
                moved_heads.append(self.commit("Second shared source move"))
            return result

        started = time.perf_counter()
        with patch.object(implementation.test_sandbox, "run", side_effect=check):
            if failure:
                expected = {
                    "old path": "shared source changed",
                    "overlap": "overlapping paths",
                    "checks": "combined checks failed",
                    "second move": "shared source changed",
                }
                with self.assertRaisesRegex(ValueError, expected[failure]):
                    implementation.integrate(self.record, "one", "alice", publish=True)
                self.assertEqual(git(self.repo, "rev-parse", "HEAD"), moved_heads[-1])
                self.assertEqual(len(list(self.private.glob("integration-*.tests.log"))),
                                 len(tested_trees))
            else:
                result = implementation.integrate(self.record, "one", "alice", publish=True)
                self.assertEqual(result["status"], "integrated")
                self.assertEqual(result["combined_review"], {
                    "original_base": self.base, "new_base": moved_heads[0],
                    "checked_tree": tested_trees[-1],
                })
                self.assertEqual(git(self.repo, "rev-parse", "HEAD^{tree}"), tested_trees[-1])
                self.assertEqual((self.repo / move).read_text(), "unrelated source change\n")
        self.assertEqual(len(tested_trees), 1 if failure in {"overlap", "old path"} else 2)
        return len(tested_trees), time.perf_counter() - started

    def test_first_disjoint_move(self):
        self.replay("docs/HOME.md")

    def test_second_disjoint_move_fixture(self):
        self.replay("projects/signal-garden/README.md")

    def test_overlap_preserves_source(self):
        self.replay("document.txt", "overlap")

    def test_file_directory_collision_preserves_source(self):
        self.replay("nested", "overlap", path="nested/document.txt")

    def test_failing_checks_preserve_source(self):
        self.replay("break-check", "checks")

    def test_another_move_preserves_source(self):
        self.replay("keeper-note", "second move")
