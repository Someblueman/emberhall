"""Acceptance checks for the mailbox comparison's sequential reference arm."""

import hashlib
import json
import unittest

from scripts.mailbox_single_trip_baseline import ARTIFACT, ARTIFACT_TEXT, run_trial, summarize


class MailboxSingleTripTests(unittest.TestCase):
    def test_ordinary_workflow(self):
        result = run_trial("ordinary")
        rows = result["rows"]
        summary = summarize(rows)
        self.assertEqual(len(rows), 10)
        self.assertTrue(all(ok for _, ok in summary["outcomes"]))
        self.assertEqual(summary["request_envelopes"], 10)
        self.assertEqual(summary["response_envelopes"], 10)
        self.assertEqual(summary["record_work"]["append_apply_attempts"], 6)

        said = rows[2]["response"]["result"]
        progress = rows[3]["response"]["result"]["events"]
        self.assertEqual([(e["op"], e["sequence"], e["id"]) for e in progress],
                         [("say", said["sequence"], said["request"])])
        finish, receipt = (rows[i]["response"]["result"] for i in (5, 6))
        self.assertEqual(receipt["event"]["id"], finish["request"])
        self.assertEqual(receipt["sequence"], finish["sequence"])
        self.assertEqual(receipt["event"]["data"]["artifacts"][ARTIFACT]["sha256"],
                         hashlib.sha256(ARTIFACT_TEXT.encode()).hexdigest())
        self.assertEqual(result["after"]["tasks"]["file-note"]["status"], "done")
        self.assertEqual(result["after"]["tasks"]["followup"]["status"], "open")
        self.assertEqual([e["op"] for e in result["after"]["events_since_seed"]],
                         ["claim", "say", "renew", "finish", "claim", "release"])

    def test_stale_and_stopped_suffix(self):
        for name in ("stale-claim", "stopped-suffix"):
            with self.subTest(name=name):
                result = run_trial(name)
                self.assertIn("claim generation changed", result["first"]["response"]["error"])
                self.assertEqual(result["before_rejection"]["head"], result["after"]["head"])
                self.assertEqual(result["after"]["tasks"]["file-note"]["status"], "done")
                self.assertIsNone(result["after"]["journal_receipts"]["claim-followup"])
                if name == "stale-claim":
                    self.assertTrue(result["continued_read"]["response"]["ok"])
                else:
                    self.assertEqual(result["unsubmitted"], ["release-followup", "read-close"])
                    for label in result["unsubmitted"]:
                        self.assertIsNone(result["after"]["mailbox_receipts"][label])

    def test_changed_payload_preserves_original_receipt(self):
        result = run_trial("changed-payload")
        self.assertIn("different content", result["retry"]["response"]["error"])
        self.assertEqual(result["before"]["head"], result["after"]["head"])
        self.assertEqual(result["before"]["mailbox_receipts"]["say-progress"],
                         result["after"]["mailbox_receipts"]["say-progress"])

    def test_cached_rejection_outlasts_prerequisite_change(self):
        result = run_trial("cached-rejection")
        self.assertEqual(result["first"]["response"], result["retry"]["response"])
        self.assertEqual(result["retry"]["dispatch_calls"], 0)
        self.assertEqual(result["before"], result["after_retry"])
        self.assertTrue(result["fresh_id"]["response"]["ok"])

    def test_commit_before_reply_is_recovered_once(self):
        result = run_trial("post-commit")
        self.assertFalse(result["delivered_before_retry"])
        before, after = result["before"], result["after"]
        self.assertEqual(before["events_since_seed"], after["events_since_seed"])
        self.assertEqual(before["journal_receipts"], after["journal_receipts"])
        self.assertEqual(result["retry"]["record_work"]["append_apply_attempts"], 0)
        original = before["mailbox_receipts"]["finish-note"]
        retried = after["mailbox_receipts"]["finish-note"]
        self.assertNotIn("response", original)
        self.assertEqual(original["sha256"], retried["sha256"])
        self.assertEqual(original["request"], retried["request"])
        self.assertTrue(retried["response"]["result"]["replayed"])
        self.assertEqual(retried["response"]["result"]["sequence"],
                         before["journal_receipts"]["finish-note"])

    def test_bounded_response_retains_receipt_identity(self):
        result = run_trial("bounded-response")
        first, retry = result["first"], result["retry"]
        self.assertEqual(first["response"], retry["response"])
        self.assertEqual(retry["dispatch_calls"], 1)
        stub = first["mailbox_receipt"]["response"]
        self.assertTrue(stub["omitted_read_body"])
        self.assertNotIn("result", stub)
        raw = json.dumps(first["response"]["result"], sort_keys=True, allow_nan=False).encode()
        self.assertEqual(stub["result_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertIn("response exceeds mailbox bound", result["over_bound"]["response"]["error"])
        receipt = result["retrieved_write"]["response"]["result"]
        self.assertEqual(dict(receipt["event"], sequence=receipt["sequence"]),
                         first["response"]["result"]["events"][0])
        self.assertEqual(result["before"]["head"], result["after"]["head"])


if __name__ == "__main__":
    unittest.main()
