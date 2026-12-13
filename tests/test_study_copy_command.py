"""Exercise fixed-channel study copy routing, authorization and disk limits."""
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from house import mailbox, resident_actions, study_copy_command as command
from house.files import workspace_path
from house.governance import canonical
from house.home import LOW_DISK_BYTES
from house.life import CONTROLLER
from house.study_copy_access import StudyCopyApproval
from scripts import bounded_journal_study as study
from scripts.study_copy_input_receipt import input_receipt
from tests.support import HouseCase


class StudyCopyCommandTests(HouseCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        root = Path(scratch.name).resolve()
        with patch.object(study, "TAIL", 2):
            bundle, _, _, runs, _, _ = study.fixture(root / "fixture")
        cls.source = root / "approved-source"
        cls.source.mkdir()
        bundle.rename(cls.source / "journal.bundle")
        runs.rename(cls.source / "runs")
        (cls.source / "inputs.json").write_text('{"excluded_bytes":0}\n')
        cls.receipt = input_receipt(cls.source)

    def setUp(self):
        super().setUp()
        (self.record.common / "house-home").mkdir()
        self.run = "fixture-study-recipient"
        self.record.append("arrive", CONTROLLER, {"name": "Controller"})
        self.workspace = self.launch(self.run, "carol")
        self.record.append("task", "alice", {"task": "rerun", "title": "Rerun study",
                                             "description": "Replay the held inputs"})
        self.claim("first", 0)
        state = self.record.read_state()
        approval = StudyCopyApproval(state["house_id"], "alice", "carol", "rerun",
                                     state["tasks"]["rerun"]["generation"], state["at"] + 600,
                                     sha256(canonical(self.receipt)).hexdigest())
        self.config = {"run": self.run, "approval": asdict(approval),
                       "source": str(self.source), "receipt": self.receipt}
        self.approval_file = self.record.common / "house-home" / command.APPROVAL_FILE
        self.approve()

    def launch(self, run, resident):
        self.record.append("life", CONTROLLER, {
            "kind": "run-start", "run": run, "resident": resident, "agent": "codex",
            "model": "gpt-6.1-sol", "source_head": "a" * 40, "workspace": "residents/" + run,
            "policy_revision": "fixture", "mode": "work",
        })
        self.record.append("life", CONTROLLER, {"kind": "run-launched", "run": run, "pgid": os.getpid()})
        self.record.append("arrive", resident, {"name": resident.title()})
        room = workspace_path(self.record, run)
        room.mkdir(parents=True)
        return room

    def claim(self, token, generation):
        self.record.append("claim", "carol", {"task": "rerun", "token": token,
                                             "expect": generation, "seconds": 900})

    def approve(self):
        self.approval_file.write_bytes(canonical(self.config))

    def execute(self, resident="carol", run=None, workspace=None):
        run = run or self.run
        workspace = workspace or self.workspace
        argv = ["study-copy", "--as", resident, "--request", "study-copy-fixture"]
        mailbox.parse(argv, self.repo, workspace, resident)
        with patch.object(command, "DELIVERY_ROOT", self.root):
            return resident_actions.execute(self.record, workspace, resident, run, argv, "fixture")

    def test_fixed_route_delivers_once_and_returns_the_exact_receipt_on_retry(self):
        def stage(record, approval, resident, run, source, receipt, scratch):
            command._verify_payload(source, receipt)
            published = scratch / "study-copy"
            shutil.copytree(source, published)
            command._verify_payload(published, receipt)

        before = self.record.read()[2]
        free = LOW_DISK_BYTES + self.receipt["logical_bytes"]
        with patch.object(command, "_deliver", side_effect=stage) as deliver, \
                patch.object(command.shutil, "disk_usage", return_value=SimpleNamespace(free=free)):
            first = self.execute()
            second = self.execute()
        self.assertEqual(deliver.call_count, 1)
        self.assertFalse(first["already_published"])
        self.assertTrue(second["already_published"])
        self.assertEqual(first["copy"], second["copy"])
        self.assertEqual(input_receipt(Path(first["copy"])), self.receipt)
        self.assertEqual(json.loads(Path(first["receipt"]).read_bytes()), self.receipt)
        self.assertEqual(first["retained_bytes"], self.receipt["logical_bytes"])
        self.assertEqual(self.record.read()[2], before)

        self.config["approval"]["expires_at"] = self.record.read_state()["at"]
        self.approve()
        with self.assertRaisesRegex(ValueError, "expired"):
            self.execute()

    def test_unrelated_resident_and_caller_supplied_paths_are_refused(self):
        room = self.launch("fixture-unrelated-room", "drew")
        with patch.object(command, "_deliver") as deliver:
            with self.assertRaisesRegex(ValueError, "approved recipient room"):
                self.execute("drew", "fixture-unrelated-room", room)
            with self.assertRaisesRegex(ValueError, "invalid resident command arguments"):
                mailbox.parse(["study-copy", "--as", "carol", "--source", str(self.source)],
                              self.repo, self.workspace, "carol")
        deliver.assert_not_called()

    def test_expired_approval_and_reclaimed_task_cannot_deliver(self):
        expiry = self.config["approval"]["expires_at"]
        self.config["approval"]["expires_at"] = self.record.read_state()["at"]
        self.approve()
        with patch.object(command, "_deliver") as deliver:
            with self.assertRaisesRegex(ValueError, "expired"):
                self.execute()
            self.config["approval"]["expires_at"] = expiry
            self.approve()
            self.record.append("release", "carol", {"task": "rerun", "token": "first", "note": "retry"})
            self.claim("second", self.record.read_state()["tasks"]["rerun"]["generation"])
            with self.assertRaisesRegex(ValueError, "generation changed"):
                self.execute()
        deliver.assert_not_called()

    def test_disk_floor_prevents_staging(self):
        free = LOW_DISK_BYTES + self.receipt["logical_bytes"] - 1
        with patch.object(command.shutil, "disk_usage", return_value=SimpleNamespace(free=free)), \
                patch.object(command, "_deliver") as deliver:
            with self.assertRaisesRegex(ValueError, "disk floor"):
                self.execute()
        deliver.assert_not_called()
        self.assertEqual({path.name for path in next(self.root.glob("emberhall-study-*")).iterdir()}, {"lock"})

    def test_missing_approval_never_opens_the_scratch_slot(self):
        self.approval_file.unlink()
        with self.assertRaisesRegex(ValueError, "no study copy is approved"):
            self.execute()
        self.assertEqual(list(self.root.glob("emberhall-study-*")), [])

    def test_tree_verifier_binds_empty_directories_and_file_bytes(self):
        destination = self.root / "mutated"
        shutil.copytree(self.source, destination)
        self.assertEqual(command._verify_payload(destination, self.receipt), self.receipt)
        extra = destination / "runs" / "unexpected-empty-directory"
        extra.mkdir()
        with self.assertRaisesRegex(ValueError, "run tree differs"):
            command._verify_payload(destination, self.receipt)
        extra.rmdir()
        bundle = destination / "journal.bundle"
        with bundle.open("ab") as output:
            output.write(b"changed")
        with self.assertRaisesRegex(ValueError, "bundle differs"):
            command._verify_payload(destination, self.receipt)

    def test_delivery_root_is_the_shared_shell_visible_directory(self):
        # The recipient shell cannot see a per-process temp directory
        # (finish 130297), so delivery must default to a shared root.
        self.assertEqual(command.DELIVERY_ROOT, Path("/tmp"))
