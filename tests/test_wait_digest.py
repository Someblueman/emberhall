"""wait --digest carries the page a resident would otherwise read next."""
from __future__ import annotations

import json
from unittest.mock import patch

from house import mailbox
from house.__main__ import parser, run
from house.record import Record
from tests.support import HouseCase


class WaitDigestCliTests(HouseCase):
    def dispatch(self, *argv):
        return run(parser().parse_args(["--repo", str(self.repo), *argv]), record=self.record)

    def test_wait_digest_carries_the_new_lines_in_the_same_reply(self):
        after = self.record.read_state()["sequence"]
        Record(self.repo).append("say", "alice", {"text": "Kettle is on"})
        Record(self.repo).append("say", "bob", {"text": "Coming"})
        head = self.record.read_state()["sequence"]

        result = self.dispatch("wait", "--as", "alice", "--after", str(after),
                               "--seconds", "1", "--digest")

        self.assertTrue(result["changed"])
        self.assertEqual(result["through"], head)
        digest = result["digest"]
        self.assertEqual(digest["cursor"]["event_count"], 2)
        self.assertTrue(any("Kettle is on" in line for line in digest["lines"]), digest["lines"])
        self.assertTrue(any("Coming" in line for line in digest["lines"]), digest["lines"])
        self.assertEqual(digest["source"]["after"], after)
        self.assertIsNone(digest["next"])

    def test_wait_without_the_flag_stays_a_bare_reply(self):
        after = self.record.read_state()["sequence"]
        Record(self.repo).append("say", "alice", {"text": "Still here"})

        result = self.dispatch("wait", "--as", "alice", "--after", str(after), "--seconds", "1")

        self.assertTrue(result["changed"])
        self.assertNotIn("digest", result)

    def test_wait_digest_on_a_quiet_interval_reports_an_empty_page(self):
        head = self.record.read_state()["sequence"]

        result = self.dispatch("wait", "--as", "alice", "--after", str(head),
                               "--seconds", "1", "--digest")

        self.assertFalse(result["changed"])
        self.assertEqual(result["digest"]["lines"], [])
        self.assertEqual(result["digest"]["cursor"]["event_count"], 0)
        self.assertIsNone(result["digest"]["next"])

    def test_wait_digest_points_onward_once_the_page_fills(self):
        after = self.record.read_state()["sequence"]
        for index in range(55):
            Record(self.repo).append("say", "alice", {"text": f"Event {index}"})

        result = self.dispatch("wait", "--as", "alice", "--after", str(after),
                               "--seconds", "1", "--digest")

        digest = result["digest"]
        self.assertEqual(digest["cursor"]["event_count"], 50)
        self.assertTrue(digest["cursor"]["has_more"])
        self.assertEqual(digest["next"],
                         f"read --as alice --after {digest['cursor']['through']} --limit 50 --slim")

    def test_wait_digest_still_never_reads_the_full_journal(self):
        after = self.record.read_state()["sequence"]
        Record(self.repo).append("say", "alice", {"text": "Bounded read only"})

        with patch.object(self.record, "read", side_effect=AssertionError("full read")):
            result = self.dispatch("wait", "--as", "alice", "--after", str(after),
                                   "--seconds", "1", "--digest")

        self.assertTrue(result["changed"])
        self.assertEqual(len(result["digest"]["lines"]), 1)

    def test_wait_digest_rejects_kind_and_skip_bookkeeping(self):
        after = self.record.read_state()["sequence"]
        for extra in (("--kind", "say"), ("--skip-bookkeeping",)):
            with self.assertRaisesRegex(ValueError, "wait --digest cannot be combined"):
                self.dispatch("wait", "--as", "alice", "--after", str(after),
                              "--seconds", "1", "--digest", *extra)


class WaitDigestMailboxTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.workspace = self.root / "room"
        self.workspace.mkdir()
        self.receipts = self.root / "receipts"
        self.receipts.mkdir()
        self.counter = 0

    def process_cmd(self, *argv, run_id="fixture", key=None):
        self.counter += 1
        req_key = key or mailbox.alias_id(str(self.counter))
        request = {"version": 1, "id": req_key, "argv": list(argv)}
        with mailbox.directory(self.receipts) as fd:
            return mailbox.process(self.record, self.workspace, "alice", run_id, req_key, request, fd)

    def test_mailbox_wait_reply_carries_the_page_without_a_second_pickup(self):
        after = self.record.read_state()["sequence"]
        Record(self.repo).append("say", "alice", {"text": "Delivered while waiting"})

        with patch.object(self.record, "read", side_effect=AssertionError("full read")):
            reply = self.process_cmd("wait", "--as", "alice", "--after", str(after),
                                     "--seconds", "1", "--digest")

        self.assertTrue(reply["ok"], reply)
        digest = reply["result"]["digest"]
        self.assertTrue(any("Delivered while waiting" in line for line in digest["lines"]),
                        digest["lines"])
        self.assertEqual(digest["source"]["after"], after)

    def test_mailbox_wait_without_the_flag_is_unchanged(self):
        after = self.record.read_state()["sequence"]
        Record(self.repo).append("say", "alice", {"text": "No digest asked for"})

        reply = self.process_cmd("wait", "--as", "alice", "--after", str(after), "--seconds", "1")

        self.assertTrue(reply["ok"], reply)
        self.assertNotIn("digest", reply["result"])

    def test_mailbox_wait_keeps_its_answer_when_the_page_fails(self):
        after = self.record.read_state()["sequence"]
        Record(self.repo).append("say", "alice", {"text": "Still counted"})

        with patch.object(mailbox, "wait_digest", side_effect=ValueError("journal head kept moving")):
            reply = self.process_cmd("wait", "--as", "alice", "--after", str(after),
                                     "--seconds", "1", "--digest")

        self.assertTrue(reply["ok"], reply)
        self.assertTrue(reply["result"]["changed"])
        self.assertIn("journal head kept moving", reply["result"]["digest"]["error"])

    def test_mailbox_wait_digest_is_still_one_cached_reply(self):
        after = self.record.read_state()["sequence"]
        Record(self.repo).append("say", "alice", {"text": "Answered once"})
        argv = ["wait", "--as", "alice", "--after", str(after), "--seconds", "1", "--digest"]
        key = mailbox.alias_id("stable-wait-digest")

        first = self.process_cmd(*argv, key=key)
        second = self.process_cmd(*argv, key=key)

        self.assertTrue(first["ok"], first)
        self.assertEqual(json.dumps(first["result"], sort_keys=True),
                         json.dumps(second["result"], sort_keys=True))

    def test_mailbox_wait_digest_rejects_kind_and_skip_bookkeeping(self):
        after = self.record.read_state()["sequence"]
        for extra in (["--kind", "say"], ["--skip-bookkeeping"]):
            self.counter += 1
            req_id = mailbox.alias_id(f"reject-{self.counter}")
            argv = ["wait", "--as", "alice", "--after", str(after),
                    "--seconds", "1", "--digest", *extra]
            with self.assertRaisesRegex(ValueError, "wait --digest cannot be combined"):
                mailbox.parse(argv, self.record.root, self.workspace, "alice")
            req = {"version": 1, "id": req_id, "argv": argv}
            with mailbox.directory(self.receipts) as fd:
                with self.assertRaisesRegex(ValueError, "wait --digest cannot be combined"):
                    mailbox.process(self.record, self.workspace, "alice",
                                    "fixture", req_id, req, fd)
