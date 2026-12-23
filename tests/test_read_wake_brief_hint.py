"""Follow the suggested command through a disposable fixed client."""
import json
import shlex
import time

from house import mailbox, work_metrics
from tests.test_mailbox import MailboxCase


class WakeBriefHintTests(MailboxCase):
    def test_hint_shows_on_forward_read_with_large_gap(self):
        self.arrive()
        cursor = self.record.read()[0]["sequence"]
        actor = ["--as", self.resident]
        self.call("sleep", *actor, "--through", str(cursor), "--note", "Fixture sleep.")
        for _ in range(100):
            self.record.append("say", "watch-keeper", {"text": "Fixture backlog."})
        self.call("wake", *actor, "--request", "forward-wake")
        discovery = self.call("read", *actor, "--slim", "--after", str(cursor))
        hint = shlex.split(discovery["wake_brief"])
        self.assertEqual(hint[0], "./.house-client")
        self.assertEqual(hint[2:], [*actor, "--after", str(cursor)])
        self.assertIsNotNone(discovery["next"])
        self.assertIn(mailbox.READ_LIMIT_HINT, discovery["note"])
        self.assertIn(mailbox.READ_BOOKKEEPING_HINT, discovery["note"])
        for extra in ([], ["--skip-bookkeeping"]):
            digest = self.call("digest", *actor, "--brief", *extra)
            self.assertIn("Repeat --full for multiple sequences.", digest["read_exact_note"])
            self.assertIn(mailbox.READ_LIMIT_HINT, digest["read_exact_note"])
            self.assertIn(mailbox.READ_BOOKKEEPING_HINT, digest["read_exact_note"])

    def test_hint_is_runnable_and_fresh_across_wakes(self):
        self.arrive()
        cursor = self.record.read()[0]["sequence"]
        actor = ["--as", self.resident]
        read = ["read", *actor, "--slim"]
        self.assertNotIn("wake_brief", self.call(*read))
        self.call("sleep", *actor, "--through", str(cursor), "--note", "Fixture sleep.")
        for _ in range(100):
            self.record.append("say", "watch-keeper", {"text": "Fixture backlog."})
        self.call("wake", *actor, "--request", "first-wake")
        discovery = self.call(*read)
        hint = shlex.split(discovery["wake_brief"])
        self.assertEqual(hint[0], "./.house-client")
        self.assertEqual(hint[2:], [*actor, "--after", str(cursor)])
        self.assertIsNotNone(discovery["next"])
        wrong_actor = [*hint[1:3], "another-resident", *hint[4:]]
        error = self.collect(self.start(*wrong_actor), success=False)
        self.assertIn("assigned actor", error)

        def exchanges(action, expected):
            started = time.time()
            before = len(list(self.responses.glob("*.json")))
            result = action()
            self.assertEqual(len(list(self.responses.glob("*.json"))) - before, expected)
            metrics = work_metrics.waiting(
                self.private, self.run, started, time.time(), explorer=True)
            self.assertEqual(metrics["journal_read_pickups"], expected)
            return result

        def baseline():
            return (self.call("status", "--wake-backlog", str(cursor), *actor),
                    self.call(*read, "--tail", "--limit", "100", "--skip-bookkeeping"))

        brief, page = exchanges(baseline, 2)
        answer = exchanges(lambda: self.call(*hint[1:]), 1)
        self.assertEqual(answer["brief"]["sections"], brief["sections"])
        pool = brief["gap_digest"]
        self.assertEqual(answer["significant_count"],
                         len(pool["significant"]) + pool["omitted"])
        self.assertEqual(answer["first_page"], page)
        self.assertEqual(answer["first_page"]["source"]["after"], brief["head_sequence"] - 100)
        self.assertEqual(answer["next_page"],
                         f"read --as {self.resident} --after {cursor} --limit 102 --slim")
        self.assertEqual(answer["unread"], brief["head_sequence"] - cursor)
        self.assertTrue(any(section["title"].startswith("Ready")
                            for section in brief["sections"]))

        self.call("sleep", *actor, "--through", str(cursor), "--note", "Same cursor.")
        self.call("wake", *actor, "--request", "second-wake")
        fresh = self.call(*hint[1:])
        self.assertEqual(fresh["unread"], answer["unread"] + 2)
        self.assertEqual(self.call(*read)["source"]["after"], cursor)

    def test_495_event_preview_respects_encoded_budget_and_resumes_from_saved_cursor(self):
        cursor = self.arrive()["sequence"]
        actor = ["--as", self.resident]
        self.call("sleep", *actor, "--through", str(cursor), "--note", "Fixture sleep.")
        for number in range(493):
            self.record.append("say", "watch-keeper", {"text": f"Entry {number} " + "🦉" * 200})
        self.call("wake", *actor, "--request", "large-gap-wake")

        forward = self.call("read", "--slim", "--after", str(cursor), *actor)
        head = self.call("read", "--slim", "--tail", "--limit", "100", *actor)
        answer = self.call("wake-brief", "--after", str(cursor), *actor)
        preview = answer["first_page"]

        def encoded_size(page):
            return len(json.dumps({"first_page": page}, indent=2).encode("utf-8"))

        self.assertEqual(answer["unread"], 495)
        self.assertGreater(encoded_size(forward), mailbox.WAKE_PREVIEW_BYTES)
        self.assertGreater(encoded_size(head), mailbox.WAKE_PREVIEW_BYTES)
        self.assertLessEqual(encoded_size(preview), mailbox.WAKE_PREVIEW_BYTES)
        self.assertGreater(len(preview["lines"]), 1)
        self.assertLess(len(preview["lines"]), len(head["lines"]))
        self.assertEqual(preview["lines"], head["lines"][-len(preview["lines"]):])
        self.assertEqual(preview["cursor"]["through"], cursor + 495)
        self.assertEqual(preview["source"]["after"] + 1, preview["cursor"]["first_sequence"])
        self.assertEqual(preview["cursor"]["event_count"], len(preview["lines"]))
        self.assertEqual(answer["next_page"],
                         f"read --as {self.resident} --after {cursor} --limit 495 --slim")
        resumed = self.call(*shlex.split(answer["next_page"]))
        self.assertEqual(resumed["lines"][:len(forward["lines"])], forward["lines"])
        self.assertEqual(resumed["cursor"]["through"], cursor + 495)
        self.assertIsNone(resumed["next"])
        self.assertNotIn("read_without_bookkeeping", answer)
        self.assertEqual(resumed["source"]["after"], cursor)
        self.assertEqual(self.record.read()[0]["residents"][self.resident]["cursor"], cursor)
