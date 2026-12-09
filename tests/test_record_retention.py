"""A finished run's records are packed into its verified archive and spent files go after 72 hours."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from house import housekeeping, mailbox, mailbox_archive, providers, run_transcripts, work_metrics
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

    def pack_transcripts(self, folder, *, seal=True):
        run_transcripts.initialize(folder)
        contents = {}
        for name in run_transcripts.NAMES:
            plain = folder / name
            contents[name] = plain.read_bytes()
            with run_transcripts.packed_path(plain).open("ab") as output:
                writer = run_transcripts.BlockWriter(output)
                writer.write(contents[name], 1)
                if seal:
                    writer.write(b"", 0)
            plain.unlink()
        return contents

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

    def test_packed_only_logs_are_archived_and_retirement_can_resume(self):
        folder = self.run_folder()
        contents = self.pack_transcripts(folder)
        shutil.rmtree(folder / "mailbox")
        stdout, stderr = (run_transcripts.packed_path(folder / name) for name in run_transcripts.NAMES)
        unlink = Path.unlink

        def interrupt(path, *args, **kwargs):
            if path == stderr:
                raise PermissionError("interrupted log retirement")
            return unlink(path, *args, **kwargs)

        with patch.object(Path, "unlink", interrupt):
            self.assertEqual(self.tidy()["kept"], {"records only partly removed": 1})

        self.assertFalse(stdout.exists())
        self.assertTrue(stderr.is_file())
        archive = mailbox_archive.archive_dir_for(folder)
        for name, data in contents.items():
            self.assertEqual(mailbox_archive.read_entry(archive, "logs/" + name), data)
        self.assertEqual(self.tidy()["records"]["runs"], 1)
        self.assertFalse(stderr.exists())
        self.assertEqual(self.tidy()["records"]["runs"], 0)

    def test_unsealed_packed_logs_are_kept(self):
        folder = self.run_folder()
        self.pack_transcripts(folder, seal=False)
        logs = [run_transcripts.packed_path(folder / name) for name in run_transcripts.NAMES]
        before = [path.read_bytes() for path in logs]

        self.tidy()

        self.assertEqual([path.read_bytes() for path in logs], before)
        self.assertTrue((folder / "mailbox").is_dir())
        self.assertTrue((folder / housekeeping.RECORDS_KEPT).is_file())
        self.assertFalse((mailbox_archive.archive_dir_for(folder) / mailbox_archive.LOCATOR_NAME).exists())

    def test_packed_log_differs_from_verified_archive(self):
        folder = self.run_folder()
        mailbox_archive.migrate_closed_run(folder)
        (folder / "stdout.jsonl").write_bytes(b"a distinct complete stream\n")
        self.pack_transcripts(folder)
        stdout = run_transcripts.packed_path(folder / "stdout.jsonl")
        before = stdout.read_bytes()

        self.tidy()

        self.assertEqual(stdout.read_bytes(), before)
        self.assertTrue((folder / housekeeping.RECORDS_KEPT).is_file())

    def test_linked_packed_log_is_kept_without_being_archived(self):
        folder = self.run_folder()
        self.pack_transcripts(folder)
        stdout = run_transcripts.packed_path(folder / "stdout.jsonl")
        outside = self.private / "elsewhere.blocks"
        stdout.rename(outside)
        stdout.symlink_to(outside)

        self.tidy()

        self.assertTrue(stdout.is_symlink())
        self.assertTrue((folder / housekeeping.RECORDS_KEPT).is_file())
        self.assertFalse((mailbox_archive.archive_dir_for(folder) / mailbox_archive.LOCATOR_NAME).exists())

    def test_receipts_remain_readable_during_retirement_and_after_retry(self):
        folder = self.run_folder()
        (folder / "stdout.jsonl").unlink()
        (folder / "stderr.log").unlink()
        live = folder / "mailbox"
        retired = folder / housekeeping.RETIRED_MAILBOX
        first, second = (format(index, "064x") for index in (1, 2))
        shutil.copyfile(live / (first + ".json"), live / (second + ".json"))
        receipts = [mailbox.lookup_receipt(self.private, RUN, key) for key in (first, second)]
        waiting = work_metrics.waiting(self.private, RUN, 0, 10)
        remove = housekeeping._remove

        def interrupt_after_unlink(path):
            if path != retired:
                return remove(path)
            self.assertFalse(live.exists())
            (path / (first + ".json")).unlink()
            self.assertEqual([mailbox.lookup_receipt(self.private, RUN, key) for key in (first, second)], receipts)
            self.assertEqual(work_metrics.waiting(self.private, RUN, 0, 10), waiting)
            raise PermissionError("interrupted retirement")

        with patch.object(housekeeping, "_remove", side_effect=interrupt_after_unlink):
            self.assertEqual(self.tidy()["kept"], {"records only partly removed": 1})

        self.assertEqual([path.name for path in retired.iterdir()], [second + ".json"])
        self.assertEqual(self.tidy(apply=False)["records"]["runs"], 1)
        self.assertTrue(retired.is_dir())
        self.assertEqual(self.tidy()["records"]["runs"], 1)
        self.assertFalse(retired.exists())
        self.assertEqual([mailbox.lookup_receipt(self.private, RUN, key) for key in (first, second)], receipts)
        self.assertEqual(work_metrics.waiting(self.private, RUN, 0, 10), waiting)

    def test_retired_mailbox_requires_a_verified_archive_covering_the_remaining_files(self):
        for index, problem in enumerate(("missing", "corrupt", "uncovered"), 1):
            with self.subTest(problem=problem):
                folder = self.run_folder(format(index, "032x"))
                if problem != "missing":
                    mailbox_archive.migrate_closed_run(folder)
                retired = (folder / "mailbox").rename(folder / housekeeping.RETIRED_MAILBOX)
                receipt = retired / (format(1, "064x") + ".json")
                if problem == "corrupt":
                    (mailbox_archive.archive_dir_for(folder) / mailbox_archive.ARCHIVE_NAME).write_bytes(b"damaged")
                if problem == "uncovered":
                    receipt.write_text('{"changed": true}')
                before = receipt.read_bytes()

                self.tidy()

                self.assertEqual(receipt.read_bytes(), before)
                self.assertTrue((folder / housekeeping.RECORDS_KEPT).is_file())

    def test_recent_unfinished_and_failed_attempt_runs_are_left_alone(self):
        recent = self.run_folder("b" * 32, ended=NOW - 3600)
        running = self.run_folder("c" * 32, status="running")
        proof = next(iter(FAILED_ATTEMPTS.values())).run
        failed = self.run_folder(proof)
        before = {f: sorted(p.name for p in f.iterdir()) for f in (recent, running, failed)}
        self.assertEqual(self.tidy()["records"]["runs"], 0)
        self.assertEqual(before, {f: sorted(p.name for p in f.iterdir()) for f in (recent, running, failed)})

    def test_dry_run_changes_nothing_and_reports_what_apply_would_remove(self):
        folder = self.run_folder()
        before = sorted(p.name for p in folder.rglob("*"))
        report = self.tidy(apply=False)
        self.assertEqual(before, sorted(p.name for p in folder.rglob("*")))
        self.assertEqual(report["records"]["runs"], 1)
        self.assertEqual(report["kept"], {})
        self.assertGreater(report["records"]["bytes"], 100 + len("prompt") + 320)

    def test_an_archive_that_fails_to_verify_keeps_the_originals(self):
        folder = self.run_folder()
        with patch.object(mailbox_archive, "migrate_closed_run", side_effect=mailbox_archive.ArchiveCorruptionError("bad")):
            report = self.tidy()
        self.assertTrue((folder / "mailbox").is_dir())
        self.assertTrue((folder / "stdout.jsonl").is_file())
        self.assertFalse((folder / "prompt.txt").exists())    # spent files need no archive
        self.assertEqual(report["kept"], {"records not packed: archive could not be made or verified": 1})
        self.assertTrue((folder / housekeeping.RECORDS_KEPT).is_file())
        later = self.tidy()    # not retried every sweep, and it does not use up a slot
        self.assertEqual(later["kept"], {"records kept: the archive did not cover them (see records-kept.json)": 1})
        self.assertTrue((folder / "mailbox").is_dir())

    def test_an_archive_that_misses_a_later_receipt_keeps_the_originals(self):
        folder = self.run_folder()
        mailbox_archive.migrate_closed_run(folder)
        late = folder / "mailbox" / (format(2, "064x") + ".json")
        late.write_text(json.dumps({"queued_at": 1.0, "response": {"ok": True}}))
        self.tidy()
        self.assertTrue(late.is_file())
        self.assertTrue((folder / "stdout.jsonl").is_file())
        self.assertFalse((folder / "opencode.db").exists())
        self.assertTrue((folder / housekeeping.RECORDS_KEPT).is_file())

    def test_two_different_copies_of_a_log_are_both_kept(self):
        folder = self.run_folder()
        (folder / "logs").mkdir()
        (folder / "logs" / "stdout.jsonl").write_text("another copy\n")
        self.tidy()
        self.assertTrue((folder / "stdout.jsonl").is_file())
        self.assertTrue((folder / "logs" / "stdout.jsonl").is_file())

    def test_a_linked_archive_is_not_trusted(self):
        folder = self.run_folder()
        elsewhere = self.private / "elsewhere"
        mailbox_archive.migrate_closed_run(folder)
        mailbox_archive.archive_dir_for(folder).rename(elsewhere)
        mailbox_archive.archive_dir_for(folder).symlink_to(elsewhere)
        self.tidy()
        self.assertTrue((folder / "mailbox").is_dir())

    def test_a_removal_error_does_not_stop_the_next_run(self):
        first, second = self.run_folder("1" * 32), self.run_folder("2" * 32)
        real = Path.unlink

        def unlink(path, *args, **kwargs):
            if path.parent == first:
                raise PermissionError("locked")
            return real(path, *args, **kwargs)
        with patch.object(Path, "unlink", unlink):
            report = self.tidy()
        self.assertEqual(report["kept"], {"records only partly removed": 1})
        self.assertFalse((second / "prompt.txt").exists())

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

            def read_state(self):
                return self.read()[0]

        with patch.object(housekeeping, "candidates", return_value={}), \
             patch.object(housekeeping, "_git_upkeep", return_value={}):
            self.state["maintenance"]["migrations"] = {}
            report = housekeeping.sweep(FakeRecord(), self.private, apply=True, now=NOW)
            self.assertNotIn("records", report)
            self.assertTrue((self.private / RUN / "prompt.txt").exists())
            self.state["maintenance"]["migrations"] = {providers.HOUSEKEEPING: {}}
            report = housekeeping.sweep(FakeRecord(), self.private, apply=True, now=NOW)
            self.assertEqual(report["records"]["runs"], 1)
            self.assertFalse((self.private / RUN / "prompt.txt").exists())
            self.run_folder("d" * 32)
            with (self.private / "records.lock").open("a+b") as lock:    # another sweep is tidying
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
                report = housekeeping.sweep(FakeRecord(), self.private, apply=True, now=NOW)
        self.assertNotIn("records", report)
        self.assertTrue((self.private / ("d" * 32) / "prompt.txt").exists())


if __name__ == "__main__":
    unittest.main()
