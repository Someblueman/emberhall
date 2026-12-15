"""Real trusted worker processes; synthetic house fixtures, never live approvals."""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
import unittest
import uuid
import zipfile
from unittest.mock import Mock, patch

from house import council, mailbox, mailbox_jobs, renovation, resident_actions
from house.record import REF, Record
from tests.support import HouseCase, SOURCE
from tests.test_council import approval
from tests.test_mailbox import MailboxCase


def _ps_available() -> bool:
    try:
        subprocess.run(["ps", "-o", "pid="], capture_output=True, check=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def _sandbox_apply_available() -> bool:
    try:
        return subprocess.run(["/usr/bin/sandbox-exec", "-p",
                               "(version 1)(allow default)", "/usr/bin/true"],
                              capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


PS_AVAILABLE = _ps_available()
SANDBOX_APPLY_AVAILABLE = _sandbox_apply_available()


def _owned_member_listing(label: str):
    """A process listing served from the test's own records, not ps.

    A room sandbox refuses the host ps binary. When a test owns the worker
    it spawned, identification comes from the test: a live group names the
    label the test knows it carries. Liveness itself stays real (killpg).
    """
    def listing(pgid: int) -> list[str]:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return []
        return [f"action worker {label}"]
    return listing


@contextlib.contextmanager
def owned_members(label: str):
    if PS_AVAILABLE:
        yield
    else:
        with patch("house.mailbox_jobs.group_members",
                   side_effect=_owned_member_listing(label)):
            yield


class RetainedInspectionReplayTests(HouseCase):
    def test_state_reads_keep_compact_replay_and_reject_a_rewound_chain(self):
        original_state, _, original_head = self.record.read()
        worker = mailbox_jobs.ReaderRecord(self.repo)
        worker.inspection = True
        with patch.object(mailbox_jobs, "warm_workers_changed", return_value=True), \
                patch.object(Record, "_verified_read", side_effect=AssertionError("full replay")):
            self.assertEqual(original_state, worker.read_state())
            self.assertIsNone(worker._replay["events"])
            self.record.append("arrive", "carol", {"name": "Carol"})
            self.assertEqual(self.record.read_state(), worker.read_state())
            self.assertIsNone(worker._replay["events"])
            self.record.git("update-ref", REF, original_head)
            with self.assertRaises(mailbox_jobs.ColdInspection):
                worker.read_state()

    def test_both_read_paths_refuse_disabled_inspection_policy(self):
        worker = mailbox_jobs.ReaderRecord(self.repo)
        worker.inspection = True
        with patch.object(mailbox_jobs, "warm_workers_changed", return_value=False):
            for read in (worker.read_state, worker.read):
                with self.subTest(read=read.__name__):
                    with self.assertRaises(mailbox_jobs.ColdInspection):
                        read()


@unittest.skipIf(os.environ.get("EMBERHALL_CANDIDATE_SANDBOX") == "1",
                     "host process-recovery fixture requires macOS setuid ps")
class JobTests(MailboxCase):
    def setUp(self):
        super().setUp()
        self.record._mailbox_runtime = self.runtime
        self.addCleanup(lambda: mailbox_jobs.stop(self.record, self.run))
        self.arrive()

    def collect(self, process, success=True):
        deadline = time.monotonic() + 15
        while process.poll() is None and time.monotonic() < deadline:
            mailbox.service(self.record, self.private, self.run)
            mailbox_jobs.tick(self.record)
            self.assertLessEqual(sum(item["status"] == "running" for item in mailbox_jobs.jobs(self.record)), 1)
            time.sleep(0.02)
        output, errors = process.communicate(timeout=2)
        self.assertEqual(process.returncode, 0 if success else 2, (output, errors))
        return json.loads(output) if success else errors

    def test_one_poll_reads_state_at_most_once_however_many_jobs_wait(self):
        for label in ("first", "second", "third", "fourth"):
            mailbox_jobs.enqueue(self.record, self.run, ["integrate", label, "--as", self.resident, "--inspect"],
                                 label)
        mailbox_jobs.tick(self.record, launch_new=False)
        with patch.object(self.record, "read_state", wraps=self.record.read_state) as reads, \
                patch.object(mailbox_jobs, "launch", return_value=False):
            mailbox_jobs.tick(self.record, inspection_runs={self.run})
            mailbox_jobs.tick(self.record)
        # The journal head did not move, so both polls reuse one verified snapshot.
        self.assertLessEqual(reads.call_count, 1)

    def fixture_runtime(self, suffix):
        path = self.private / "worker-fixture.pyz"
        with zipfile.ZipFile(path, "w") as archive:
            for file in (SOURCE / "house").glob("*.py"):
                content = file.read_bytes()
                if file.name == "resident_actions.py":
                    content += suffix.encode()
                archive.writestr("house/" + file.name, content)
        self.record._mailbox_runtime = path

    def test_inspect_queue_reply_reaches_fixed_mailbox_and_running_is_distinct(self):
        argv = ["integrate", "old-review", "--as", self.resident, "--inspect"]
        key = self.raw(argv)
        mailbox.service(self.record, self.private, self.run)
        job = mailbox_jobs.jobs(self.record)[0]
        self.assertEqual(job["status"], "queued")
        self.assertIsNone(mailbox_jobs.result(self.record, job["id"]))
        now = time.time()
        wait_seconds = mailbox_jobs.INSPECT_REPLY_SECONDS + 1
        job["created_at"] = now - wait_seconds
        path = self.private / "jobs" / job["id"]
        mailbox_jobs.write(path / "job.json", job)

        for label, status, offset in (
            ("earlier-queued", "queued", -3),
            ("earlier-running", "running", -2),
            ("earlier-done", "done", -1),
            ("later-queued", "queued", 1),
        ):
            other_id = mailbox_jobs.enqueue(self.record, self.run, [argv[0], label, *argv[2:]], label)
            other_path = self.private / "jobs" / other_id / "job.json"
            other = mailbox_jobs.read(other_path)
            other.update(status=status, created_at=job["created_at"] + offset)
            mailbox_jobs.write(other_path, other)

        with patch.object(mailbox_jobs, "time", wraps=time) as clock:
            clock.time.return_value = now
            mailbox.service(self.record, self.private, self.run)
            reply = json.loads((self.responses / (key + ".json")).read_text())
            self.assertTrue(reply["ok"])
            queued = reply["result"]
            self.assertEqual({key for key in queued} - {"dispatch_reason"}, {
                "run", "status", "retryable", "detail", "wait_seconds", "jobs_ahead"})
            self.assertIn(queued.get("dispatch_reason"),
                          ("no-observation", "lane-full", "worker-unavailable"))
            queued.pop("dispatch_reason")
            self.assertEqual(queued, {
                "run": "old-review", "status": "queue-wait", "retryable": True,
                "detail": "Inspection remains queued.", "wait_seconds": wait_seconds, "jobs_ahead": 2,
            })

            job["status"] = "running"
            mailbox_jobs.write(path / "job.json", job)
            self.assertEqual(mailbox_jobs.result(self.record, job["id"]), {"ok": True, "result": {
                "run": "old-review", "status": "timeout", "retryable": True,
                "detail": "Inspection is still running; its result is not yet available.",
                "wait_seconds": wait_seconds, "jobs_ahead": 2,
            }})

        completed = {"ok": True, "result": {"status": "inspection", "diff": "x"}}
        mailbox_jobs.complete(self.record, job, completed)
        self.assertEqual(mailbox_jobs.result(self.record, job["id"]), completed)

    def test_jobs_use_pinned_code_and_client_ignores_workspace_module_shadows(self):
        for name in ("pathlib.py", "json.py"):
            (self.workspace / name).write_text("raise RuntimeError('workspace module must never load')\n")
        first = self.start("council", "--as", self.resident, "--request", "status-one", "status")
        second = self.start("council", "--as", self.resident, "--request", "status-two", "status")
        self.assertIsNone(self.collect(first)["council"])
        self.assertIsNone(self.collect(second)["council"])
        self.assertEqual([item["status"] for item in mailbox_jobs.jobs(self.record)], ["done", "done"])
        # A repeated explicit request uses its preserved result, not another worker.
        self.assertIsNone(self.call("council", "--as", self.resident, "--request", "status-one", "status")["council"])
        self.assertEqual(len(mailbox_jobs.jobs(self.record)), 2)

    def test_checkpoint_worker_exports_private_prefix_and_recovers_lost_result(self):
        self.call("task", "checkpoint-work", "--as", self.resident,
                  "--title", "Checkpoint", "--description", "Synthetic export fixture")
        self.call("claim", "checkpoint-work", "--as", self.resident,
                  "--expect", "0", "--token", "checkpoint-token")
        before = self.record.read()
        argv = ["checkpoint", "--as", self.resident, "--task", "checkpoint-work",
                "--token", "checkpoint-token"]
        job = mailbox_jobs.enqueue(self.record, self.run, argv, "checkpoint-worker-proof")
        mailbox_jobs.tick(self.record)
        child = self.record._mailbox_processes[job]
        child.wait(timeout=15)
        result_path = self.private / "jobs" / job / "result.json"
        original = json.loads(result_path.read_text())
        self.assertTrue(original["ok"], original)
        result_path.unlink()  # Accepted export, lost worker result.
        fresh = Record(self.repo)
        mailbox_jobs.recover(fresh)
        recovered = mailbox_jobs.result(fresh, job)
        self.assertEqual(recovered, original)
        receipt = recovered["result"]
        self.assertEqual(receipt["head"], before[2])
        restored = Record(self.new_repo("export-restored"))
        restored.restore(str(self.workspace / receipt["bundle"]), receipt["anchor"])
        self.assertEqual(restored.read(), before)
        self.assertEqual(self.record.read(), before)
        self.record._mailbox_processes.clear()

    def test_action_parser_denies_owner_initializers_roots_and_other_identity(self):
        for argv in (["council", "--as", self.resident, "authorize"],
                     ["checkpoint", "--as", self.resident, "--task", "x", "--token", "x", "--destination", "/tmp"],
                     ["checkpoint", "--as", "alice", "--task", "x", "--token", "x"],
                     ["checkpoint", "--as", self.resident, "--task", "x"],
                     ["council", "--as", self.resident, "authorize-wake", "--source", "x"],
                     ["runtime-test", "--as", self.resident, "--task", "x", "--token", "x", "--source-repo", "/tmp"],
                     ["runtime-refresh", "--as", "alice", "--task", "x"],
                     ["integrate", "other", "--as", self.resident, "--repo", "/tmp"]):
            key = self.raw(argv)
            for _ in range(3):
                mailbox.service(self.record, self.private, self.run)
            response = json.loads((self.responses / (key + ".json")).read_text())
            self.assertFalse(response["ok"])
        self.assertEqual(mailbox_jobs.jobs(self.record), [])

    def test_long_worker_does_not_block_other_mail_and_recovery_preserves_interruption(self):
        self.fixture_runtime("\ndef execute(*args):\n import time\n time.sleep(30)\n return {'unexpected': True}\n")
        job = mailbox_jobs.enqueue(self.record, self.run,
            ["council", "--as", self.resident, "status"], "slow-fixture-job")
        before = time.monotonic()
        mailbox_jobs.tick(self.record)
        self.assertLess(time.monotonic() - before, 2)
        self.assertTrue(self.call("verify")["valid"])
        fresh = Record(self.repo)  # Lost coordinator memory, same durable job.
        with owned_members(job):
            mailbox_jobs.recover(fresh)
        response = mailbox_jobs.result(fresh, job)
        self.assertFalse(response["ok"])
        self.assertIn("interrupted", response["error"])
        mailbox_jobs.stop(self.record, self.run)  # Reap the first parent's handle.
        for child in self.record._mailbox_processes.values():
            child.wait(timeout=5)
        self.record._mailbox_processes.clear()

    def test_known_worker_result_survives_coordinator_memory_loss(self):
        job = mailbox_jobs.enqueue(self.record, self.run,
            ["council", "--as", self.resident, "status"], "known-fixture-job")
        mailbox_jobs.tick(self.record)
        child = self.record._mailbox_processes[job]
        child.wait(timeout=10)
        fresh = Record(self.repo)
        mailbox_jobs.recover(fresh)
        self.assertTrue(mailbox_jobs.result(fresh, job)["ok"])
        self.record._mailbox_processes.clear()

    def test_worker_cannot_launch_before_its_persistent_receipt(self):
        job = mailbox_jobs.enqueue(self.record, self.run,
            ["council", "--as", self.resident, "status"], "rejected-fixture-job")
        original = mailbox_jobs.write
        def refuse(path, value):
            if path.name == "job.json" and value["status"] == "running":
                raise ValueError("injected receipt rejection")
            return original(path, value)
        with patch("house.mailbox_jobs.write", refuse):
            mailbox_jobs.tick(self.record)
        response = mailbox_jobs.result(self.record, job)
        self.assertFalse(response["ok"])
        self.assertIn("launch", response["error"])

    def test_queued_action_dies_with_requester_and_unknown_group_is_not_signalled(self):
        job = mailbox_jobs.enqueue(self.record, self.run,
            ["council", "--as", self.resident, "status"], "stopped-fixture-job")
        mailbox_jobs.stop(self.record, self.run)
        self.assertFalse(mailbox_jobs.result(self.record, job)["ok"])
        item = {"id": job, "pgid": 12345, "resident": self.resident, "run": self.run,
                "argv": ["council", "--as", self.resident, "status"], "requestid": "unknown"}
        with patch("house.mailbox_jobs.group_members", return_value=["unrelated service"]), \
                patch("house.mailbox_jobs.kill_group") as kill:
            with self.assertRaisesRegex(ValueError, "unidentified"):
                mailbox_jobs.interrupt(self.record, item)
            kill.assert_not_called()

    @unittest.skipIf(os.environ.get("EMBERHALL_CANDIDATE_SANDBOX") == "1", "host sandbox fixture cannot nest")
    @unittest.skipIf(not SANDBOX_APPLY_AVAILABLE,
                     "nested sandbox cannot apply in this room; the coordinator host runs this")
    def test_worker_death_during_sandbox_test_keeps_descendant_identifiable(self):
        self.fixture_runtime("\ndef execute(record, workspace, *args):\n"
            " import sys\n from house.test_sandbox import run\n"
            " with (workspace/'sandbox-tests.log').open('w') as output:\n"
            "  return run([sys.executable,'-c',\"from pathlib import Path;import time;Path('test-started').write_text('yes');time.sleep(30)\"],workspace,stdout=output,timeout=60)\n")
        job = mailbox_jobs.enqueue(self.record, self.run,
            ["council", "--as", self.resident, "status"], "sandbox-descendant-fixture")
        mailbox_jobs.tick(self.record)
        child = self.record._mailbox_processes[job]
        deadline = time.monotonic() + 10
        while not (self.workspace / "test-started").exists() and child.poll() is None and time.monotonic() < deadline:
            time.sleep(0.03)
        self.assertTrue((self.workspace / "test-started").exists())
        os.kill(child.pid, signal.SIGKILL)
        child.wait(timeout=5)
        self.assertTrue(any(job in command for command in mailbox_jobs.group_members(child.pid)))
        fresh = Record(self.repo)
        mailbox_jobs.recover(fresh)
        self.assertTrue(mailbox_jobs.group_stopped(child.pid))
        self.assertFalse(mailbox_jobs.result(fresh, job)["ok"])
        self.record._mailbox_processes.clear()
        fresh._mailbox_runtime = self.runtime
        following = mailbox_jobs.enqueue(fresh, self.run,
            ["council", "--as", self.resident, "status"], "after-crash-fixture")
        deadline = time.monotonic() + 10
        while mailbox_jobs.result(fresh, following) is None and time.monotonic() < deadline:
            mailbox_jobs.tick(fresh)
            time.sleep(0.03)
        self.assertTrue(mailbox_jobs.result(fresh, following)["ok"])

    @unittest.skipIf(not SANDBOX_APPLY_AVAILABLE,
                     "nested sandbox cannot apply in this room; the coordinator host runs this")
    def test_sandbox_timeout_stops_descendants_and_next_action_runs(self):
        self.fixture_runtime("\ndef execute(record, workspace, *args):\n"
            " import sys\n from house.test_sandbox import run\n"
            " grandchild = \"import json,os,time;from pathlib import Path;Path('descendant.json').write_text(json.dumps({'group':os.getpgrp(),'scratch':os.environ['TMPDIR']}));time.sleep(30)\"\n"
            " code = \"import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',\" + repr(grandchild) + \"]);time.sleep(30)\"\n"
            " with (workspace/'sandbox-tests.log').open('w') as output:\n"
            "  return run([sys.executable,'-c',code],workspace,stdout=output,timeout=2)\n")
        job = mailbox_jobs.enqueue(self.record, self.run,
            ["council", "--as", self.resident, "status"], "sandbox-timeout-fixture")
        mailbox_jobs.tick(self.record)
        child = self.record._mailbox_processes[job]
        child.wait(timeout=15)
        observed = json.loads((self.workspace / 'descendant.json').read_text())
        self.assertEqual(observed['group'], child.pid)
        self.assertTrue(mailbox_jobs.group_stopped(child.pid))
        self.assertFalse(Path(observed['scratch']).exists())
        mailbox_jobs.tick(self.record)  # Previously raised unidentified group.
        result = mailbox_jobs.result(self.record, job)
        self.assertFalse(result['ok'])
        self.assertIn('TimeoutExpired', result['error'])
        self.record._mailbox_runtime = self.runtime
        following = mailbox_jobs.enqueue(self.record, self.run,
            ["council", "--as", self.resident, "status"], "after-timeout-fixture")
        mailbox_jobs.tick(self.record)
        self.record._mailbox_processes[following].wait(timeout=10)
        mailbox_jobs.tick(self.record)
        self.assertTrue(mailbox_jobs.result(self.record, following)['ok'])

    @unittest.skipIf(not SANDBOX_APPLY_AVAILABLE,
                     "nested sandbox cannot apply in this room; the coordinator host runs this")
    def test_guardian_survives_worker_death_after_candidate_exits(self):
        self.fixture_runtime("\ndef execute(record, workspace, *args):\n"
            " import sys,time\n from house import test_sandbox\n"
            " def pause_cleanup(*args, **kwargs):\n"
            "  (workspace/'cleanup-ready').write_text('yes')\n"
            "  time.sleep(30)\n"
            " test_sandbox._stop_group = pause_cleanup\n"
            " code = \"import subprocess,sys;subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)'])\"\n"
            " with (workspace/'sandbox-tests.log').open('w') as output:\n"
            "  return test_sandbox.run([sys.executable,'-c',code],workspace,stdout=output,timeout=10)\n")
        job = mailbox_jobs.enqueue(self.record, self.run,
            ["council", "--as", self.resident, "status"], "sandbox-cleanup-crash-fixture")
        mailbox_jobs.tick(self.record)
        child = self.record._mailbox_processes[job]
        deadline = time.monotonic() + 10
        while not (self.workspace / 'cleanup-ready').exists() and child.poll() is None and time.monotonic() < deadline:
            time.sleep(0.03)
        self.assertTrue((self.workspace / 'cleanup-ready').exists())
        os.kill(child.pid, signal.SIGKILL)
        child.wait(timeout=5)
        self.assertTrue(any(job in command for command in mailbox_jobs.group_members(child.pid)))
        fresh = Record(self.repo)
        mailbox_jobs.recover(fresh)
        self.assertTrue(mailbox_jobs.group_stopped(child.pid))
        self.assertFalse(mailbox_jobs.result(fresh, job)['ok'])
        self.record._mailbox_processes.clear()

    def test_changed_runtime_is_rejected_before_worker_imports(self):
        job = mailbox_jobs.enqueue(self.record, self.run,
            ["council", "--as", self.resident, "status"], "runtime-change-fixture")
        self.runtime.write_bytes(b"not the pinned archive")
        mailbox_jobs.tick(self.record)
        self.assertFalse(getattr(self.record, "_mailbox_processes", {}))
        reply = mailbox_jobs.result(self.record, job)
        self.assertFalse(reply["ok"])
        self.assertIn("before launch", reply["error"])


class RetainedReadTests(MailboxCase):
    def setUp(self):
        super().setUp()
        self.record._mailbox_runtime = self.runtime
        self.record.append("arrive", self.resident, {"name": "Reader fixture"})
        self.enterContext(patch.dict(os.environ, {mailbox_jobs.RETAIN_READS_ENV: "1"}))
        self.addCleanup(mailbox_jobs.recover, self.record)

    def enqueue(self, request, action="status"):
        return mailbox_jobs.enqueue(self.record, self.run,
            ["council", "--as", self.resident, action], request)

    def collect_job(self, job, record=None):
        record = record or self.record
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            mailbox_jobs.tick(record)
            response = mailbox_jobs.result(record, job)
            if response is not None:
                return response
            time.sleep(0.01)
        self.fail("mailbox result did not arrive")

    def fresh(self, job):
        item = mailbox_jobs.read(self.private / "jobs" / job / "job.json")
        processes = {}
        self.assertTrue(mailbox_jobs.start(self.record, item, "worker", processes))
        self.assertEqual(processes[job].wait(timeout=10), 0)
        mailbox_jobs._finish_interrupted(self.record, item)
        self.record._mailbox_processes.pop(job)
        return mailbox_jobs.result(self.record, job)

    def hold_dispatch(self):
        """Keep a published job in flight until the fixture writes its pipe message."""
        original = subprocess.Popen
        held = []

        def spawn(*args, **kwargs):
            child = original(*args, **kwargs)
            if any(arg.startswith(mailbox_jobs.RETAINED_MARKER + "=") for arg in args[0]):
                send = child.stdin.write

                def hold(command):
                    held.append(lambda: send(command))
                    return len(command)

                child.stdin.write = hold
            return child

        return held, patch("house.mailbox_jobs.subprocess.Popen", side_effect=spawn)

    def test_fixed_client_reuses_verified_history_and_keeps_fresh_authority(self):
        request = self.start("council", "--as", self.resident, "--request", "retained-first", "status")
        deadline = time.monotonic() + 12
        while request.poll() is None and time.monotonic() < deadline:
            mailbox.service(self.record, self.private, self.run)
            mailbox_jobs.tick(self.record)
            time.sleep(0.01)
        output, errors = request.communicate(timeout=2)
        self.assertEqual(request.returncode, 0, errors)
        first = mailbox_jobs.jobs(self.record)[0]["id"]
        second = self.enqueue("unchanged")
        self.assertEqual(self.collect_job(second)["result"], json.loads(output))
        self.assertEqual(self.fresh(self.enqueue("fresh-control"))["result"], json.loads(output))
        self.record.append("say", self.resident, {"text": "External append"})
        appended = self.enqueue("after-append")
        self.assertEqual(self.collect_job(appended)["result"], json.loads(output))
        unchanged = self.enqueue("after-append-again")
        self.assertTrue(self.collect_job(unchanged)["ok"])
        observations = [mailbox_jobs.worker_work(self.record, job)
                        for job in (first, second, appended, unchanged)]
        self.assertEqual(len({work["pid"] for work in observations}), 1)
        counts = [work["record_work"] for work in observations]
        self.assertGreater(counts[0]["replay_apply_attempts"], 0)
        self.assertEqual([work["replay_apply_attempts"] for work in counts[1:]], [0, 1, 0])
        self.assertTrue(all(work["ref_checks"] > 0 and work["append_apply_attempts"] == 0 for work in counts))

        self.record.append("sleep", self.resident, {"through": len(self.record.read()[1]), "note": "Fixture"})
        refused = self.collect_job(self.enqueue("retained-refusal"))
        self.assertEqual(refused, self.fresh(self.enqueue("fresh-refusal")))
        self.assertFalse(refused["ok"])
        self.assertIn("active, awake resident and fixed room", refused["error"])

    def test_concurrent_ticks_leave_a_live_foreign_read_alone(self):
        # Pause dispatch while it owns the filesystem lock, then make a
        # competing tick both during dispatch and while the child owns the job.
        job = self.enqueue("concurrent")
        foreign = Record(self.repo)
        entered, release = threading.Event(), threading.Event()
        original = mailbox_jobs.start_reader
        errors = []

        def paused(*args):
            entered.set()
            if not release.wait(5):
                raise RuntimeError("competing tick did not run")
            return original(*args)

        def owner_tick():
            try:
                mailbox_jobs.tick(self.record)
            except Exception as error:
                errors.append(error)

        held, hold = self.hold_dispatch()
        with hold, patch("house.mailbox_jobs.start_reader", side_effect=paused) as start:
            thread = threading.Thread(target=owner_tick)
            thread.start()
            try:
                self.assertTrue(entered.wait(5))
                mailbox_jobs.tick(foreign)
                self.assertEqual(mailbox_jobs.jobs(foreign)[0]["status"], "queued")
            finally:
                release.set()
                thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertFalse(errors)
            self.assertEqual(start.call_count, 1)
        with patch("house.mailbox_jobs._stop_process", side_effect=AssertionError("foreign worker interrupted")):
            started = time.monotonic()
            mailbox_jobs.tick(foreign)
            self.assertLess(time.monotonic() - started, 2)
            self.assertIsNone(mailbox_jobs.result(foreign, job))
            self.assertEqual(len(held), 1)
            held.pop()()
            self.assertTrue(self.collect_job(job, foreign)["ok"])
        self.assertEqual(mailbox_jobs.worker_work(self.record, job)["pid"],
                         self.record._mailbox_readers["reader.lock"].process.pid)

    def test_worker_death_runtime_replacement_and_shutdown(self):
        job = self.enqueue("killed")
        # Dispatch no command bytes, leaving a real child waiting on its pipe.
        _, hold = self.hold_dispatch()
        with hold:
            mailbox_jobs.tick(self.record)
        dead = self.record._mailbox_readers["reader.lock"].process
        dead.kill()
        dead.wait(timeout=5)
        self.assertIn("interrupted", self.collect_job(job)["error"])
        recovered = self.enqueue("after-death")
        self.assertTrue(self.collect_job(recovered)["ok"])
        old = self.record._mailbox_readers["reader.lock"].process
        self.assertIsNot(dead, old)

        replacement = self.private / "replacement.pyz"
        replacement.write_bytes(self.runtime.read_bytes())
        with zipfile.ZipFile(replacement, "a") as archive:
            archive.comment = b"distinct pinned runtime"
        self.record._mailbox_runtime = replacement
        switched = self.enqueue("after-runtime-change")
        self.assertTrue(self.collect_job(switched)["ok"])
        new = self.record._mailbox_readers["reader.lock"].process
        self.assertEqual(old.returncode, 0)
        self.assertIsNot(old, new)
        work = mailbox_jobs.worker_work(self.record, switched)
        self.assertEqual(work["pid"], new.pid)
        self.assertGreater(work["record_work"]["replay_apply_attempts"], 0)
        stale = self.enqueue("queued-before-bytes-change")
        with zipfile.ZipFile(replacement, "a") as archive:
            archive.comment = b"bytes changed after queueing"
        self.assertIn("before launch", self.collect_job(stale)["error"])
        updated = self.enqueue("after-bytes-change")
        self.assertTrue(self.collect_job(updated)["ok"])
        self.assertEqual(new.returncode, 0)
        updated_reader = self.record._mailbox_readers["reader.lock"].process
        self.assertIsNot(updated_reader, new)
        mailbox_jobs.recover(self.record)
        self.assertEqual(updated_reader.returncode, 0)
        self.assertFalse(self.record._mailbox_readers)
        self.assertFalse(mailbox_jobs.lock_held(self.private / "jobs" / "reader.lock"))

        active = self.enqueue("shutdown-while-running")
        _, hold = self.hold_dispatch()
        with hold:
            mailbox_jobs.tick(self.record)
        closing = self.record._mailbox_readers["reader.lock"].process
        mailbox_jobs.recover(self.record)
        self.assertIsNotNone(closing.returncode)
        self.assertIn("interrupted", mailbox_jobs.result(self.record, active)["error"])


class CouncilActionTests(MailboxCase):
    def setUp(self):
        super().setUp()
        # Separate real repository with the approved fixture house ID. This is a
        # test-only founding identity, not a live Steward approval.
        approved = Record(self.new_repo("approved"))
        with patch("house.record.uuid.uuid4", side_effect=[uuid.uuid4(), uuid.UUID(council.APPROVED_HOUSE)]):
            approved.found("Approved fixture", "Original rules")
        for actor in ("alice", "watch-keeper"):
            approved.append("arrive", actor, {"name": actor})
        approved.append("council-authorize", "alice", approval())
        approved.append("life", "watch-keeper", {"kind": "run-start", "run": self.run,
            "resident": self.resident, "agent": "codex", "model": "gpt-6.1-sol", "source_head": self.base,
            "workspace": "residents/" + self.run, "policy_revision": "fixture", "mode": "work"})
        approved.append("life", "watch-keeper", {"kind": "run-launched", "run": self.run, "pgid": os.getpid()})
        approved.append("arrive", self.resident, {"name": "Resident"})
        self.approved = approved
        self.action_room = approved.common / "house-home" / "residents" / self.run
        self.action_room.mkdir(parents=True)

    def execute(self, *args, request="action-fixture"):
        return resident_actions.execute(self.approved, self.action_room, self.resident, self.run,
            ["council", "--as", self.resident, *args], request)

    def test_proposal_is_local_snapshot_and_cannot_skip_trial_or_wake_authorization(self):
        (self.action_room / "proposal.md").write_text("Preserve useful errors.")
        proposed = self.execute("propose", "rule-one", "--title", "One", "--file", "proposal.md", "--reason", "Observed")
        (self.action_room / "proposal.md").write_text("Changed after acceptance")
        self.assertEqual(self.execute("propose", "rule-one", "--title", "One", "--file", "proposal.md",
                                     "--reason", "Observed")["sequence"], proposed["sequence"])
        self.assertEqual(self.approved.read()[0]["proposals"]["rule-one"]["text"], "Preserve useful errors.")
        with self.assertRaisesRegex(ValueError, "trial"):
            self.execute("endorse", "rule-one", "--evidence", "Not enough", request="endorse-fixture")
        with self.assertRaisesRegex(ValueError, "authorization"):
            self.execute("propose", "wake-one", "--title", "Wake", "--file", "proposal.md",
                         "--reason", "Fixture", "--mode", "wake-prompt", request="wake-fixture")
        with self.assertRaisesRegex(ValueError, "relative"):
            self.execute("propose", "escape", "--title", "Escape", "--file", "../proposal.md", "--reason", "No",
                         request="escape-fixture")
        original = self.approved.read()[0]["rule_revision"]
        # Stub only the network transport. The real journal gate still rejects.
        with patch("house.steward.sync", return_value={}):
            with self.assertRaisesRegex(ValueError, "trial"):
                self.execute("enact", "rule-one", request="enact-fixture")
        self.assertEqual(self.approved.read()[0]["rule_revision"], original)


class InspectionRetryTests(MailboxCase):
    def test_new_request_ids_follow_the_same_queued_and_running_inspection(self):
        self.arrive()
        self.record._mailbox_runtime = self.runtime
        argv = ["integrate", "old-review", "--as", self.resident, "--inspect", "--path", "note.md"]

        def submit(label):
            return self.raw([*argv, "--request", label], key=mailbox.alias_id(label))

        def reply(key):
            return json.loads((self.responses / (key + ".json")).read_text())["result"]

        original = submit("original-inspection")
        self.assertEqual(mailbox.service(self.record, self.private, self.run), 0)
        job, = mailbox_jobs.jobs(self.record)
        path = self.private / "jobs" / job["id"] / "job.json"
        job["created_at"] -= mailbox_jobs.INSPECT_REPLY_SECONDS + 1
        mailbox_jobs.write(path, job)

        queued = submit("queued-retry")
        self.assertEqual(mailbox.service(self.record, self.private, self.run), 2)
        self.assertEqual("queue-wait", reply(original)["status"])
        self.assertEqual("queue-wait", reply(queued)["status"])

        job["status"] = "running"
        mailbox_jobs.write(path, job)
        running = submit("running-retry")
        self.assertEqual(mailbox.service(self.record, self.private, self.run), 1)
        self.assertEqual("timeout", reply(running)["status"])
        self.assertEqual([job["id"]], [item["id"] for item in mailbox_jobs.jobs(self.record)])

        completed = {"status": "inspection", "diff": "original inspection result"}
        mailbox_jobs.complete(self.record, job, {"ok": True, "result": completed})
        recovered = Record(self.repo)
        recovered._mailbox_runtime = self.runtime
        submit("queued-retry")
        submit("running-retry")
        submit("new-after-completion")
        self.assertEqual(mailbox.service(recovered, self.private, self.run), 2)
        self.assertEqual(completed, reply(queued))
        self.assertEqual(completed, reply(running))
        self.assertEqual(2, len(mailbox_jobs.jobs(recovered)))

    def test_different_path_or_run_creates_a_new_inspection(self):
        self.record._mailbox_runtime = self.runtime
        argv = ["integrate", "old-review", "--as", self.resident, "--inspect", "--path", "note.md"]
        original = mailbox_jobs.enqueue(self.record, self.run, argv, "original")
        other_path = mailbox_jobs.enqueue(self.record, self.run, [*argv[:-1], "other.md"], "different-path")
        # A returning resident gets a new run ID even if its old job is still running.
        state = self.record.read_state()
        state["life"]["runs"]["new-run"] = {"resident": self.resident}
        with patch.object(self.record, "read_state", return_value=state):
            other_run = mailbox_jobs.enqueue(self.record, "new-run", argv, "different-run")
        self.assertEqual(3, len({original, other_path, other_run}))
        self.assertEqual(3, len(mailbox_jobs.jobs(self.record)))

    def test_merge_previews_are_never_folded_together(self):
        self.record._mailbox_runtime = self.runtime
        argv = ["integrate", "old-review", "--as", self.resident, "--inspect", "--preview"]
        first = mailbox_jobs.enqueue(self.record, self.run, argv, "first-preview")
        second = mailbox_jobs.enqueue(self.record, self.run, argv, "second-preview")
        self.assertNotEqual(first, second)
        self.assertEqual(2, len(mailbox_jobs.jobs(self.record)))

    def test_mid_tick_starts_journal_reads_and_holds_room_writers(self):
        self.arrive()
        self.record._mailbox_runtime = self.runtime
        lens_job = mailbox_jobs.enqueue(self.record, self.run, ["lens", "--task", "example"], "mid-lens")
        receipt_job = mailbox_jobs.enqueue(self.record, self.run, ["receipt", "req-1"], "mid-receipt")
        inspect_job = mailbox_jobs.enqueue(
            self.record, self.run, ["integrate", "old-review", "--as", self.resident, "--inspect"], "mid-inspect")
        view_job = mailbox_jobs.enqueue(
            self.record, self.run, ["view", "--as", self.resident, "page.html"], "mid-view")
        site_job = mailbox_jobs.enqueue(
            self.record, self.run, ["read-site", "--as", self.resident, "index.html"], "mid-site")
        worker_job = mailbox_jobs.enqueue(
            self.record, self.run, ["council", "--as", self.resident, "status"], "mid-worker")
        reedbank_job = mailbox_jobs.enqueue(
            self.record, self.run, ["reedbank", "--as", self.resident, "status"], "mid-reedbank")
        with patch.object(mailbox_jobs, "start", return_value=True) as start:
            mailbox_jobs.tick(self.record, inspection_runs={self.run})
        launched = [call.args[1]["id"] for call in start.call_args_list]
        self.assertEqual([lens_job, receipt_job, inspect_job], launched)
        for held in (view_job, site_job, worker_job, reedbank_job):
            self.assertEqual("queued", mailbox_jobs.read(self.private / "jobs" / held / "job.json")["status"])

    def test_mid_tick_journal_read_does_not_preempt_assigned_review_inspection(self):
        self.arrive()
        self.record._mailbox_runtime = self.runtime
        lens_job = mailbox_jobs.enqueue(self.record, self.run, ["lens", "--task", "example"], "prio-lens")
        review_job = mailbox_jobs.enqueue(
            self.record, self.run, ["integrate", "assigned-run", "--as", self.resident, "--inspect"], "prio-review")
        state, head = mailbox.state_snapshot(self.record)
        state = {
            **state,
            "life": {
                **state["life"],
                "runs": {
                    **state["life"]["runs"],
                    self.run: {
                        **state["life"]["runs"][self.run],
                        "review": {"target": "assigned-run", "deadline": time.time() + 3600},
                    },
                },
            },
        }
        with patch.object(mailbox, "state_snapshot", return_value=(state, head)), \
             patch.object(mailbox_jobs, "lane_slots", return_value=1), \
             patch.object(mailbox_jobs, "start", return_value=True) as start:
            mailbox_jobs.tick(self.record, inspection_runs={self.run})
        launched = [call.args[1]["id"] for call in start.call_args_list]
        self.assertEqual([review_job], launched)
        self.assertEqual("queued", mailbox_jobs.read(self.private / "jobs" / lens_job / "job.json")["status"])

    def test_mid_tick_applies_queue_bound_to_journal_reads_without_expiring_room_writers(self):
        self.arrive()
        self.record._mailbox_runtime = self.runtime
        stale_lens = mailbox_jobs.enqueue(self.record, self.run, ["lens", "--task", "example"], "stale-lens")
        stale_site = mailbox_jobs.enqueue(
            self.record, self.run, ["read-site", "--as", self.resident, "index.html"], "stale-site")
        for job_id in (stale_lens, stale_site):
            path = self.private / "jobs" / job_id / "job.json"
            item = mailbox_jobs.read(path)
            item["created_at"] -= mailbox_jobs.INSPECT_QUEUE_BOUND + 5
            mailbox_jobs.write(path, item)
        with patch.object(mailbox_jobs, "start", return_value=True) as start:
            mailbox_jobs.tick(self.record, inspection_runs={self.run})
        start.assert_not_called()
        lens_result = mailbox_jobs.result(self.record, stale_lens)
        self.assertIsNotNone(lens_result)
        self.assertFalse(lens_result["ok"])
        self.assertEqual("queue-wait", lens_result["status"])
        self.assertEqual("queued", mailbox_jobs.read(self.private / "jobs" / stale_site / "job.json")["status"])

    def check_completed_retry(self, *, overlap):
        self.arrive()
        self.record._mailbox_runtime = self.runtime
        argv = ["integrate", "old-review", "--inspect", "--as", self.resident,
                "--request", "inspect-once"]
        key = self.raw(argv, key=mailbox.alias_id("inspect-once"))
        envelope = self.requests / (key + ".json")
        original_inode = envelope.stat().st_ino
        self.assertEqual(mailbox.service(self.record, self.private, self.run), 0)
        job, = mailbox_jobs.jobs(self.record)
        job["created_at"] -= mailbox_jobs.INSPECT_REPLY_SECONDS + 1
        mailbox_jobs.write(self.private / "jobs" / job["id"] / "job.json", job)

        write_json = mailbox.write_json

        def stop_before_unlink(fd, name, value, limit):
            write_json(fd, name, value, limit)
            if limit == mailbox.MAX_RESPONSE:
                raise OSError("fixture paused after writing the provisional reply")

        if overlap:
            with patch.object(mailbox, "write_json", side_effect=stop_before_unlink):
                self.assertEqual(mailbox.service(self.record, self.private, self.run), 0)
            self.assertEqual(envelope.stat().st_ino, original_inode)
            different = [argv[0], "another-review", *argv[2:]]
            with self.assertRaisesRegex(ValueError, "request id reused with different content"):
                mailbox.submit(self.workspace, self.resident, different)
        else:
            self.assertEqual(mailbox.service(self.record, self.private, self.run), 1)
            self.assertFalse(envelope.exists())
        reply = json.loads((self.responses / envelope.name).read_text())
        self.assertEqual(reply["result"]["status"], "queue-wait")

        completed = {"status": "inspection", "diff": "original inspection result"}
        if not overlap:
            mailbox_jobs.complete(self.record, job, {"ok": True, "result": completed})
        elapsed = 0
        delivered = 0

        def poll(_):
            nonlocal elapsed, delivered
            if overlap and elapsed == 0:
                # Retry saw both files. Retire the original envelope before
                # the client polls again, just as service does after its write.
                self.assertEqual(envelope.stat().st_ino, original_inode)
                envelope.unlink()
                mailbox_jobs.complete(self.record, job, {"ok": True, "result": completed})
            elapsed += 600  # Bound a failed action to three polls without real sleeping.
            delivered += mailbox.service(self.record, self.private, self.run)

        clock = Mock(wraps=time)
        clock.monotonic.side_effect = lambda: elapsed
        clock.sleep.side_effect = poll
        try:
            with patch.object(mailbox, "time", clock):
                result = mailbox.submit(self.workspace, self.resident, argv)
        finally:
            self.assertEqual([item["id"] for item in mailbox_jobs.jobs(self.record)], [job["id"]])
        self.assertEqual(result, completed)
        self.assertEqual(delivered, 1)
        self.assertFalse(envelope.exists())

    def test_exact_retry_recovers_the_completed_inspection_from_one_job(self):
        self.check_completed_retry(overlap=False)

    def test_exact_retry_survives_unlink_of_the_original_inspection_request(self):
        self.check_completed_retry(overlap=True)


class InspectionPagingJobTests(MailboxCase):
    def setUp(self):
        super().setUp()
        self.arrive()
        self.record._mailbox_runtime = self.runtime
        self.author = "paging-author"
        self.record.append("life", "watch-keeper", {"kind": "run-start", "run": self.author,
            "resident": "author", "agent": "codex", "model": "gpt-6.1-sol",
            "source_head": self.base, "workspace": "residents/" + self.author,
            "policy_revision": "fixture", "mode": "work"})
        self.record.append("arrive", "author", {"name": "Author"})
        from house.home_work import contribution, git, room
        author_room = room(self.record, self.private, self.author, self.base)
        self.large_text = ("0123456789abcdef\n" * 5000) + "MAILBOX TAIL LINE\n"
        (author_room / "big.txt").write_text(self.large_text, encoding="utf-8")
        contribution(author_room, self.base, self.private / self.author / "contribution.json",
                     journal_artifacts={})
        self.record.append("life", "watch-keeper", {"kind": "run-finish", "run": self.author,
            "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})

    def test_stale_queued_inspection_answers_queue_wait(self):
        argv = ["integrate", self.author, "--as", self.resident, "--inspect"]
        job = mailbox_jobs.enqueue(self.record, self.run, argv, "stale-inspect")
        path = self.private / "jobs" / job / "job.json"
        item = json.loads(path.read_text())
        item["created_at"] = time.time() - mailbox_jobs.INSPECT_QUEUE_BOUND - 60
        mailbox_jobs.write(path, item)
        mailbox_jobs.tick(self.record)
        result = mailbox_jobs.result(self.record, job)
        self.assertIsNotNone(result)
        self.assertFalse(result["ok"])
        self.assertEqual("queue-wait", result["status"])
        self.assertTrue(result["retryable"])
        self.assertGreater(result["waited_seconds"], mailbox_jobs.INSPECT_QUEUE_BOUND)

    def test_fresh_queued_inspection_still_launches(self):
        argv = ["integrate", self.author, "--as", self.resident, "--inspect"]
        job = mailbox_jobs.enqueue(self.record, self.run, argv, "fresh-inspect")
        mailbox_jobs.tick(self.record)
        self.assertIsNone(mailbox_jobs.result(self.record, job))
        with patch("house.mailbox_jobs.group_members", return_value=[]), \
                patch("house.mailbox_jobs.group_stopped", return_value=True):
            child = self.record._mailbox_processes[job]
            self.assertEqual(child.wait(timeout=10), 0)
            mailbox_jobs.tick(self.record)
        self.assertTrue(mailbox_jobs.result(self.record, job)["ok"])

    def test_paged_inspection_routes_to_inspection_lane_and_reconstructs_via_worker(self):
        base = ["integrate", self.author, "--as", self.resident]
        for extra in (["--inspect", "--diff-after", "0"],
                      ["--inspect", "--path", "big.txt", "--content-after", "0"]):
            self.assertEqual(mailbox_jobs.lane(self.record, {
                "argv": base + extra, "run": self.run, "resident": self.resident, "lane": "worker"}),
                "inspection")
        for extra in (["--diff-after", "0"], ["--path", "big.txt", "--content-after", "0"]):
            self.assertEqual(mailbox_jobs.lane(self.record, {
                "argv": base + extra, "run": self.run, "resident": self.resident, "lane": "inspection"}),
                "worker")

        # Execute real resident_actions through the inspection lane and reconstruct big.txt.
        chunks = []
        cursor = 0
        while True:
            argv = base + ["--inspect", "--path", "big.txt", "--content-after", str(cursor)]
            job = mailbox_jobs.enqueue(self.record, self.run, argv, f"page-{cursor}")
            with patch("house.mailbox_jobs.group_members", return_value=[]), \
                    patch("house.mailbox_jobs.group_stopped", return_value=True):
                mailbox_jobs.tick(self.record)
                child = self.record._mailbox_processes[job]
                child.wait(timeout=10)
                mailbox_jobs.tick(self.record)
            result = mailbox_jobs.result(self.record, job)
            self.assertTrue(result["ok"], result)
            payload = result["result"]
            chunks.append(payload["content"])
            if not payload["content_has_more"]:
                break
            cursor = payload["content_through"]
        self.assertEqual("".join(chunks), self.large_text)
        self.assertIn("MAILBOX TAIL LINE\n", chunks[-1])

        # Malformed cursor and missing --inspect / --path fail closed in resident_actions.
        for bad in (["--inspect", "--path", "big.txt", "--content-after", "-1"],
                    ["--inspect", "--content-after", "0"],
                    ["--diff-after", "0"]):
            with self.assertRaises(ValueError):
                resident_actions.execute(self.record, self.workspace, self.resident, self.run,
                                         base + bad, "bad-req")

    def test_failed_acceptance_details_reach_mailbox_review_and_inspection(self):
        from house.integrate import inspect_contribution

        acceptance = ("ERROR: test_gate (tests.test_gate.Gate.test_gate)\n"
                      "----------------------------------------------------------------------\n"
                      "Traceback (most recent call last):\n  File \"test_gate.py\", line 5\n"
                      "KeyError: 'fixture'\n\n"
                      "----------------------------------------------------------------------\n"
                      + "private passing output\n" * 500 + "FAILED (errors=1)\n")
        # Run the real mailbox worker and integration code with a pinned fixture
        # for candidate test output, independent of host sandbox availability.
        runtime = self.private / "failed-tests-fixture.pyz"
        with zipfile.ZipFile(runtime, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for file in (SOURCE / "house").glob("*.py"):
                content = file.read_bytes()
                if file.name == "test_sandbox.py":
                    content += ("\ndef run(command, *, cwd, stdout, timeout, terminals):\n"
                                f"    stdout.write({acceptance!r})\n"
                                "    return subprocess.CompletedProcess(command, 1)\n").encode()
                archive.writestr("house/" + file.name, content)
        self.record._mailbox_runtime = runtime
        base = ["integrate", self.author, "--as", self.resident]

        def call(*options):
            key = self.raw(base + list(options))
            with patch("house.mailbox_jobs.group_members", return_value=[]), \
                    patch("house.mailbox_jobs.group_stopped", return_value=True):
                mailbox.service(self.record, self.private, self.run)
                mailbox_jobs.tick(self.record)
                child, = self.record._mailbox_processes.values()
                self.assertEqual(child.wait(timeout=10), 0)
                mailbox_jobs.tick(self.record)
                mailbox.service(self.record, self.private, self.run)
            response = json.loads((self.responses / (key + ".json")).read_text())
            self.assertTrue(response["ok"], response)
            return response["result"]

        reviewed = call("--publish")
        self.assertEqual(reviewed["status"], "tests-failed")
        details = {"source": "untrusted candidate output", "summary": "FAILED (errors=1)",
                   "failures": [{"kind": "ERROR", "test": "test_gate (tests.test_gate.Gate.test_gate)",
                                 "error": "KeyError: 'fixture'"}]}
        self.assertEqual({key: reviewed["diagnostics"][key] for key in details}, details)
        self.assertNotIn("test_gate", reviewed["diagnostics"]["tail"])
        self.assertEqual(call("--inspect")["outcome"]["diagnostics"], details)
        self.record.append("wake", "author", {})
        own = inspect_contribution(self.record, self.author, "author")
        self.assertEqual(own["status"], "decided")
        self.assertEqual(own["outcome"]["diagnostics"], details)
        self.assertNotIn("diagnostics", inspect_contribution(self.record, self.author, "unknown")["outcome"])

        path = self.private / self.author / "integration.json"
        legacy = json.loads(path.read_text())
        log = self.private / legacy["diagnostics"]["log_file"]
        for key in ("failures", "summary"):
            del legacy["diagnostics"][key]
        path.write_text(json.dumps(legacy))
        original = path.read_bytes()
        before = self.record.read()[2]
        self.assertEqual(call()["diagnostics"], reviewed["diagnostics"])
        self.assertEqual(call("--inspect")["outcome"]["diagnostics"], details)
        log.write_text(acceptance.replace("fixture", "modified"))
        for options in ((), ("--inspect",)):
            reply = call(*options)
            diagnostics = reply.get("outcome", reply)["diagnostics"]
            self.assertEqual(diagnostics["reason"], "retained test log sha256 mismatch")
            self.assertNotIn("failures", diagnostics)
        log.unlink()
        missing = call("--inspect")["outcome"]["diagnostics"]
        self.assertEqual(missing["reason"], "retained test log is unavailable")
        self.assertNotIn("tail", missing)
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(self.record.read()[2], before)


class CheckpointLaneTests(MailboxCase):
    def setUp(self):
        super().setUp()
        self.record.append("arrive", self.resident, {"name": "Checkpoint fixture"})
        self.record._mailbox_runtime = self.runtime

    def enqueue(self, request, argv):
        job = mailbox_jobs.enqueue(self.record, self.run, argv, request)
        return self.private / "jobs" / job / "job.json"

    def checkpoint(self, request):
        return self.enqueue(request, ["checkpoint", "--as", self.resident,
                                      "--task", "checkpoint-work", "--token", "checkpoint-token"])

    def test_checkpoint_starts_while_publish_holds_worker_slot(self):
        publish = self.enqueue("publish", ["integrate", self.run, "--as", self.resident, "--publish"])
        item = mailbox_jobs.read(publish)
        item.update(status="running", started_at=time.time(), slot="worker.lock")
        mailbox_jobs.write(publish, item)
        first = self.checkpoint("first-checkpoint")
        second = self.checkpoint("second-checkpoint")
        lock_path = self.private / "jobs" / "worker.lock"
        launch = mailbox_jobs.launch

        def launch_fixture(*args):
            with patch.object(mailbox_jobs.subprocess, "Popen", return_value=Mock(pid=123)):
                return launch(*args)

        with lock_path.open("a+b") as lock, \
             patch.object(mailbox_jobs, "launch", side_effect=launch_fixture) as spawn:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            mailbox_jobs.tick(self.record)
        spawn.assert_called_once()
        self.assertEqual("running", mailbox_jobs.read(publish)["status"])
        started = mailbox_jobs.read(first)
        self.assertEqual("running", started["status"])
        self.assertEqual("checkpoint.lock", started["slot"])
        self.assertEqual("queued", mailbox_jobs.read(second)["status"])

    def test_two_rejections_start_while_publish_holds_worker_slot(self):
        publish = self.enqueue("publish", ["integrate", self.run, "--as", self.resident, "--publish"])
        item = mailbox_jobs.read(publish)
        item.update(status="running", started_at=time.time(), slot="worker.lock")
        mailbox_jobs.write(publish, item)
        rejects = [self.enqueue(f"reject-{index}",
                   ["integrate", f"contribution-{index}", "--as", self.resident, "--reject", "No."])
                   for index in range(3)]
        item = mailbox_jobs.read(rejects[0])
        item.update(status="running", started_at=time.time(), slot="worker-1.lock")
        mailbox_jobs.write(rejects[0], item)
        jobs_dir = self.private / "jobs"

        with (jobs_dir / "worker.lock").open("a+b") as worker_lock, \
             (jobs_dir / "worker-1.lock").open("a+b") as overflow_lock, \
             patch.object(mailbox_jobs.subprocess, "Popen", return_value=Mock(pid=123)) as spawn:
            fcntl.flock(worker_lock.fileno(), fcntl.LOCK_EX)
            fcntl.flock(overflow_lock.fileno(), fcntl.LOCK_EX)
            mailbox_jobs.tick(self.record)

        spawn.assert_called_once()
        self.assertEqual(mailbox_jobs.read(publish)["status"], "running")
        jobs = [mailbox_jobs.read(path) for path in rejects]
        self.assertCountEqual([job["status"] for job in jobs], ["running", "running", "queued"])
        self.assertEqual({job["slot"] for job in jobs if job["status"] == "running"},
                         {"worker-1.lock", "worker-2.lock"})

    def test_same_contribution_rejection_waits_for_running_one(self):
        first = self.enqueue("reject-a", ["integrate", "contribution-a", "--as", self.resident, "--reject", "No."])
        item = mailbox_jobs.read(first)
        item.update(status="running", started_at=time.time(), slot="worker.lock")
        mailbox_jobs.write(first, item)
        same = self.enqueue("reject-b", ["integrate", "contribution-a", "--as", self.resident, "--reject", "No."])
        other = self.enqueue("reject-c", ["integrate", "contribution-b", "--as", self.resident, "--reject", "No."])
        lock_path = self.private / "jobs" / "worker.lock"

        with lock_path.open("a+b") as lock, \
             patch.object(mailbox_jobs.subprocess, "Popen", return_value=Mock(pid=123)) as spawn:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            mailbox_jobs.tick(self.record)

        spawn.assert_called_once()
        self.assertEqual(mailbox_jobs.read(first)["status"], "running")
        self.assertEqual(mailbox_jobs.read(same)["status"], "queued")
        started = mailbox_jobs.read(other)
        self.assertEqual("running", started["status"])
        self.assertEqual("worker-1.lock", started["slot"])

    def test_checkpoint_blocks_sleep_and_legacy_install_drain(self):
        path = self.checkpoint("checkpoint-only")
        item = mailbox_jobs.read(path)
        state, _, head = self.record.read()
        for status in ("queued", "running"):
            with self.subTest(status=status):
                item["status"] = status
                mailbox_jobs.write(path, item)
                key = self.raw(["sleep", "--as", self.resident, "--through", str(state["sequence"]),
                                "--note", "After checkpoint", "--request", "sleep-" + status])
                with patch("house.providers.housekeeping_changed", return_value=True):
                    mailbox.service(self.record, self.private, self.run)
                reply = mailbox_jobs.read(self.responses / (key + ".json"))
                self.assertFalse(reply["ok"], reply)
                self.assertIn("checkpoint request is still " + status, reply["error"])
                self.assertEqual(head, self.record.read()[2])
                # With no active rooms, the job alone determines the legacy drain.
                with patch.object(self.record, "read", return_value=({"life": {"runs": {}}}, [], head)):
                    self.assertFalse(renovation.drained(self.record, self.private))
                # A live install preserves the queue across restart and waits for running workers.
                self.assertEqual(status == "queued", renovation.workers_idle(self.record))
        mailbox_jobs.complete(self.record, item, {"ok": True, "result": {}})
        with patch.object(self.record, "read", return_value=({"life": {"runs": {}}}, [], head)):
            self.assertTrue(renovation.drained(self.record, self.private))
        self.assertTrue(renovation.workers_idle(self.record))


class ArchivedWorkerEvidenceTests(MailboxCase):
    """Archived completed-worker evidence without host process inspection.

    These tests never call ``tick``/``recover``/``interrupt`` and never need
    ``ps``, so they run under the native sandbox where ``ps`` is denied.
    """

    def setUp(self):
        super().setUp()
        self.record.append("arrive", self.resident, {"name": "Archive fixture"})
        self.record._mailbox_runtime = self.runtime
        self.job = mailbox_jobs.enqueue(self.record, self.run,
            ["council", "--as", self.resident, "status"], "archive-fixture-job")
        self.path = self.private / "jobs" / self.job
        self.item = mailbox_jobs.read(self.path / "job.json")
        self.item.update(status="running", pgid=os.getpid(), started_at=time.time())
        mailbox_jobs.write(self.path / "job.json", self.item)

    def invoke(self):
        reader, writer = os.pipe()
        os.write(writer, b"go")
        os.close(writer)
        try:
            with patch.dict(os.environ):
                return mailbox_jobs.main(["--repo", str(self.repo), "--job", self.job,
                                          "--gate", str(reader)])
        finally:
            try:
                os.close(reader)
            except OSError:
                pass

    def complete(self):
        self.assertEqual(0, self.invoke())
        response = mailbox_jobs.read(self.path / "result.json")
        mailbox_jobs.complete(self.record, self.item, response)
        return mailbox_jobs.read(self.path / "record-work.json")

    def test_archived_evidence_is_readable_without_host_ps(self):
        work = self.complete()
        self.assertTrue(work["runtime_verified"])
        self.assertTrue(work["action_ok"])
        # Even if the host process table is denied, reading completed evidence works.
        with patch("house.mailbox_jobs.group_members",
                   side_effect=PermissionError("ps denied")):
            self.assertEqual(work, mailbox_jobs.worker_work(self.record, self.job))
            self.assertEqual(work, mailbox_jobs.worker_work(
                self.record, self.job, run=self.run,
                runtime_sha256=self.item["runtime_sha256"]))

    def test_archived_evidence_validates_run_job_runtime_identities(self):
        work = self.complete()
        # Exact counters are preserved against caller mutation of a prior read.
        first = mailbox_jobs.worker_work(self.record, self.job)
        self.assertEqual(work["record_work"], first["record_work"])
        first["record_work"]["read_calls"] = 999999
        self.assertEqual(work["record_work"],
            mailbox_jobs.worker_work(self.record, self.job)["record_work"])
        # Wrong expected run/runtime are refused, not guessed.
        self.assertIsNone(mailbox_jobs.worker_work(
            self.record, self.job, run="0" * 32))
        self.assertIsNone(mailbox_jobs.worker_work(
            self.record, self.job, runtime_sha256="a" * 64))
        # Tampered stored identities are refused. Run tampering is caught
        # only when the caller checks the expected run, since the job hash
        # binds the requestid, not the run field itself.
        tampered = dict(self.item, run="0" * 32)
        mailbox_jobs.write(self.path / "job.json", tampered)
        self.assertIsNone(mailbox_jobs.worker_work(
            self.record, self.job, run=self.run))
        tampered = dict(self.item, requestid="mailbox-x-y")
        mailbox_jobs.write(self.path / "job.json", tampered)
        self.assertIsNone(mailbox_jobs.worker_work(self.record, self.job))
        tampered = dict(self.item, runtime_sha256="a" * 64)
        mailbox_jobs.write(self.path / "job.json", tampered)
        self.assertIsNone(mailbox_jobs.worker_work(self.record, self.job))
        mailbox_jobs.write(self.path / "job.json", self.item)
        self.assertEqual(work, mailbox_jobs.worker_work(self.record, self.job))

    def test_active_malformed_and_oversized_evidence_is_refused(self):
        # Active worker: before completion the evidence reader must refuse.
        self.assertEqual(0, self.invoke())
        self.assertIsNone(mailbox_jobs.worker_work(self.record, self.job))
        response = mailbox_jobs.read(self.path / "result.json")
        mailbox_jobs.complete(self.record, self.item, response)
        self.assertIsNotNone(mailbox_jobs.worker_work(self.record, self.job))
        # Malformed counters and oversized diagnostics stay unavailable.
        work = mailbox_jobs.worker_work(self.record, self.job)
        mailbox_jobs.write(self.path / "record-work.json",
            dict(work, record_work=None))
        self.assertIsNone(mailbox_jobs.worker_work(self.record, self.job))
        (self.path / "record-work.json").write_text(" " * 4097)
        self.assertIsNone(mailbox_jobs.worker_work(self.record, self.job))

