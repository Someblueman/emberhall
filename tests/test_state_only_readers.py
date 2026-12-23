"""House tools that need only the journal's state stop copying every event."""
from unittest.mock import patch

from house import custodian
from house.record import Record
from tests.support import HouseCase


class StateOnlyReaderTests(HouseCase):
    def receipt_request(self, receipt_id, request="state-only-request"):
        return {"version": 1, "house": self.foundation["house_id"], "resident": "alice",
                "request": request, "action": "receipt", "data": {"id": receipt_id}}

    def test_the_custodian_receipt_reads_one_event_and_never_the_whole_journal(self):
        self.record.append("say", "alice", {"text": "a durable note"}, "note-receipt")
        state, events, _ = self.record.read()
        sequence = state["receipts"]["note-receipt"]
        record = Record(self.repo, checkpoint_dir=None)
        with patch.object(record, "read", side_effect=AssertionError("whole journal")):
            reply = custodian.handle(record, self.foundation["anchor"], "alice",
                                     self.receipt_request("note-receipt"))
        self.assertEqual(reply["result"], {"sequence": sequence, "event": events[sequence - 1]})
        self.assertIsNone(record._replay["events"])

    def test_missing_receipt_keeps_the_lookup_error(self):
        with patch.object(self.record, "read", side_effect=AssertionError("whole journal")):
            with self.assertRaisesRegex(KeyError, "missing-receipt"):
                custodian.handle(self.record, self.foundation["anchor"], "alice",
                                 self.receipt_request("missing-receipt"))

    def test_one_event_read_matches_the_whole_journal_read(self):
        self.record.append("say", "alice", {"text": "first"})
        self.record.append("say", "alice", {"text": "second"})
        events = self.record.read()[1]
        self.assertEqual(len(events), 5)
        for sequence, event in enumerate(events, 1):
            self.assertEqual(self.record.read_event(sequence), event)

    def test_reading_the_state_leaves_the_events_unmaterialised(self):
        record = Record(self.repo)
        state = record.read_state()
        self.assertEqual(state["sequence"], 3)
        self.assertIsNone(record._replay["events"])

    def test_the_state_read_gives_the_same_state_as_the_whole_journal_read(self):
        self.record.append("say", "alice", {"text": "a durable note"}, "note-receipt")
        whole_state = self.record.read()[0]
        bounded_state = self.record.read_state()
        self.assertEqual(whole_state["sequence"], bounded_state["sequence"])
        self.assertEqual(whole_state["receipts"], bounded_state["receipts"])
        self.assertEqual(whole_state["house_id"], bounded_state["house_id"])
