"""Exercise the preparation command with a real Git delta and export receipt."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1]


class PrepareDependencyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.parent = Path(temporary.name).resolve()
        self.room = self.parent / "room"
        self.room.mkdir()
        self.scratch = self.parent / "scratch"
        self.scratch.mkdir()
        self.git(self.room, "init", "-q")
        (self.room / "prerequisite.txt").write_text("original\n")
        (self.room / "obsolete.txt").write_text("remove this\n")
        (self.room / "follow-up.txt").write_text("starting point\n")
        self.commit(self.room, "starting point")
        self.base = self.git(self.room, "rev-parse", "HEAD").strip()
        self.git(self.room, "checkout", "--detach", self.base)

        earlier = self.parent / "earlier"
        self.git(self.parent, "clone", "--quiet", str(self.room), str(earlier))
        (earlier / "prerequisite.txt").write_text("earlier change\n")
        (earlier / "obsolete.txt").unlink()
        (earlier / "binary").write_bytes(bytes(range(256)))
        self.commit(earlier, "earlier change")
        self.expected = self.git(earlier, "rev-parse", "HEAD").strip()
        patch = self.git(earlier, "diff", "--binary", "--full-index", self.base, self.expected, raw=True)
        digest = hashlib.sha256(patch).hexdigest()
        self.patch_path = self.room / ".git" / f"salvage-earlier-{digest}.patch"
        self.patch_path.write_bytes(patch)
        (self.room / ".git/export.json").write_text(json.dumps({
            "status": "exported", "run": "earlier", "base": self.base,
            "contribution": self.expected, "path": str(self.patch_path.relative_to(self.room)),
            "selected_paths": ["binary", "obsolete.txt", "prerequisite.txt"],
            "patch_bytes": len(patch), "patch_sha256": digest,
        }))
        client = self.room / ".house-client"
        client.write_text(
            "#!/bin/sh\n"
            '[ "$*" = "integrate earlier --export-patch --as builder --request fixture-prepare" ] || exit 3\n'
            "cat .git/export.json\n"
        )
        client.chmod(0o700)

    def git(self, path, *args, raw=False):
        return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args], cwd=path,
                              capture_output=True, check=True, text=not raw).stdout

    def commit(self, path, message):
        self.git(path, "add", "-A")
        self.git(path, "-c", "user.name=Fixture", "-c", "user.email=fixture@local",
                 "-c", "commit.gpgsign=false", "commit", "-qm", message)

    def prepare(self, *, expected=None, own="follow-up.txt"):
        return subprocess.run(
            [sys.executable, "-m", "house.prepare_dependency", "earlier",
             "--expect-source", expected or self.expected, "--as", "builder",
             "--request", "fixture-prepare", "--own", own, "--parent", str(self.scratch)],
            cwd=self.room, env={**os.environ, "PYTHONPATH": str(SOURCE)},
            capture_output=True, text=True, timeout=30,
        )

    def test_preparation_stages_only_prerequisite_in_copy(self):
        (self.room / "follow-up.txt").write_text("work in progress\n")
        (self.room / "local-only.txt").write_text("private scratch\n")
        before = self.git(self.room, "status", "--porcelain")
        result = self.prepare()
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        checkout = Path(receipt["checkout"])
        self.assertEqual(receipt["starting_source"], self.base)
        self.assertEqual(receipt["prerequisite_source"], self.expected)
        self.assertEqual((checkout / "prerequisite.txt").read_text(), "earlier change\n")
        self.assertEqual((checkout / "binary").read_bytes(), bytes(range(256)))
        self.assertFalse((checkout / "obsolete.txt").exists())
        self.assertFalse((checkout / "local-only.txt").exists())
        self.assertEqual((checkout / "follow-up.txt").read_text(), "starting point\n")

        (checkout / "follow-up.txt").write_text("follow-up to carry back\n")
        self.assertEqual(self.git(checkout, "diff", "--name-only").splitlines(), ["follow-up.txt"])
        self.assertEqual(self.git(checkout, "diff", "--cached", "--name-only").splitlines(),
                         ["binary", "obsolete.txt", "prerequisite.txt"])
        self.assertEqual(self.git(self.room, "status", "--porcelain"), before)
        self.assertEqual(self.git(self.room, "rev-parse", "HEAD").strip(), self.base)
        self.assertEqual((self.room / "follow-up.txt").read_text(), "work in progress\n")

    def test_wrong_identity_and_overlap_create_no_checkout(self):
        wrong = self.prepare(expected=self.base)
        self.assertEqual(wrong.returncode, 2)
        self.assertIn("exact requested contribution", wrong.stderr)
        overlap = self.prepare(own="BINARY/nested.txt")
        self.assertEqual(overlap.returncode, 2)
        self.assertIn("overlaps owned path", overlap.stderr)
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_same_size_patch_change_is_rejected(self):
        original = self.patch_path.read_bytes()
        self.patch_path.write_bytes(b"?" + original[1:])
        result = self.prepare()
        self.assertEqual(result.returncode, 2)
        self.assertIn("patch bytes differ", result.stderr)
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_conflicting_new_base_removes_partial_copy(self):
        (self.room / "prerequisite.txt").write_text("different change\n")
        self.commit(self.room, "different source")
        before = self.git(self.room, "status", "--porcelain")
        result = self.prepare()
        self.assertEqual(result.returncode, 2)
        self.assertIn("git apply failed", result.stderr)
        self.assertEqual(list(self.scratch.iterdir()), [])
        self.assertEqual(self.git(self.room, "status", "--porcelain"), before)
        self.assertEqual((self.room / "prerequisite.txt").read_text(), "different change\n")
