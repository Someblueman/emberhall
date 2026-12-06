"""TDD tests for event-free receipt lookup and two retained inspection reader slots."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from unittest.mock import patch

from house import (
    life,
    mailbox_jobs,
    record as record_module,
    record_checkpoint,
    resident_actions,
    review_completion,
    staffing,
)
from house.home_work import contribution, git, room
from house.record import Record
from tests.support import HouseCase
from tests.test_project_work import projects, start_data


def _setup_private_key(common: Path) -> Path:
    folder = common / "house-home"
    folder.mkdir(mode=0o700, exist_ok=True)
    os.chmod(folder, 0o700)
    key_path = folder / record_checkpoint.KEY_NAME
    key_path.write_bytes(os.urandom(32))
    os.chmod(key_path, 0o600)
    return folder


class EventFreeReceiptLookupTests(HouseCase):
    def test_read_receipt_matches_full_read_without_retaining_events(self):
        self.record.append("say", "alice", {"text": "First"}, "req-1")
        self.record.append("say", "alice", {"text": "Second"}, "req-2")
        expected_state, expected_events, _ = Record(self.repo, checkpoint_dir=None).read()

        cold = Record(self.repo)
        with patch.object(Record, "_verified_read", side_effect=AssertionError("unexpected full replay")):
            state, seq, event = cold.read_receipt("req-2")
            missing_state, missing_seq, missing_event = cold.read_receipt("missing-req")
            none_state, none_seq, none_event = cold.read_receipt(None)
            empty_state, empty_seq, empty_event = cold.read_receipt("")

        self.assertEqual(state, expected_state)
        self.assertEqual(seq, expected_state["receipts"]["req-2"])
        self.assertEqual(event, expected_events[seq - 1])
        self.assertIsNone(cold._replay["events"])

        # Returned objects must be isolated from Record's private replay cache.
        state["residents"]["alice"]["name"] = "Mutated"
        event["data"]["text"] = "Mutated"
        self.assertEqual(cold._replay["state"]["residents"]["alice"]["name"], "Alice")

        self.assertEqual(missing_state, expected_state)
        self.assertIsNone(missing_seq)
        self.assertIsNone(missing_event)
        self.assertEqual(none_state, expected_state)
        self.assertIsNone(none_seq)
        self.assertIsNone(none_event)
        self.assertEqual(empty_state, expected_state)
        self.assertIsNone(empty_seq)
        self.assertIsNone(empty_event)

    def test_read_receipt_uses_sealed_checkpoint_on_cold_start(self):
        _setup_private_key(self.record.common)
        self.record.append("say", "alice", {"text": "Pre-checkpoint"}, "pre-req")
        Record(self.repo).read_state()  # writes sealed checkpoint
        self.record.append("say", "alice", {"text": "Tail event"}, "tail-req")
        expected_state, expected_events, _ = Record(self.repo, checkpoint_dir=None).read()

        cold = Record(self.repo)
        with patch.object(Record, "_verified_read", side_effect=AssertionError("unexpected full replay")), \
                patch("house.record.apply_event", wraps=record_module.apply_event) as applied:
            state_pre, seq_pre, ev_pre = cold.read_receipt("pre-req")
            state_tail, seq_tail, ev_tail = cold.read_receipt("tail-req")

        self.assertEqual(applied.call_count, 1)
        self.assertEqual(state_pre, expected_state)
        self.assertEqual(seq_pre, expected_state["receipts"]["pre-req"])
        self.assertEqual(ev_pre, expected_events[seq_pre - 1])
        self.assertEqual(state_tail, expected_state)
        self.assertEqual(seq_tail, expected_state["receipts"]["tail-req"])
        self.assertEqual(ev_tail, expected_events[seq_tail - 1])
        self.assertIsNone(cold._replay["events"])

    def test_read_receipt_preserves_legacy_verified_read_subclass(self):
        self.record.append("say", "alice", {"text": "Legacy"}, "legacy-req")
        calls = []

        class LegacyRecord(Record):
            def _verified_read(self, *, extension_only: bool = False):
                calls.append(extension_only)
                return super()._verified_read(extension_only=extension_only)

        legacy = LegacyRecord(self.repo)
        state, seq, event = legacy.read_receipt("legacy-req")
        self.assertEqual(len(calls), 1)
        self.assertEqual(seq, state["receipts"]["legacy-req"])
        self.assertEqual(event["data"]["text"], "Legacy")

    def test_resident_actions_known_result_short_circuits_read_only_commands(self):
        self.record.append("say", "alice", {"text": "Existing receipt"}, "reused-req")
        readonly_commands = (
            ["integrate", "--as", "alice", "author", "--inspect"],
            ["integrate", "--as", "alice", "author", "--inspect", "--path", "note.md"],
            ["integrate", "--as", "alice", "author", "--export-patch"],
            ["council", "--as", "alice", "status"],
            ["council", "--as", "alice", "wake-prompt"],
            ["view", "--as", "alice", "index.html"],
            ["read-site", "--as", "alice", "head.json"],
            ["reedbank", "--as", "alice", "status"],
        )
        with patch.object(Record, "read", side_effect=AssertionError("read called")), \
                patch.object(Record, "read_state", side_effect=AssertionError("read_state called")), \
                patch.object(Record, "read_receipt", side_effect=AssertionError("read_receipt called")), \
                patch.object(Record, "_verified_read", side_effect=AssertionError("_verified_read called")), \
                patch.object(Record, "_verified_state", side_effect=AssertionError("_verified_state called")):
            for argv in readonly_commands:
                with self.subTest(argv=argv):
                    self.assertIsNone(
                        resident_actions.known_result(self.record, "alice", "run-1", argv, "reused-req")
                    )

    def test_resident_actions_known_result_recovers_receipt_without_full_read(self):
        self.record.append("arrive", "carol", {"name": "Carol"})
        notice = self.record.append("say", "alice", {"text": "Notice fixture"}, "council-notice-p1")
        tested = self.record.append("say", "alice", {"text": "Runtime test fixture"}, "runtime-tested-t1")

        cold = Record(self.repo)
        with patch.object(Record, "_verified_read", side_effect=AssertionError("unexpected full replay")):
            self.assertEqual(
                resident_actions.known_result(
                    cold, "alice", "run-1", ["council", "--as", "alice", "notice", "p1"], "ignored"
                ),
                {"request": "council-notice-p1", "sequence": notice["sequence"], "replayed": True},
            )
            self.assertEqual(
                resident_actions.known_result(
                    cold, "alice", "run-1",
                    ["runtime-test", "--as", "alice", "--task", "t1", "--token", "tok"], "ignored"
                ),
                {"request": "runtime-tested-t1", "sequence": tested["sequence"], "replayed": True},
            )
            # Another resident must never inherit Alice's receipt.
            self.assertIsNone(
                resident_actions.known_result(
                    cold, "carol", "run-2", ["council", "--as", "carol", "notice", "p1"], "ignored"
                )
            )
            self.assertIsNone(
                resident_actions.known_result(
                    cold, "alice", "run-1", ["council", "--as", "alice", "notice", "missing"], "ignored"
                )
            )
        self.assertIsNone(cold._replay["events"])

    def test_reader_record_integrate_inspect_stays_event_free_end_to_end(self):
        self.record = projects(self)
        self.repo = self.record.root
        (self.repo / "note.md").write_text("Base\n")
        git(self.repo, "add", "note.md")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Fixture",
            "-c", "user.email=fixture@local", "commit", "-qm", "Fixture source")
        base = git(self.repo, "rev-parse", "HEAD")
        private = self.record.common / "house-home"
        private.mkdir(exist_ok=True)
        run = "a" * 32
        reviewer = "resident-" + run
        for r in (run, "author"):
            self.record.append("life", life.CONTROLLER, start_data(r, source_head=base))
            self.record.append("arrive", "resident-" + r, {"name": "Reviewer" if r == run else "Author"})
        self.record.append("life", life.CONTROLLER, {"kind": "run-launched", "run": run, "pgid": os.getpid()})
        workspace = room(self.record, private, run, base)
        author_room = room(self.record, private, "author", base)
        (author_room / "note.md").write_text("Event-free inspection bytes.\n")
        contribution(author_room, base, private / "author" / "contribution.json", journal_artifacts={})
        self.record.append("life", life.CONTROLLER, {
            "kind": "run-finish", "run": "author", "outcome": "success",
            "exit_code": 0, "usage": {}, "elapsed_seconds": 1,
        })

        worker = mailbox_jobs.ReaderRecord(self.repo)
        worker.inspection = True
        with patch.object(mailbox_jobs, "warm_workers_changed", return_value=True), \
                patch.object(Record, "_verified_read", side_effect=AssertionError("unexpected full replay")):
            result = resident_actions.execute(
                worker, workspace, reviewer, run,
                ["integrate", "--as", reviewer, "author", "--inspect", "--path", "note.md"],
                "inspect-req-1",
            )
        self.assertIn("Event-free inspection bytes.", result["content"])
        self.assertIsNone(worker._replay["events"])

    def test_review_completion_known_result_recovers_without_full_read(self):
        self.record = projects(self)
        self.repo = self.record.root
        (self.repo / "note.md").write_text("Base\n")
        git(self.repo, "add", "note.md")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Fixture",
            "-c", "user.email=fixture@local", "commit", "-qm", "Base commit")
        base = git(self.repo, "rev-parse", "HEAD")
        private = self.record.common / "house-home"
        private.mkdir(exist_ok=True)
        self.record.append("life", life.CONTROLLER, start_data("source-run", source_head=base))
        self.record.append("arrive", "resident-source-run", {"name": "Author"})
        author_room = room(self.record, private, "source-run", base)
        (author_room / "note.md").write_text("Changed\n")
        report = contribution(author_room, base, private / "source-run" / "contribution.json", journal_artifacts={})
        self.record.append("life", life.CONTROLLER, {
            "kind": "run-finish", "run": "source-run", "outcome": "success",
            "exit_code": 0, "usage": {}, "elapsed_seconds": 1,
        })

        reviewer = "review-known-reviewer"
        self.record.append("arrive", reviewer, {"name": "Reviewer"})
        with patch.object(staffing, "enabled", lambda state: True):
            self.record.append("task", reviewer, {
                "task": "review-known", "title": "Review", "description": "Check",
                "helper": "review", "review_run": "source-run",
            })
            token = "review-tok"
            self.record.append("claim", reviewer, {
                "task": "review-known", "token": token, "expect": 0, "seconds": 600,
            })
            receipt = {
                "run": "source-run", "actor": reviewer, "base": base,
                "contribution": report["commit"], "status": "rejected",
                "reason": "fixture rejection",
            }
            (private / "source-run" / "integration.json").write_text(json.dumps(receipt))
            done = review_completion.complete(self.record, "review-known", reviewer, token, "known-req")

            cold = Record(self.repo)
            with patch.object(Record, "_verified_read", side_effect=AssertionError("unexpected full replay")):
                self.assertIsNone(review_completion.known_result(cold, "review-known", reviewer, token, ""))
                known = review_completion.known_result(cold, "review-known", reviewer, token, "known-req")
                with self.assertRaisesRegex(ValueError, "another resident"):
                    review_completion.known_result(cold, "review-known", "alice", token, "known-req")

        self.assertEqual(known["sequence"], done["sequence"])
        self.assertTrue(known["replayed"])
        self.assertEqual(known["status"], "rejected")
        self.assertIsNone(cold._replay["events"])

    def test_inspection_readers_widened_to_both_reader_slots(self):
        self.assertEqual(mailbox_jobs.INSPECTION_READERS, mailbox_jobs.READER_SLOTS)
        self.assertEqual(mailbox_jobs.INSPECTION_READERS, ("reader.lock", "reader-1.lock"))
