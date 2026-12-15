from contextlib import redirect_stdout
from dataclasses import asdict, replace
import hashlib
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from house import mailbox, mailbox_archive
from scripts.review_queue_collect_export import export_retained_window, main
from scripts.review_queue_live_comparison import read_manifest
from scripts.review_queue_trace_retention import FORMAT, RetainedChunk
from tests.test_review_queue_manifest import fixture_with_journal


class ReviewQueueCollectExportTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.destination = self.root / "exports"
        self.private = self.root / "private"
        for folder in (self.destination, self.private):
            folder.mkdir(mode=0o700)
        self.record, self.window, captures, self.pickup = fixture_with_journal()
        self.archive = captures[0].runtime_sha256
        self.process = replace(captures[0].process, private=self.private)
        self.observe = Mock(return_value=self.process)
        self.chunks = [self.retain_fixture(capture) for capture in captures]
        self.ticks = (1, 5)

    def retain_fixture(self, capture):
        saved = asdict(capture)
        del saved["process"]["private"]
        count = len(capture.review_phases)
        saved.update(elapsed=[4] * count, replay_attempts=[0] * count, receipts=None)
        data = json.dumps({"format": FORMAT, "capture": saved}).encode()
        path = self.root / f"retained-{capture.review_phases[0].tick}.json"
        path.write_bytes(data)
        return RetainedChunk(path, hashlib.sha256(data).hexdigest())

    def archive_receipt(self, run):
        run_dir = self.private / run
        mailbox_dir = run_dir / "mailbox"
        mailbox_dir.mkdir(parents=True)
        key = "e" * 64
        argv = ["status"]
        signature = mailbox.fingerprint(argv)
        receipt = {"sha256": signature, "request": {"version": 1, "id": key, "argv": argv},
                   "queued_at": 11, "first_seen": 16, "response_ready_at": 17,
                   "response": {"id": key, "sha256": signature, "ok": True}}
        (mailbox_dir / f"{key}.json").write_text(json.dumps(receipt))
        mailbox_archive.pack_closed_run(run_dir, mailbox_archive.archive_dir_for(run_dir))

    def run_export(self, destination):
        return export_retained_window(
            self.record, self.private, self.window, self.chunks, self.ticks, destination,
            observe_process=self.observe, runtime_sha256=self.archive,
            source="disposable supervisor fixture",
        )

    def assert_refused(self, reason, destination=None):
        with patch("scripts.review_queue_window.export_pickup_window") as receipts:
            result = self.run_export(self.destination if destination is None else destination)
        self.assertEqual("indeterminate", result["status"])
        self.assertIn(reason, result["reason"])
        self.assertNotIn("manifest", result)
        receipts.assert_not_called()
        self.assertEqual([], list(self.destination.iterdir()))

    def test_command_writes_and_reopens_a_twenty_run_manifest(self):
        for run in self.pickup["pickup"]:
            self.archive_receipt(run)
        output = io.StringIO()
        argv = ["--repo", str(self.root), "--pid", str(self.process.pid),
                "--python", "/test/python",
                "--entry", str(self.root / "runtime-fixture.pyz"), "--archive-sha256", self.archive,
                "--window", ":".join(map(str, self.window)), "--ticks", "1:5",
                "--private-dir", str(self.private), "--destination", str(self.destination),
                "--source", "disposable supervisor fixture"]
        for chunk in self.chunks:
            argv.extend(("--chunk", str(chunk.path), chunk.sha256))
        depth = {"depths": dict.fromkeys(self.pickup["pickup"], 1),
                 "verified_through": 1, "verified_head": "commit-1"}
        with (patch("scripts.review_queue_collect_export.installed_process_observer",
                    return_value=self.observe) as observer,
              patch("scripts.review_queue_collect_export.Record", return_value=self.record),
              patch("scripts.review_queue_pickup_window.run_start_depths", return_value=depth),
              redirect_stdout(output)):
            self.assertEqual(0, main(argv))
        observer.assert_called_once_with(
            pid=self.process.pid, python=Path("/test/python"), repo=self.root,
            entry=self.root / "runtime-fixture.pyz", expected_archive=self.archive,
        )
        self.assertEqual(2, self.observe.call_count)
        report = json.loads(output.getvalue())
        self.assertEqual("exported", report["status"])
        self.assertEqual(20, report["preflight"]["measured_non_review_runs"])
        manifest = Path(report["manifest"])
        self.assertEqual(self.destination, manifest.parent.parent)
        self.assertEqual(0o700, manifest.parent.stat().st_mode & 0o777)
        capture, runs, journal = read_manifest(manifest)
        self.assertEqual(20, journal["non_review_runs"])
        self.assertEqual(dict.fromkeys(self.pickup["pickup"], 10), runs)
        self.assertEqual(self.pickup["pickup"], capture["pickup"])
        self.assertTrue(capture["complete"])
        self.assertTrue(capture["pickup_runtime"]["complete"])
        self.assertTrue(manifest.with_name("witness.json").is_file())

    def test_old_captures_are_refused_even_when_the_archive_is_unchanged(self):
        for process in (replace(self.process, pid=999), replace(self.process, started_at=2)):
            with self.subTest(process=process):
                self.observe.return_value = process
                self.assert_refused("different coordinator process")
        self.record._verified_state.assert_not_called()

    def test_failures_or_changes_at_either_observation_stop_before_pickup(self):
        failure = subprocess.TimeoutExpired("ps", 5)
        denied = PermissionError("process observation denied")
        other_runtime = replace(self.process, runtime_sha256="b" * 64)
        restarted = replace(self.process, started_at=2)
        for readings, reason in (([failure], "timed out"), ([self.process, failure], "timed out"),
                                 ([self.process, denied], "process observation denied"),
                                 ([other_runtime], "archive identity mismatch"),
                                 ([self.process, other_runtime], "archive identity mismatch"),
                                 ([self.process, restarted], "coordinator changed")):
            with self.subTest(readings=readings):
                self.observe.side_effect = readings
                self.assert_refused(reason)

    def test_public_or_symlink_destination_stops_before_pickup(self):
        public = self.root / "public"
        public.mkdir(mode=0o755)
        public.chmod(0o755)
        link = self.root / "link"
        link.symlink_to(self.destination, target_is_directory=True)
        for path in (public, link):
            with self.subTest(path=path):
                self.assert_refused("owner-only directory", path)
        self.observe.assert_not_called()
        self.assertEqual([], list(public.iterdir()))

    def test_destination_that_becomes_public_stops_before_pickup(self):
        def observe():
            if self.observe.call_count == 2:
                self.destination.chmod(0o755)
            return self.process

        self.observe.side_effect = observe
        self.assert_refused("owner-only directory")

    def test_unverified_chunks_or_journal_stop_before_pickup(self):
        original = self.chunks[0]
        self.chunks[0] = replace(original, sha256="b" * 64)
        self.assert_refused("digest mismatch")
        self.chunks[0] = original
        self.record._verified_state.side_effect = ValueError("journal unavailable")
        self.assert_refused("journal unavailable")

    def test_incomplete_finish_window_stops_before_pickup(self):
        self.window = (self.window[0], self.window[0] + 6)
        self.assert_refused("incomplete timing preflight")
