"""A finished run's records are packed into its verified archive and spent files go after 72 hours."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from house import housekeeping, mailbox_archive, providers
from house.maintenance import FAILED_ATTEMPTS

NOW = 10_000_000.0
OLD = NOW - housekeeping.RECORD_SECONDS - 60
RUN = "a" * 32


class RecordRetentionTests(unittest.TestCase):
    def setUp(self):
        self.private = Path(tempfile.mkdtemp(prefix="record-retention-"))
        self.addCleanup(shutil.rmtree, self.private, ignore_errors=True)
        self.state = {"life": {"runs": {}}, "maintenance": {"migrations": {providers.HOUSEKEEPING: {}}}}

    def run_folder(self, run=RUN, *, ended=OLD, status="completed"):
        folder = self.private / run
        (folder / "mailbox").mkdir(parents=True)
        (folder / "mailbox" / (format(1, "064x") + ".json")).write_text(json.dumps(
            {"queued_at": 0.0, "response_ready_at": 5.0, "request": {"argv": ["read"]},
             "response": {"ok": True}}, sort_keys=True))
        (folder / "stdout.jsonl").write_text('{"type":"step"}\n' * 20)
        (folder / "stderr.log").write_text("warning\n")
        (folder / "prompt.txt").write_text("prompt")
        (folder / "opencode.db").write_bytes(b"x" * 100)
        (folder / "xdg_data_home" / "opencode").mkdir(parents=True)
        (folder / "xdg_data_home" / "opencode" / "log").write_text("log")
        for keep in ("contribution.json", "integration.json", "preservation.json"):
            (folder / keep).write_text("{}")
        self.state["life"]["runs"][run] = {"status": status, "ended_at": ended}
        return folder

    def tidy(self, *, apply=True):
        report = {"rooms": [], "checkouts": [], "kept": {}, "bytes": 0}
        housekeeping.tidy_records(self.state, self.private, NOW, report, apply=apply)
        return report

    def test_old_run_is_packed_then_spent_files_removed_and_kept_files_stay(self):
        folder = self.run_folder()
        report = self.tidy()
        self.assertEqual(report["records"]["runs"], 1)
        self.assertGreater(report["records"]["bytes"], 0)
        left = sorted(p.name for p in folder.iterdir())
        self.assertEqual(left, ["archive", "contribution.json", "integration.json", "preservation.json"])
        archive = mailbox_archive.archive_dir_for(folder)
        mailbox_archive.verify_archive(archive)
        self.assertEqual(mailbox_archive.lookup_receipt(archive, format(1, "064x"))["response"], {"ok": True})
        self.assertIn("logs/stdout.jsonl", {e["name"] for e in mailbox_archive.list_entries(archive)})
        self.assertEqual(self.tidy()["records"]["runs"], 0)    # nothing left to do

    def test_recent_unfinished_and_failed_attempt_runs_are_left_alone(self):
        recent = self.run_folder("b" * 32, ended=NOW - 3600)
        running = self.run_folder("c" * 32, status="running")
        proof = next(iter(FAILED_ATTEMPTS.values())).run
        failed = self.run_folder(proof)
        before = {f: sorted(p.name for p in f.iterdir()) for f in (recent, running, failed)}
        self.assertEqual(self.tidy()["records"]["runs"], 0)
        self.assertEqual(before, {f: sorted(p.name for p in f.iterdir()) for f in (recent, running, failed)})

    def test_dry_run_changes_nothing(self):
        folder = self.run_folder()
        before = sorted(p.name for p in folder.rglob("*"))
        report = self.tidy(apply=False)
        self.assertEqual(before, sorted(p.name for p in folder.rglob("*")))
        self.assertEqual(report["records"]["runs"], 1)

    def test_an_archive_that_fails_to_verify_keeps_the_originals(self):
        folder = self.run_folder()
        with patch.object(mailbox_archive, "migrate_closed_run", side_effect=mailbox_archive.ArchiveCorruptionError("bad")):
            report = self.tidy()
        self.assertTrue((folder / "mailbox").is_dir())
        self.assertTrue((folder / "stdout.jsonl").is_file())
        self.assertFalse((folder / "prompt.txt").exists())    # spent files need no archive
        self.assertEqual(report["kept"], {"records not packed: archive could not be made or verified": 1})

    def test_empty_folders_need_no_archive(self):
        folder = self.run_folder()
        shutil.rmtree(folder / "mailbox"); (folder / "stdout.jsonl").unlink(); (folder / "stderr.log").unlink()
        (folder / "logs").mkdir()
        self.tidy()
        self.assertFalse((folder / "logs").exists())
        self.assertFalse((folder / "archive").exists())

    def test_work_per_sweep_is_bounded(self):
        for index in range(housekeeping.RECORD_LIMIT + 3):
            self.run_folder(format(index, "032x"))
        with patch.object(housekeeping, "RECORD_LIMIT", 2):
            self.assertEqual(self.tidy()["records"]["runs"], 2)

    def test_sweep_tidies_only_after_the_migration(self):
        self.run_folder()
        test = self

        class FakeRecord:
            common = test.private

            def read(self):
                return test.state, [], "h"
        with patch.object(housekeeping, "candidates", return_value={}):
            self.state["maintenance"]["migrations"] = {}
            report = housekeeping.sweep(FakeRecord(), self.private, apply=True, now=NOW)
            self.assertNotIn("records", report)
            self.assertTrue((self.private / RUN / "prompt.txt").exists())
            self.state["maintenance"]["migrations"] = {providers.HOUSEKEEPING: {}}
            report = housekeeping.sweep(FakeRecord(), self.private, apply=True, now=NOW)
        self.assertEqual(report["records"]["runs"], 1)
        self.assertFalse((self.private / RUN / "prompt.txt").exists())


if __name__ == "__main__":
    unittest.main()
