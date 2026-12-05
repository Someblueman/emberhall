"""Read-only answers deliver in full but persist as thin stubs.

The room gets the full result. The private mailbox thins large read-only
results, retains small receipts and re-executes thinned reads after lost
delivery.
"""
import hashlib
import json
from unittest.mock import patch

from house import mailbox, work_metrics
from tests.test_mailbox import MailboxCase


LARGE_RESULT = {"valid": True, "report": "x" * 3000}


def _envelope_bytes(private, run, key):
    return (private / run / "mailbox" / (key + ".json")).read_bytes()


class ThinReceiptTests(MailboxCase):
    def test_read_only_delivers_full_but_persists_stub(self):
        with patch.object(mailbox, "dispatch", return_value=LARGE_RESULT):
            reply = self.call("verify")
        self.assertEqual(reply, LARGE_RESULT)
        # The delivered response in the room is complete.
        (key,) = [p.stem for p in
                  (self.private / self.run / "mailbox").glob("*.json")]
        item = mailbox.lookup_receipt(self.private, self.run, key)
        raw = _envelope_bytes(self.private, self.run, key)
        self.assertTrue(item["response"]["omitted_read_body"])
        self.assertNotIn("result", item["response"])
        self.assertIn("result_bytes", item["response"])
        self.assertIn("result_sha256", item["response"])
        self.assertLess(len(raw), 20_000)
        self.assertIn("queued_at", item)
        self.assertIn("response_ready_at", item)
        self.assertEqual(item["response"]["sha256"], item["sha256"])

    def test_small_read_keeps_the_delivered_answer(self):
        self.arrive()
        through = self.record.read()[0]["sequence"]
        key = self.raw(["read", "--as", self.resident, "--after", str(through)])
        self.assertEqual(mailbox.service(self.record, self.private, self.run), 1)
        reply = json.loads((self.responses / (key + ".json")).read_bytes())
        item = mailbox.lookup_receipt(self.private, self.run, key)
        self.assertEqual(item["response"], reply)
        self.assertTrue(reply["ok"])
        self.assertNotIn("omitted_read_body", item["response"])

    def test_mutation_and_error_stay_full(self):
        self.arrive()
        said = self.call("say", "--as", self.resident, "--request", "thin-check",
                         "hello from thin receipt check")
        say_key = mailbox.alias_id("thin-check")
        item = mailbox.lookup_receipt(self.private, self.run, say_key)
        self.assertIn("result", item["response"])
        self.assertNotIn("omitted_read_body", item["response"])
        self.assertEqual(item["response"]["result"]["sequence"], said["sequence"])

    def test_waiting_parity_after_thinning(self):
        with patch.object(mailbox, "dispatch", return_value=LARGE_RESULT):
            self.call("verify")
            before = work_metrics.waiting(self.private, self.run, 0.0, 1e12)
            self.call("verify")
        after = work_metrics.waiting(self.private, self.run, 0.0, 1e12)
        self.assertGreaterEqual(after["measured_requests"], 2)
        self.assertEqual(after["unmeasured_requests"], before["unmeasured_requests"])

    def test_lost_delivery_reexecutes_read_in_full(self):
        key = hashlib.sha256(b"thin-replay-key").hexdigest()
        request = {"version": 1, "id": key, "argv": ["verify"]}
        with (mailbox.directory(self.private, self.run, "mailbox", create=True) as receipts,
              patch.object(mailbox, "dispatch", return_value=LARGE_RESULT) as dispatch):
            first = mailbox.process(self.record, self.workspace, self.resident,
                                    self.run, key, request, receipts)
            # Simulate delivery loss: private copy is now a stub; room file gone.
            second = mailbox.process(self.record, self.workspace, self.resident,
                                     self.run, key, request, receipts)
        self.assertEqual(dispatch.call_count, 2)
        self.assertTrue(first["ok"])
        self.assertTrue(second["ok"])
        self.assertIn("result", second)
        item = mailbox.lookup_receipt(self.private, self.run, key)
        self.assertTrue(item["response"]["omitted_read_body"])

    def test_result_hash_matches_delivered_body(self):
        with patch.object(mailbox, "dispatch", return_value=LARGE_RESULT):
            reply = self.call("verify")
        (key,) = [p.stem for p in
                  (self.private / self.run / "mailbox").glob("*.json")]
        item = mailbox.lookup_receipt(self.private, self.run, key)
        raw = json.dumps(reply, sort_keys=True, allow_nan=False).encode()
        self.assertEqual(item["response"]["result_bytes"], len(raw))
        self.assertEqual(item["response"]["result_sha256"],
                         hashlib.sha256(raw).hexdigest())
