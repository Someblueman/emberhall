"""Unit tests for scripts/verification_receipt_trial.py."""

from __future__ import annotations

import io
import sys
import tarfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import verification_receipt_trial as trial

PY = sys.executable
OK_CMD = [PY, "-c", "print('ok')"]
FAIL_CMD = [PY, "-c", "import sys; sys.exit(1)"]


ROOT = Path(__file__).resolve().parents[1]
COMMIT = trial.current_commit(ROOT)


class SnapshotFixture(unittest.TestCase):
    def setUp(self):
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w") as tree:
            content = b"reviewed source"
            member = tarfile.TarInfo("reviewed.txt")
            member.size = len(content)
            tree.addfile(member, io.BytesIO(content))
        git = patch.object(trial, "_git", side_effect=lambda root, op, *args: {
            "rev-parse": COMMIT.encode(), "status": b"", "archive": archive.getvalue(),
        }[op])
        self.git = git.start()
        self.addCleanup(git.stop)


class SnapshotTests(SnapshotFixture):
    def test_commands_use_fresh_snapshots_of_reviewed_source(self):
        reader = [PY, "-c", "from pathlib import Path; "
                  "p = Path('reviewed.txt'); print(p.read_text()); p.unlink()"]
        first = trial.seal(ROOT, COMMIT, reader)
        self.assertEqual(first["exit_code"], 0)
        verdict = trial.verify(ROOT, first, COMMIT, reader, reader)
        self.assertTrue(verdict["ok"])

    def test_dirty_checkout_is_rejected_before_archiving(self):
        self.git.side_effect = [COMMIT.encode(), b" M reviewed.txt"]
        with self.assertRaisesRegex(ValueError, "tracked changes"):
            trial.seal(ROOT, COMMIT, OK_CMD)
        self.assertEqual(self.git.call_count, 2)

    def test_changed_head_is_rejected_before_archiving(self):
        self.git.side_effect = [b"0" * 40]
        with self.assertRaisesRegex(ValueError, "HEAD changed"):
            trial.seal(ROOT, COMMIT, OK_CMD)
        self.assertEqual(self.git.call_count, 1)

    def test_failed_full_repeat_cannot_produce_comparison(self):
        with patch.object(trial, "_run", side_effect=[(0, "", 1.0), (1, "", 0.1)]):
            with self.assertRaisesRegex(ValueError, "full repeat 1 failed"):
                trial.run_trial(root=ROOT, full_argv=OK_CMD, spot_argv=OK_CMD)

    def test_failed_spot_repeat_cannot_produce_comparison(self):
        with self.assertRaisesRegex(ValueError, "receipt repeat 1 failed"):
            trial.run_trial(root=ROOT, full_argv=OK_CMD, spot_argv=FAIL_CMD)


class SealTests(SnapshotFixture):
    def test_seal_records_commit_command_and_output_hash(self):
        receipt = trial.seal(ROOT, COMMIT, OK_CMD)
        self.assertEqual(receipt["commit"], COMMIT)
        self.assertEqual(receipt["argv"], OK_CMD)
        self.assertEqual(receipt["exit_code"], 0)
        self.assertEqual(len(receipt["output_sha256"]), 64)
        self.assertGreaterEqual(receipt["seconds"], 0.0)

    def test_seal_is_deterministic_for_same_output(self):
        first = trial.seal(ROOT, COMMIT, OK_CMD)
        second = trial.seal(ROOT, COMMIT, OK_CMD)
        self.assertEqual(first["output_sha256"], second["output_sha256"])


class VerifyTests(SnapshotFixture):
    def test_verify_ok_with_matching_commit_and_passing_spot(self):
        receipt = trial.seal(ROOT, COMMIT, OK_CMD)
        verdict = trial.verify(ROOT, receipt, COMMIT, OK_CMD, OK_CMD)
        self.assertTrue(verdict["ok"])
        self.assertFalse(verdict["requires_rerun"])

    def test_failed_seal_requires_rerun_before_passing_spot_check(self):
        receipt = trial.seal(ROOT, COMMIT, FAIL_CMD)
        self.assertEqual(receipt["exit_code"], 1)
        with patch.object(trial, "_run", return_value=(0, "ok", 0.01)) as spot:
            verdict = trial.verify(ROOT, receipt, COMMIT, FAIL_CMD, OK_CMD)
        self.assertTrue(verdict["requires_rerun"])
        self.assertFalse(verdict["ok"])
        spot.assert_not_called()

    def test_same_commit_different_command_requires_rerun(self):
        receipt = trial.seal(ROOT, COMMIT, [*OK_CMD, "extra-argument"])
        self.assertEqual(receipt["exit_code"], 0)
        with patch.object(trial, "_run", return_value=(0, "ok", 0.01)) as spot:
            verdict = trial.verify(ROOT, receipt, COMMIT, OK_CMD, OK_CMD)
        self.assertTrue(verdict["requires_rerun"])
        self.assertFalse(verdict["ok"])
        spot.assert_not_called()

    def test_verify_forces_rerun_on_commit_mismatch(self):
        receipt = trial.seal(ROOT, COMMIT, OK_CMD)
        verdict = trial.verify(ROOT, receipt, "def456", OK_CMD, OK_CMD)
        self.assertFalse(verdict["ok"])
        self.assertTrue(verdict["requires_rerun"])
        self.assertEqual(verdict["reason"], "commit-mismatch")

    def test_verify_forces_rerun_on_malformed_receipt(self):
        verdict = trial.verify(ROOT, {"commit": COMMIT}, COMMIT, OK_CMD, OK_CMD)
        self.assertFalse(verdict["ok"])
        self.assertTrue(verdict["requires_rerun"])
        self.assertEqual(verdict["reason"], "malformed-receipt")

    def test_verify_forces_rerun_on_tampered_output_hash(self):
        receipt = trial.seal(ROOT, COMMIT, OK_CMD)
        receipt["output_sha256"] = "not-a-hash"
        verdict = trial.verify(ROOT, receipt, COMMIT, OK_CMD, OK_CMD)
        self.assertFalse(verdict["ok"])
        self.assertTrue(verdict["requires_rerun"])

    def test_verify_forces_rerun_when_spot_check_fails(self):
        receipt = trial.seal(ROOT, COMMIT, OK_CMD)
        verdict = trial.verify(ROOT, receipt, COMMIT, OK_CMD, FAIL_CMD)
        self.assertFalse(verdict["ok"])
        self.assertTrue(verdict["requires_rerun"])
        self.assertEqual(verdict["reason"], "spot-check-failed")


class TrialSummaryTests(SnapshotFixture):
    def test_run_trial_reports_both_paths_and_guards(self):
        summary = trial.run_trial(
            root=ROOT, full_argv=OK_CMD, spot_argv=OK_CMD, repeats=2
        )
        self.assertEqual(summary["commit"], COMMIT)
        self.assertTrue(summary["verify_ok"])
        self.assertTrue(summary["altered_command_reruns"])
        self.assertTrue(summary["foreign_commit_reruns"])
        self.assertGreaterEqual(summary["full_median_seconds"], 0.0)
        self.assertGreaterEqual(summary["verify_median_seconds"], 0.0)


if __name__ == "__main__":
    unittest.main()
