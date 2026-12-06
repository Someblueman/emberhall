"""Disposable checkout tests for the integration candidate's copy-on-write path."""

import errno
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from house.home_work import _clonefile, git
from house.integrate import _candidate_checkout


class IntegrationCandidateCopies(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.source = root / "source"
        self.source.mkdir()
        git(self.source, "init", "--quiet")
        (self.source / "notes.txt").write_text("clean source")
        git(self.source, "add", "notes.txt")
        git(self.source, "-c", "user.name=Trial", "-c", "user.email=trial@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "Clean source")
        self.base = git(self.source, "rev-parse", "HEAD")
        self.private = self.source / ".git" / "house-home"
        self.private.mkdir()

    def check_candidate(self, candidate):
        self.assertEqual(git(candidate, "rev-parse", "HEAD"), self.base)
        self.assertEqual(git(candidate, "remote"), "")
        self.assertFalse((candidate / ".git/objects/info/alternates").exists())
        git(candidate, "fsck", "--full")

    @unittest.skipUnless(sys.platform == "darwin", "requires macOS clonefile")
    def test_native_seed_is_reused_without_sharing_edits(self):
        try:
            _clonefile(self.source / "notes.txt", self.private / "probe")
        except OSError as error:
            if error.errno in (errno.ENOTSUP, errno.EXDEV):
                self.skipTest("filesystem lacks copy-on-write cloning")
            raise
        first = _candidate_checkout(self.source, self.private, self.base)
        with patch("house.integrate._clone_room", side_effect=AssertionError("fell back to Git clone")):
            second = _candidate_checkout(self.source, self.private, self.base)
        seed = self.private / "room-seed/source"
        self.assertNotEqual((second / "notes.txt").stat().st_ino,
                            (seed / "notes.txt").stat().st_ino)
        (first / "notes.txt").write_text("review edits")
        for checkout in (seed, second, self.source):
            self.assertEqual((checkout / "notes.txt").read_text(), "clean source")
        self.check_candidate(first)
        self.check_candidate(second)
        git(first, "-c", "user.name=Trial", "-c", "user.email=trial@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "--quiet", "-am", "Proposed edit")
        proposal = git(first, "rev-parse", "HEAD")
        git(second, "fetch", "--quiet", str(first), proposal)
        git(second, "merge", "--no-edit", proposal)
        self.assertEqual((second / "notes.txt").read_text(), "review edits")
        self.assertEqual(git(seed, "rev-parse", "HEAD"), self.base)
        self.assertEqual((seed / "notes.txt").read_text(), "clean source")

    def test_failed_copy_falls_back_to_independent_git_checkout(self):
        with patch("house.home_work.sys.platform", "darwin"), patch(
                "house.home_work._clonefile", side_effect=OSError(errno.ENOTSUP, "clone unavailable")
        ) as clone:
            candidate = _candidate_checkout(self.source, self.private, self.base)
        clone.assert_called_once()
        self.assertEqual((candidate / "notes.txt").read_text(), "clean source")
        self.assertFalse((self.private / "room-seed/source").exists())
        self.check_candidate(candidate)
