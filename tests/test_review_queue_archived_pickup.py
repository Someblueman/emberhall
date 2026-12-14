import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from house import mailbox, mailbox_archive
from scripts.review_queue_archived_pickup import pickup_row


class ReviewQueueArchivedPickupTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.private = Path(temporary.name)
        self.run = "a" * 32
        self.run_dir = self.private / self.run
        self.archive = mailbox_archive.archive_dir_for(self.run_dir)
        self.receipts = self.run_dir / "mailbox"
        self.receipts.mkdir(parents=True)

    def receipt(self, ordinal, *, argv=None, queued=10, first=12, ready=20, ok=True):
        key = f"{ordinal:064x}"
        argv = argv or ["status"]
        signature = mailbox.fingerprint(argv)
        return {
            "sha256": signature,
            "request": {"version": 1, "id": key, "argv": argv},
            "queued_at": queued,
            "first_seen": first,
            "response_ready_at": ready,
            "response": {"id": key, "sha256": signature, "ok": ok},
        }

    def pack(self, *receipts):
        for receipt in receipts:
            key = receipt["request"]["id"]
            (self.receipts / f"{key}.json").write_text(json.dumps(receipt))
        mailbox_archive.pack_closed_run(self.run_dir, self.archive)
        for path in self.receipts.iterdir():
            path.unlink()
        self.receipts.rmdir()

    def pickup(self, depth=2):
        return pickup_row(self.private, self.run, started_at=5, ended_at=50,
                          waiting_reviews=depth)

    def test_first_service_median_excludes_wait_and_includes_failed_reply(self):
        self.pack(self.receipt(1, first=12, ready=40),
                  self.receipt(2, argv=["integrate", "kept-private"], first=16, ok=False),
                  self.receipt(3, argv=["wait", "--seconds", "30"], first=20, ready=45))
        self.assertEqual(self.pickup(), {"waiting_reviews": 2, "median_seconds": 4})
        self.assertIsNone(self.pickup(None))

    def test_missing_archive_and_wait_only_are_unknown(self):
        self.assertIsNone(self.pickup())
        self.pack(self.receipt(1, argv=["wait"]))
        self.assertIsNone(self.pickup())

    def test_out_of_run_clock_refuses_partial_median(self):
        self.pack(self.receipt(1), self.receipt(2, first=51, ready=52))
        with self.assertRaisesRegex(ValueError, "clocks"):
            self.pickup()

    def test_first_service_is_measured_when_no_response_was_ready(self):
        receipt = self.receipt(1)
        del receipt["response"]
        del receipt["response_ready_at"]
        self.pack(receipt)
        self.assertEqual(self.pickup(0), {"waiting_reviews": 0, "median_seconds": 2})

    def test_missing_first_service_and_mismatched_reply_are_refused(self):
        first = self.receipt(1)
        del first["first_seen"]
        reply = self.receipt(2)
        reply["response"]["sha256"] = "0" * 64
        for receipt, reason in ((first, "clocks"), (reply, "response")):
            with self.subTest(reason=reason):
                self.receipts.mkdir(exist_ok=True)
                self.pack(receipt)
                with self.assertRaisesRegex(ValueError, reason):
                    self.pickup()

    def test_tampered_archive_refuses_metrics(self):
        self.pack(self.receipt(1))
        archive = self.archive / mailbox_archive.ARCHIVE_NAME
        archive.write_bytes(archive.read_bytes() + b"changed")
        with self.assertRaises(mailbox_archive.ArchiveCorruptionError):
            self.pickup()
