"""Authorize disclosure against claim and run transitions in a disposable journal."""
from dataclasses import replace
from hashlib import sha256
from unittest.mock import patch

from house.governance import canonical
from house.study_copy_access import StudyCopyApproval, require_access
from tests.support import HouseCase


class StudyCopyAccessTests(HouseCase):
    run_id = "independent-rerun"
    recipient = "carol"
    task = "rerun-study"

    def setUp(self):
        super().setUp()
        self.record.append("arrive", "watch-keeper", {"name": "Controller"})
        self.record.append("task", "alice", {
            "task": self.task, "title": "Rerun the study", "description": "Use the approved copy",
        })
        self.record.append("life", "watch-keeper", {
            "kind": "run-start", "run": self.run_id, "resident": self.recipient, "agent": "codex",
            "model": "gpt-6.1-sol", "source_head": "a" * 40, "workspace": "residents/" + self.run_id,
            "policy_revision": "fixture", "mode": "work",
        })
        self.record.append("arrive", self.recipient, {"name": "Carol"})
        self.claim("token-one", 0)
        state = self.record.read_state()
        self.held_receipt = {
            "format": "bounded-journal-input-receipt-v1",
            "journal_head": "b" * 40,
            "runs": {"tree_sha256": "c" * 64},
        }
        self.approval = StudyCopyApproval(
            house_id=state["house_id"], producer="alice", recipient=self.recipient, task=self.task,
            generation=state["tasks"][self.task]["generation"], expires_at=state["at"] + 300,
            receipt_sha256=sha256(canonical(self.held_receipt)).hexdigest(),
        )

    def launch(self):
        self.record.append("life", "watch-keeper", {
            "kind": "run-launched", "run": self.run_id, "pgid": 42,
        })

    def claim(self, token, generation):
        self.record.append("claim", self.recipient, {
            "task": self.task, "token": token, "expect": generation, "seconds": 600,
        })

    def authorize(self, **changes):
        args = dict(approval=self.approval, resident=self.recipient, run=self.run_id,
                    held_receipt=self.held_receipt)
        require_access(self.record, **(args | changes))

    def test_live_recipient_can_retry_after_renewal_and_journal_stays_unchanged(self):
        self.launch()
        self.authorize()
        self.record.append("renew", self.recipient, {"task": self.task, "token": "token-one", "seconds": 900})
        before = self.record.read()
        with self.record.locked():
            self.authorize(held_receipt=dict(reversed(list(self.held_receipt.items()))))
        self.assertEqual(self.record.read(), before)

    def test_absent_approval_foreign_house_producer_and_wrong_copy_are_refused(self):
        self.launch()
        for changes, error in (
            ({"approval": None}, "no study copy is approved"),
            ({"approval": replace(self.approval, house_id="elsewhere")}, "another house"),
            ({"resident": "alice"}, "independent recipient"),
            ({"resident": "bob"}, "independent recipient"),
            ({"approval": replace(self.approval, producer=self.recipient)}, "independent recipient"),
            ({"held_receipt": self.held_receipt | {"runs": {"tree_sha256": "d" * 64}}}, "differs"),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                self.authorize(**changes)

    def test_inactive_unlaunched_foreign_and_sleeping_rooms_are_refused(self):
        with self.assertRaisesRegex(ValueError, "active launched room"):
            self.authorize()
        self.launch()
        with self.assertRaisesRegex(ValueError, "active launched room"):
            self.authorize(run="other-room")
        self.record.append("sleep", self.recipient, {
            "through": self.record.read_state()["sequence"], "note": "Later",
        })
        with self.assertRaisesRegex(ValueError, "active launched room"):
            self.authorize()
        self.record.append("wake", self.recipient, {})
        self.authorize()
        self.record.append("life", "watch-keeper", {
            "kind": "run-finish", "run": self.run_id, "outcome": "interrupted", "exit_code": None,
            "usage": {}, "elapsed_seconds": 1,
        })
        with self.assertRaisesRegex(ValueError, "active launched room"):
            self.authorize()

    def test_release_and_same_resident_reclaim_invalidate_old_approval(self):
        self.launch()
        self.record.append("release", self.recipient, {
            "task": self.task, "token": "token-one", "note": "Handoff",
        })
        with self.assertRaisesRegex(ValueError, "live rerun claim"):
            self.authorize()
        self.claim("token-two", 1)
        with self.assertRaisesRegex(ValueError, "generation changed"):
            self.authorize()
        self.authorize(approval=replace(self.approval, generation=2))

    def test_claim_and_approval_expire_at_their_respective_boundaries(self):
        self.launch()
        state = self.record.read_state()
        lease_end = state["tasks"][self.task]["until"]
        with patch("house.study_copy_access.time", return_value=lease_end):
            with self.assertRaisesRegex(ValueError, "live rerun claim"):
                self.authorize(approval=replace(self.approval, expires_at=lease_end + 1))
        with patch("house.study_copy_access.time", return_value=self.approval.expires_at):
            with self.assertRaisesRegex(ValueError, "approval expired"):
                self.authorize()
        with patch("house.study_copy_access.time", return_value=state["at"] - 1):
            with self.assertRaisesRegex(ValueError, "approval expired"):
                self.authorize(approval=replace(self.approval, expires_at=state["at"]))
            with self.assertRaisesRegex(ValueError, "invalid"):
                self.authorize(approval=replace(self.approval, expires_at=float("inf")))
