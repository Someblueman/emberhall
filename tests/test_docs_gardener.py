from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/docs_gardener.py"


class DocsGardenerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.git("init", "-q")
        self.write("docs/README.md", "- `skills/`\n- [Existing](skills/old.md)\n")
        self.write("docs/skills/README.md", "# Skills\n")
        self.write("docs/skills/old.md", "# Existing guide\n")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "Fixture")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def write(self, path, contents):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(contents, encoding="utf-8")

    def append_index(self, line):
        with (self.root / "docs/README.md").open("a", encoding="utf-8") as index:
            index.write(line + "\n")

    def run_checker(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.root,
                              check=False, capture_output=True, text=True)

    def test_accepts_correctly_indexed_guide_and_filed_report(self):
        self.write("docs/skills/review-guide.md", "# Review a source change\n")
        self.append_index("- [Review a source change](skills/review-guide.md)")
        report = "evidence/native-residents/recovery-trial.md"
        self.write(report, "# Trial report\n")
        result = self.run_checker("--artifact", report)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_prose_mention_is_not_an_index_entry(self):
        self.write("docs/skills/recovery.md", "# How to recover\n")
        self.append_index("See [this guide](skills/recovery.md) for recovery steps.")
        result = self.run_checker()
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing document entry for docs/skills/recovery.md", result.stdout)

    def test_detects_indexed_report_under_docs(self):
        self.write("docs/skills/REVIEW-20261208.md", "# Review of one task\n")
        self.append_index("- [Review](skills/REVIEW-20261208.md)")
        result = self.run_checker()
        self.assertEqual(result.returncode, 1)
        self.assertIn("docs/skills/REVIEW-20261208.md: file the task report", result.stdout)

    def test_detects_report_heading_and_explicit_misfiling(self):
        self.write("docs/skills/recovery.md", "# Independent trial for one task\n")
        result = self.run_checker("--artifact", "docs/skills/recovery.md")
        self.assertEqual(result.returncode, 1)
        self.assertIn("docs/skills/recovery.md: file the task report", result.stdout)
        self.assertEqual(result.stdout.count("docs/skills/recovery.md:"), 1)
        self.assertIn("file the task report", self.run_checker().stdout)

    def test_detects_deleted_target_and_new_broken_link(self):
        (self.root / "docs/skills/old.md").unlink()
        self.write("docs/skills/README.md", "- `tool_name` ([guide](missing.md))\n")
        result = self.run_checker()
        self.assertEqual(result.returncode, 1)
        self.assertIn("stale entry for docs/skills/old.md", result.stdout)
        self.assertIn("stale entry for docs/skills/missing.md", result.stdout)

    def test_checks_staged_guide_against_a_prior_commit(self):
        self.write("docs/skills/recovery.md", "# How to recover\n")
        self.git("add", "docs/skills/recovery.md")
        result = self.run_checker("--base", "HEAD")
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing document entry for docs/skills/recovery.md", result.stdout)


if __name__ == "__main__":
    unittest.main()
