"""Exercise an approved producer and recipient pair in disposable scratch."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from house import mailbox_archive
from scripts import bounded_journal_mailbox_source_inventory as inventory


def run_id(number):
    return format(number, "032x")


class MailboxSourceInventoryTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.producer = self.root / "producer"
        self.recipient = self.root / "recipient"
        self.sidecar = self.root / "source.json"
        self.manifest = {
            "sampled_at": "2026-12-09T00:00:00Z",
            "scope": "complete",
            "journal_head": "d" * 40,
            "runs": {run_id(index): {} for index in range(1, 7)},
            "copies": {},
        }
        self.producer.mkdir()
        (self.producer / "manifest.json").write_text(json.dumps(self.manifest))
        for index in (1, 2, 5):
            (self.producer / run_id(index) / "mailbox").mkdir(parents=True)
        (self.producer / run_id(3)).mkdir()
        mailbox_archive.archive_dir_for(self.producer / run_id(6)).mkdir(parents=True)
        shutil.copytree(self.producer, self.recipient)

    def save_source(self, source):
        payload = json.dumps(source, sort_keys=True).encode()
        self.sidecar.write_bytes(payload)
        return hashlib.sha256(payload).hexdigest()

    def command(self, *args):
        return subprocess.run([sys.executable, str(Path(inventory.__file__)), *map(str, args)],
                              capture_output=True, text=True)

    def test_classifies_export_omissions_and_source_gaps(self):
        (self.recipient / run_id(1) / "mailbox").rmdir()
        shutil.rmtree(self.recipient / run_id(2))
        hash_before = inventory.study.fingerprint(self.producer), inventory.study.fingerprint(self.recipient)
        producer = self.command("capture", "--runs", self.producer)
        self.assertEqual(producer.returncode, 0, producer.stderr)
        self.sidecar.write_text(producer.stdout)
        sha256 = hashlib.sha256(producer.stdout.encode()).hexdigest()
        args = ("compare", "--runs", self.recipient, "--source-inventory", self.sidecar,
                "--expect-source-sha256", sha256)
        compact = self.command(*args)
        self.assertEqual(compact.returncode, 1, compact.stderr)
        self.assertNotIn("run_ids_by_origin", json.loads(compact.stdout))
        detailed = self.command(*args, "--details")
        self.assertEqual(detailed.returncode, 1, detailed.stderr)
        report = json.loads(detailed.stdout)
        self.assertEqual(report["run_ids_by_origin"], {
            "mailbox_missing_from_export": [run_id(1)],
            "run_missing_from_export": [run_id(2)],
            "mailbox_missing_at_source": [run_id(3)],
            "source_run_missing": [run_id(4)],
        })
        self.assertEqual(report["missing_mailboxes"], 2)
        self.assertEqual(report["missing_run_directories"], 2)
        self.assertEqual(report["empty_raw_without_archive"], 1)
        self.assertEqual(report["copied_mailbox_paths"], 2)
        self.assertEqual((inventory.study.fingerprint(self.producer), inventory.study.fingerprint(self.recipient)),
                         hash_before)

    def test_rejects_tampering_and_a_different_manifest_at_the_same_head(self):
        source = inventory.capture(self.producer)
        sha256 = self.save_source(source)
        self.sidecar.write_text(self.sidecar.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "trusted SHA-256"):
            inventory.compare(self.recipient, self.sidecar, sha256)

        self.save_source(source)
        (self.recipient / "manifest.json").write_text(json.dumps(self.manifest, indent=2))
        with self.assertRaisesRegex(ValueError, "different closed-run manifest or cut"):
            inventory.compare(self.recipient, self.sidecar, sha256)

    def test_rejects_duplicate_and_undeclared_source_gaps(self):
        for row in (run_id(4), run_id(7)):
            with self.subTest(row=row):
                source = inventory.capture(self.producer)
                source["run_ids"]["missing_mailboxes"].append(row)
                sha256 = self.save_source(source)
                with self.assertRaisesRegex(ValueError, "distinct declared runs"):
                    inventory.compare(self.recipient, self.sidecar, sha256)

    def test_complete_pair_returns_zero_and_missing_cut_returns_two(self):
        for copy in (self.producer, self.recipient):
            for index in (3, 4):
                (copy / run_id(index) / "mailbox").mkdir(parents=True)
        sha256 = self.save_source(inventory.capture(self.producer))
        result = self.command("compare", "--runs", self.recipient, "--source-inventory", self.sidecar,
                              "--expect-source-sha256", sha256)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any(json.loads(result.stdout)["gaps_by_origin"].values()))

        del self.manifest["journal_head"]
        (self.producer / "manifest.json").write_text(json.dumps(self.manifest))
        result = self.command("capture", "--runs", self.producer)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("declared journal head", result.stderr)
