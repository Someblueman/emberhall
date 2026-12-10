"""Exercise the complete-copy acceptance command on disposable inputs."""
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

    def command(self, since=None):
        return subprocess.run([
            sys.executable, str(Path(acceptance.__file__).resolve()), str(self.copy),
            "--expect", str(self.expected), "--since", study.date(self.since if since is None else since),
        ], capture_output=True, text=True)

    def test_complete_copy_passes_without_changing_inputs(self):
        before = receipt.input_receipt(self.copy)
        result = self.command()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["checks"], {"replay": "pass", "coverage": "pass", "size": "pass"})
        self.assertEqual(report["closed_runs"]["checks"]["measured_empty_mailboxes"], 1)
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

    def test_unverified_projection_is_not_acceptance(self):
        result = self.command(since=self.since - 30 * study.DAY)
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertEqual(report["checks"], {"replay": "pass", "coverage": "pass", "size": "unverified"})
        self.assertIn("did not pass every check", result.stderr)
