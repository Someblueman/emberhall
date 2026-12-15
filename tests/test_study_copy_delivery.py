"""Exercise study-copy delivery with a disposable journal and real input receipts."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch

from house.governance import canonical
from house.study_copy_access import StudyCopyApproval
from house.study_copy_delivery import DeliveryRefused, deliver
from scripts import bounded_journal_study as study
from scripts import study_copy_input_receipt as receipt
from tests.support import HouseCase


class StudyCopyDeliveryTests(HouseCase):
    run_id = "independent-rerun"
    task_id = "rerun-study"
    recipient = "carol"

    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        root = Path(scratch.name)
        with patch.object(study, "TAIL", 2):
            bundle, _, cls.head, runs, _, _ = study.fixture(root / "fixture")
        cls.export = root / "export"
        cls.export.mkdir()
        bundle.rename(cls.export / "journal.bundle")
        runs.rename(cls.export / "runs")
        cls.expected = receipt.input_receipt(cls.export)

    def setUp(self):
        super().setUp()
        self.hold = self.root / "held"
        shutil.copytree(self.export, self.hold)
        self.scratch = self.root / "recipient-scratch" / self.run_id
        self.scratch.mkdir(mode=0o700, parents=True)
        self.dest = self.scratch / "study-copy"

        self.record.append("arrive", "watch-keeper", {"name": "Controller"})
        self.record.append("task", "alice", {
            "task": self.task_id, "title": "Rerun the study", "description": "Use the approved copy",
        })
        self.record.append("life", "watch-keeper", {
            "kind": "run-start", "run": self.run_id, "resident": self.recipient, "agent": "codex",
            "model": "gpt-6.1-sol", "source_head": "a" * 40, "workspace": "residents/" + self.run_id,
            "policy_revision": "fixture", "mode": "work",
        })
        self.record.append("arrive", self.recipient, {"name": "Carol"})
        self.record.append("life", "watch-keeper", {
            "kind": "run-launched", "run": self.run_id, "pgid": 42,
        })
        self.record.append("claim", self.recipient, {
            "task": self.task_id, "token": "claim-token", "expect": 0, "seconds": 600,
        })
        state = self.record.read_state()
        self.approval = StudyCopyApproval(
            house_id=state["house_id"], producer="alice", recipient=self.recipient, task=self.task_id,
            generation=state["tasks"][self.task_id]["generation"], expires_at=state["at"] + 300,
            receipt_sha256=sha256(canonical(self.expected)).hexdigest(),
        )
        self.keywords = dict(
            record=self.record, approval=self.approval, resident=self.recipient, run=self.run_id,
            hold_dir=self.hold, expected_receipt=self.expected,
            recipient_scratch=self.scratch, receipt_of=receipt.input_receipt,
        )

    def deliver(self, **overrides):
        return deliver(**(self.keywords | overrides))

    def test_success_stages_and_verifies_with_measurements(self):
        before = receipt.input_receipt(self.hold)
        result = self.deliver()
        self.assertGreaterEqual(result["provisioning_seconds"], 0.0)
        self.assertEqual(result["retained_bytes"], before["logical_bytes"])
        self.assertEqual(result["journal_head"], self.head)
        self.assertEqual(receipt.input_receipt(self.dest), before)
        self.assertEqual(receipt.input_receipt(self.hold), before)
        self.assertEqual(list(self.scratch.iterdir()), [self.dest])

    def test_read_only_held_root_publishes_a_read_only_copy(self):
        self.hold.chmod(0o500)

        self.deliver(read_only=True)

        self.assertEqual(receipt.input_receipt(self.dest), self.expected)
        self.assertEqual(receipt.input_receipt(self.hold), self.expected)
        self.assertEqual(self.hold.stat().st_mode & 0o777, 0o500)
        for path in (self.dest, *self.dest.rglob("*")):
            self.assertEqual(path.stat().st_mode & 0o222, 0, str(path))
        self.assertEqual(list(self.scratch.iterdir()), [self.dest])

    def test_refuses_when_held_receipt_differs(self):
        mailbox = self.hold / "runs" / format(4, "032x") / "mailbox"
        mailbox.rmdir()
        with self.assertRaisesRegex(DeliveryRefused, "held copy receipt differs"):
            self.deliver()
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_refuses_invalid_access_before_reading_the_hold(self):
        for changes, message in (
            ({"approval": replace(self.approval, expires_at=0)}, "approval expired"),
            ({"approval": replace(self.approval, generation=self.approval.generation + 1)},
             "claim generation changed"),
            ({"resident": "alice"}, "independent recipient"),
        ):
            with self.subTest(message=message), patch.object(receipt, "input_receipt") as read:
                with self.assertRaisesRegex(DeliveryRefused, message):
                    self.deliver(receipt_of=read, **changes)
                read.assert_not_called()
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_removes_staged_copy_when_post_check_differs(self):
        def change_staged(path):
            if path != self.hold:
                self.assertFalse(self.dest.exists())
                (path / "runs" / format(4, "032x") / "mailbox").rmdir()
            return receipt.input_receipt(path)

        with self.assertRaisesRegex(DeliveryRefused, "staged copy receipt differs"):
            self.deliver(receipt_of=change_staged)
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_partial_copy_leaves_no_destination_and_can_retry(self):
        def interrupt(source, target, **kwargs):
            self.assertEqual(source, self.hold)
            target.mkdir()
            (target / "journal.bundle").write_bytes(b"partial")
            raise OSError("interrupted copy")

        with patch("house.study_copy_delivery.shutil.copytree", side_effect=interrupt):
            with self.assertRaisesRegex(DeliveryRefused, "interrupted copy"):
                self.deliver()
        self.assertEqual(list(self.scratch.iterdir()), [])
        self.deliver()
        self.assertEqual(receipt.input_receipt(self.dest), self.expected)

    def test_release_during_staging_refuses_publication_and_cleans_up(self):
        def release_after_copy(path):
            verified = receipt.input_receipt(path)
            if path != self.hold:
                self.record.append("release", self.recipient, {
                    "task": self.task_id, "token": "claim-token", "note": "Handoff",
                })
            return verified

        with self.assertRaisesRegex(DeliveryRefused, "live rerun claim"):
            self.deliver(receipt_of=release_after_copy)
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_resident_source_room_cannot_be_used_as_scratch(self):
        room = self.root / ".house-residents" / self.run_id
        room.mkdir(mode=0o700, parents=True)
        with self.assertRaisesRegex(DeliveryRefused, "outside source and live stores"):
            self.deliver(recipient_scratch=room)
        self.assertEqual(list(room.iterdir()), [])

    def test_publication_preserves_a_destination_created_while_staging(self):
        def create_destination(path):
            if path != self.hold:
                self.dest.symlink_to(self.scratch / "missing")
            return receipt.input_receipt(path)

        with self.assertRaisesRegex(DeliveryRefused, "destination already exists"):
            self.deliver(receipt_of=create_destination)
        self.assertTrue(self.dest.is_symlink())
        self.assertEqual(list(self.scratch.iterdir()), [self.dest])
