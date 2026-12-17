import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from house import mailbox, work_metrics


class ExplorerReadVolumeTests(unittest.TestCase):
    def test_counts_full_and_thinned_successful_direct_reads(self):
        with TemporaryDirectory() as root:
            private = Path(root)
            receipts = private / "trial" / "mailbox"
            receipts.mkdir(parents=True)
            small = {"text": "é"}
            large = {"text": "é" * 1000}
            large_reply = {"ok": True, "result": large}
            thin = mailbox.thin_response("status", large_reply, len(json.dumps(large_reply).encode()))
            self.assertTrue(thin["omitted_read_body"])
            samples = [
                ("read", {"ok": True, "result": small}, 3),
                ("status", thin, 3),
                ("digest", {"ok": False, "error": "failure"}, 3),
                ("say", {"ok": True, "result": small}, 3),
                ("read", {"ok": True, "result": small}, 20),
            ]
            for index, (command, response, ready) in enumerate(samples):
                receipt = {"queued_at": ready - 1, "response_ready_at": ready,
                           "request": {"argv": [command]}, "response": response}
                (receipts / f"{index:064x}.json").write_text(json.dumps(receipt))
            ordinary = work_metrics.waiting(private, "trial", 0, 10)
            observed = work_metrics.waiting(private, "trial", 0, 10, explorer=True)
            self.assertEqual(2, observed.pop("journal_read_replies"))
            self.assertEqual(sum(len(json.dumps(value).encode()) for value in (small, large)),
                             observed.pop("journal_read_result_bytes"))
            self.assertEqual(ordinary, observed)
