"""Check missing-mailbox evidence from a verified disposable journal cut."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from house import work_metrics
from house.life import CONTROLLER
from scripts import bounded_journal_mailbox_witness as witness, bounded_journal_study as study


class MailboxWitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        root = Path(directory.name)
        writer = study.narrow.new_record(root / "writer.git")
        cls.anchor = writer.found("Mailbox evidence fixture", "A disposable journal.")["anchor"]
        writer.append("arrive", CONTROLLER, {"name": "Fixture controller"}, "controller")
        writer.append("arrive", "fixture-resident", {"name": "Fixture resident"}, "resident")
        cls.run_ids = [f"{number:032x}" for number in range(1, 7)]
        positive, zero, unavailable, copied, wrong_actor, wrong_run = cls.run_ids

        def observe(run, value, *, actor=CONTROLLER):
            text = work_metrics.WAIT_PREFIX + json.dumps({"run": run, **value})
            writer.append("say", actor, {"text": text}, f"home-{run}-mailbox-time")

        activity = {"mailbox_seconds": 2, "voluntary_seconds": 0,
                    "measured_requests": 1, "unmeasured_requests": 2}
        observe(positive, activity)
        observe(zero, dict.fromkeys(activity, 0))
        observe(unavailable, {"unavailable": True})
        observe(copied, activity)
        observe(wrong_actor, activity, actor="fixture-resident")
        writer.append("say", CONTROLLER, {"text": work_metrics.WAIT_PREFIX + json.dumps(
            {"run": positive, **dict.fromkeys(activity, 0)})}, f"home-{wrong_run}-mailbox-time")

        cls.bundle = root / "fixture.bundle"
        cls.head = writer.bundle(str(cls.bundle))["head"]
        cls.fixture_runs = root / "closed"
        cls.fixture_runs.mkdir()
        manifest = {"sampled_at": study.date(time.time() + 60), "journal_head": cls.head,
                    "scope": "complete", "runs": dict.fromkeys(cls.run_ids, {}), "copies": {}}
        (cls.fixture_runs / "manifest.json").write_text(json.dumps(manifest))
        for run in cls.run_ids:
            if run != zero:
                (cls.fixture_runs / run).mkdir()
        (cls.fixture_runs / copied / "mailbox").mkdir()

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.runs = Path(directory.name) / "closed"
        shutil.copytree(self.fixture_runs, self.runs)

    def test_activity_classifies_only_missing_paths_and_keeps_inputs_intact(self):
        files_before = study.fingerprint(self.runs)
        bundle_before = self.bundle.read_bytes()
        result = witness.witness(self.bundle, self.anchor, self.head, self.runs, details=True)
        self.assertEqual(study.fingerprint(self.runs), files_before)
        self.assertEqual(self.bundle.read_bytes(), bundle_before)
        self.assertEqual(result["gap_activity"], {"positive_observation": 1, "zero_observation": 1,
                                                  "no_usable_observation": 3})
        positive, zero, unavailable, copied, wrong_actor, wrong_run = self.run_ids
        self.assertEqual(result["runs"][positive], {"gap": "missing_mailboxes",
                         "category": "positive_observation", "measured_requests": 1, "unmeasured_requests": 2})
        self.assertEqual(result["runs"][zero]["gap"], "missing_run_directories")
        self.assertEqual(result["runs"][zero]["category"], "zero_observation")
        for run in (unavailable, wrong_actor, wrong_run):
            self.assertEqual(result["runs"][run]["category"], "no_usable_observation")
        self.assertNotIn(copied, result["runs"])

    def test_rejects_a_mismatched_manifest_or_bundle(self):
        other_head = "f" * 40
        with self.assertRaisesRegex(ValueError, "manifest must name"):
            witness.witness(self.bundle, self.anchor, other_head, self.runs)
        manifest_path = self.runs / "manifest.json"
        manifest = json.loads(manifest_path.read_bytes())
        manifest["journal_head"] = other_head
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "bundle does not match"):
            witness.witness(self.bundle, self.anchor, other_head, self.runs)

    def test_default_cli_reports_gaps_without_run_ids(self):
        command = [sys.executable, str(Path(witness.__file__)), "--journal", str(self.bundle),
                   "--anchor", self.anchor, "--head", self.head, "--runs", str(self.runs)]
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        summary = json.loads(result.stdout)
        self.assertEqual(summary["missing_run_directories"] + summary["missing_mailboxes"], 5)
        self.assertNotIn("runs", summary)
        for run in self.run_ids:
            self.assertNotIn(run, result.stdout)
