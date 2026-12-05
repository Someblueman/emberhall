"""Check ordered fixture batches against the sequential mailbox reference."""

from dataclasses import replace
import unittest
from unittest.mock import patch

from house import mailbox
from scripts.mailbox_single_trip_baseline import Call, Interrupted, Trial
from scripts.mailbox_single_trip_prototype import Batch, Prototype, compare
from tests.test_mailbox import MailboxCase


class MailboxSingleTripPrototypeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = MailboxCase()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.trial = Trial(self.fixture)
        self.batch = Batch("ordinary", self.trial.calls)
        self.prototype = Prototype(self.trial)

    def test_paired_workload(self):
        pair = compare()
        self.assertTrue(pair["responses_match"])
        self.assertTrue(pair["state_matches"])
        self.assertEqual(pair["sequential"]["request_envelopes"], 10)
        self.assertEqual(pair["batch"]["request_envelopes"], 1)
        self.assertEqual(pair["batch"]["response_envelopes"], 1)

    def stale_batch(self):
        calls = self.batch.calls
        claim = calls[7]
        stale = replace(claim, argv=(*claim.argv[:3], "1", *claim.argv[4:5],
                                     "fixture-next-claim-token", *claim.argv[6:]))
        return replace(self.batch, calls=(*calls[:7], stale, *calls[8:]))

    def test_stale_keeps_prefix_and_stops_suffix(self):
        batch = self.stale_batch()
        result = self.prototype.submit(batch)["response"]
        self.assertEqual([slot["status"] for slot in result["slots"]],
                         ["ok"] * 7 + ["rejected", "unattempted", "unattempted"])
        failed = result["slots"][7]["response"]
        self.assertIn("claim generation changed", failed["error"])
        state = self.trial.checkpoint(*batch.calls)
        self.assertEqual(state["tasks"]["file-note"]["status"], "done")
        self.assertIsNone(state["journal_receipts"]["claim-followup"])
        for index in (8, 9):
            self.assertIsNone(state["mailbox_receipts"][batch.calls[index].label])
            with self.assertRaises(FileNotFoundError):
                self.prototype.retrieve(batch.key, index)
        self.assertTrue(self.trial.send(batch.calls[-1])["response"]["ok"])

    def test_changed_payload_rejected_for_batch_and_slot_identity(self):
        batch = replace(self.batch, calls=self.batch.calls[:3])
        self.prototype.submit(batch)
        say = batch.calls[-1]
        before = self.trial.checkpoint(say)
        changed = replace(say, argv=(say.argv[0], "Changed text.", *say.argv[2:]))
        altered = replace(batch, calls=(*batch.calls[:2], changed))
        with self.assertRaisesRegex(ValueError, "batch request id reused"):
            self.prototype.submit(altered)
        other = Batch("another-batch", (changed,))
        rejected = self.prototype.submit(other)["response"]["slots"][0]["response"]
        self.assertIn("mailbox request id reused", rejected["error"])
        self.assertEqual(self.trial.checkpoint(say), before)

    def test_rejection_replays_even_after_claim_prerequisite_changes(self):
        batch = self.stale_batch()
        first = self.prototype.submit(batch)["response"]
        claim, release = self.batch.calls[7:9]
        advance = Call("advance-generation", (*claim.argv[:-1], "advance-generation"))
        self.assertTrue(self.trial.send(advance)["response"]["ok"])
        self.assertTrue(self.trial.send(release)["response"]["ok"])
        before = self.trial.checkpoint(batch.calls[7])
        with patch.object(mailbox, "process", side_effect=AssertionError("cached batch dispatched")):
            retry = self.prototype.submit(batch)["response"]
        self.assertEqual(retry, first)
        self.assertEqual(self.trial.checkpoint(batch.calls[7]), before)
        fresh = Call("fresh-claim", (*batch.calls[7].argv[:-1], "fresh-claim"))
        self.assertTrue(self.trial.send(fresh)["response"]["ok"])

    def test_resume_after_finish_commits_before_reply(self):
        finish = self.batch.calls[5]
        write = mailbox.write_json

        def cut(fd, name, data, limit):
            if name == finish.key + ".json" and "request" in data and "response" in data:
                raise Interrupted
            return write(fd, name, data, limit)

        with patch.object(mailbox, "write_json", cut), self.assertRaises(Interrupted):
            self.prototype.submit(self.batch)
        self.assertFalse((self.fixture.responses / f"batch-{self.batch.key}.json").exists())
        before = self.trial.checkpoint(finish)
        self.assertNotIn("response", before["mailbox_receipts"][finish.label])
        self.assertEqual(before["tasks"]["file-note"]["status"], "done")

        self.trial.record = type(self.trial.record)(self.trial.record.root)
        self.prototype = Prototype(self.trial)
        resumed = self.prototype.submit(self.batch)
        recovered = resumed["response"]["slots"][5]["response"]["result"]
        self.assertTrue(recovered["replayed"])
        self.assertEqual(recovered["sequence"], before["journal_receipts"][finish.label])
        after = self.trial.checkpoint(finish)
        self.assertEqual([e["op"] for e in after["events_since_seed"]],
                         ["claim", "say", "renew", "finish", "claim", "release"])
        self.assertEqual(resumed["record_work"]["append_apply_attempts"], 2)
        replay = self.prototype.submit(self.batch)
        self.assertEqual(replay["response"], resumed["response"])
        self.assertEqual(self.trial.checkpoint(finish), after)

    def test_bounded_reply_points_to_individual_results(self):
        self.prototype.reply_limit = 1900
        result = self.prototype.submit(self.batch)["response"]
        self.assertTrue(result["results_omitted"])
        self.assertEqual(len(result["slots"]), 10)
        self.assertTrue(all("response" not in slot for slot in result["slots"]))
        finish_slot = result["slots"][5]
        finish = self.prototype.retrieve(self.batch.key, 5)
        self.assertEqual(finish["id"], finish_slot["id"])
        receipt = self.prototype.retrieve(self.batch.key, 6)
        self.assertEqual(receipt["result"]["sequence"], finish["result"]["sequence"])
        self.assertEqual(receipt["result"]["event"]["id"], finish["result"]["request"])

    def test_ineligible_suffix_is_rejected_before_any_write(self):
        call = Call("ineligible", ("wait", "--as", self.fixture.resident, "--after", "0"))
        invalid = Batch("invalid", (self.batch.calls[1], call))
        before = self.trial.checkpoint(*invalid.calls)
        with self.assertRaisesRegex(ValueError, "ineligible"):
            self.prototype.submit(invalid)
        self.assertEqual(self.trial.checkpoint(*invalid.calls), before)


if __name__ == "__main__":
    unittest.main()
