"""Regression tests for the disposable storage study."""
from pathlib import Path
import json
import shutil
import tempfile
import unittest
from unittest.mock import patch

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
                self.assertFalse((run / "stdout.jsonl").exists())
                self.assertEqual(study.archive.read_entry(run / "archive", "logs/stdout.jsonl"),
                                 b"diagnostic for completed run\n" * 500)
                self.assertTrue((run / "opencode.db").is_file())
                self.assertTrue((run / "jobs" / "result.json").is_file())
            self.assertTrue((empty / "mailbox").is_dir())

            for label in ("stock", "candidate"):
                sizes = report[label]["included_bytes"]
                self.assertEqual(sizes["total"], study.narrow.store_bytes(scratch / label))
                self.assertEqual(sizes["total"], sizes["hot"] + sizes["cold"])
                self.assertEqual(report[label]["hot_bytes_over_cap"], 0)
                run_root = scratch / label / "runs"
                self.assertTrue((run_root / "copies" / "retained-copy").is_file())
                expected = {
                    "manifest": (run_root / "manifest.json").stat().st_size,
                    "opencode_database": sum(p.stat().st_size for p in run_root.glob("*/opencode.db")),
                    "jobs": sum(p.stat().st_size for p in run_root.glob("*/jobs/result.json")),
                }
                if label == "stock":
                    expected["stdout"] = sum(p.stat().st_size for p in run_root.glob("*/stdout.jsonl"))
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

    def test_missing_mailbox_is_classified_as_export_gap(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runs = root / "copies"
            shutil.copytree(self.runs, runs)
            shutil.rmtree(runs / format(4, "032x") / "mailbox")
            scratch = root / "scratch"
            scratch.mkdir()
            report = self.run_copy(scratch, journal=False, runs=runs)
            gaps = report["closed_runs"]["export_gaps"]
            self.assertEqual(gaps, {"declared_runs": 4, "copied_mailbox_paths": 3,
                                    "missing_run_directories": 0, "missing_mailboxes": 1})
            self.assertEqual(report["export_gaps"], gaps)
            # The trial counts match the export snapshot: nothing was lost in the trial.
            self.assertEqual(report["closed_runs"]["checks"]["missing_mailboxes"],
                             gaps["missing_mailboxes"])
            self.assertEqual(report["checks"]["size"], "unverified")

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
            missing = scratch / "candidate" / "runs" / format(4, "032x")
            self.assertFalse((missing / "archive").exists())
            self.assertTrue((missing / "stdout.jsonl").is_file())
            damaged = runs / format(1, "032x") / "archive" / study.archive.ARCHIVE_NAME
            with damaged.open("ab") as output:
                output.write(b"damaged")
            scratch = root / "corrupt"
            scratch.mkdir()
            with self.assertRaises(study.archive.ArchiveCorruptionError):
                self.run_copy(scratch, journal=False, runs=runs)

    def save_packed(self, run, name, data):
        transcripts = study.run_transcripts
        transcripts.initialize(run)
        for logical in transcripts.NAMES:
            path = transcripts.packed_path(run / logical)
            if logical != name:
                path.unlink()
                continue
            with path.open("ab") as stream:
                writer = transcripts.BlockWriter(stream)
                for offset in range(0, len(data), transcripts.BLOCK_BYTES):
                    writer.write(data[offset:offset + transcripts.BLOCK_BYTES], 1)
                writer.write(b"", 0)
        return transcripts.packed_path(run / name)

    def test_plain_and_packed_conflicts_precede_retirement(self):
        for name in study.run_transcripts.NAMES:
            for packed in (False, True):
                with self.subTest(name=name, packed=packed), tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    run = root / "run"
                    (run / "mailbox").mkdir(parents=True)
                    (run / "mailbox" / "saved.json").write_bytes(b"receipt")
                    path = run / name
                    path.write_bytes(b"older archive")
                    study.archive.pack_closed_run(run, run / "archive")
                    if packed:
                        path.unlink()
                        self.save_packed(run, name, b"different raw transcript")
                    else:
                        path.write_bytes(b"different raw transcript")
                    before = study.fingerprint(root)
                    with self.assertRaisesRegex(ValueError, "copies disagree for archived entry logs/"):
                        study.install_archive(run, study.Scratch(root), before[0], expired=True)
                    self.assertEqual(study.fingerprint(root), before)

    def test_staged_copy_collision_keeps_both_versions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root / "run"
            (run / "mailbox").mkdir(parents=True)
            source = root / "source"
            source.mkdir()
            (source / "stderr.log").write_bytes(b"saved error")
            study.archive.pack_closed_run(source, run / "archive")
            entries = study.archive.list_entries(run / "archive")
            other = root / "other.log"
            other.write_bytes(b"saved Error")
            self.assertEqual(len(b"saved error"), other.stat().st_size)
            before = study.fingerprint(root)
            with self.assertRaisesRegex(ValueError, "staged copy collides for archived entry logs/stderr.log"):
                study.repack_run(run / "archive", entries,
                                 {"logs/stderr.log": (other, other.stat().st_size)},
                                 study.Scratch(root), before[0])
            # Both versions survive: the new file is untouched and the
            # archive still holds the entry it had before the collision.
            self.assertEqual(study.fingerprint(root), before)
            self.assertEqual(study.archive.read_entry(run / "archive", "logs/stderr.log"),
                             b"saved error")

    def test_matching_copies_retire_and_archive_remains_readable_on_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root / "run"
            (run / "mailbox").mkdir(parents=True)
            (run / "stderr.log").write_bytes(b"saved error")
            study.archive.pack_closed_run(run, run / "archive")
            packed = self.save_packed(run, "stderr.log", b"saved error")
            (run / "stdout.jsonl").write_bytes(b"another saved transcript")
            (run / "logs").mkdir()
            (run / "logs" / "stderr.log").write_bytes(b"saved error")
            (run / "logs" / "unknown.log").write_bytes(b"unrelated log")
            scratch = study.Scratch(root)
            self.assertEqual(study.install_archive(run, scratch, study.narrow.store_bytes(root), False), (1, 0))
            for path in (packed, run / "stderr.log", run / "logs" / "stderr.log", run / "stdout.jsonl"):
                self.assertFalse(path.exists())
            self.assertEqual(study.archive.read_entry(run / "archive", "logs/stderr.log"), b"saved error")
            self.assertEqual(study.archive.read_entry(run / "archive", "logs/stdout.jsonl"),
                             b"another saved transcript")
            self.assertEqual((run / "logs" / "unknown.log").read_bytes(), b"unrelated log")
            self.assertTrue((run / "mailbox").is_dir())
            before = study.fingerprint(root)
            self.assertEqual(study.install_archive(run, scratch, before[0], False), (0, 0))
            self.assertEqual(study.fingerprint(root), before)

    def test_scratch_reserve_accounts_for_plain_and_decoded_packed_bytes(self):
        for packed in (False, True):
            with self.subTest(packed=packed), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                run = root / "run"
                (run / "mailbox").mkdir(parents=True)
                data = b"x" * (2 * 1024 * 1024)
                if packed:
                    path = self.save_packed(run, "stderr.log", data)
                    self.assertLess(path.stat().st_size, 8 * 1024)
                else:
                    (run / "stderr.log").write_bytes(data)
                before = study.fingerprint(root)
                usage = shutil.disk_usage(root)._replace(free=study.FREE_RESERVE + 1024 * 1024)
                with patch.object(study.shutil, "disk_usage", return_value=usage):
                    with self.assertRaisesRegex(ValueError, "insufficient scratch space"):
                        study.install_archive(run, study.Scratch(root), before[0], False)
                self.assertEqual(study.fingerprint(root), before)

    def test_packed_stdout_survives_archiving_and_expires_when_eligible(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root / "run"
            (run / "mailbox").mkdir(parents=True)
            data = b"saved stdout\n" * 20_000
            packed = self.save_packed(run, "stdout.jsonl", data)
            (run / "stderr.log").write_bytes(b"keep stderr")
            scratch = study.Scratch(root)
            self.assertEqual(study.install_archive(run, scratch, study.narrow.store_bytes(root), False), (1, 0))
            self.assertFalse(packed.exists())
            self.assertEqual(study.archive.read_entry(run / "archive", "logs/stdout.jsonl"), data)
            self.assertEqual(study.install_archive(run, scratch, study.narrow.store_bytes(root), True),
                             (1, len(data)))
            self.assertEqual({row["name"] for row in study.archive.list_entries(run / "archive")},
                             {"logs/stderr.log"})

    def test_failed_publication_preserves_old_archive_and_raw_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root / "run"
            run.mkdir()
            (run / "stderr.log").write_bytes(b"saved error")
            study.archive.pack_closed_run(run, run / "archive")
            (run / "stdout.jsonl").write_bytes(b"new transcript")
            before = study.fingerprint(root)
            replace = Path.replace

            def fail_second_replace(source, target):
                if source.parent.name == "replacement" and source.name == study.archive.MANIFEST_NAME:
                    raise OSError("test publication failure")
                return replace(source, target)

            with patch.object(Path, "replace", fail_second_replace):
                with self.assertRaisesRegex(OSError, "test publication failure"):
                    study.install_archive(run, study.Scratch(root), before[0], False)
            self.assertEqual(study.fingerprint(root), before)
            study.archive.verify_archive(run / "archive")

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
