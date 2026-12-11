"""Exercise the recipient command without touching a live study hold."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from house.governance import canonical
from scripts import bounded_journal_study as study
from scripts import rerun_study_copy as rerun
from scripts import study_copy_input_receipt as input_copy


class RerunStudyCopyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        root = Path(scratch.name)
        with patch.object(study, "TAIL", 2):
            bundle, _, _, runs, observed, since = study.fixture(root / "fixture")
        cls.since, cls.observed = study.date(since), study.date(observed)
        cls.export = root / "export"
        cls.export.mkdir()
        bundle.rename(cls.export / "journal.bundle")
        runs.rename(cls.export / "runs")

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name)
        self.source = root / "received"
        self.expected = root / "trusted.json"
        shutil.copytree(self.export, self.source)

    def approve(self):
        receipt = input_copy.input_receipt(self.source)
        self.expected.write_bytes(canonical(receipt))
        return receipt

    def args(self, since=None):
        return [str(self.source), "--expect", str(self.expected), "--since", since or self.since]

    def command(self, since=None):
        return subprocess.run([sys.executable, rerun.__file__, *self.args(since)],
                              capture_output=True, text=True)

    def test_complete_rerun_checks_both_receipts(self):
        expected = self.approve()
        result = self.command()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["input_receipt"], {
            "before": "match", "after": "match", "logical_bytes": expected["logical_bytes"],
            "sha256": sha256(canonical(expected)).hexdigest(),
        })
        self.assertEqual(report["study"]["checks"], {"replay": "pass", "coverage": "pass", "size": "pass"})
        self.assertEqual(input_copy.input_receipt(self.source), expected)
        self.assertEqual(set(report["seconds"]), {"preflight", "study", "postflight"})

    def test_approved_mailbox_gap_remains_visible(self):
        (self.source / "runs" / format(4, "032x") / "mailbox").rmdir()
        self.approve()
        result = self.command()
        self.assertEqual(result.returncode, 2, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["input_receipt"]["after"], "match")
        self.assertEqual(report["study"]["export_gaps"]["missing_mailboxes"], 1)
        self.assertEqual(report["study"]["checks"], {
            "replay": "pass", "coverage": "unverified", "size": "unverified",
        })

    def test_preflight_mismatch_does_not_launch_study(self):
        self.approve()
        (self.source / "runs" / format(4, "032x") / "mailbox").rmdir()
        result = self.command()
        self.assertEqual(result.returncode, 1)
        self.assertIn("preflight: study input receipt differs", result.stderr)
        self.assertNotIn("Running the full study", result.stderr)

    def test_postflight_rejects_a_copy_changed_after_replay(self):
        self.approve()
        replay = rerun.replay

        def replay_and_change(*args):
            result = replay(*args)
            (self.source / "runs" / format(4, "032x") / "mailbox").rmdir()
            return result

        output = StringIO()
        with (patch.object(rerun, "replay", side_effect=replay_and_change),
              redirect_stdout(output), redirect_stderr(StringIO())):
            self.assertEqual(rerun.main(self.args()), 1)
        result = json.loads(output.getvalue())
        self.assertEqual(result["study"]["checks"]["replay"], "pass")
        self.assertEqual(result["input_receipt"]["after"], "failed")
        self.assertIn("receipt differs", result["postflight_error"])

    def test_study_failure_still_checks_the_copy(self):
        self.approve()
        result = self.command(self.observed)
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertEqual(report["input_receipt"]["after"], "match")
        self.assertIn("sample date later", report["study"]["error"])

    def test_progress_interval_does_not_stop_replay(self):
        receipt = self.approve()
        report = {"checks": {"replay": "pass", "coverage": "pass", "size": "pass"}}
        progress = StringIO()
        with patch.object(rerun.subprocess, "Popen") as popen, redirect_stderr(progress):
            process = popen.return_value.__enter__.return_value
            process.communicate.side_effect = [subprocess.TimeoutExpired([], 30), (json.dumps(report), None)]
            process.returncode = 0
            self.assertEqual(rerun.replay(self.source, receipt, self.since), (0, report))
        self.assertEqual(process.communicate.call_count, 2)
        self.assertIn("Study still running", progress.getvalue())


if __name__ == "__main__":
    unittest.main()
