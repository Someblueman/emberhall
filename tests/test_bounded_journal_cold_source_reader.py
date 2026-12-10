"""Exercise real Git review reads on a disposable retained contribution."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from scripts.bounded_journal_cold_source_reader import compare, read_review


def git(repo, *args, data=None):
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=Fixture", "-c", "user.email=fixture@local", *args],
        input=data, capture_output=True, check=True,
    ).stdout.decode().strip()


def revision(repo, content, parent=None):
    blob = git(repo, "hash-object", "-w", "--stdin", data=content)
    tree = git(repo, "mktree", data=f"100644 blob {blob}\tchanged.txt\n".encode())
    args = ["commit-tree", tree, "-m", "Fixture"]
    if parent is not None:
        args.extend(["-p", parent])
    return git(repo, *args)


class ColdSourceReaderTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.base_repo = self.root / "base.git"
        git(self.root, "init", "--bare", "--template=", str(self.base_repo))
        self.base = revision(self.base_repo, b"before\n")
        self.run = self.root / ("a" * 32)
        self.run.mkdir()
        source = self.run / "forming.git"
        git(self.root, "init", "--bare", "--template=", str(source))
        alternate = source / "objects/info/alternates"
        alternate.write_text(str(self.base_repo / "objects") + "\n")
        self.head = revision(source, b"after\n", self.base)
        (source / "HEAD").write_text(self.head + "\n")
        git(source, "repack", "-a", "-d", "--local")
        self.original_dependency = self.root / "former-base.git" / "objects"
        alternate.write_text(str(self.original_dependency) + "\n")
        self.source = source.rename(self.run / f"source-{self.head}.git")
        (self.run / "contribution.json").write_text(json.dumps({
            "base": self.base, "commit": self.head, "retained_source": "git-objects-v1",
        }))
        (self.run / "integration.json").write_text(json.dumps({
            "run": self.run.name, "contribution": self.head, "status": "integrated", "test_exit": 0,
        }))
        self.work = self.root / "work"
        self.work.mkdir()

    def test_cold_review_reads_exact_diff_from_original_base_and_head(self):
        result = compare(self.run, self.base_repo, self.base, self.work)
        self.assertEqual(result["base"], self.base)
        self.assertEqual(result["head"], self.head)
        self.assertEqual(result["changed_paths"], ["changed.txt"])
        diff = (self.work / "cold.diff").read_bytes()
        self.assertIn(b"-before\n+after\n", diff)
        self.assertEqual(diff, (self.work / "hot.diff").read_bytes())
        cold = self.work / "cold" / self.run.name / self.source.name
        self.assertEqual(len(list((cold / "objects/pack").glob("*.pack"))), 1)
        self.assertFalse((self.work / "hot" / self.run.name / self.source.name).exists())
        self.assertEqual(result["hot_source_bytes_after"], 0)
        self.assertEqual(result["hot_source_bytes_before"], result["cold_source_bytes_after"])
        self.assertEqual((self.source / "objects/info/alternates").read_text(),
                         str(self.original_dependency) + "\n")

    def test_missing_original_base_fails(self):
        other = self.root / "different.git"
        git(self.root, "init", "--bare", "--template=", str(other))
        revision(other, b"unrelated\n")
        with self.assertRaises(subprocess.CalledProcessError):
            compare(self.run, other, self.base, self.work)

    def test_wrong_head_fails_even_when_git_can_read_it(self):
        compare(self.run, self.base_repo, self.base, self.work)
        cold = self.work / "cold" / self.run.name / self.source.name
        (cold / "HEAD").write_text(self.base + "\n")
        with self.assertRaisesRegex(ValueError, "retained contribution identity changed"):
            read_review(cold, self.base_repo, {"base": self.base, "commit": self.head},
                        self.work / "wrong-head.diff")

    def test_mismatched_independently_recorded_base_fails(self):
        with self.assertRaisesRegex(ValueError, "contribution identity changed"):
            compare(self.run, self.base_repo, self.head, self.work)
