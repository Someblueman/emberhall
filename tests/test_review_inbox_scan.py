import tempfile
import unittest
from pathlib import Path

from scripts.review_inbox_scan import classify, scan


class ReviewInboxScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "house-home"
        self.home.mkdir()

    def make_run(self, run, *files):
        run_dir = self.home / run
        run_dir.mkdir(parents=True, exist_ok=True)
        for rel in files:
            target = run_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("{}")
        return run_dir

    def item(self, run, wait=100, status="pending"):
        return {"id": f"{run}-review", "review_run": run, "status": status,
                "wait_seconds": wait}

    def test_integrable_when_contribution_present(self):
        self.make_run("aaaa", "contribution.json")
        status, _ = classify(self.home, "aaaa")
        self.assertEqual(status, "integrable")

    def test_dead_after_preservation_error(self):
        self.make_run("bbbb", "preservation-error.json", "preservation.json")
        status, _ = classify(self.home, "bbbb")
        self.assertEqual(status, "dead")

    def test_dead_when_archive_only(self):
        self.make_run("cccc", "preservation.json", "archive/archive.zip")
        status, _ = classify(self.home, "cccc")
        self.assertEqual(status, "dead")

    def test_unknown_without_record(self):
        status, _ = classify(self.home, "dddd")
        self.assertEqual(status, "unknown")

    def test_scan_counts_and_stale_flag(self):
        self.make_run("aaaa", "contribution.json")
        self.make_run("bbbb", "preservation-error.json")
        page = {"items": [self.item("aaaa", wait=10), self.item("bbbb", wait=900000)]}
        lines, counts = scan(page, self.home)
        self.assertEqual(counts, {"integrable": 1, "dead": 1, "unknown": 0})
        self.assertTrue(any("STALE>72h" in line for line in lines))
        self.assertIn("summary integrable=1 dead=1 unknown=0", lines[-1])


if __name__ == "__main__":
    unittest.main()
