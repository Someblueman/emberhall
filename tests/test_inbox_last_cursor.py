"""The inbox cursor comes from the tail of the journal, not a copy of all of it."""
import datetime as dt
import json
from unittest.mock import patch

from house import inbox
from house.life import CONTROLLER
from tests.support import HouseCase


class InboxCursorTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record.append("arrive", CONTROLLER, {"name": "Watch keeper"})

    def receipt(self, checked_through):
        return self.record.append("say", CONTROLLER, {
            "text": "house-inbox-v1 " + json.dumps({"accepted": [], "checked_through": checked_through})})

    def matches(self, event):
        return (event["op"] == "say" and event["actor"] == CONTROLLER
                and event["data"]["text"].startswith("house-inbox-v1 "))

    def test_the_reader_finds_the_same_receipt_the_whole_journal_scan_would(self):
        self.receipt(10)
        self.record.append("say", "alice", {"text": "unrelated"})
        self.receipt(20)
        events = self.record.read()[1]
        expected = [event for event in events if self.matches(event)][-1]
        found = self.record.read_last_event(self.matches)
        self.assertEqual(found, expected)
        self.assertEqual(json.loads(found["data"]["text"].split(" ", 1)[1])["checked_through"], 20)

    def test_the_reader_returns_nothing_when_no_event_matches(self):
        self.record.append("say", "alice", {"text": "unrelated"})
        self.assertIsNone(self.record.read_last_event(self.matches))

    def test_the_reader_finds_a_receipt_that_is_far_back_in_the_journal(self):
        self.receipt(30)
        for index in range(300):
            self.record.append("say", "alice", {"text": f"letter {index}"})
        found = self.record.read_last_event(self.matches)
        self.assertIsNotNone(found)
        self.assertEqual(json.loads(found["data"]["text"].split(" ", 1)[1])["checked_through"], 30)

    def test_the_poll_reads_its_cursor_from_the_tail_and_never_copies_the_journal(self):
        self.receipt(1_700_000_000)
        seen = {}

        def fake_tick(record, *, stamp, started_at):
            seen["stamp"] = stamp
            return "pending", None, {"status": "running"}

        with (patch.object(self.record, "read", side_effect=AssertionError("whole journal")),
              patch("house.inbox.pages", return_value=[]) as pages,
              patch("house.inbox_worker.tick", side_effect=fake_tick)):
            result = inbox.poll(self.record)
        self.assertEqual(result, {"accepted": []})
        self.assertEqual(pages.call_count, 0)
        self.assertEqual(seen["stamp"], dt.datetime.fromtimestamp(
            1_700_000_000 - 60, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
