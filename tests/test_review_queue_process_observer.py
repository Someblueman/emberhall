from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from house.record_work import FIELDS
from house.service_trace import Batch, runtime_identity
from scripts.mailbox_installed_capture import Process
from scripts.review_queue_process_observer import installed_process_observer
from scripts.review_queue_trace_retention import load_chunks, retain_chunk


class InstalledProcessObserverTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name) / "house checkout"
        private = self.repo / ".git" / "house-home"
        private.mkdir(parents=True, mode=0o700)
        self.entry = private / "runtime-approved.pyz"
        self.entry.write_bytes(b"fixture archive")
        self.digest = hashlib.sha256(self.entry.read_bytes()).hexdigest()
        self.python = Path("/pinned/python")
        self.command = (f"{self.python} -I {self.entry} home --repo {self.repo} "
                        f"--runtime {self.entry} --publish serve")
        self.pid = 1234
        self.ps = self.enterContext(patch("scripts.review_queue_process_observer.subprocess.run"))
        self.ps.return_value = self.row()
        self.hash_runtime = self.enterContext(patch(
            "scripts.review_queue_process_observer.runtime_identity", wraps=runtime_identity,
        ))

    def row(self, *, command=None, uid=None, clock="12:34:56"):
        return CompletedProcess([], 0,
                                f" {os.geteuid() if uid is None else uid} "
                                f"Wed Jan  7 {clock} 2026 {self.command if command is None else command}\n")

    def observer(self, *, digest=None):
        return installed_process_observer(pid=self.pid, python=self.python, repo=self.repo,
                                          entry=self.entry, expected_archive=digest or self.digest)

    def test_observer_supplies_process_to_retained_trace_capture(self):
        self.pid = os.getpid()
        observe = self.observer()
        batch = Batch(self.digest, "executing-archive")
        batch.tick = 1
        root = batch.begin("tick")
        review = batch.begin("source_review")
        review["waiting_reviews"] = 2
        batch.end(review, False)
        batch.end(batch.begin("admission"), False)
        batch.end(root, False)
        for span in batch.spans:
            span["record_work"] = dict.fromkeys(FIELDS, 0)
        batch.save(self.entry.parent, 0)
        destination = self.repo / "retained"
        destination.mkdir(mode=0o700)

        retained = retain_chunk(destination, observe, self.digest, 1, 1)
        capture, = load_chunks((retained,), self.digest, 1, 1)
        self.assertEqual(capture.process.pid, self.pid)
        self.assertEqual(capture.review_phases[0].waiting_reviews, 2)
        self.hash_runtime.assert_called_once()

    def test_checks_supervisor_pid_and_hashes_unchanged_archive_once(self):
        observe = self.observer()
        start = datetime(2026, 1, 7, 12, 34, 57, tzinfo=timezone.utc).timestamp()
        expected = Process(self.pid, start, self.digest, self.entry.parent)
        self.assertEqual(observe(), expected)
        self.assertEqual(observe(), expected)
        self.hash_runtime.assert_called_once_with(self.entry, self.entry)
        self.assertEqual(self.ps.call_count, 3)
        self.assertEqual(self.ps.call_args.args[0],
                         ["/bin/ps", "-ww", "-p", str(self.pid), "-o", "uid=", "-o", "lstart=", "-o", "command="])
        self.assertEqual(self.ps.call_args.kwargs["env"], {"LC_ALL": "C", "TZ": "UTC"})

    def test_launcher_wrong_archive_other_command_and_other_user_are_refused(self):
        for row in (
            self.row(command=f"{self.python} {self.entry.parent / 'launcher.py'}"),
            self.row(command=self.command.replace(str(self.entry), str(self.entry.with_name("runtime-other.pyz")))),
            self.row(command=self.command.replace(" serve", " tick")),
            self.row(uid=os.geteuid() + 1),
        ):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "not the pinned coordinator launch"):
                self.ps.return_value = row
                self.observer()()
        self.hash_runtime.assert_not_called()

    def test_wrong_digest_and_symlink_are_refused(self):
        with self.assertRaisesRegex(ValueError, "digest differs from the installation"):
            self.observer(digest="a" * 64)()
        target = self.entry.with_name("different-file")
        self.entry.rename(target)
        self.entry.symlink_to(target)
        with self.assertRaisesRegex(ValueError, "owner-controlled regular runtime archive"):
            self.observer()()

    def test_process_replacement_during_first_file_read_is_refused(self):
        self.ps.side_effect = [self.row(), self.row(clock="12:35:00")]
        with self.assertRaisesRegex(ValueError, "changed while being verified"):
            self.observer()()

    def test_archive_changed_during_hash_is_refused(self):
        def replace_after_read(*args):
            digest = runtime_identity(*args)
            self.entry.write_bytes(b"new archive after hashing")
            return digest

        self.hash_runtime.side_effect = replace_after_read
        with self.assertRaisesRegex(ValueError, "archive changed while being verified"):
            self.observer()()

    def test_subsequent_observation_detects_process_disappearance_or_replacement(self):
        observe = self.observer()
        observe()
        self.ps.return_value = self.row(clock="12:35:00")
        with self.assertRaisesRegex(ValueError, "coordinator was replaced"):
            observe()
        self.ps.return_value = CompletedProcess([], 1, "")
        with self.assertRaisesRegex(ValueError, "process is unavailable"):
            observe()
        self.hash_runtime.assert_called_once()

    def test_archive_replacement_cannot_reuse_cached_digest_even_with_identical_bytes(self):
        observe = self.observer()
        observe()
        replacement = self.entry.with_name("replacement")
        replacement.write_bytes(self.entry.read_bytes())
        replacement.replace(self.entry)
        with self.assertRaisesRegex(ValueError, "archive changed after verification"):
            observe()
        self.hash_runtime.assert_called_once()
