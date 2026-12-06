"""Synthetic Git journals: warm dispatch is reuse, never a validation shortcut."""
from __future__ import annotations

import json
import time
from unittest.mock import patch

from house import mailbox, record as record_module
from house.__main__ import parser, run
from house.record import ANCHOR, REF, Record
from tests.support import HouseCase


class WarmMailboxTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record.append("learn", "alice", {"lesson": "example", "key": "example",
            "claim": "A synthetic lesson", "evidence": "Fixture only"})
        self.workspace = self.root / "room"
        self.workspace.mkdir()
        self.receipts = self.root / "receipts"
        self.receipts.mkdir()
        self.counter = 0

    def call(self, *argv):
        self.counter += 1
        key = mailbox.alias_id(str(self.counter))
        request = {"version": 1, "id": key, "argv": list(argv)}
        with mailbox.directory(self.receipts) as fd:
            return mailbox.process(self.record, self.workspace, "alice", "fixture", key, request, fd)

    def counted(self, callback):
        applied = []
        original = record_module.apply_event
        def apply(state, event, **kwargs):
            applied.append(event["id"])
            return original(state, event, **kwargs)
        with patch("house.record.apply_event", side_effect=apply):
            result = callback()
        return result, applied

    def test_unchanged_read_commands_replay_zero_events_and_match_cold_dispatch(self):
        mailbox.snapshot(self.record)
        for argv in (("read", "--as", "alice", "--after", "1", "--limit", "2"),
                     ("status", "--tasks"), ("rules",),
                     ("lesson", "example", "--as", "alice")):
            with self.subTest(command=argv[0]), patch("time.time", return_value=time.time()):
                expected = run(parser().parse_args(["--repo", str(self.repo), *argv]))
                # A warm command must not silently construct another Record.
                with patch("house.__main__.Record", side_effect=AssertionError("cold Record")):
                    response, applied = self.counted(lambda: self.call(*argv))
                self.assertTrue(response["ok"], response)
                self.assertEqual([], applied)
                self.assertEqual(json.dumps(expected, sort_keys=True),
                                 json.dumps(response["result"], sort_keys=True))

    def test_write_reuses_record_and_receipt_retry_does_not_append(self):
        mailbox.snapshot(self.record)
        argv = ("say", "--as", "alice", "--request", "stable", "Hello")
        response, applied = self.counted(lambda: self.call(*argv))
        self.assertTrue(response["ok"], response)
        self.assertEqual(1, len(applied), "only the new event is validated")
        result = response["result"]
        # Read once to verify the new Git commit; append currently keeps its
        # pre-write replay, so this costs one application, never a cold replay.
        actual, applied = self.counted(self.record.read)
        self.assertEqual(1, len(applied))
        self.assertEqual(Record(self.repo).read(), actual)
        args = parser().parse_args(["--repo", str(self.repo), *argv])
        args.request = result["request"]
        expected = run(args)
        self.counter -= 1  # Same transport id and payload, including saved response.
        retry, applied = self.counted(lambda: self.call(*argv))
        self.assertEqual(response, retry)
        self.assertEqual([], applied)
        self.assertTrue(expected["replayed"])
        self.assertEqual(result["sequence"], expected["sequence"])

    def test_warm_mutation_reads_only_inside_locked_append(self):
        mailbox.snapshot(self.record)
        with patch.object(self.record, "read", side_effect=AssertionError("full read")), \
                patch.object(self.record, "_verified_state",
                             wraps=self.record._verified_state) as state_reads, \
                patch.object(self.record, "locked", wraps=self.record.locked) as locks:
            response = self.call("say", "--as", "alice", "One locked read")
        self.assertTrue(response["ok"], response)
        self.assertEqual(1, locks.call_count)
        self.assertEqual(1, state_reads.call_count)

    def test_returned_data_cannot_change_later_results_or_replay(self):
        mailbox.snapshot(self.record)
        response = self.call("read", "--as", "alice", "--after", "0", "--limit", "10")
        response["result"]["events"][0]["data"]["name"] = "corrupted"
        response["result"]["events"].clear()
        lesson = self.call("lesson", "example", "--as", "alice")
        lesson["result"]["reviews"].append({"fake": True})
        self.assertEqual(Record(self.repo).read(), self.record.read())
        self.assertEqual([], self.call("lesson", "example", "--as", "alice")["result"]["reviews"])

    def test_external_append_is_verified_before_read_or_write(self):
        mailbox.snapshot(self.record)
        outsider = Record(self.repo)
        outsider.append("arrive", "carol", {"name": "Carol"})
        response, applied = self.counted(lambda: self.call("verify"))
        self.assertTrue(response["ok"], response)
        self.assertEqual(1, len(applied))
        self.assertEqual(len(outsider.read()[1]), response["result"]["events"])
        self.assertEqual(outsider.read(), self.record.read())

    def test_wake_claim_finish_and_sleep_validate_only_the_new_event(self):
        self.record.append("task", "alice", {"task": "work", "title": "Fixture",
            "description": "Synthetic task"})
        (self.workspace / "result.txt").write_text("Synthetic result\n")
        commands = [
            ("wake", "--as", "alice"),
            ("claim", "work", "--as", "alice", "--expect", "0",
             "--token", "alice-token", "--seconds", "1800"),
            ("finish", "work", "--as", "alice", "--token", "alice-token",
             "--result", "Synthetic finish", "--artifact", "result.txt"),
        ]
        for argv in commands:
            with self.subTest(command=argv[0]):
                mailbox.snapshot(self.record)
                response, applied = self.counted(lambda: self.call(*argv))
                self.assertTrue(response["ok"], response)
                self.assertEqual(1, len(applied))
                self.assertEqual(Record(self.repo).read(), self.record.read())
        state, _, _ = mailbox.snapshot(self.record)
        response, applied = self.counted(lambda: self.call("sleep", "--as", "alice",
            "--through", str(state["sequence"]), "--note", "Synthetic handoff"))
        self.assertTrue(response["ok"], response)
        self.assertEqual(1, len(applied))
        self.assertEqual(Record(self.repo).read(), self.record.read())

    def test_competing_claim_after_snapshot_is_checked_under_append_lock(self):
        self.record.append("task", "alice", {"task": "work", "title": "Fixture",
            "description": "Synthetic task"})
        mailbox.snapshot(self.record)
        dispatch = mailbox.dispatch
        def race(args, *, record):
            Record(self.repo).append("claim", "bob", {"task": "work", "expect": 0,
                "token": "bob-token", "seconds": 1800})
            return dispatch(args, record=record)
        with patch("house.mailbox.dispatch", side_effect=race):
            response = self.call("claim", "work", "--as", "alice", "--expect", "0",
                                 "--token", "alice-token", "--seconds", "1800")
        self.assertFalse(response["ok"], response)
        self.assertEqual(Record(self.repo).read(), self.record.read())
        self.assertTrue(self.call("say", "--as", "alice", "Still healthy")["ok"])

    def test_changed_anchor_is_not_hidden_by_mailbox_snapshot(self):
        mailbox.snapshot(self.record)
        anchor = self.record.ref(ANCHOR)
        self.record.git("update-ref", ANCHOR, self.record.ref(REF))
        response = self.call("rules")
        self.assertFalse(response["ok"])
        self.assertIn("foundation anchor mismatch", response["error"])
        self.record.git("update-ref", ANCHOR, anchor)
        self.assertTrue(self.call("rules")["ok"])

    def test_invalid_external_event_cannot_be_hidden_by_a_warm_record(self):
        state, _, head = mailbox.snapshot(self.record)
        bad = {"id": "invalid-external", "op": "say", "actor": "unknown",
               "at": state["at"], "data": {"text": "Not authorized"}}
        oid = self.record.commit(bad, head)
        self.record.git("update-ref", REF, oid, head)
        with self.assertRaises(ValueError):
            self.call("rules")
        self.assertIsNone(self.record._replay)
        self.record.git("update-ref", REF, head, oid)
        self.assertTrue(self.call("rules")["ok"])

    def test_rewound_history_is_reverified_instead_of_using_future_state(self):
        before = self.record.read()
        self.record.append("arrive", "carol", {"name": "Carol"})
        mailbox.snapshot(self.record)
        self.record.git("update-ref", REF, before[2])
        response = self.call("verify")
        self.assertTrue(response["ok"], response)
        self.assertEqual(before[2], response["result"]["head"])
        self.assertEqual(before, self.record.read())

    def test_fixed_identity_and_locked_claim_validation_are_preserved(self):
        mailbox.snapshot(self.record)
        with self.assertRaisesRegex(ValueError, "another resident"):
            self.call("say", "--as", "bob", "forged")
        self.record.append("task", "alice", {"task": "work", "title": "Fixture",
            "description": "Synthetic task"})
        mailbox.snapshot(self.record)
        Record(self.repo).append("claim", "bob", {"task": "work", "expect": 0,
            "token": "bob-token", "seconds": 1800})
        before = Record(self.repo).read()
        response = self.call("claim", "work", "--as", "alice", "--expect", "0",
                             "--token", "alice-token", "--seconds", "1800")
        self.assertFalse(response["ok"], response)
        self.assertEqual(before, Record(self.repo).read())

    def test_injected_record_must_match_the_command_root(self):
        args = parser().parse_args(["--repo", str(self.root), "rules"])
        with self.assertRaisesRegex(ValueError, "does not match"):
            run(args, record=self.record)

    def test_cli_without_injection_still_constructs_its_record(self):
        args = parser().parse_args(["--repo", str(self.repo), "rules"])
        with patch("house.__main__.Record", wraps=Record) as factory:
            self.assertEqual(run(args, record=self.record), run(args))
        factory.assert_called_once_with(str(self.repo))
