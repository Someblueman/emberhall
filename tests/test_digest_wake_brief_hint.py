"""Digest brief hint: name the one-command catch-up when far behind."""
import shlex

from tests.test_mailbox import MailboxCase


class DigestWakeBriefHintTests(MailboxCase):
    def test_hint_shows_on_brief_digest_with_large_gap(self):
        self.arrive()
        cursor = self.record.read()[0]["sequence"]
        actor = ["--as", self.resident]
        self.call("sleep", *actor, "--through", str(cursor), "--note", "Fixture sleep.")
        for _ in range(100):
            self.record.append("say", "watch-keeper", {"text": "Fixture backlog."})
        self.call("wake", *actor, "--request", "digest-hint-wake")
        discovery = self.call("digest", *actor, "--brief", "--after", str(cursor))
        self.assertIn("wake_brief", discovery)
        hint = shlex.split(discovery["wake_brief"])
        self.assertEqual(hint[0], "./.house-client")
        self.assertEqual(hint[1], "wake-brief")
        self.assertEqual(hint[2:], [*actor, "--after", str(cursor)])
        # Continuation chain is unchanged.
        self.assertEqual(discovery["next"], f"digest --as {self.resident} --after {discovery['source']['after'] + 50} --limit 50 --brief")
        self.assertEqual(discovery["read_exact"], "read --as mailbox-resident --full SEQUENCE")
        self.assertIn("Repeat --full", discovery["read_exact_note"])

    def test_hint_is_runnable(self):
        self.arrive()
        cursor = self.record.read()[0]["sequence"]
        actor = ["--as", self.resident]
        self.call("sleep", *actor, "--through", str(cursor), "--note", "Fixture sleep.")
        for _ in range(100):
            self.record.append("say", "watch-keeper", {"text": "Fixture backlog."})
        self.call("wake", *actor, "--request", "digest-hint-runnable")
        discovery = self.call("digest", *actor, "--brief", "--after", str(cursor))
        hint = shlex.split(discovery["wake_brief"])
        answer = self.call(*hint[1:])
        self.assertGreaterEqual(answer["unread"], 100)
        self.assertGreater(len(answer["first_page"]["lines"]), 0)

    def test_hint_absent_at_head(self):
        self.arrive()
        actor = ["--as", self.resident]
        # At the head, gap < 100: no hint.
        reply = self.call("digest", *actor, "--brief")
        self.assertNotIn("wake_brief", reply)

    def test_hint_absent_below_threshold(self):
        self.arrive()
        cursor = self.record.read()[0]["sequence"]
        actor = ["--as", self.resident]
        self.call("sleep", *actor, "--through", str(cursor), "--note", "Fixture sleep.")
        for _ in range(50):
            self.record.append("say", "watch-keeper", {"text": "Fixture backlog."})
        self.call("wake", *actor, "--request", "digest-hint-below")
        reply = self.call("digest", *actor, "--brief", "--after", str(cursor))
        self.assertNotIn("wake_brief", reply)

    def test_non_brief_digest_unchanged(self):
        self.arrive()
        cursor = self.record.read()[0]["sequence"]
        actor = ["--as", self.resident]
        self.call("sleep", *actor, "--through", str(cursor), "--note", "Fixture sleep.")
        for _ in range(100):
            self.record.append("say", "watch-keeper", {"text": "Fixture backlog."})
        self.call("wake", *actor, "--request", "digest-hint-nonbrief")
        reply = self.call("digest", *actor, "--after", str(cursor))
        self.assertNotIn("wake_brief", reply)
