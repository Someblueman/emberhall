"""Copy-only checks for readers already inside a mailbox when it is retired."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from house import mailbox, mailbox_archive, work_metrics
from scripts.cold_records import build_fixture


class ArchiveReceiptCutoverTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.private = Path(temporary.name)
        self.run = "a" * 32
        self.run_dir = self.private / self.run
        self.live = self.run_dir / "mailbox"
        self.key = format(1, "064x")
        build_fixture(self.run_dir)
        self.receipt = mailbox.lookup_receipt(self.private, self.run, self.key)
        self.waiting = work_metrics.waiting(self.private, self.run, 0, 50)
        migration = mailbox_archive.migrate_closed_run(self.run_dir)
        self.assertTrue(migration["receipt_checked"])

    def retire_mailbox(self):
        retired = self.live.rename(self.run_dir / ".mailbox-retired")
        shutil.rmtree(retired)

    def test_lookup_retries_when_open_mailbox_is_retired(self):
        read_json = mailbox.read_json

        def read_after_retirement(fd, name, limit):
            self.retire_mailbox()
            return read_json(fd, name, limit)

        with patch.object(mailbox, "read_json", side_effect=read_after_retirement) as read:
            self.assertEqual(mailbox.lookup_receipt(self.private, self.run, self.key), self.receipt)
        read.assert_called_once()

    def test_waiting_replaces_partly_read_mailbox_with_archive(self):
        read_json = mailbox.read_json

        def read_then_retire(fd, name, limit):
            try:
                return read_json(fd, name, limit)
            finally:
                if self.live.exists():
                    self.retire_mailbox()

        with patch.object(mailbox, "read_json", side_effect=read_then_retire) as read:
            self.assertEqual(work_metrics.waiting(self.private, self.run, 0, 50), self.waiting)
        self.assertGreater(read.call_count, 1)

    def test_unchanged_live_directory_takes_precedence(self):
        path = self.live / (self.key + ".json")
        changed = self.receipt | {"response": {"ok": False}}
        path.write_text(json.dumps(changed))
        self.assertEqual(mailbox.lookup_receipt(self.private, self.run, self.key), changed)

        path.write_text("{")
        with self.assertRaises(json.JSONDecodeError):
            mailbox.lookup_receipt(self.private, self.run, self.key)
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            mailbox.lookup_receipt(self.private, self.run, self.key)
        waiting = work_metrics.waiting(self.private, self.run, 0, 50)
        self.assertEqual(waiting["measured_requests"], self.waiting["measured_requests"] - 1)
