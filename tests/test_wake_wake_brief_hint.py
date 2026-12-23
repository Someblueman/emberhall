"""Exercise the wake reply through the fixed mailbox client."""
import shlex

from tests import test_mailbox


class WakeReplyHintTests(test_mailbox.MailboxCase):
    def prepare_wake(self, gap):
        cursor = self.arrive()["sequence"]
        actor = ["--as", self.resident]
        self.call("sleep", *actor, "--through", str(cursor), "--note", "Fixture sleep.")
        for _ in range(gap - 2):
            self.record.append("say", "watch-keeper", {"text": "Fixture backlog."})
        return cursor, ["wake", *actor, "--request", "return"]

    def test_large_gap_hint_runs_in_one_exchange_and_wake_replays(self):
        cursor, wake = self.prepare_wake(100)
        reply = self.call(*wake)
        hint = shlex.split(reply["wake_brief"])
        self.assertEqual(hint, [
            "./.house-client", "wake-brief", "--as", self.resident, "--after", str(cursor),
        ])
        self.assertEqual(reply["next"], f"python3 -m house read --as {self.resident}")
        read = ["read", "--as", self.resident, "--limit", "50", "--slim"]
        before = len(list(self.responses.glob("*.json")))
        first = self.call(*read, "--after", str(cursor))
        self.assertTrue(first["cursor"]["has_more"])
        second = self.call(*read, "--after", str(first["cursor"]["through"]))
        self.assertFalse(second["cursor"]["has_more"])
        self.assertEqual(len(list(self.responses.glob("*.json"))) - before, 2)

        before = len(list(self.responses.glob("*.json")))
        brief = self.call(*hint[1:])
        self.assertEqual(len(list(self.responses.glob("*.json"))) - before, 1)
        self.assertEqual(brief["unread"], 100)
        self.assertTrue(brief["first_page"]["lines"])
        self.assertIsNone(brief["next_page"])
        tail = self.call(*hint[1:], "--tail")
        self.assertEqual(tail["read_from_saved_cursor"],
                         f"read --as {self.resident} --after {cursor} --limit 100 --slim")

        state, _, head = self.record.read()
        replay = self.call(*wake)
        self.assertEqual(replay["request"], reply["request"])
        self.assertEqual(replay["sequence"], reply["sequence"])
        after, _, after_head = self.record.read()
        self.assertEqual(after_head, head)
        self.assertEqual(after["receipts"], state["receipts"])

    def test_recent_sleep_has_no_hint(self):
        cursor, wake = self.prepare_wake(2)
        reply = self.call(*wake)
        self.assertEqual(reply["sequence"] - cursor, 2)
        self.assertNotIn("wake_brief", reply)

    def test_gap_of_fifty_has_no_hint(self):
        cursor, wake = self.prepare_wake(50)
        reply = self.call(*wake)
        self.assertEqual(reply["sequence"] - cursor, 50)
        self.assertNotIn("wake_brief", reply)
