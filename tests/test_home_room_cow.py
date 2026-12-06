"""Disposable checks for the controller's private source-room copies."""
import errno
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from house.home_work import _clonefile, git, room
from house.opencode_tool import validate_workspace


class PrivateRoomCopies(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        source = self.root / "source"
        source.mkdir()
        git(source, "init", "--quiet")
        self.private = source / ".git" / "house-home"
        self.private.mkdir()
        self.record = SimpleNamespace(root=source, common=source / ".git",
                                      read_state=lambda: {})
        self.base = self.commit(source, "first version")

        # An unrelated ref must never become part of the room's object store.
        git(source, "checkout", "--quiet", "--orphan", "private-record")
        self.unrelated = self.commit(source, "unrelated object")
        git(source, "checkout", "--quiet", "--detach", self.base)
        self.branch = git(source, "for-each-ref", "--format=%(refname:short)",
                          "--contains", self.base, "refs/heads")
        git(source, "checkout", "--quiet", self.branch)

    @staticmethod
    def commit(path, content):
        (path / "notes.txt").write_text(content)
        git(path, "add", "notes.txt")
        git(path, "-c", "user.name=Room Trial", "-c", "user.email=room@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", content)
        return git(path, "rev-parse", "HEAD")

    def check_independent_room(self, workspace, base):
        validate_workspace(workspace)
        self.assertEqual(git(workspace, "rev-parse", "HEAD"), base)
        self.assertEqual(git(workspace, "remote"), "")
        self.assertFalse((workspace / ".git/objects/info/alternates").exists())
        self.assertEqual(git(workspace, "rev-list", "--all"), base)
        with self.assertRaises(subprocess.CalledProcessError):
            git(workspace, "cat-file", "-e", self.unrelated)

    @unittest.skipUnless(sys.platform == "darwin", "requires macOS clonefile")
    def test_native_seed_reuse_and_replacement_leave_independent_rooms(self):
        probe = self.root / "probe"
        probe.mkdir()
        (probe / "data").write_bytes(b"probe")
        try:
            _clonefile(probe, self.root / "probe-copy")
        except OSError as error:
            if error.errno in (errno.ENOTSUP, errno.EXDEV):
                self.skipTest("filesystem lacks copy-on-write cloning")
            raise

        first = room(self.record, self.private, "first", self.base)
        seed = self.private / "room-seed/source"
        self.check_independent_room(first, self.base)
        with patch("house.home_work._clone_room", side_effect=AssertionError("seed was not reused")):
            second = room(self.record, self.private, "second", self.base)
        self.check_independent_room(second, self.base)
        self.assertNotEqual((first / "notes.txt").stat().st_ino,
                            (seed / "notes.txt").stat().st_ino)
        self.commit(first, "private edit")
        self.assertEqual((second / "notes.txt").read_text(), "first version")
        self.assertEqual((seed / "notes.txt").read_text(), "first version")
        newer = self.commit(self.record.root, "next source version")
        third = room(self.record, self.private, "third", newer)
        validate_workspace(third)
        self.assertEqual(git(seed, "rev-parse", "HEAD"), newer)
        self.assertEqual(git(third, "rev-parse", "HEAD"), newer)
        git(first, "fsck", "--full")
        git(second, "fsck", "--full")

    def test_clone_error_removes_partial_copy_and_falls_back(self):
        def incomplete_copy(source, target):
            target.mkdir()
            (target / "partial").touch()
            raise OSError(errno.ENOTSUP, "copy-on-write unavailable")

        with patch("house.home_work.sys.platform", "darwin"), patch(
                "house.home_work._clonefile", side_effect=incomplete_copy) as clone:
            workspace = room(self.record, self.private, "fallback", self.base)
        clone.assert_called_once()
        self.check_independent_room(workspace, self.base)
        self.assertEqual(list(workspace.parent.iterdir()), [workspace])
        self.assertFalse((self.private / "room-seed/source").exists())
