"""Real bounded inspection workers alongside the serialized action worker."""
import fcntl
import shutil
import time
import zipfile
from unittest.mock import patch

from house import mailbox, mailbox_jobs, providers
from house.home_work import contribution, room
from house.integrate import inspect_contribution, workspace_path
from house.record import Record
from tests.support import SOURCE
from tests.test_mailbox import MailboxCase


class InspectionJobTests(MailboxCase):
    def setUp(self):
        super().setUp()
        self.arrive()
        self.record._mailbox_runtime = self.runtime
        # ps is unavailable in resident/candidate sandboxes. Model only process
        # enumeration with our exact owned Popen handles; Git, workers, signals,
        # durable receipts and inherited kernel locks remain real. This does not
        # witness host-wide process identification or descendant recovery.
        for name, replacement in (("group_members", self.members), ("group_stopped", self.stopped)):
            observation = patch("house.mailbox_jobs." + name, side_effect=replacement)
            observation.start()
            self.addCleanup(observation.stop)
        self.addCleanup(lambda: mailbox_jobs.stop(self.record, self.run))
        self.author = "inspection-author"
        self.record.append("life", "watch-keeper", {"kind": "run-start", "run": self.author,
            "resident": "author", "agent": "codex", "model": "gpt-6.1-sol",
            "source_head": self.base, "workspace": "residents/" + self.author,
            "policy_revision": "fixture", "mode": "work"})
        self.record.append("arrive", "author", {"name": "Author"})
        author_room = room(self.record, self.private, self.author, self.base)
        (author_room / "note.md").write_text("Committed inspection bytes.\n")
        contribution(author_room, self.base, self.private / self.author / "contribution.json",
                     journal_artifacts={})
        self.record.append("life", "watch-keeper", {"kind": "run-finish", "run": self.author,
            "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})

    def members(self, pgid):
        for job, child in getattr(self.record, "_mailbox_processes", {}).items():
            if child.pid == pgid:
                return [job] if child.poll() is None else []
        raise AssertionError("fixture queried a group it does not own")

    def stopped(self, pgid):
        for child in getattr(self.record, "_mailbox_processes", {}).values():
            if child.pid == pgid:
                child.wait(timeout=30)
                return True
        raise AssertionError("fixture queried a group it does not own")

    def enqueue(self, name, *mode):
        return mailbox_jobs.enqueue(self.record, self.run,
            ["integrate", self.author, "--as", self.resident, *mode], name)

    def wait_result(self, job):
        deadline = time.monotonic() + 60
        while mailbox_jobs.result(self.record, job) is None and time.monotonic() < deadline:
            mailbox_jobs.tick(self.record)
            time.sleep(.02)
        result = mailbox_jobs.result(self.record, job)
        self.assertIsNotNone(result, "worker did not finish within fixture deadline")
        return result

    def metadata(self, job):
        return mailbox_jobs.read(self.private / "jobs" / job / "job.json")

    def paused_runtime(self, *, mutation=False):
        runtime = self.private / "paused-inspection.pyz"
        with zipfile.ZipFile(runtime, "w") as archive:
            for file in (SOURCE / "house").glob("*.py"):
                content = file.read_bytes()
                if file.name == "resident_actions.py":
                    content += b'''
_original_execute = execute
def execute(record, workspace, resident, run, argv, requestid):
 from house import integrate
 import time
 original_source = integrate.source
 def source(*args, **kwargs):
  value = original_source(*args, **kwargs)
  if not kwargs.get("admitted"): (workspace / "source-admitted").touch()
  if kwargs.get("admitted") and HOLD_MUTATION:
   (workspace / "mutation-entered").touch()
   deadline = time.monotonic() + 90
   while not (workspace / "proceed").exists() and time.monotonic() < deadline: time.sleep(.02)
  return value
 integrate.source = source
 original = integrate.inspect_contribution
 def pause(*args, **kwargs):
  if not HOLD_MUTATION:
   (workspace / "inspection-entered").touch()
   deadline = time.monotonic() + 90
   while not (workspace / "proceed").exists() and time.monotonic() < deadline: time.sleep(.02)
  return original(*args, **kwargs)
 integrate.inspect_contribution = pause
 return _original_execute(record, workspace, resident, run, argv, requestid)
'''.replace(b'HOLD_MUTATION', str(mutation).encode())
                archive.writestr("house/" + file.name, content)
        self.record._mailbox_runtime = runtime

    def wait_entered(self, marker="inspection-entered"):
        deadline = time.monotonic() + 60
        while not (self.workspace / marker).exists() and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertTrue((self.workspace / marker).exists())

    def test_exact_inspection_finishes_while_mutation_holds_lock_and_mutations_serialize(self):
        self.paused_runtime(mutation=True)
        writer = self.enqueue("writer", "--reject", "Fixture rejection")
        mailbox_jobs.tick(self.record)
        self.wait_entered("mutation-entered")  # Real integrator holds integration.lock.
        child = self.record._mailbox_processes[writer]
        second_writer = self.enqueue("second-writer", "--reject", "Fixture rejection")
        inspection = self.enqueue("inspection", "--inspect", "--path", "note.md")
        result = self.wait_result(inspection)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["result"]["content"], "Committed inspection bytes.\n")
        self.assertIsNone(child.poll())
        self.assertEqual(self.metadata(writer)["status"], "running")
        self.assertEqual(self.metadata(second_writer)["status"], "queued")
        self.assertFalse((self.private / self.author / "integration.json").exists())
        (self.workspace / "proceed").touch()
        self.assertEqual(self.wait_result(writer)["result"]["status"], "rejected")
        self.assertEqual(self.wait_result(second_writer)["result"]["status"], "rejected")

    def test_three_inspections_run_at_once_each_under_its_own_inherited_lock(self):
        self.assert_inspection_slots(3)

    def test_review_queue_migration_runs_six_inspections_at_once(self):
        read_state = self.record.read_state

        def migrated():
            state = read_state()
            state.setdefault("maintenance", {}).setdefault("migrations", {})[providers.REVIEW_QUEUE] = {}
            return state

        with patch.object(self.record, "read_state", side_effect=migrated):
            self.assert_inspection_slots(6)

    def test_lighter_load_upgrade_keeps_three_inspections_and_lets_earlier_ones_finish(self):
        queue = {"maintenance": {"migrations": {providers.REVIEW_QUEUE: {}}}}
        lighter = {"maintenance": {"migrations": {providers.REVIEW_QUEUE: {}, providers.REVIEW_LOAD: {}}}}
        self.assertEqual(6, mailbox_jobs.lane_slots("inspection", queue))
        self.assertEqual(3, mailbox_jobs.lane_slots("inspection", lighter))
        self.assertEqual(1, mailbox_jobs.lane_slots("worker", lighter))

    def test_live_review_inspection_gets_a_slot_behind_aged_work(self):
        other = [mailbox_jobs.enqueue(self.record, self.run, ["lens", "--task", f"task-{n}"], f"lens-{n}")
                 for n in range(3)]
        assigned = self.enqueue("assigned", "--inspect", "--path", "note.md")
        now = time.time()
        for job, age in zip([*other, assigned], [mailbox_jobs.INSPECT_REPLY_SECONDS, 3, 2, 1]):
            metadata = self.metadata(job)
            metadata["created_at"] = now - age
            mailbox_jobs.write(self.private / "jobs" / job / "job.json", metadata)

        state = self.record.read_state()
        run = state["life"]["runs"][self.run]

        def dispatch():
            with (patch.object(mailbox_jobs.mailbox, "state_snapshot", return_value=(state, None)),
                  patch.object(mailbox_jobs.time, "time", return_value=now),
                  patch.object(mailbox_jobs, "start", return_value=True) as started):
                mailbox_jobs.tick(self.record)
            return [call.args[1]["id"] for call in started.call_args_list]

        self.assertEqual(other, dispatch())
        run["review"] = {"target": self.author, "deadline": now + 3600}
        self.assertEqual([other[0], assigned, other[1]], dispatch())
        run["review"]["target"] = "a-different-contribution"
        self.assertEqual(other, dispatch())
        run["review"].update(target=self.author, deadline=now)
        self.assertEqual(other, dispatch())

    def assert_inspection_slots(self, count):
        self.paused_runtime()
        looks = [self.enqueue(f"inspection-{n}", "--inspect", "--diff-after", str(n))
                 for n in range(count + 1)]
        mailbox_jobs.tick(self.record)
        self.wait_entered()
        mailbox_jobs.tick(self.record)
        self.assertEqual(["running"] * count + ["queued"], [self.metadata(job)["status"] for job in looks])
        for slot in range(count):
            name = "inspection" if slot == 0 else f"inspection-{slot}"
            with (self.private / "jobs" / (name + ".lock")).open("a+b") as lock:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        (self.workspace / "proceed").touch()
        for job in looks:
            self.assertTrue(self.wait_result(job)["ok"])

    def test_queued_reply_reports_last_dispatch_obstacle(self):
        argv = ["integrate", self.author, "--as", self.resident, "--inspect"]
        key = self.raw(argv)
        mailbox.service(self.record, self.private, self.run)
        job = mailbox_jobs.jobs(self.record)[0]["id"]
        now = time.time()
        wait_seconds = mailbox_jobs.INSPECT_REPLY_SECONDS + 10
        metadata = self.metadata(job)
        metadata["created_at"] = now - wait_seconds
        mailbox_jobs.write(self.private / "jobs" / job / "job.json", metadata)

        def assert_reason(reason):
            reply = mailbox_jobs.result(self.record, job)["result"]
            self.assertEqual(reply["status"], "queue-wait")
            self.assertEqual(reply["dispatch_reason"], reason)
            self.assertEqual(reply["wait_seconds"], wait_seconds)
            self.assertEqual(reply["jobs_ahead"], 0)

        with patch.object(mailbox_jobs.time, "time", return_value=now):
            assert_reason("no-observation")
            for slots in (mailbox_jobs.LEGACY_INSPECTION_SLOTS, mailbox_jobs.SLOTS["inspection"]):
                with self.subTest(slots=slots), patch.object(
                    mailbox_jobs, "_running_lanes", return_value=([], {"inspection": slots})
                ), patch.object(mailbox_jobs, "start") as start:
                    mailbox_jobs.tick(self.record)
                    start.assert_not_called()
                    assert_reason("lane-full")

            with patch.object(mailbox_jobs, "start", return_value=False) as start:
                mailbox_jobs.tick(self.record)
                start.assert_called_once()
            assert_reason("worker-unavailable")
            mailbox_jobs.tick(self.record, launch_new=False)
            assert_reason("worker-unavailable")
            self.assertEqual(mailbox.service(self.record, self.private, self.run), 1)

        reply = mailbox_jobs.read(self.responses / (key + ".json"))["result"]
        self.assertEqual(reply["dispatch_reason"], "worker-unavailable")
        self.assertEqual(reply["wait_seconds"], wait_seconds)
        self.assertEqual(reply["jobs_ahead"], 0)

        completed = {"ok": True, "result": {"status": "inspection"}}
        mailbox_jobs.complete(self.record, self.metadata(job), completed)
        self.raw(argv, key=key)
        self.assertEqual(mailbox.service(self.record, self.private, self.run), 1)
        self.assertEqual(mailbox_jobs.read(self.responses / (key + ".json"))["result"],
                         completed["result"])

    def test_lane_reparses_entire_fixed_command_and_ignores_stored_labels(self):
        base = ["integrate", self.author, "--as", self.resident]
        for mode in (["--inspect"], ["--inspect", "--path", "note.md"]):
            item = {"argv": base + mode, "run": self.run, "resident": self.resident,
                    "lane": "worker"}
            self.assertEqual(mailbox_jobs.lane(self.record, item), "inspection")
        for argv in (base, base + ["--publish"], base + ["--reject", "No"],
                     base + ["--path", "note.md"],
                     ["council", "--as", self.resident, "status"],
                     ["runtime-refresh", "--as", self.resident, "--task", "x"],
                     ["runtime-test", "--as", self.resident, "--task", "x", "--token", "x"],
                     ["review-complete", "--as", self.resident, "--task", "x", "--token", "x"]):
            self.assertEqual(mailbox_jobs.lane(self.record, {
                "argv": argv, "run": self.run, "resident": self.resident, "lane": "inspection"}), "worker")
        self.assertEqual(mailbox_jobs.lane(self.record, {
            "argv": ["checkpoint", "--as", self.resident, "--task", "x", "--token", "x"],
            "run": self.run, "resident": self.resident, "lane": "worker"}), "checkpoint")
        for argv in (base + ["--inspect", "--publish"], base + ["--inspect", "--reject", "No"],
                     base + ["--inspect", "--repo", "/tmp"],
                     base + ["--inspect", "--artifacts-from=/tmp"],
                     base + ["--inspect", "--unknown"],
                     ["integrate", self.author, "--as", "alice", "--inspect"],
                     ["council", "--as", self.resident, "authorize"],
                     ["integrate", self.author, "--as", self.resident, "--ins"],
                     ["verify"]):
            with self.subTest(argv=argv), self.assertRaises(ValueError):
                mailbox_jobs.lane(self.record, {"argv": argv, "run": self.run,
                                               "resident": self.resident})

    def test_inspection_still_checks_source_independence_and_exact_changed_path(self):
        jobs = [self.enqueue("wrong-path", "--inspect", "--path", "source.txt")]
        jobs.append(mailbox_jobs.enqueue(self.record, self.run,
            ["integrate", self.run, "--as", self.resident, "--inspect"], "active-source"))
        for job in jobs:
            result = self.wait_result(job)
            self.assertFalse(result["ok"], result)
        self.assertIn("exact changed", mailbox_jobs.result(self.record, jobs[0])["error"])
        self.assertIn("stopped resident", mailbox_jobs.result(self.record, jobs[1])["error"])
        self.assertFalse((self.private / self.author / "integration.json").exists())

    def test_stopped_requester_cancels_both_queues_but_preserves_started_jobs(self):
        self.paused_runtime()
        with (self.private / "integration.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            writer = self.enqueue("running-writer", "--reject", "Retain")
            inspection = self.enqueue("running-inspection", "--inspect")
            mailbox_jobs.tick(self.record)
            self.wait_entered()
            queued = [self.enqueue("queued-writer", "--reject", "Retain"),
                      self.enqueue("queued-inspection", "--inspect", "--path", "note.md")]
            self.wait_entered("source-admitted")
            self.record.append("life", "watch-keeper", {"kind": "run-finish", "run": self.run,
                "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})
            mailbox_jobs.stop(self.record, self.run, running=False)
            for job in queued:
                self.assertFalse(mailbox_jobs.result(self.record, job)["ok"])
            for job in (writer, inspection):
                self.assertIsNone(self.record._mailbox_processes[job].poll())
                self.assertEqual(self.metadata(job)["status"], "running")
            (self.workspace / "proceed").touch()
            # Observe the source refusal before the writer can record a decision.
            inspected = self.wait_result(inspection)
            self.assertFalse(inspected["ok"], inspected)
            self.assertIn("different, awake resident", inspected["error"])
        # The admitted writer can still finish after its requester stops.
        self.assertTrue(self.wait_result(writer)["ok"])
        stopped = self.enqueue("after-requester-exit", "--inspect")
        self.assertIn("stopped", self.wait_result(stopped)["error"])

    def test_recovery_stops_both_owned_lanes_retains_results_and_releases_locks(self):
        self.paused_runtime()
        with (self.private / "integration.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            writer = self.enqueue("recover-writer", "--reject", "Retain")
            inspection = self.enqueue("recover-inspection", "--inspect")
            mailbox_jobs.tick(self.record)
            self.wait_entered()
            fresh = Record(self.repo)
            mailbox_jobs.recover(fresh)
            for job in (writer, inspection):
                self.assertIsNotNone(self.record._mailbox_processes[job].poll())
                self.assertIn("interrupted", mailbox_jobs.result(fresh, job)["error"])
            previous = [mailbox_jobs.result(fresh, job) for job in (writer, inspection)]
            mailbox_jobs.recover(fresh)
            self.assertEqual([mailbox_jobs.result(fresh, job) for job in (writer, inspection)], previous)
        for name in ("worker", "inspection"):
            with (self.private / "jobs" / (name + ".lock")).open("a+b") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.assertFalse((self.private / self.author / "integration.json").exists())
        (self.workspace / "proceed").touch()
        following = self.enqueue("after-recovery", "--inspect")
        self.assertTrue(self.wait_result(following)["ok"])

    def test_timeout_is_per_lane_and_unknown_group_is_never_signalled(self):
        self.paused_runtime()
        with (self.private / "integration.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            writer = self.enqueue("timeout-writer", "--reject", "Retain")
            inspection = self.enqueue("timeout-inspection", "--inspect")
            mailbox_jobs.tick(self.record)
            self.wait_entered()
            item = self.metadata(inspection)
            item["started_at"] = time.time() - 1201
            mailbox_jobs.write(self.private / "jobs" / inspection / "job.json", item)
            mailbox_jobs.tick(self.record)
            self.assertIn("interrupted", mailbox_jobs.result(self.record, inspection)["error"])
            self.assertIsNone(self.record._mailbox_processes[writer].poll())
            unknown = self.metadata(writer)
            with patch("house.mailbox_jobs.group_members", return_value=["unrelated service"]), \
                    patch("house.mailbox_jobs.kill_group") as kill:
                with self.assertRaisesRegex(ValueError, "unidentified"):
                    mailbox_jobs.interrupt(self.record, unknown)
                kill.assert_not_called()
        self.assertTrue(self.wait_result(writer)["ok"])

    def test_inspection_runtime_and_durable_launch_gate_remain_enforced(self):
        job = self.enqueue("changed-runtime", "--inspect")
        original = self.runtime.read_bytes()
        self.runtime.write_bytes(b"changed pinned runtime")
        mailbox_jobs.tick(self.record)
        self.assertIn("before launch", mailbox_jobs.result(self.record, job)["error"])
        self.assertFalse(getattr(self.record, "_mailbox_processes", {}))
        self.runtime.write_bytes(original)
        job = self.enqueue("failed-gate", "--inspect")
        original_write = mailbox_jobs.write
        def refuse(path, value):
            if path.name == "job.json" and value["status"] == "running":
                raise ValueError("injected durable receipt failure")
            return original_write(path, value)
        with patch("house.mailbox_jobs.write", side_effect=refuse):
            mailbox_jobs.tick(self.record)
        self.assertIn("failed to launch", mailbox_jobs.result(self.record, job)["error"])
        self.assertFalse(mailbox_jobs.result(self.record, job)["ok"])

    def test_completed_inspection_result_survives_lost_coordinator_handles(self):
        job = self.enqueue("saved-inspection", "--inspect", "--path", "note.md")
        mailbox_jobs.tick(self.record)
        self.record._mailbox_processes[job].wait(timeout=30)
        fresh = Record(self.repo)
        mailbox_jobs.recover(fresh)
        result = mailbox_jobs.result(fresh, job)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["result"]["content"], "Committed inspection bytes.\n")
        mailbox_jobs.recover(fresh)
        self.assertEqual(mailbox_jobs.result(fresh, job), result)

    def test_duplicate_running_lane_fails_closed_before_start_or_signal(self):
        for mode, count in ((["--inspect"], mailbox_jobs.SLOTS["inspection"] + 1),
                            (["--publish"], mailbox_jobs.SLOTS["worker"] + 1)):
            item = {"argv": ["integrate", self.author, "--as", self.resident, *mode],
                    "run": self.run, "resident": self.resident, "status": "running"}
            with patch("house.mailbox_jobs.jobs", return_value=[item.copy() for _ in range(count)]), \
                    patch("house.mailbox_jobs.start") as start, \
                    patch("house.mailbox_jobs.interrupt") as interrupt:
                with self.assertRaisesRegex(ValueError, "more trusted action workers"):
                    mailbox_jobs.tick(self.record)
                start.assert_not_called()
                interrupt.assert_not_called()

    def test_decided_inspection_shows_outcome_without_source_bytes(self):
        # December 3 contract: a decided contribution returns its outcome even
        # when the source room is gone; no bytes are read back.
        writer = self.enqueue("deciding-writer", "--reject", "Fixture rejection")
        self.assertEqual(self.wait_result(writer)["result"]["status"], "rejected")
        state, _, _ = self.record.read()
        author_room = workspace_path(self.record, self.author, state)
        self.assertTrue(author_room.exists())
        shutil.rmtree(author_room)
        # With the retained bundle gone too, no readable source remains.
        for retained in (self.private / self.author).glob("source-*.git"):
            shutil.rmtree(retained)
        decided = inspect_contribution(self.record, self.author, self.resident)
        self.assertEqual(decided["status"], "decided")
        self.assertEqual(decided["outcome"]["status"], "rejected")
        self.assertNotIn("content", decided)
        self.assertNotIn("paths", decided)

    def test_undecided_inspection_for_stopped_requester_is_denied(self):
        # A stopped requester gets no inspection of a contribution that has not
        # been decided, and no receipt is created by the denial.
        self.record.append("life", "watch-keeper", {"kind": "run-finish", "run": self.run,
            "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})
        job = self.enqueue("stopped-inspection", "--inspect", "--path", "note.md")
        denied = self.wait_result(job)
        self.assertFalse(denied["ok"], denied)
        self.assertIn("stopped", denied["error"])
        self.assertFalse((self.private / self.author / "integration.json").exists())
