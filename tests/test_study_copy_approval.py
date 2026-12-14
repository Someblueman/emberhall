"""Controller approval and retention accounting on disposable study inputs."""
from contextlib import redirect_stdout
from dataclasses import replace
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
from time import time
from types import SimpleNamespace
from unittest.mock import patch

from house import housekeeping, study_copy_approval, study_copy_command
from house.governance import canonical
from house.home import LOW_DISK_BYTES
from house.life import CONTROLLER
from house.study_copy_access import StudyCopyApproval
from scripts import bounded_journal_study as study
from scripts.study_copy_input_receipt import input_receipt
from tests.support import HouseCase


class StudyCopyApprovalTests(HouseCase):
    run_id = "fixture-study-rerun"
    recipient = "carol"

    def setUp(self):
        super().setUp()
        self.private = self.record.common / "house-home"
        self.private.mkdir()
        self.approval_file = self.private / study_copy_command.APPROVAL_FILE
        self.delivery_root = (self.root / "delivery-root").resolve()
        self.delivery_root.mkdir()
        self.other_temp = (self.root / "process-tmp").resolve()
        self.other_temp.mkdir()
        with patch.object(study, "TAIL", 2):
            bundle, _, _, runs, _, _ = study.fixture(self.root / "fixture")
        self.source = self.root.resolve() / "held"
        self.source.mkdir()
        bundle.rename(self.source / "journal.bundle")
        runs.rename(self.source / "runs")
        self.receipt = input_receipt(self.source)

        self.record.append("arrive", CONTROLLER, {"name": "Controller"})
        self.record.append("life", CONTROLLER, {
            "kind": "run-start", "run": self.run_id, "resident": self.recipient, "agent": "codex",
            "model": "gpt-6.1-sol", "source_head": "a" * 40, "workspace": "residents/" + self.run_id,
            "policy_revision": "fixture", "mode": "work",
        })
        self.record.append("life", CONTROLLER, {"kind": "run-launched", "run": self.run_id, "pgid": 42})
        self.record.append("arrive", self.recipient, {"name": "Carol"})
        self.task()
        self.record.append("claim", self.recipient, {
            "task": "work", "token": "first", "expect": 0, "seconds": 900,
        })
        state = self.record.read_state()
        self.approval = StudyCopyApproval(state["house_id"], "alice", self.recipient, "work",
                                          state["tasks"]["work"]["generation"], state["at"] + 600,
                                          sha256(canonical(self.receipt)).hexdigest())
        self.free = SimpleNamespace(free=LOW_DISK_BYTES + self.receipt["logical_bytes"])
        self.enterContext(patch.object(study_copy_command, "DELIVERY_ROOT", self.delivery_root))
        self.enterContext(patch.object(tempfile, "gettempdir", return_value=str(self.other_temp)))
        self.enterContext(patch.object(shutil, "disk_usage", return_value=self.free))

    def approve(self, **changes):
        kwargs = dict(approval=self.approval, run=self.run_id, source=self.source, receipt=self.receipt)
        return study_copy_approval.write_approval(self.record, **(kwargs | changes))

    def test_reference_is_private_and_opens_through_the_existing_command(self):
        head = self.record.read()[2]
        self.assertEqual(self.approve(), self.approval_file)
        self.assertEqual(self.approval_file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(study_copy_command._load_approval(self.record, self.run_id),
                         (self.approval, self.source, self.receipt))
        self.assertEqual(self.approve(), self.approval_file)
        with self.assertRaisesRegex(ValueError, "already recorded"):
            self.approve(approval=replace(self.approval, expires_at=self.approval.expires_at + 1))
        result = study_copy_command.provision(self.record, self.recipient, self.run_id)
        self.assertEqual(input_receipt(Path(result["copy"])), self.receipt)
        self.assertEqual(self.record.read()[2], head)

    def test_scratch_slot_matches_delivery_root_even_when_tempdir_differs(self):
        slot = study_copy_approval.scratch_slot(self.record.common)
        self.assertEqual(slot.parent, self.delivery_root)
        self.assertNotEqual(slot.parent, self.other_temp)
        self.approve()
        result = study_copy_command.provision(self.record, self.recipient, self.run_id)
        self.assertEqual(Path(result["copy"]), slot / "study-copy")
        report = housekeeping.retention_report(self.record.read_state(), self.private)
        self.assertEqual(report["provisioned_study_copy_bytes"], self.receipt["logical_bytes"])
        self.assertEqual(list(self.other_temp.iterdir()), [])

    def test_ineligible_approval_is_refused_without_writing(self):
        linked = self.root.resolve() / "linked"
        linked.symlink_to(self.source, target_is_directory=True)
        inside = self.record.root / "held"
        shutil.copytree(self.source, inside)
        in_slot = study_copy_approval.scratch_slot(self.record.common) / "held"
        shutil.copytree(self.source, in_slot)
        for changes, error in (
            ({"source": linked}, "standalone"),
            ({"source": inside}, "standalone"),
            ({"source": in_slot}, "standalone"),
            ({"run": "foreign-room"}, "active launched room"),
            ({"approval": replace(self.approval, producer=self.recipient)}, "independent recipient"),
            ({"approval": replace(self.approval, expires_at=time() + 25 * 3600)}, "24 hours"),
            ({"approval": replace(self.approval, expires_at=time() - 1)}, "expired"),
            ({"approval": replace(self.approval, expires_at=float("nan"))}, "expired"),
            ({"receipt": self.receipt | {"logical_bytes": 1}}, "differs"),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                self.approve(**changes)
            self.assertFalse(self.approval_file.exists())
        shutil.rmtree(in_slot.parent)
        self.free.free -= 1
        with self.assertRaisesRegex(ValueError, "disk floor"):
            self.approve()
        self.free.free += 1
        with (self.source / "journal.bundle").open("ab") as stream:
            stream.write(b"changed")
        with self.assertRaisesRegex(ValueError, "bundle differs"):
            self.approve()
        self.assertEqual(list(self.private.iterdir()), [])

    def test_claim_is_checked_again_after_payload_verification(self):
        def verify_then_release(path, receipt):
            result = study_copy_command._verify_payload(path, receipt)
            self.record.append("release", self.recipient, {
                "task": "work", "token": "first", "note": "released",
            })
            return result

        with patch.object(study_copy_approval, "_verify_payload", side_effect=verify_then_release):
            with self.assertRaisesRegex(ValueError, "live rerun claim"):
                self.approve()
        self.assertEqual(list(self.private.iterdir()), [])

    def test_symlinks_cannot_receive_an_approval(self):
        outside = self.root / "outside"
        outside.mkdir()
        victim = outside / self.approval_file.name
        victim.write_text("untouched")
        self.approval_file.symlink_to(victim)
        with self.assertRaises(OSError):
            self.approve()
        self.approval_file.unlink()
        self.private.rmdir()
        self.private.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(OSError):
            self.approve()
        self.assertEqual(victim.read_text(), "untouched")
        self.assertEqual(list(outside.iterdir()), [victim])

    def test_budget_counts_held_and_provisioned_files_once(self):
        state = self.record.read_state()
        held_bytes = self.receipt["logical_bytes"]
        self.assertEqual(housekeeping.retention_report(state, self.private)["total_bytes"], 0)
        self.approve()
        held = housekeeping.retention_report(state, self.private)
        self.assertEqual((held["held_study_copy_bytes"], held["total_bytes"]), (held_bytes, held_bytes))
        first = study_copy_command.provision(self.record, self.recipient, self.run_id)
        repeat = study_copy_command.provision(self.record, self.recipient, self.run_id)
        self.assertTrue(repeat["already_published"])
        report = housekeeping.retention_report(state, self.private)
        self.assertEqual((report["provisioned_study_copy_bytes"], report["total_bytes"],
                          report["reclaimable_bytes"]), (held_bytes, 2 * held_bytes, 0))

        stdout = io.StringIO()
        with patch("sys.argv", ["housekeeping", "--repo", str(self.repo), "--budget"]), redirect_stdout(stdout):
            self.assertEqual(housekeeping.main(), 0)
        budget = json.loads(stdout.getvalue())
        self.assertEqual((budget["held_study_copy_bytes"], budget["provisioned_study_copy_bytes"],
                          budget["total_bytes"]), (held_bytes, held_bytes, 2 * held_bytes))

        # File aliases share bytes. The meter never follows a symlink or counts JSON receipts as copies.
        copy = Path(first["copy"])
        bundle = copy / "journal.bundle"
        bundle.parent.chmod(0o700)
        bundle.unlink()
        os.link(self.source / bundle.name, bundle)
        (copy / "alias").symlink_to(self.source / bundle.name)
        linked = housekeeping.retention_report(state, self.private)
        self.assertEqual(linked["total_bytes"], 2 * held_bytes - bundle.stat().st_size)

        self.approval_file.unlink()
        orphan = housekeeping.retention_report(state, self.private)
        self.assertEqual((orphan["held_study_copy_bytes"], orphan["total_bytes"]), (0, held_bytes))
