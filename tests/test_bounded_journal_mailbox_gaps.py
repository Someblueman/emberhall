"""Check the disposable mailbox inventory against the bounded study."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts import bounded_journal_mailbox_gaps as gaps, bounded_journal_study as study


class MailboxGapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        _, _, cls.head, cls.fixture_runs, cls.sampled_at, _ = study.fixture(Path(directory.name) / "input")

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.runs = self.root / "closed"
        shutil.copytree(self.fixture_runs, self.runs)

    def run_id(self, number):
        return format(number, "032x")

    def test_missing_mailbox_matches_the_study_and_keeps_copy_intact(self):
        summary, details = gaps.inventory(self.runs)
        self.assertEqual(summary["declared_runs"], 4)
        self.assertEqual(summary["copied_mailbox_paths"], 4)
        self.assertEqual(summary["empty_raw_without_archive"], 1)
        self.assertEqual(summary["declared_journal_head"], self.head)
        self.assertFalse(any(details.values()))

        empty = self.run_id(4)
        (self.runs / empty / "mailbox").rmdir()
        before = study.fingerprint(self.runs)
        summary, details = gaps.inventory(self.runs)
        self.assertEqual(study.fingerprint(self.runs), before)
        self.assertEqual(details["missing_mailboxes"], [empty])
        self.assertEqual(summary["empty_raw_without_archive"], 0)
        scratch = self.root / "scratch"
        scratch.mkdir()
        report = study.run_study(scratch, bundle=None, anchor=None, head=None,
                                 runs=self.runs, observed_at=self.sampled_at, since=None)
        self.assertEqual(summary["missing_mailboxes"], report["closed_runs"]["checks"]["missing_mailboxes"])

    def test_cli_distinguishes_missing_runs_and_mailboxes(self):
        absent, missing = self.run_id(3), self.run_id(4)
        shutil.rmtree(self.runs / absent)
        (self.runs / missing / "mailbox").rmdir()
        command = [sys.executable, str(Path(gaps.__file__)), "--runs", str(self.runs)]
        compact = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(compact.returncode, 1, compact.stderr)
        self.assertNotIn("run_ids", json.loads(compact.stdout))
        detailed = subprocess.run([*command, "--details"], capture_output=True, text=True)
        self.assertEqual(detailed.returncode, 1, detailed.stderr)
        summary = json.loads(detailed.stdout)
        self.assertEqual(summary["run_ids"], {"missing_run_directories": [absent], "missing_mailboxes": [missing]})
        self.assertEqual(summary["missing_run_directories"], 1)
        self.assertEqual(summary["missing_mailboxes"], 1)
        self.assertEqual(summary["copied_mailbox_paths"], 2)

    def test_linked_mailbox_cannot_supply_evidence(self):
        path = self.runs / self.run_id(4) / "mailbox"
        path.rmdir()
        path.symlink_to(self.runs / self.run_id(2) / "mailbox", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "copied mailbox is not a regular directory"):
            gaps.inventory(self.runs)
