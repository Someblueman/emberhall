"""Retained inspection dispatch using real workers and disposable journals."""
import hashlib
import json
import os
import time
from unittest.mock import patch
import zipfile

from house import council, life, mailbox_jobs, maintenance, providers
from house.home_work import contribution, git, room
from house.record import REF, Record
from tests.support import HouseCase, SOURCE
from tests.test_project_work import projects, start_data
from tests.test_wake_policy import approval as wake_approval


class WarmInspectionTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record = projects(self)
        self.repo = self.record.root
        (self.repo / "note.md").write_text("Base\n")
        git(self.repo, "add", "note.md")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Fixture",
            "-c", "user.email=fixture@local", "commit", "-qm", "Fixture source")
        self.base = git(self.repo, "rev-parse", "HEAD")
        self.record.append("council-wake-authorize", "alice", wake_approval())
        self.upgrade(maintenance.COURSE_SCOPE, maintenance.OWNER_MODULES | maintenance.COURSE_MODULES)
        self.upgrade(providers.INSTALL_AFTER_REVIEW)
        self.private = self.record.common / "house-home"
        self.private.mkdir()
        self.root_jobs = self.private / "jobs"
        self.runtime = self.private / "fixture.pyz"
        self.write_runtime(self.runtime)
        self.record._mailbox_runtime = self.runtime
        self.run = "a" * 32
        self.resident = "resident-" + self.run
        for run in (self.run, "author"):
            self.record.append("life", life.CONTROLLER, start_data(run, source_head=self.base))
            self.record.append("arrive", "resident-" + run, {"name": "Reviewer" if run == self.run else "Author"})
        self.record.append("life", life.CONTROLLER, {"kind": "run-launched", "run": self.run, "pgid": os.getpid()})
        self.workspace = room(self.record, self.private, self.run, self.base)
        author_room = room(self.record, self.private, "author", self.base)
        (author_room / "note.md").write_text("Committed inspection bytes.\n")
        contribution(author_room, self.base, self.private / "author" / "contribution.json", journal_artifacts={})
        self.record.append("life", life.CONTROLLER, {"kind": "run-finish", "run": "author",
            "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})
        self.enterContext(patch.dict(os.environ, {mailbox_jobs.RETAIN_READS_ENV: ""}))
        # Only the host-wide observation is substituted. The fixture lets its
        # own processes exit through their normal return or through pipe EOF.
        self.enterContext(patch("house.mailbox_jobs.group_members", return_value=[]))
        self.enterContext(patch("house.mailbox_jobs.group_stopped", return_value=True))
        self.enterContext(patch("house.mailbox_jobs.kill_group", side_effect=AssertionError("unexpected signal")))
        self.addCleanup(self.close_workers)

    def close_workers(self):
        (self.workspace / "proceed").touch()
        mailbox_jobs.close_readers(self.record)
        for child in getattr(self.record, "_mailbox_processes", {}).values():
            child.wait(timeout=10)

    def upgrade(self, scope, extra=()):
        state = self.record.read_state()
        manifest = maintenance.protected_manifest(state)
        self.record.append("owner-migrate", "alice", {"scope": scope,
            "approval_sha256": maintenance.SOURCES.get(scope, "a" * 64),
            "house": state["house_id"], "owner_id": council.OWNER_ID,
            "source_head": self.base, "source_sha256": "b" * 64,
            "protected_files": manifest | {name: "b" * 64 for name in extra if name not in manifest},
            "previous_manifest_sha256": maintenance.fingerprint(manifest),
            "previous_runtime_sha256": "c" * 64, "runtime_sha256": "d" * 64,
            "test_output_sha256": "e" * 64, "test_count": 1})

    def write_runtime(self, path, worker_suffix=b""):
        with zipfile.ZipFile(path, "w") as archive:
            for module in (SOURCE / "house").glob("*.py"):
                content = module.read_bytes()
                if module.name == "mailbox_jobs.py":
                    content += worker_suffix
                archive.writestr("house/" + module.name, content)

    def enqueue(self, name, *args):
        if not args:
            args = ("integrate", "author", "--inspect", "--path", "note.md")
        command, *options = args
        return mailbox_jobs.enqueue(self.record, self.run, [command, "--as", self.resident, *options], name)

    def metadata(self, job):
        return mailbox_jobs.read(self.root_jobs / job / "job.json")

    def output(self, job):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            mailbox_jobs.tick(self.record)
            if mailbox_jobs.result(self.record, job) is not None:
                return (self.root_jobs / job / "result.json").read_bytes()
            time.sleep(.02)
        self.fail("inspection did not finish")

    def applies(self, job):
        return mailbox_jobs.worker_work(self.record, job)["record_work"]["replay_apply_attempts"]

    def test_migration_enables_warm_inspection_with_cold_byte_parity(self):
        with patch.dict(os.environ, {mailbox_jobs.RETAIN_READS_ENV: "1"}):
            cold = self.enqueue("pre-migration")
            original = self.output(cold)
        self.assertNotIn("retained", self.metadata(cold))
        self.assertEqual(self.applies(cold), self.record.read_state()["sequence"])
        self.upgrade(providers.WARM_WORKERS)
        first = self.enqueue("first")
        self.assertEqual(original, self.output(first))
        self.assertEqual(self.applies(first), self.record.read_state()["sequence"])
        repeat = self.enqueue("repeat")
        self.assertEqual(original, self.output(repeat))
        self.assertEqual(self.applies(repeat), 0)
        self.assertEqual(self.metadata(first)["pgid"], self.metadata(repeat)["pgid"])

        Record(self.repo).append("say", self.resident, {"text": "External append"})
        advanced = self.enqueue("advanced")
        head = self.record.ref(REF)
        self.assertEqual(original, self.output(advanced))
        self.assertEqual(self.applies(advanced), 1)
        with patch("house.mailbox_jobs.warm_workers_changed", return_value=False):
            control = self.enqueue("same-head-cold")
            self.assertEqual(self.output(control), self.output(advanced))
        self.assertEqual(self.record.ref(REF), head)

        self.record.append("sleep", self.resident, {"through": self.record.read_state()["sequence"], "note": "Done"})
        denied = self.output(self.enqueue("asleep"))
        with patch("house.mailbox_jobs.warm_workers_changed", return_value=False):
            self.assertEqual(denied, self.output(self.enqueue("asleep-cold")))
        self.assertIn(b"active, awake resident and fixed room", denied)

    def test_other_inspection_doors_keep_the_same_result_bytes(self):
        self.upgrade(providers.WARM_WORKERS)
        for argv in (("view", "missing.html"), ("read-site", "../outside"),
                     ("reedbank", "status")):
            with self.subTest(command=argv[0]):
                with patch("house.mailbox_jobs.warm_workers_changed", return_value=False):
                    cold = self.output(self.enqueue("cold-" + argv[0], *argv))
                job = self.enqueue("warm-" + argv[0], *argv)
                self.assertEqual(cold, self.output(job))
                self.assertIn("retained", self.metadata(job))

    def test_repeated_receipt_reuses_verified_state_without_warming_history_trace(self):
        self.upgrade(providers.WARM_WORKERS)
        event = self.record.append("say", self.resident, {"text": "Receipt body"}, "receipt-target")

        def enqueue_receipt(name):
            return mailbox_jobs.enqueue(self.record, self.run, ["receipt", "receipt-target"], name)

        with patch("house.mailbox_jobs.warm_workers_changed", return_value=False):
            cold = enqueue_receipt("receipt-cold")
            expected = self.output(cold)
        self.assertIn(b"Receipt body", expected)
        self.assertEqual(self.applies(cold), event["sequence"])

        first = enqueue_receipt("receipt-first")
        self.assertEqual(expected, self.output(first))
        self.assertIn("retained", self.metadata(first))

        repeated = enqueue_receipt("receipt-repeat")
        self.assertEqual(expected, self.output(repeated))
        self.assertEqual(self.applies(repeated), 0)

        self.record.append("say", self.resident, {"text": "One more event"})
        advanced = enqueue_receipt("receipt-after-append")
        self.assertEqual(expected, self.output(advanced))
        self.assertEqual(self.applies(advanced), 1)
        self.assertEqual(self.metadata(first)["pgid"], self.metadata(advanced)["pgid"])

        trace = mailbox_jobs.enqueue(self.record, self.run, ["lens", "--resident", self.resident], "cold-trace")
        self.assertIn(b"Receipt body", self.output(trace))
        self.assertNotIn("retained", self.metadata(trace))

    def test_rewritten_journal_replays_in_a_fresh_worker(self):
        self.upgrade(providers.WARM_WORKERS)
        parent = self.record.ref(REF)
        old_head = self.record.append("say", "alice", {"text": "Old suffix"})["head"]
        original = self.output(self.enqueue("warm-before-rewrite"))
        child = self.record._mailbox_readers["reader.lock"].process

        # Competing valid suffix in this disposable journal. The owner
        # migration and admission are still in the shared prefix.
        event = {"op": "say", "actor": "alice", "id": "new-suffix", "at": self.record.read_state()["at"],
                 "data": {"text": "New suffix"}}
        replacement = self.record.commit(event, parent)
        self.record.git("update-ref", REF, replacement, old_head)
        job = self.enqueue("after-rewrite")
        self.assertEqual(original, self.output(job))
        self.assertTrue(self.metadata(job)["retained_fallback"])
        self.assertNotIn("retained", self.metadata(job))
        self.assertEqual(child.returncode, 2)
        self.assertEqual(self.applies(job), self.record.read_state()["sequence"])
        self.assertEqual(self.record.ref(REF), replacement)

    def test_worker_exit_retries_cold(self):
        self.upgrade(providers.WARM_WORKERS)
        self.write_runtime(self.runtime, b'''
_run_job = run_job
def run_job(record, job, *, reader=None):
    if reader is not None:
        os._exit(7)
    return _run_job(record, job)
''')
        job = self.enqueue("crashed-reader")
        mailbox_jobs.tick(self.record)
        child = self.record._mailbox_readers["reader.lock"].process
        self.assertEqual(child.wait(timeout=10), 7)
        mailbox_jobs.recover(Record(self.repo))
        self.assertEqual(self.metadata(job)["status"], "queued")
        self.assertIn(b"Committed inspection bytes.", self.output(job))
        self.assertTrue(self.metadata(job)["retained_fallback"])
        self.assertEqual(self.applies(job), self.record.read_state()["sequence"])

    def test_runtime_change_retires_idle_worker_and_replays_with_replacement(self):
        self.upgrade(providers.WARM_WORKERS)
        original = self.output(self.enqueue("old-runtime"))
        installed = self.private / "runtime-replacement.pyz"
        for change in ("path", "digest"):
            with self.subTest(change=change):
                old = self.record._mailbox_readers["reader.lock"].process
                if change == "path":
                    self.write_runtime(installed)
                else:
                    with zipfile.ZipFile(installed, "a") as archive:
                        archive.comment = b"New archive bytes at the same path"
                # Installation can change the receipt before the next
                # resident launch refreshes the coordinator's cached path.
                mailbox_jobs.write(self.private / "active-runtime.json", {"entry": str(installed),
                    "runtime_sha256": hashlib.sha256(installed.read_bytes()).hexdigest()})
                mailbox_jobs.tick(self.record, launch_new=False)
                self.assertEqual(old.returncode, 0)
                job = self.enqueue("changed-" + change)
                self.assertEqual(original, self.output(job))
                self.assertEqual(self.metadata(job)["runtime"], str(installed))
                self.assertIsNot(old, self.record._mailbox_readers["reader.lock"].process)
                self.assertEqual(self.applies(job), self.record.read_state()["sequence"])

    def test_two_retained_processes_and_cold_overflow_obey_inspection_slots(self):
        self.upgrade(providers.WARM_WORKERS)
        self.write_runtime(self.runtime, b'''
_run_job = run_job
def run_job(record, job, *, reader=None):
    item = read(record.common / "house-home" / "jobs" / job / "job.json")
    proceed = workspace_path(record, item["run"]) / "proceed"
    deadline = time.monotonic() + 8
    while not proceed.exists() and time.monotonic() < deadline:
        time.sleep(.02)
    rc = _run_job(record, job, reader=reader)
    if reader is not None and record._replay and record._replay.get("events") is not None:
        raise AssertionError("retained inspection worker retained full event list")
    return rc
''')
        jobs = [self.enqueue(f"concurrent-{n}", "integrate", "author", "--inspect", "--path", "note.md",
                             "--diff-after", str(n)) for n in range(4)]
        mailbox_jobs.tick(self.record)
        metadata = [self.metadata(job) for job in jobs]
        self.assertEqual([item["status"] for item in metadata], ["running"] * 3 + ["queued"])
        slots = [item.get("slot") for item in metadata]
        self.assertEqual(slots[:3], ["reader.lock", "reader-1.lock", "inspection.lock"])
        self.assertIsNone(slots[3])
        self.assertEqual(len({item["pgid"] for item in metadata[:3]}), 3)
        foreign = Record(self.repo)
        mailbox_jobs.tick(foreign)
        self.assertEqual(self.metadata(jobs[-1])["status"], "queued")
        (self.workspace / "proceed").touch()
        results = [self.output(job) for job in jobs]
        self.assertEqual([json.loads(result)["result"]["diff_after"] for result in results], list(range(4)))
        for result in results:
            self.assertIn(b"Committed inspection bytes.", result)
        self.assertEqual(len(self.record._mailbox_readers), 2)
        self.assertEqual(set(self.record._mailbox_readers), {"reader.lock", "reader-1.lock"})

    def test_warm_inspection_cold_start_loads_sealed_checkpoint_without_event_list(self):
        self.upgrade(providers.WARM_WORKERS)
        key_path = self.private / "history-cache-integrity.key"
        key_path.write_bytes(os.urandom(32))
        os.chmod(self.private, 0o700)
        os.chmod(key_path, 0o600)
        # Coordinator's read_state() seals the checkpoint for the unmodified runtime;
        # a brand-new retained inspection worker starts with zero replay applies.
        Record(self.repo).read_state()
        self.assertTrue((self.private / "record-state-v1.ckpt").is_file())
        cold_after_ckpt = self.enqueue("checkpoint-cold-start")
        output = self.output(cold_after_ckpt)
        self.assertIn(b"Committed inspection bytes.", output)
        self.assertEqual(self.applies(cold_after_ckpt), 0)
        # Appending 1 event while the checkpoint stays at N-1 requires only 1 tail apply.
        mailbox_jobs.close_readers(self.record)
        self.record.checkpoint_dir = None
        self.record._auto_checkpoint = False
        Record(self.repo, checkpoint_dir=None).append("say", self.resident, {"text": "Single tail event"})
        tail_job = self.enqueue("checkpoint-tail-start")
        self.assertIn(b"Committed inspection bytes.", self.output(tail_job))
        self.assertEqual(self.applies(tail_job), 1)
