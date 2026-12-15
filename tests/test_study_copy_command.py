"""Exercise fixed-channel study copy routing, authorization and disk limits."""
import base64
from dataclasses import asdict
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from house import council, home, mailbox, maintenance, resident_actions, shelf, study_copy_command as command
from house.files import workspace_path
from house.governance import canonical
from house.home import LOW_DISK_BYTES
from house.life import CONTROLLER
from house.record import Record
from house.study_copy_access import StudyCopyApproval
from scripts import bounded_journal_study as study
from scripts.study_copy_input_receipt import input_receipt
from tests.support import HouseCase
from tests.test_project_work import projects
from tests.test_wake_policy import approval as wake_approval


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
        def stage(record, approval, resident, run, source, receipt, scratch, *, read_only):
            self.assertFalse(read_only)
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

    def open_study_need(self):
        self.record = projects(self)
        self.repo = self.record.root
        self.approval_file = self.record.common / "house-home" / command.APPROVAL_FILE
        self.approval_file.parent.mkdir()
        self.record.append("council-wake-authorize", "alice", wake_approval())
        for scope, digest, modules in (
            (maintenance.KEEP_MOVING_SCOPE, maintenance.KEEP_MOVING_SHA256,
             {"house/shelf.py", "house/shelf_gate.py", "house/windows.py", "house/home_control.py"}),
            (maintenance.COURSE_SCOPE, maintenance.COURSE_SHA256, maintenance.COURSE_MODULES),
            (shelf.WORTH_BUILDING, "a" * 64, set()),
        ):
            old = maintenance.protected_manifest(self.record.read_state())
            additions = (modules | maintenance.OWNER_MODULES) - old.keys()
            self.record.append("owner-migrate", "alice", {
                "scope": scope, "approval_sha256": digest, "house": council.APPROVED_HOUSE,
                "owner_id": council.OWNER_ID, "source_head": "a" * 40, "source_sha256": "b" * 64,
                "protected_files": old | {name: "c" * 64 for name in additions},
                "previous_manifest_sha256": maintenance.fingerprint(old), "previous_runtime_sha256": "d" * 64,
                "runtime_sha256": "e" * 64, "test_output_sha256": "f" * 64, "test_count": 1})
        self.producer_room = self.launch("study-producer", "producer")
        self.record.append("task", "producer", {"task": "rerun", "title": "Rerun study",
                                               "description": "Replay the approved inputs"})
        detail = "An independent resident needs access to the same inputs to compare the rerun with the original. " * 2
        self.record.append("shelf", "producer", {"kind": "need-raise", "need": "study-access",
                                                "need_kind": "access", "for": "a", "ask": "Allow one study copy.",
                                                "unlocks": detail, "without": detail, "cost": "Existing disk only"})
        self.receipt_path = self.root / "trusted-receipt.json"
        self.receipt_path.write_bytes(canonical(self.receipt))
        return {"kind": "need-answer", "need": "study-access", "answer": "granted", "note": "One independent rerun.",
                "study_copy_grant": {
                    "source": str(self.source), "receipt_path": str(self.receipt_path),
                    "receipt_sha256": sha256(canonical(self.receipt)).hexdigest(), "task": "rerun",
                    "producer": "producer", "uses": 1, "lifetime_seconds": 86400}}

    def study_need(self):
        return self.record.read_state()["shelf"]["needs"]["study-access"]

    def launch_claimant(self, run, resident, token):
        room = self.launch(run, resident)
        generation = self.record.read_state()["tasks"]["rerun"]["generation"]
        self.record.append("claim", resident, {"task": "rerun", "token": token,
                                               "expect": generation, "seconds": 900})
        return room

    def test_shelf_grant_binds_first_eligible_mailbox_request_and_expires(self):
        answer = self.open_study_need()
        self.cli("shelf", "--as", "alice", "--request", "one-rerun", "--data", json.dumps(answer))
        self.assertNotIn("study_copy_binding", self.study_need())
        self.record.append("claim", "producer", {"task": "rerun", "token": "original", "expect": 0, "seconds": 900})
        with self.assertRaisesRegex(ValueError, "independent recipient"):
            self.execute("producer", "study-producer", self.producer_room)
        self.assertNotIn("study_copy_binding", self.study_need())
        self.record.append("release", "producer", {"task": "rerun", "token": "original", "note": "Independent rerun"})

        room = self.launch_claimant("study-reader", "reader", "reader-token")
        result = self.provision_real("reader", "study-reader", room)
        state, events, _ = self.record.read()
        generation = state["tasks"]["rerun"]["generation"]
        self.assertEqual(events[-1]["op"], "life")
        self.assertEqual(events[-1]["actor"], CONTROLLER)
        self.assertEqual(events[-1]["data"], {"kind": "study-copy-bind", "need": "study-access",
                                             "run": "study-reader", "resident": "reader", "generation": generation})
        expiry = events[-1]["at"] + 86400
        self.assertEqual(result["expires_at"], expiry)
        self.assertEqual(self.study_need()["study_copy_binding"]["expires_at"], expiry)
        self.assertFalse(self.approval_file.exists())
        copy = Path(result["copy"])
        self.assertEqual(input_receipt(copy), self.receipt)
        self.assertFalse(any(path.stat().st_mode & 0o222 for path in [copy, *copy.rglob("*")]))
        self.assertIsNone(self.retire())
        with self.assertRaisesRegex(ValueError, "already been consumed"):
            self.execute("reader", "study-reader", room)
        with patch.object(command, "time", return_value=expiry):
            report = self.retire()
        self.assertEqual(report["reason"], "approval_expired")
        self.assertFalse(copy.exists())

    def test_grant_consumption_survives_claim_loss_cleanup_and_cold_replay(self):
        answer = self.open_study_need()
        self.record.append("shelf", "alice", answer)
        room = self.launch_claimant("study-reader", "reader", "reader-token")
        delivered = self.provision_real("reader", "study-reader", room)
        expected = self.study_need()["study_copy_binding"]
        self.record.append("release", "reader", {"task": "rerun", "token": "reader-token", "note": "Handoff"})
        next_room = self.launch_claimant("next-reader", "next", "next-token")
        self.receipt_path.unlink()
        self.record = Record(self.repo, checkpoint_dir=None)
        self.assertEqual(self.study_need()["study_copy_binding"], expected)
        report = self.retire()
        self.assertEqual(report["reason"], "claim_ended")
        self.assertFalse(Path(delivered["copy"]).exists())
        with self.assertRaisesRegex(ValueError, "already been consumed"):
            self.execute("next", "next-reader", next_room)
        self.assertEqual(self.study_need()["study_copy_binding"], expected)

    def test_changed_source_bytes_refuse_without_spending_the_grant(self):
        answer = self.open_study_need()
        self.record.append("shelf", "alice", answer)
        room = self.launch_claimant("study-reader", "reader", "reader-token")
        changed = next(path for path in sorted(self.source.rglob("*")) if path.is_file())
        original = changed.read_bytes()
        changed.write_bytes(original + b"changed")
        with self.assertRaises(ValueError):
            self.execute("reader", "study-reader", room)
        self.assertNotIn("study_copy_binding", self.study_need())
        changed.write_bytes(original)
        self.provision_real("reader", "study-reader", room)
        self.assertIn("study_copy_binding", self.study_need())

    def test_newer_grant_is_not_shadowed_by_an_older_grant_with_missing_inputs(self):
        answer = self.open_study_need()
        self.record.append("shelf", "alice", answer)
        self.receipt_path.unlink()
        detail = "An independent resident needs access to the same inputs to compare the rerun with the original. " * 2
        self.record.append("shelf", "producer", {"kind": "need-raise", "need": "study-access-again",
                                                "need_kind": "access", "for": "a", "ask": "Allow one study copy.",
                                                "unlocks": detail, "without": detail, "cost": "Existing disk only"})
        replacement = self.root / "replacement-receipt.json"
        replacement.write_bytes(canonical(self.receipt))
        again = dict(answer, need="study-access-again",
                     study_copy_grant=dict(answer["study_copy_grant"], receipt_path=str(replacement)))
        self.record.append("shelf", "alice", again)
        room = self.launch_claimant("study-reader", "reader", "reader-token")
        self.provision_real("reader", "study-reader", room)
        needs = self.record.read_state()["shelf"]["needs"]
        self.assertIn("study_copy_binding", needs["study-access-again"])
        self.assertNotIn("study_copy_binding", needs["study-access"])

    def test_refused_delivery_returns_the_grant_until_three_failures(self):
        answer = self.open_study_need()
        self.record.append("shelf", "alice", answer)
        room = self.launch_claimant("study-reader", "reader", "reader-token")
        with patch.object(command, "_deliver", side_effect=ValueError("delivery failed: [Errno 13] Permission denied")):
            for attempt in range(1, 4):
                with self.assertRaisesRegex(ValueError, "Permission denied"):
                    self.provision_real("reader", "study-reader", room)
                need = self.study_need()
                self.assertEqual(need["study_copy_failures"], attempt)
                self.assertEqual("study_copy_binding" in need, attempt == 3)
                slot = next(self.root.glob("emberhall-study-*"))
                self.assertEqual({path.name for path in slot.iterdir()}, {"lock"})
        self.record = Record(self.repo, checkpoint_dir=None)
        self.assertEqual(self.study_need()["study_copy_failures"], 3)
        with self.assertRaisesRegex(ValueError, "already been consumed"):
            self.provision_real("reader", "study-reader", room)

    def test_refused_delivery_then_success_binds_once(self):
        answer = self.open_study_need()
        self.record.append("shelf", "alice", answer)
        room = self.launch_claimant("study-reader", "reader", "reader-token")
        with patch.object(command, "_deliver", side_effect=ValueError("delivery failed: refused")):
            with self.assertRaisesRegex(ValueError, "refused"):
                self.provision_real("reader", "study-reader", room)
        self.assertNotIn("study_copy_binding", self.study_need())
        result = self.provision_real("reader", "study-reader", room)
        self.assertEqual(input_receipt(Path(result["copy"])), self.receipt)
        self.assertEqual(self.study_need()["study_copy_binding"]["run"], "study-reader")

    def test_grant_still_checks_receipt_and_disk_floor_before_binding(self):
        answer = self.open_study_need()
        self.record.append("shelf", "alice", answer)
        room = self.launch_claimant("study-reader", "reader", "reader-token")
        self.receipt_path.write_bytes(canonical(self.receipt | {"journal_head": "changed"}))
        with self.assertRaisesRegex(ValueError, "differs from the approved input receipt"):
            self.execute("reader", "study-reader", room)
        self.receipt_path.write_bytes(canonical(self.receipt))
        free = LOW_DISK_BYTES + self.receipt["logical_bytes"] - 1
        with patch.object(command.shutil, "disk_usage", return_value=SimpleNamespace(free=free)):
            with self.assertRaisesRegex(ValueError, "disk floor"):
                self.execute("reader", "study-reader", room)
        self.assertNotIn("study_copy_binding", self.study_need())

    def test_only_steward_can_attach_valid_grant_to_granted_access_need(self):
        answer = self.open_study_need()
        grant = answer["study_copy_grant"]
        self.rejected("shelf", "producer", answer, "only the Steward")
        self.rejected("shelf", "alice", answer | {"answer": "declined"}, "granted access need")
        self.rejected("shelf", "alice", answer | {"trial": "fixture"}, "real access need")
        for changes, reason in (
            ({"uses": True}, "invalid uses"),
            ({"uses": 2}, "invalid uses"),
            ({"lifetime_seconds": 86401}, "invalid lifetime_seconds"),
            ({"source": "relative"}, "must be absolute"),
            ({"source": str(self.root / "missing")}, "existing directory"),
            ({"source": str(self.repo)}, "standalone"),
            ({"receipt_sha256": "a" * 64}, "differs from the approved input receipt"),
        ):
            with self.subTest(changes=changes):
                self.rejected("shelf", "alice", answer | {"study_copy_grant": grant | changes}, reason)
        self.assertEqual(self.study_need()["status"], "open")
        self.assertNotIn("study_copy_grant", self.study_need())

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

    def provision_real(self, resident="carol", run=None, workspace=None):
        free = LOW_DISK_BYTES + self.receipt["logical_bytes"]
        with patch.object(command.shutil, "disk_usage", return_value=SimpleNamespace(free=free)):
            return self.execute(resident=resident, run=run, workspace=workspace)

    def retire(self):
        with patch.object(command, "DELIVERY_ROOT", self.root):
            return command.retire(self.record)

    def finish_rerun(self, resident="carol", token="first", result="Completed study rerun"):
        payload = b"rerun complete\n"
        self.record.append("finish", resident, {
            "task": "rerun",
            "token": token,
            "result": result,
            "artifacts": {
                "evidence/rerun.txt": {
                    "sha256": sha256(payload).hexdigest(),
                    "base64": base64.b64encode(payload).decode("ascii"),
                }
            },
        })

    def test_retire_fast_noop_avoids_reading_journal_when_idle(self):
        self.approval_file.unlink()
        with patch.object(self.record, "read_state", side_effect=AssertionError("should not read journal")):
            self.assertIsNone(self.retire())

        slot = self.root / ("emberhall-study-" + sha256(os.fsencode(self.record.common)).hexdigest())
        slot.mkdir(mode=0o700)
        (slot / "lock").write_bytes(b"")
        with patch.object(self.record, "read_state", side_effect=AssertionError("should not read journal")):
            self.assertIsNone(self.retire())

    def test_retire_keeps_live_approved_copy_untouched(self):
        delivered = self.provision_real()
        self.assertIsNone(self.retire())
        self.assertTrue(self.approval_file.exists())
        self.assertEqual(input_receipt(Path(delivered["copy"])), self.receipt)

    def test_retire_clears_slot_and_approval_when_rerun_task_finishes(self):
        delivered = self.provision_real()
        slot = Path(delivered["copy"]).parent
        self.finish_rerun()
        before_head = self.record.read()[2]

        report = self.retire()
        self.assertIsNotNone(report)
        self.assertEqual(report["reason"], "task_finished")
        self.assertTrue(report["removed_approval"])
        self.assertGreater(report["reclaimed_bytes"], self.receipt["logical_bytes"])
        self.assertEqual(set(report["removed_entries"]), {"claim.json", "receipt.json", "study-copy"})
        self.assertFalse(self.approval_file.exists())
        self.assertEqual({p.name for p in slot.iterdir()}, {"lock"})
        self.assertEqual(input_receipt(self.source), self.receipt)
        self.assertEqual(self.record.read()[2], before_head)
        self.assertIsNone(self.retire())

    def test_retire_clears_slot_at_approval_expiry_cutoff(self):
        delivered = self.provision_real()
        slot = Path(delivered["copy"]).parent
        expiry = self.config["approval"]["expires_at"]
        with patch.object(command, "time", return_value=expiry):
            report = self.retire()
        self.assertIsNotNone(report)
        self.assertEqual(report["reason"], "approval_expired")
        self.assertTrue(report["removed_approval"])
        self.assertFalse(self.approval_file.exists())
        self.assertEqual({p.name for p in slot.iterdir()}, {"lock"})

    def test_retire_clears_slot_when_run_stops_or_claim_changes_or_approval_invalid(self):
        # 1. Recipient run stops.
        delivered = self.provision_real()
        slot = Path(delivered["copy"]).parent
        self.record.append("life", CONTROLLER, {
            "kind": "run-finish", "run": self.run, "outcome": "interrupted",
            "exit_code": 1, "usage": {}, "elapsed_seconds": 1.0,
        })
        report = self.retire()
        self.assertIsNotNone(report)
        self.assertEqual(report["reason"], "run_ended")
        self.assertFalse(self.approval_file.exists())
        self.assertEqual({p.name for p in slot.iterdir()}, {"lock"})

        # 2. Claim generation changes under a fresh active run (interrupted run-finish
        # already released carol's claim).
        run2 = "fixture-study-recipient-2"
        room2 = self.launch(run2, "drew")
        gen2 = self.record.read_state()["tasks"]["rerun"]["generation"]
        self.record.append("claim", "drew", {"task": "rerun", "token": "second",
                                             "expect": gen2, "seconds": 900})
        state = self.record.read_state()
        approval2 = StudyCopyApproval(state["house_id"], "alice", "drew", "rerun",
                                      state["tasks"]["rerun"]["generation"], state["at"] + 600,
                                      sha256(canonical(self.receipt)).hexdigest())
        self.config = {"run": run2, "approval": asdict(approval2),
                       "source": str(self.source), "receipt": self.receipt}
        self.approve()
        self.provision_real(resident="drew", run=run2, workspace=room2)
        self.record.append("release", "drew", {"task": "rerun", "token": "second", "note": "reclaim"})
        self.record.append("claim", "drew", {
            "task": "rerun", "token": "third",
            "expect": self.record.read_state()["tasks"]["rerun"]["generation"], "seconds": 900,
        })
        report2 = self.retire()
        self.assertIsNotNone(report2)
        self.assertEqual(report2["reason"], "claim_generation_changed")
        self.assertEqual({p.name for p in slot.iterdir()}, {"lock"})

        # 3. Non-independent approval (producer == recipient) is retired as invalid_approval.
        state = self.record.read_state()
        bad_approval = StudyCopyApproval(state["house_id"], "drew", "drew", "rerun",
                                         state["tasks"]["rerun"]["generation"], state["at"] + 600,
                                         sha256(canonical(self.receipt)).hexdigest())
        self.config = {"run": run2, "approval": asdict(bad_approval),
                       "source": str(self.source), "receipt": self.receipt}
        self.approve()
        report3 = self.retire()
        self.assertIsNotNone(report3)
        self.assertEqual(report3["reason"], "invalid_approval")
        self.assertTrue(report3["removed_approval"])
        self.assertFalse(self.approval_file.exists())

    def test_retire_cleans_interrupted_stage_and_unblocks_live_retry(self):
        delivered = self.provision_real()
        slot = Path(delivered["copy"]).parent
        stray = slot / ".study-copy-interrupted"
        stray_nested = stray / "nested"
        stray_nested.mkdir(parents=True)
        stray_file = stray_nested / "partial.bin"
        stray_file.write_bytes(b"partial-bytes")
        stray_file.chmod(0o400)
        stray_nested.chmod(0o500)

        with self.assertRaisesRegex(ValueError, "interrupted study copy"):
            self.provision_real()

        report = self.retire()
        self.assertIsNotNone(report)
        self.assertEqual(report["reason"], "interrupted_stage_cleaned")
        self.assertFalse(report["removed_approval"])
        self.assertEqual(report["removed_entries"], [".study-copy-interrupted"])
        self.assertEqual(report["reclaimed_bytes"], len(b"partial-bytes"))
        self.assertFalse(stray.exists())

        retried = self.provision_real()
        self.assertTrue(retried["already_published"])
        self.assertEqual(input_receipt(Path(retried["copy"])), self.receipt)

    def test_retire_clears_stale_slot_for_new_valid_approval_and_orphan_without_approval(self):
        delivered = self.provision_real()
        slot = Path(delivered["copy"]).parent
        self.record.append("release", "carol", {"task": "rerun", "token": "first", "note": "handoff"})
        run2 = "fixture-study-recipient-new"
        room2 = self.launch(run2, "drew")
        self.record.append("claim", "drew", {
            "task": "rerun", "token": "drew-tok",
            "expect": self.record.read_state()["tasks"]["rerun"]["generation"], "seconds": 900,
        })
        state = self.record.read_state()
        approval2 = StudyCopyApproval(state["house_id"], "alice", "drew", "rerun",
                                      state["tasks"]["rerun"]["generation"], state["at"] + 600,
                                      sha256(canonical(self.receipt)).hexdigest())
        self.config = {"run": run2, "approval": asdict(approval2),
                       "source": str(self.source), "receipt": self.receipt}
        self.approve()

        report = self.retire()
        self.assertIsNotNone(report)
        self.assertEqual(report["reason"], "stale_slot_cleared")
        self.assertFalse(report["removed_approval"])
        self.assertTrue(self.approval_file.exists())
        self.assertEqual({p.name for p in slot.iterdir()}, {"lock"})

        delivered2 = self.provision_real(resident="drew", run=run2, workspace=room2)
        self.assertEqual(input_receipt(Path(delivered2["copy"])), self.receipt)

        self.approval_file.unlink()
        orphan = self.retire()
        self.assertIsNotNone(orphan)
        self.assertEqual(orphan["reason"], "no_approval")
        self.assertFalse(orphan["removed_approval"])
        self.assertEqual({p.name for p in slot.iterdir()}, {"lock"})

    def test_retire_rechecks_live_approval_under_lock_before_clearing_slot(self):
        # Regression: if approval + slot rotate to a new live recipient between
        # the unlocked pre-check and acquiring slot/lock, retire must use the
        # locked approval status and never delete the new live copy.
        delivered = self.provision_real()
        slot = Path(delivered["copy"]).parent
        self.record.append("release", "carol", {"task": "rerun", "token": "first", "note": "handoff"})
        run2 = "fixture-study-recipient-rotated"
        self.launch(run2, "drew")
        self.record.append("claim", "drew", {
            "task": "rerun", "token": "drew-tok",
            "expect": self.record.read_state()["tasks"]["rerun"]["generation"], "seconds": 900,
        })
        state = self.record.read_state()
        approval2 = StudyCopyApproval(state["house_id"], "alice", "drew", "rerun",
                                      state["tasks"]["rerun"]["generation"], state["at"] + 600,
                                      sha256(canonical(self.receipt)).hexdigest())
        new_config = {"run": run2, "approval": asdict(approval2),
                      "source": str(self.source), "receipt": self.receipt}
        new_binding = {
            "run": run2, "resident": "drew", "task": approval2.task,
            "generation": approval2.generation, "receipt_sha256": approval2.receipt_sha256,
            "expires_at": approval2.expires_at,
        }
        # First status check returns an older live binding (simulating pre-lock read),
        # while the file on disk and claim.json already hold the rotated live binding.
        old_binding = {**new_binding, "run": self.run, "resident": "carol", "generation": 1}
        self.config = new_config
        self.approve()
        (slot / "claim.json").write_bytes(canonical(new_binding))

        original_status = command._approval_status
        calls = 0

        def racing_status(record, private_dir):
            nonlocal calls
            calls += 1
            if calls == 1:
                return None, old_binding, dict(old_binding)
            return original_status(record, private_dir)

        with patch.object(command, "_approval_status", side_effect=racing_status):
            report = self.retire()
        self.assertIsNone(report)
        self.assertEqual(calls, 2)
        self.assertTrue((slot / "study-copy").is_dir())
        self.assertEqual(json.loads((slot / "claim.json").read_bytes()), new_binding)

    def test_retire_skips_non_blockingly_when_slot_lock_is_held(self):
        delivered = self.provision_real()
        slot = Path(delivered["copy"]).parent
        self.finish_rerun(result="Done")
        with (slot / "lock").open("r+b") as held_lock:
            fcntl.flock(held_lock, fcntl.LOCK_EX)
            self.assertIsNone(self.retire())
            self.assertTrue(self.approval_file.exists())
            self.assertTrue((slot / "study-copy").is_dir())
        report = self.retire()
        self.assertIsNotNone(report)
        self.assertEqual(report["reason"], "task_finished")

    def test_home_tick_retires_finished_study_copy_before_disk_check(self):
        delivered = self.provision_real()
        slot = Path(delivered["copy"]).parent
        self.finish_rerun(result="Finished rerun")
        order = []
        original_retire = command.retire

        def tracked_retire(record, private=None):
            result = original_retire(record, private)
            order.append(("retire", result is not None))
            return result

        runtime = self.root / "runtime.pyz"
        runtime.write_bytes(b"fixture-runtime")
        coordinator = home.Coordinator(self.record, runtime, publish=True)
        with patch.object(command, "DELIVERY_ROOT", self.root), \
                patch.object(command, "retire", side_effect=tracked_retire), \
                patch.object(coordinator, "reap", return_value=[]), \
                patch.object(coordinator, "resolve_completed_help"), \
                patch.object(coordinator, "service_mailboxes"), \
                patch.object(coordinator, "swap_high"), \
                patch.object(coordinator, "disk_low",
                             side_effect=lambda: (order.append(("disk_low", True)), False)[1]):
            coordinator.tick(start=False, poll=False)

        self.assertEqual(order, [("retire", True), ("disk_low", True)])
        self.assertFalse(self.approval_file.exists())
        self.assertEqual({p.name for p in slot.iterdir()}, {"lock"})
        receipt_path = self.record.common / "house-home" / command.RETIREMENT_FILE
        self.assertTrue(receipt_path.exists())
        self.assertEqual(receipt_path.stat().st_mode & 0o777, 0o600)
        saved = json.loads(receipt_path.read_text())
        self.assertEqual(saved["reason"], "task_finished")
        self.assertGreater(saved["reclaimed_bytes"], self.receipt["logical_bytes"])

    def test_retire_and_provision_handle_malformed_approval_fields_safely(self):
        cases = [
            ("string_expires_at", {"expires_at": "2026-12-13T18:00:00Z"}),
            ("bool_expires_at", {"expires_at": True}),
            ("none_expires_at", {"expires_at": None}),
            ("list_task", {"task": ["rerun"]}),
            ("int_task", {"task": 123}),
            ("bool_generation", {"generation": True}),
            ("string_generation", {"generation": "1"}),
            ("negative_generation", {"generation": -1}),
            ("int_house_id", {"house_id": 42}),
            ("list_producer", {"producer": ["alice"]}),
            ("none_recipient", {"recipient": None}),
            ("int_receipt_sha256", {"receipt_sha256": 99}),
        ]
        for label, overrides in cases:
            with self.subTest(case=label):
                bad = {
                    **self.config,
                    "approval": {**self.config["approval"], **overrides},
                }
                self.approval_file.write_bytes(json.dumps(bad).encode("utf-8"))
                with self.assertRaisesRegex(ValueError, "invalid controller study copy approval"):
                    self.provision_real()
                report = self.retire()
                self.assertIsNotNone(report)
                self.assertEqual(report["reason"], "invalid_approval")
                self.assertTrue(report["removed_approval"])
                self.assertFalse(self.approval_file.exists())

        # Source containing a NUL byte or non-string source is also retired safely.
        for label, bad_source in (("nul_source", "/tmp/bad\x00path"), ("int_source", 123)):
            with self.subTest(case=label):
                bad = {**self.config, "source": bad_source}
                self.approval_file.write_bytes(json.dumps(bad).encode("utf-8"))
                with self.assertRaisesRegex(ValueError, "invalid controller study copy"):
                    self.provision_real()
                report = self.retire()
                self.assertIsNotNone(report)
                self.assertEqual(report["reason"], "invalid_approval")
                self.assertTrue(report["removed_approval"])
                self.assertFalse(self.approval_file.exists())

    def test_home_tick_survives_malformed_approval_and_clears_slot_without_stopping_controller(self):
        delivered = self.provision_real()
        slot = Path(delivered["copy"]).parent
        # Corrupt the approval with a matching-house string expires_at (exact rejection case).
        damaged = {
            **self.config,
            "approval": {**self.config["approval"], "expires_at": "2026-12-13T18:00:00Z"},
        }
        self.approval_file.write_bytes(json.dumps(damaged).encode("utf-8"))

        order = []
        runtime = self.root / "runtime.pyz"
        runtime.write_bytes(b"fixture-runtime")
        coordinator = home.Coordinator(self.record, runtime, publish=True)
        with patch.object(command, "DELIVERY_ROOT", self.root), \
                patch.object(coordinator, "reap", return_value=[]), \
                patch.object(coordinator, "resolve_completed_help"), \
                patch.object(coordinator, "service_mailboxes"), \
                patch.object(coordinator, "swap_high"), \
                patch.object(coordinator, "disk_low",
                             side_effect=lambda: (order.append("disk_low"), False)[1]):
            coordinator.tick(start=False, poll=False)

        self.assertEqual(order, ["disk_low"])
        self.assertFalse(self.approval_file.exists())
        self.assertEqual({p.name for p in slot.iterdir()}, {"lock"})
        receipt_path = self.record.common / "house-home" / command.RETIREMENT_FILE
        self.assertTrue(receipt_path.exists())
        saved = json.loads(receipt_path.read_text())
        self.assertEqual(saved["reason"], "invalid_approval")
        self.assertTrue(saved["removed_approval"])
        self.assertGreater(saved["reclaimed_bytes"], self.receipt["logical_bytes"])
        self.assertFalse((self.record.common / "house-home" / "study-copy-retirement-error.json").exists())

    def test_home_tick_catches_unexpected_retirement_type_error_and_preserves_live_copy(self):
        delivered = self.provision_real()
        slot = Path(delivered["copy"]).parent
        order = []
        runtime = self.root / "runtime.pyz"
        runtime.write_bytes(b"fixture-runtime")
        coordinator = home.Coordinator(self.record, runtime, publish=True)
        with patch.object(command, "DELIVERY_ROOT", self.root), \
                patch.object(command, "retire", side_effect=TypeError("unexpected malformed field")), \
                patch.object(coordinator, "reap", return_value=[]), \
                patch.object(coordinator, "resolve_completed_help"), \
                patch.object(coordinator, "service_mailboxes"), \
                patch.object(coordinator, "swap_high"), \
                patch.object(coordinator, "disk_low",
                             side_effect=lambda: (order.append("disk_low"), False)[1]):
            coordinator.tick(start=False, poll=False)

        self.assertEqual(order, ["disk_low"])
        error_path = self.record.common / "house-home" / "study-copy-retirement-error.json"
        self.assertTrue(error_path.exists())
        saved_err = json.loads(error_path.read_text())
        self.assertEqual(saved_err["error"], "TypeError")
        self.assertIn("unexpected malformed field", saved_err["reason"])
        # Live approval and delivered copy stay intact.
        self.assertTrue(self.approval_file.exists())
        self.assertEqual(input_receipt(Path(delivered["copy"])), self.receipt)
        self.assertTrue((slot / "study-copy").is_dir())
