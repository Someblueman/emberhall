"""Exercise the complete-copy acceptance command on disposable inputs."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import bounded_journal_acceptance as acceptance
from scripts import bounded_journal_study as study
from scripts import study_copy_input_receipt as receipt


class BoundedJournalAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        root = Path(scratch.name)
        with patch.object(study, "TAIL", 2):
            bundle, _, _, runs, _, cls.since = study.fixture(root / "fixture")
        cls.export = root / "export"
        cls.export.mkdir()
        bundle.rename(cls.export / "journal.bundle")
        runs.rename(cls.export / "runs")
        cls.expected = root / "receipt.json"
        cls.expected.write_text(json.dumps(receipt.input_receipt(cls.export)))

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.copy = Path(scratch.name) / "copy"
        shutil.copytree(self.export, self.copy)

    def arguments(self, since=None):
        return [
            str(Path(acceptance.__file__).resolve()), str(self.copy),
            "--expect", str(self.expected), "--since", study.date(self.since if since is None else since),
        ]

    def command(self, since=None):
        return subprocess.run([sys.executable, *self.arguments(since)], capture_output=True, text=True)

    def test_complete_copy_passes_without_changing_inputs(self):
        before = receipt.input_receipt(self.copy)
        result = self.command()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["checks"], {"replay": "pass", "coverage": "pass", "size": "pass"})
        self.assertEqual(report["journal"]["source"]["bundle_sha256"], before["journal_bundle"]["sha256"])
        self.assertEqual(report["closed_runs"]["checks"]["measured_empty_mailboxes"], 1)
        self.assertEqual(report["closed_runs"]["source"]["tree_sha256"], before["runs"]["tree_sha256"])
        self.assertEqual(receipt.input_receipt(self.copy), before)

    def test_missing_mailbox_stops_before_replay(self):
        (self.copy / "runs" / format(4, "032x") / "mailbox").rmdir()
        result = self.command()
        self.assertEqual(result.returncode, 2)
        self.assertIn("1 missing mailboxes", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_mismatched_receipt_stops_before_replay(self):
        path = self.copy / "runs" / "copies" / "retained-copy"
        path.write_text("different payload")
        result = self.command()
        self.assertEqual(result.returncode, 2)
        self.assertIn("receipt differs", result.stderr)
        self.assertEqual(result.stdout, "")

    def assert_rejects_change_after_preflight(self, change, expected_error="closed-run tree differs"):
        preflight = acceptance.preflight

        def preflight_then_change(source, expected):
            approved = preflight(source, expected)
            change()
            return approved

        stdout = StringIO()
        with (patch.object(acceptance, "preflight", side_effect=preflight_then_change),
              patch.object(sys, "argv", self.arguments()), redirect_stdout(stdout)):
            result = acceptance.main()

        self.assertEqual(result, 1)
        report = json.loads(stdout.getvalue())
        self.assertEqual(report["error"], f"{expected_error} from the expected receipt")
        self.assertNotIn("journal", report)
        self.assertEqual(report["checks"]["replay"], "unverified")

    def test_same_head_bundle_changed_after_preflight_stops_before_replay(self):
        bundle = self.copy / "journal.bundle"
        header, pack = bundle.read_bytes().split(b"\n\n", 1)
        lines = header.split(b"\n")
        # Reorder the two advertised refs without changing their targets or pack.
        reordered = b"\n".join((*lines[:-2], lines[-1], lines[-2])) + b"\n\n" + pack
        self.assert_rejects_change_after_preflight(
            lambda: bundle.write_bytes(reordered), "copied journal bundle differs")

    def test_file_changed_after_preflight_stops_before_replay(self):
        retained = self.copy / "runs" / "copies" / "retained-copy"
        self.assert_rejects_change_after_preflight(lambda: retained.write_bytes(b"x" * retained.stat().st_size))

    def test_empty_directory_added_after_preflight_stops_before_replay(self):
        mailbox = self.copy / "runs" / format(4, "032x") / "mailbox"
        self.assert_rejects_change_after_preflight((mailbox / "late-empty-directory").mkdir)

    def test_unverified_projection_is_not_acceptance(self):
        result = self.command(since=self.since - 30 * study.DAY)
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertEqual(report["checks"], {"replay": "pass", "coverage": "pass", "size": "unverified"})
        self.assertIn("did not pass every check", result.stderr)
