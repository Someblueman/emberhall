"""Exercise the handoff receipt against disposable copies of the study inputs."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import bounded_journal_study as study
from scripts import study_copy_input_receipt as receipt


class StudyCopyInputReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        root = Path(scratch.name)
        with patch.object(study, "TAIL", 2):
            bundle, cls.foundation, cls.head, runs, _, _ = study.fixture(root / "fixture")
        cls.export = root / "export"
        cls.export.mkdir()
        bundle.rename(cls.export / "journal.bundle")
        runs.rename(cls.export / "runs")
        (cls.export / "inputs.json").write_text('{"excluded_bytes":0}\n')

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.source = self.root / "producer-copy"
        shutil.copytree(self.export, self.source)

    def command(self, path, *args):
        return subprocess.run(
            [sys.executable, str(Path(receipt.__file__).resolve()), str(path), *args],
            capture_output=True, text=True,
        )

    def test_receipt_matches_after_producer_copy_is_removed(self):
        before = study.fingerprint(self.source)
        capture = self.command(self.source)
        self.assertEqual(capture.returncode, 0, capture.stderr)
        self.assertEqual(study.fingerprint(self.source), before)
        identity = json.loads(capture.stdout)
        self.assertEqual(identity["foundation"], self.foundation)
        self.assertEqual(identity["journal_head"], self.head)
        self.assertEqual(identity["closed_runs"], 4)
        self.assertEqual(identity["logical_bytes"], before[0])
        self.assertIn(f"{before[0]:,} logical bytes", capture.stderr)

        expected = self.root / "receipt.json"
        expected.write_text(capture.stdout)
        received = self.root / "recipient-copy"
        shutil.copytree(self.source, received)
        shutil.rmtree(self.source)
        verified = self.command(received, "--expect", str(expected))
        self.assertEqual(verified.returncode, 0, verified.stderr)
        self.assertEqual(verified.stdout, capture.stdout)
        self.assertEqual(study.fingerprint(received), before)

    def test_receipt_binds_empty_mailbox_directories_and_payload_bytes(self):
        expected = self.root / "receipt.json"
        expected.write_text(json.dumps(receipt.input_receipt(self.source)))
        mailbox = self.source / "runs" / format(4, "032x") / "mailbox"
        mailbox.rmdir()
        changed = self.command(self.source, "--expect", str(expected))
        self.assertEqual(changed.returncode, 1)
        self.assertIn("differs from the expected receipt", changed.stderr)
        mailbox.mkdir()
        diagnostic = mailbox.parent / "stdout.jsonl"
        data = diagnostic.read_bytes()
        diagnostic.write_bytes(b"X" + data[1:])
        self.assertEqual(self.command(self.source, "--expect", str(expected)).returncode, 1)

    def test_missing_run_refused_before_opening_bundle(self):
        missing = self.source / "runs" / format(4, "032x")
        shutil.rmtree(missing)
        with patch.object(receipt, "bundle_foundation") as probe:
            with self.assertRaises(FileNotFoundError):
                receipt.input_receipt(self.source)
        probe.assert_not_called()

    def test_linked_payload_is_refused(self):
        path = self.source / "runs" / format(4, "032x") / "stdout.jsonl"
        path.unlink()
        path.symlink_to(self.export / "inputs.json")
        with self.assertRaisesRegex(ValueError, "regular files and directories"):
            receipt.input_receipt(self.source)

    def test_compares_manifest_head_using_only_the_bundle_header(self):
        manifest_path = self.source / "runs" / "manifest.json"
        manifest = json.loads(manifest_path.read_bytes())
        manifest["journal_head"] = "0" * 40
        manifest_path.write_text(json.dumps(manifest))
        with patch.object(receipt.subprocess, "run", wraps=subprocess.run) as git:
            with self.assertRaisesRegex(ValueError, "same journal head"):
                receipt.input_receipt(self.source)
        git.assert_called_once()
        self.assertEqual(git.call_args.args[0][:3], ["git", "bundle", "list-heads"])
