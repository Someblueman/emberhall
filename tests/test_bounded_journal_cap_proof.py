"""Exercise the measured cap proof on a disposable journal and Git repository."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import bounded_journal_cap_proof as proof
from scripts import bounded_journal_study as study
from scripts import study_copy_input_receipt as input_copy


class BoundedJournalCapProofTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        bundle, _, _, runs, _, since = study.fixture(self.root / "fixture")
        self.source = self.root / "approved-copy"
        self.source.mkdir()
        bundle.rename(self.source / "journal.bundle")
        runs.rename(self.source / "runs")
        self.since = study.date(since)

        self.run = self.source / "runs" / format(4, "032x")
        (self.run / "mailbox").rmdir()
        temporary_repo = self.root / "bare.git"
        repo = study.narrow.new_record(temporary_repo)
        tree = repo.git("mktree", data=b"").decode().strip()
        head = repo.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test",
                        "commit-tree", tree, data=b"Fixture source\n").decode().strip()
        repo.git("update-ref", "--no-deref", "HEAD", head)
        study.pack(repo, head, temporary_repo / "objects" / "pack")
        self.repo = self.run / f"source-{head}.git"
        temporary_repo.rename(self.repo)
        (self.run / "integration.json").write_text(json.dumps({
            "status": "integrated", "run": self.run.name, "test_exit": 0, "contribution": head,
        }))
        (self.run / "contribution.json").write_text(json.dumps({
            "commit": head, "retained_source": proof.RETAINED_SOURCE,
        }))
        self.expected = input_copy.input_receipt(self.source)
        self.receipt = self.root / "receipt.json"
        self.receipt.write_text(json.dumps(self.expected))
        self.scratch = self.root / "scratch"
        self.scratch.mkdir()

    def command(self):
        argv = ["cap-proof", str(self.source), "--expect", str(self.receipt), "--since", self.since]
        output = io.StringIO()
        with patch("sys.argv", argv), redirect_stdout(output):
            code = proof.main()
        return code, json.loads(output.getvalue())

    def test_measures_moved_bytes_and_retains_existing_gap(self):
        original = input_copy.runs_fingerprint(self.repo)
        report = proof.prove(self.source, self.expected, self.since, study.Scratch(self.scratch))
        self.assertEqual(report["checks"], {"replay": "pass", "coverage": "unverified", "hot_cap": "pass"})
        self.assertEqual(report["missing_mailboxes_before"], 1)
        self.assertEqual(report["missing_mailboxes_after"], 1)
        self.assertEqual(report["repositories_restored"], 1)
        self.assertEqual(report["packs_verified"], 1)
        candidate = self.scratch / "candidate"
        self.assertFalse((candidate / "runs" / self.run.name / self.repo.name).exists())
        self.assertEqual(input_copy.runs_fingerprint(candidate / "cold-source" / self.run.name / self.repo.name),
                         original)
        before, after = report["candidate_before"], report["candidate_after"]
        self.assertEqual(before["hot"] - after["hot"], original[0])
        self.assertEqual(after["cold"] - before["cold"], original[0])
        self.assertEqual(after["total"], before["total"])
        self.assertEqual(input_copy.input_receipt(self.source), self.expected)

    def test_caps_exit_status_even_with_replay_pass(self):
        with patch.object(study, "HOT_CAP", 1):
            code, report = self.command()
        self.assertEqual(code, 1)
        self.assertEqual(report["checks"]["replay"], "pass")
        self.assertEqual(report["checks"]["hot_cap"], "fail")
        self.assertLess(report["headroom_bytes"], 0)

    def test_refuses_missing_study_input_before_replay(self):
        (self.source / "journal.bundle").unlink()
        with patch.object(study, "run_study") as replay:
            code, report = self.command()
        replay.assert_not_called()
        self.assertEqual(code, 1)
        self.assertEqual(report["checks"]["hot_cap"], "unverified")
        self.assertNotIn("candidate_after", report)

    def test_refuses_missing_integrated_source_even_with_matching_receipt(self):
        shutil.rmtree(self.repo)
        self.receipt.write_text(json.dumps(input_copy.input_receipt(self.source)))
        code, report = self.command()
        self.assertEqual(code, 1)
        self.assertEqual(report["checks"]["hot_cap"], "unverified")
        self.assertIn("missing retained repository", report["error"])

    def test_refuses_cap_when_replay_fails(self):
        with patch.object(study, "run_study", side_effect=study.ReplayFailure("fixture replay failure")):
            code, report = self.command()
        self.assertEqual(code, 1)
        self.assertEqual(report["checks"], {"replay": "fail", "coverage": "unverified", "hot_cap": "unverified"})
        self.assertNotIn("candidate_after", report)


if __name__ == "__main__":
    unittest.main()
