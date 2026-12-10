"""Check the allocation report against disposable study layouts."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts import bounded_journal_disk_allocation as allocation


class BoundedJournalDiskAllocationTests(unittest.TestCase):
    def test_counts_retained_files_in_their_regions(self):
        with tempfile.TemporaryDirectory() as directory:
            scratch = Path(directory)
            layout = scratch / "candidate"
            cold = [layout / name for name in (
                "sealed/pack/base.pack", "runs/copies/backup", "runs/run/archive/manifest.json",
            )]
            hot = [layout / name for name in (
                "journal.git/objects/pack/tail.pack", "runs/manifest.json", "runs/run/jobs/archive/log",
            )]
            for path in [*hot, *cold, scratch / "input.bundle"]:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"x")

            with hot[0].open("r+b") as file:
                file.seek(1024 ** 2)
                file.write(b"x")
            expected = {"hot": 1024 ** 2 + 3, "cold": 3, "total": 1024 ** 2 + 6}
            result = allocation.layout_allocation(layout, expected)
            for region, paths in (("hot", hot), ("cold", cold)):
                self.assertEqual(result[region], {
                    "files": len(paths),
                    "logical_bytes": expected[region],
                    "allocated_file_bytes": sum(path.stat().st_blocks * 512 for path in paths),
                })
            self.assertEqual(result["total"]["files"], 6)
            self.assertEqual(result["total"]["allocated_file_bytes"],
                             result["hot"]["allocated_file_bytes"] + result["cold"]["allocated_file_bytes"])

    def test_refuses_wrong_region_even_when_total_matches(self):
        with tempfile.TemporaryDirectory() as directory:
            layout = Path(directory)
            (layout / "unexpected").write_bytes(b"abc")
            with self.assertRaisesRegex(ValueError, "hot logical bytes differ"):
                allocation.layout_allocation(layout, {"hot": 0, "cold": 3, "total": 3})

    def test_fixture_command_adds_allocation_to_the_normal_study(self):
        result = subprocess.run([sys.executable, str(Path(allocation.__file__)), "--fixture"],
                                check=True, capture_output=True, text=True)
        report = json.loads(result.stdout)
        self.assertEqual(report["checks"], {"coverage": "pass", "replay": "pass", "size": "pass"})
        disk = report["disk_allocation"]
        for label in ("stock", "candidate"):
            for region in ("hot", "cold", "total"):
                self.assertEqual(disk[label][region]["logical_bytes"], report[label]["included_bytes"][region])
            self.assertGreater(disk[label]["cold"]["allocated_file_bytes"], 0)
            self.assertEqual(disk[label]["allocated_hot_bytes_over_cap"], 0)


if __name__ == "__main__":
    unittest.main()
