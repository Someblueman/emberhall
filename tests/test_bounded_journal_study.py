"""Regression tests for the disposable storage study."""
from pathlib import Path
import json
import shutil
import tempfile
import unittest

from scripts import bounded_journal_study as study


class BoundedJournalStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.bundle, cls.anchor, cls.head, cls.runs, cls.sampled_at, cls.since = study.fixture(
            Path(directory.name) / "sample")

    def run_copy(self, target, *, journal=True, runs=None, dated=True):
        return study.run_study(
            target, bundle=self.bundle if journal else None,
            anchor=self.anchor if journal else None, head=self.head if journal else None,
            runs=runs, observed_at=self.sampled_at, since=self.since if dated else None)

    def test_full_copy_preserves_history_receipts_and_retained_files(self):
        with tempfile.TemporaryDirectory() as directory:
            scratch = Path(directory)
            source_before = study.fingerprint(self.runs)
            report = self.run_copy(scratch, runs=self.runs)
            self.assertEqual(study.fingerprint(self.runs), source_before)
            self.assertEqual(report["checks"], {"coverage": "pass", "replay": "pass", "size": "pass"})
            self.assertEqual(report["journal"]["source"]["head"], self.head)
            self.assertEqual(report["journal"]["source"]["tail_events"], study.TAIL)
            self.assertEqual(report["journal"]["source"]["receipt_checks"], 3)
            self.assertGreater(report["candidate"]["net_journal_bytes_per_day"]["cold"], 0)
            counts = report["closed_runs"]["checks"]
            self.assertEqual(counts["receipts"], 3)
            self.assertEqual(counts["measured_empty_mailboxes"], 1)
            self.assertEqual(counts["measured_requests"], 6)
            self.assertEqual(counts["mailbox_seconds"], 87)
            self.assertEqual(counts["voluntary_seconds"], 60)

            candidate = scratch / "candidate" / "runs"
            old, held, recent, empty = (candidate / format(i, "032x") for i in range(1, 5))
            self.assertFalse((old / "opencode.db").exists())
            self.assertEqual({e["name"] for e in study.archive.list_entries(old / "archive")},
                             {"mailbox/" + format(i, "064x") + ".json" for i in (1, 2)}
                             | {"jobs/result.json"})
            for run in (held, recent, empty):
                self.assertTrue((run / "stdout.jsonl").is_file())
                self.assertTrue((run / "opencode.db").is_file())
                self.assertTrue((run / "jobs" / "result.json").is_file())

            for label in ("stock", "candidate"):
                sizes = report[label]["included_bytes"]
                self.assertEqual(sizes["total"], study.narrow.store_bytes(scratch / label))
                self.assertEqual(sizes["total"], sizes["hot"] + sizes["cold"])
                self.assertEqual(report[label]["hot_bytes_over_cap"], 0)
                run_root = scratch / label / "runs"
                self.assertTrue((run_root / "copies" / "retained-copy").is_file())
                expected = {
                    "manifest": (run_root / "manifest.json").stat().st_size,
                    "stdout": sum(p.stat().st_size for p in run_root.glob("*/stdout.jsonl")),
                    "opencode_database": sum(p.stat().st_size for p in run_root.glob("*/opencode.db")),
                    "jobs": sum(p.stat().st_size for p in run_root.glob("*/jobs/result.json")),
                }
                if label == "stock":
                    expected["mailbox"] = sum(p.stat().st_size for p in run_root.glob("*/mailbox/*.json"))
                by_kind = report["closed_runs"]["hot_bytes_by_kind"][label]
                self.assertEqual(by_kind, expected)
                self.assertEqual(sum(by_kind.values()), report["closed_runs"]["bytes"][label]["hot"])
            self.assertGreaterEqual(report["scratch_peak_observed_bytes"],
                                    study.narrow.store_bytes(scratch))

            undated = report["closed_runs"]["additional_retained_copies"]
            undated["added_in_window_bytes"] = None
            partial = study.summarize(report["journal"], report["closed_runs"], 7, False, 0)
            self.assertIsNone(partial["candidate"]["projected_total_bytes"])
            self.assertEqual(partial["checks"]["size"], "unverified")
            run_hot = report["closed_runs"]["bytes"]["candidate"]["hot"]
            report["journal"]["bytes"]["candidate"]["hot"] = study.HOT_CAP - run_hot + 1
            oversized = study.summarize(report["journal"], report["closed_runs"], 7, False, 0)
            self.assertEqual(oversized["checks"]["size"], "fail")
            self.assertEqual(oversized["candidate"]["hot_bytes_over_cap"], 1)

    def test_independent_inputs_show_missing_and_undated_as_unverified(self):
        with tempfile.TemporaryDirectory() as directory:
            scratch = Path(directory)
            journal_only = scratch / "journal-only"
            journal_only.mkdir()
            only_journal = self.run_copy(journal_only, dated=False)
            self.assertIsNone(only_journal["closed_runs"])
            self.assertIsNone(only_journal["candidate"]["net_journal_bytes_per_day"])
            self.assertEqual(only_journal["checks"],
                             {"coverage": "unverified", "replay": "pass", "size": "unverified"})

            runs_only = scratch / "runs-only"
            runs_only.mkdir()
            only_runs = self.run_copy(runs_only, journal=False, runs=self.runs)
            self.assertIsNone(only_runs["journal"])
            self.assertEqual(only_runs["checks"],
                             {"coverage": "unverified", "replay": "unverified", "size": "unverified"})
            self.assertEqual(only_runs["closed_runs"]["checks"]["removed_diagnostic_bytes"], 0)

    def test_missing_mailbox_and_corrupt_archive_are_distinct(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runs = root / "copies"
            shutil.copytree(self.runs, runs)
            shutil.rmtree(runs / format(4, "032x") / "mailbox")
            scratch = root / "scratch"
            scratch.mkdir()
            counts = self.run_copy(scratch, journal=False, runs=runs)["closed_runs"]["checks"]
            self.assertEqual(counts["missing_mailboxes"], 1)
            self.assertEqual(counts["measured_empty_mailboxes"], 0)
            damaged = runs / format(1, "032x") / "archive" / study.archive.ARCHIVE_NAME
            with damaged.open("ab") as output:
                output.write(b"damaged")
            scratch = root / "corrupt"
            scratch.mkdir()
            with self.assertRaises(study.archive.ArchiveCorruptionError):
                self.run_copy(scratch, journal=False, runs=runs)

    def test_same_head_and_count_cannot_hide_different_ordered_events(self):
        stock = None, {}, [{"id": "a"}, {"id": "b"}], "head", {}
        reordered = None, {}, [{"id": "b"}, {"id": "a"}], "head", {}
        with self.assertRaisesRegex(study.ReplayFailure, "canonical event 1 differs"):
            study.event_parity(stock, reordered)

    def test_manifest_cannot_point_outside_the_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            row = {"sampled_at": study.date(self.sampled_at), "scope": "sample",
                   "runs": {"../escape": {}}, "copies": {}}
            (root / "manifest.json").write_text(json.dumps(row))
            with self.assertRaisesRegex(ValueError, "invalid closed-run copy manifest"):
                study.read_manifest(root)
