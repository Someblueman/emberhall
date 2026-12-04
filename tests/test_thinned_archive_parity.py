"""Thinned receipts keep waiting accounting and lookups after archiving.

Disposable-copy parity for keep-only-what-the-house-reads. All fixtures live
in temp dirs. A thinned run migrates, recovers and fails loudly on corruption
exactly like a full run.
"""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from house import housekeeping, mailbox, mailbox_archive, work_metrics
from tests.test_bounded_retention import _envelope, _key

RUN = "f" * 32
START, END = 0.0, 20_000_000.0


class ThinnedArchiveParityTests(unittest.TestCase):
    def setUp(self):
        self.private = Path(tempfile.mkdtemp(prefix="thinned-parity-"))
        self.addCleanup(shutil.rmtree, self.private, ignore_errors=True)
        self.folder = self.private / RUN
        (self.folder / "mailbox").mkdir(parents=True)
        big = {"blob": "x" * 600_000}
        for key, argv, result in (
                (_key(1), ["status"], big),
                (_key(2), ["say"], {"sequence": 1})):
            full = _envelope(key, argv, result)
            stub, _, _ = housekeeping.thin_envelope(full)
            path = self.folder / "mailbox" / (key + ".json")
            path.write_text(json.dumps(stub, sort_keys=True))
        (self.folder / "stdout.jsonl").write_bytes(b'{"type":"step"}\n' * 100)

    def test_migration_preserves_accounting_and_stub_lookups(self):
        live_waiting = work_metrics.waiting(self.private, RUN, START, END)
        live_stub = mailbox.lookup_receipt(self.private, RUN, _key(1))
        self.assertTrue(live_stub["response"]["omitted_read_body"])
        report = mailbox_archive.migrate_closed_run(self.folder, start=START, end=END)
        self.assertFalse(report.get("disagreement"))
        archived_waiting = mailbox_archive.waiting_from_archive(
            mailbox_archive.archive_dir_for(self.folder), RUN, START, END)
        self.assertEqual(archived_waiting, live_waiting)
        archived_stub = mailbox_archive.lookup_receipt(
            mailbox_archive.archive_dir_for(self.folder), _key(1))
        self.assertEqual(archived_stub, live_stub)
        # Originals stay; stripping already happened pre-pack, so pack is small.
        self.assertTrue((self.folder / "mailbox" / (_key(1) + ".json")).is_file())

    def test_recovery_after_lost_locator_republishes(self):
        mailbox_archive.migrate_closed_run(self.folder, start=START, end=END)
        dest = mailbox_archive.archive_dir_for(self.folder)
        self.assertTrue((dest / mailbox_archive.LOCATOR_NAME).is_file())
        (dest / mailbox_archive.LOCATOR_NAME).unlink()  # crash before publish
        out = mailbox_archive.recover(dest, source_dir=self.folder)
        self.assertEqual(out["status"], "recovered")
        self.assertTrue(mailbox_archive.verify_archive(dest)["entries"] > 0)
        stub = mailbox_archive.lookup_receipt(dest, _key(1))
        self.assertTrue(stub["response"]["omitted_read_body"])

    def test_corruption_raises_loudly_never_zero(self):
        mailbox_archive.migrate_closed_run(self.folder, start=START, end=END)
        dest = mailbox_archive.archive_dir_for(self.folder)
        raw = bytearray((dest / mailbox_archive.ARCHIVE_NAME).read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        (dest / mailbox_archive.ARCHIVE_NAME).write_bytes(bytes(raw))
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            mailbox_archive.waiting_from_archive(dest, RUN, START, END)
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            mailbox_archive.lookup_receipt(dest, _key(1))
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            mailbox_archive.verify_archive(dest)


if __name__ == "__main__":
    unittest.main()
