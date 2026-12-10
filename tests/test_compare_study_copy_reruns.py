"""Exercise handoff comparison with two disposable runs at one journal cut."""

from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts import bounded_journal_study as study
from scripts.compare_study_copy_reruns import compare


class CompareStudyCopyRerunsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name)
        bundle, anchor, head, runs, sampled, since = study.fixture(cls.root / "producer")
        recipient = cls.root / "recipient"
        recipient.mkdir()
        recipient_bundle = recipient / bundle.name
        recipient_runs = recipient / runs.name
        shutil.copyfile(bundle, recipient_bundle)
        shutil.copytree(runs, recipient_runs)
        producer_scratch = cls.root / "scratch-producer"
        producer_scratch.mkdir()
        cls.producer = study.run_study(producer_scratch, bundle=bundle, anchor=anchor,
                                       head=head, runs=runs, observed_at=sampled, since=since)
        shutil.rmtree(cls.root / "producer")
        recipient_scratch = cls.root / "scratch-recipient"
        recipient_scratch.mkdir()
        cls.recipient = study.run_study(recipient_scratch, bundle=recipient_bundle,
                                        anchor=anchor, head=head, runs=recipient_runs,
                                        observed_at=sampled, since=since)

    def test_recipient_reproduces_study_after_the_producer_copy_is_removed(self):
        recipient = deepcopy(self.recipient)
        recipient["journal"]["timings"]["stock"]["startup_s"] += 1
        recipient["closed_runs"]["archive_verification_s"]["stock"] += 1
        result = compare(self.producer, recipient)
        self.assertEqual(result["comparison"], "match")
        self.assertTrue(result["study_verified"])
        self.assertEqual(result["inputs"]["producer"], result["inputs"]["recipient"])

    def test_comparison_points_to_the_changed_input_window_or_result(self):
        for group, key, field, value, expected in (
            ("journal", "source", "bundle_sha256", "a" * 64, "journal.source.bundle_sha256"),
            ("closed_runs", "source", "sha256", "b" * 64, "closed_runs.source.sha256"),
            ("window", None, "days", 1, "window.days"),
            ("closed_runs", "checks", "missing_mailboxes", 1, "closed_runs.checks.missing_mailboxes"),
            ("checks", None, "size", "fail", "checks.size"),
        ):
            with self.subTest(field=expected):
                recipient = deepcopy(self.recipient)
                section = recipient[group]
                if key is not None:
                    section = section[key]
                section[field] = value
                result = compare(self.producer, recipient)
                self.assertEqual(result["comparison"], "different")
                self.assertEqual(result["changed_fields"], [expected])

    def test_comparison_reports_pack_size_variation(self):
        recipient = deepcopy(self.producer)
        recipient["journal"]["bytes"]["candidate"]["hot"] += 1
        recipient["candidate"]["included_bytes"]["hot"] += 1
        result = compare(self.producer, recipient)
        self.assertEqual(result["comparison"], "match")
        measurements = result["pack_measurements"]
        self.assertEqual(measurements["changed_fields"], ["candidate.included_bytes.hot", "journal.bytes.candidate.hot"])
        hot = measurements["candidate_included_bytes"]
        self.assertEqual(hot["recipient"]["hot"] - hot["producer"]["hot"], 1)

    def test_partial_failed_and_unverified_studies_cannot_pass(self):
        missing_runs = deepcopy(self.recipient)
        missing_runs["closed_runs"] = None
        result = compare(missing_runs, missing_runs)
        self.assertEqual(result["comparison"], "incomplete")
        self.assertIn("closed_runs", result["issues"]["recipient"])
        failed = {"checks": {"replay": "fail"}, "error": "replay stopped"}
        self.assertEqual(compare(self.producer, failed)["comparison"], "incomplete")

        for outcome in ("fail", "unverified"):
            report = deepcopy(self.recipient)
            report["checks"]["size"] = outcome
            result = compare(report, report)
            self.assertEqual(result["comparison"], "match")
            self.assertFalse(result["study_verified"])
            self.assertEqual(result["study_checks"]["recipient"]["size"], outcome)

    def test_command_reports_measured_handoff_values(self):
        producer_path = self.root / "producer.json"
        recipient_path = self.root / "recipient.json"
        producer_path.write_text(json.dumps(self.producer), encoding="utf-8")
        recipient_path.write_text(json.dumps(self.recipient), encoding="utf-8")
        command = Path(__file__).resolve().parents[1] / "scripts" / "compare_study_copy_reruns.py"
        run = subprocess.run([sys.executable, str(command), str(producer_path), str(recipient_path),
                              "--provisioning-seconds", "0.25", "--blocked-attempts", "0",
                              "--repeated-attempts", "0", "--lost-study-seconds", "0",
                              "--retained-bytes", "93110"],
                             capture_output=True, check=True, text=True)
        self.assertEqual(json.loads(run.stdout)["handoff"], {
            "provisioning_seconds": 0.25, "blocked_attempts": 0,
            "repeated_attempts": 0, "lost_study_seconds": 0, "retained_bytes": 93110,
        })
