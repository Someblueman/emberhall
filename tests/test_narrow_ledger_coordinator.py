"""Exercise coordinator writer selection with disposable archives and workers."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from unittest.mock import patch

from house import home, mailbox_jobs, publication_worker
from house.record import REF, Record
from house.record_archive import prepare_archive
from house.record_cut import select_cut
from tests.support import HouseCase, SOURCE
from tests.test_mailbox import MailboxCase
from tests.test_publication_worker import _make_test_runtime


class CoordinatorWriterTests(MailboxCase):
    def setUp(self):
        super().setUp()
        self.source = self.record
        bundle = self.root / "seed.bundle"
        receipt = self.source.bundle(str(bundle))
        self.cut_head = receipt["head"]
        cut = prepare_archive(bundle, self.root / "archive",
                              expected_anchor=receipt["anchor"], expected_head=self.cut_head)
        self.writer = Path(cut["hot"])
        self.record = Record(self.repo, journal_root=self.writer)
        self.record._mailbox_runtime = self.runtime

    def inspect(self, *arguments):
        result = subprocess.run(
            [sys.executable, "-m", "house.home", "--repo", str(self.repo), *arguments, "inspect"],
            cwd=SOURCE, check=True, capture_output=True, text=True, timeout=10,
        )
        return json.loads(result.stdout)

    def worker_result(self, path):
        deadline = time.monotonic() + 10
        while not path.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(path.exists(), "worker did not return a result")
        return json.loads(path.read_text())

    def test_fixed_mailbox_and_both_reader_processes_follow_the_writer(self):
        self.arrive()
        written = self.call("say", "--as", self.resident, "--request", "after-cut",
                            "Written through the mailbox after the cut.")
        head = written["head"]
        self.assertEqual(self.inspect()["head"], self.cut_head)
        self.assertEqual(self.inspect("--journal-root", str(self.writer))["head"], head)
        self.assertEqual(self.source.ref(REF), self.cut_head)
        self.assertEqual(Record(self.writer).ref(REF), head)

        root = self.private / "jobs"
        argv = ["council", "--as", self.resident, "status"]
        cold = mailbox_jobs.enqueue(self.record, self.run, argv, "attached-status-cold")
        item = mailbox_jobs.read(root / cold / "job.json")
        processes = {}
        self.assertTrue(mailbox_jobs.launch(self.record, item, root / "worker.lock", processes))
        child = processes[cold]
        try:
            self.assertEqual(child.wait(timeout=10), 0)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
        expected = {"ok": True, "result": {"council": None, "proposals": {}}}
        self.assertEqual(self.worker_result(root / cold / "result.json"), expected)

        retained = mailbox_jobs.enqueue(self.record, self.run, argv, "attached-status-retained")
        item = mailbox_jobs.read(root / retained / "job.json")
        self.addCleanup(mailbox_jobs.close_readers, self.record)
        self.assertTrue(mailbox_jobs.start_reader(self.record, root, item))
        self.assertEqual(self.worker_result(root / retained / "result.json"), expected)

    def test_native_launcher_checks_the_run_in_the_selected_writer(self):
        runtime = _make_test_runtime(self.root, "")
        coordinator = home.Coordinator(self.record, runtime)
        with patch.object(home, "active_policy", return_value={"revision": "synthetic-fixture-policy"}), \
                patch.object(home, "active_prompt", return_value="Inert fixture"), \
                patch.object(home.providers, "command", return_value=([sys.executable, "-c", "pass"], dict(os.environ))):
            run = coordinator.start("codex")
        self.assertIsNotNone(run)
        child = coordinator.running[run].process
        try:
            self.assertEqual(child.wait(timeout=10), 0)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
        self.assertNotIn(run, self.source.read_state()["life"]["runs"])

    def test_publication_guardian_and_executor_follow_the_writer(self):
        self.arrive()
        head = self.call("say", "--as", self.resident, "--request", "publish-after-cut", "After the cut.")["head"]
        self.record._mailbox_runtime = _make_test_runtime(self.root, """
def publish(record, *, push=False):
    return {"journal": record.read()[2], "source": record.git("rev-parse", "HEAD").decode().strip()}
""")
        state = publication_worker.tick(self.record, wanted=(head, self.base))
        job = state["job_id"]
        child = self.record._publication_processes[job]
        try:
            result = self.worker_result(self.private / "publication" / job / "result.json")
            self.assertEqual(result,
                             {"ok": True, "result": {"journal": head, "source": self.base}})
            self.assertEqual(self.source.ref(REF), self.cut_head)
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
            child.wait(timeout=5)


class CoordinatorRestartTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.cuts = self.record.common / "house-home" / "journal-cuts"
        self.runtime = _make_test_runtime(self.root, "")

    def prepare_and_select(self, source, name):
        self.cuts.mkdir(parents=True, exist_ok=True)
        bundle = self.root / f"{name}.bundle"
        receipt = source.bundle(str(bundle))
        identity = {"expected_anchor": receipt["anchor"], "expected_head": receipt["head"]}
        prepare_archive(bundle, self.cuts / name, **identity)
        return Record(select_cut(self.cuts, name, **identity))

    def start_coordinator(self, *arguments):
        def tick(coordinator, *, start):
            self.assertFalse(start)
            return coordinator.record.append("say", "alice", {"text": "The coordinator wrote here."})

        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr), \
                patch.object(home.signal, "signal"), \
                patch.object(home.Coordinator, "recover"), \
                patch.object(home.Coordinator, "tick", autospec=True, side_effect=tick), \
                patch.object(home.Coordinator, "close"):
            status = home.main(["--repo", str(self.repo), "--runtime", str(self.runtime),
                                *arguments, "tick"])
        return status, json.loads(stdout.getvalue() or stderr.getvalue())

    def test_normal_startup_writes_to_each_selected_cut(self):
        source_head = self.record.ref(REF)
        first = self.prepare_and_select(self.record, "first")
        status, result = self.start_coordinator()
        self.assertEqual(status, 0, result)
        first_head = result["head"]
        self.assertNotEqual(first_head, source_head)
        self.assertEqual(first.ref(REF), first_head)

        second = self.prepare_and_select(first, "second")
        status, result = self.start_coordinator()
        self.assertEqual(status, 0, result)
        self.assertNotEqual(result["head"], first_head)
        self.assertEqual(second.ref(REF), result["head"])
        self.assertEqual(first.ref(REF), first_head)
        self.assertEqual(self.record.ref(REF), source_head)

        inspection = StringIO()
        with redirect_stdout(inspection):
            self.assertEqual(home.main(["--repo", str(self.repo), "inspect"]), 0)
        self.assertEqual(json.loads(inspection.getvalue())["head"], second.ref(REF))

        status, result = self.start_coordinator("--journal-root", str(first.root))
        self.assertEqual(status, 2, result)
        self.assertIn("explicit writer differs", result["message"])
        self.assertEqual(first.ref(REF), first_head)

    def test_unconfigured_startup_keeps_using_source_journal(self):
        source_head = self.record.ref(REF)
        status, result = self.start_coordinator()
        self.assertEqual(status, 0, result)
        self.assertEqual(self.record.ref(REF), result["head"])
        self.assertNotEqual(result["head"], source_head)

    def test_missing_selection_stops_startup_before_stock_write(self):
        self.cuts.mkdir(parents=True)
        source_head = self.record.ref(REF)
        status, result = self.start_coordinator()
        self.assertEqual(status, 2, result)
        self.assertIn("no cut has been selected", result["message"])
        self.assertEqual(self.record.ref(REF), source_head)
