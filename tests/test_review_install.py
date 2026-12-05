"""Independent publication, batched installs, and coordinator restart recovery."""
import json
from pathlib import Path
import subprocess
import time
import uuid
import zipfile
from unittest.mock import Mock, patch

from house import council, integrate, mailbox_jobs, maintenance, owner_upgrade, renovation, runtime, wake_policy
from house.governance import canonical
from house.home import Coordinator
from house.home_work import client, contribution, git, room
from house.life import CONTROLLER
from house.owner_upgrade import REQUEST, atomic_json
from house.providers import INSTALL_AFTER_REVIEW
from house.record import Record
from house.resident_actions import execute, known_result
from house.watch_recovery import prepare_runtime
from tests.support import HouseCase, SOURCE
from tests.test_council import approval


class ReviewInstallTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.repo = self.new_repo("approved")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        self.record = Record(self.repo)
        with patch("house.record.uuid.uuid4", side_effect=[uuid.uuid4(), uuid.UUID(council.APPROVED_HOUSE)]):
            self.record.found("Review install fixture", "Initial rules")
        for actor in ("alice", "bob", CONTROLLER):
            self.record.append("arrive", actor, {"name": actor})
        for directory in ("house", "docs", "tests"):
            (self.repo / directory).mkdir()
        names = (wake_policy.PROTECTED_FILES | maintenance.OWNER_MODULES | maintenance.COURSE_MODULES
                 | {"house/view.py", "house/example.py", "docs/WATCH_PROMPT.md", "tests/test_fixture.py"})
        for name in names:
            (self.repo / name).write_text("# Fixture source\n")
        self.commit("Base runtime")
        self.snapshot = wake_policy.source_snapshot(self.repo)
        self.record.append("council-authorize", "alice", approval())
        self.record.append("council-wake-authorize", "alice", wake_policy.approval("Fixture", self.snapshot))
        self.private = self.record.common / "house-home"
        self.private.mkdir()
        self.active = prepare_runtime(self.record, self.private)
        atomic_json(self.private / "active-runtime.json", self.active)
        # The historical great-work amendment is outside this fixture's scope.
        historical = patch.object(maintenance, "enact_great_work")
        historical.start()
        self.addCleanup(historical.stop)
        self.migrate(maintenance.COURSE_SCOPE, maintenance.COURSE_SHA256,
                     extra=maintenance.OWNER_MODULES | maintenance.COURSE_MODULES)
        self.coordinator = Coordinator(self.record, Path(self.active["entry"]))

    def commit(self, title):
        git(self.repo, "add", ".")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test", "-c", "user.email=test@local",
            "commit", "-m", title)

    def migrate(self, scope=INSTALL_AFTER_REVIEW, approval_hash="a" * 64, *, extra=()):
        state = self.record.read_state()
        old = maintenance.protected_manifest(state)
        manifest = old | {name: self.snapshot["files"][name] for name in extra}
        self.record.append("owner-migrate", "alice", {
            "scope": scope, "approval_sha256": approval_hash, "house": state["house_id"],
            "owner_id": council.OWNER_ID, "source_head": self.snapshot["source_head"],
            "source_sha256": self.snapshot["source_sha256"], "protected_files": manifest,
            "previous_manifest_sha256": maintenance.fingerprint(old),
            "previous_runtime_sha256": self.active["runtime_sha256"],
            "runtime_sha256": self.active["runtime_sha256"], "test_output_sha256": "b" * 64, "test_count": 1})

    def start(self, run, resident, **assignment):
        head = git(self.repo, "rev-parse", "HEAD")
        self.record.append("life", CONTROLLER, {"kind": "run-start", "run": run,
            "resident": resident, "agent": "codex", "model": "gpt-6.1-sol", "source_head": head,
            "workspace": "residents/" + run, "policy_revision": "fixture", "mode": "work", **assignment})
        workspace = room(self.record, self.private, run, head)
        (self.private / run).mkdir()
        return head, workspace

    def finish(self, run):
        self.record.append("life", CONTROLLER, {"kind": "run-finish", "run": run, "outcome": "success",
            "exit_code": 0, "usage": {}, "elapsed_seconds": 1})

    def candidate(self, run="one", name="house/example.py", *, delete=False, extra=()):
        author = "author-" + run
        head, workspace = self.start(run, author)
        self.record.append("arrive", author, {"name": author})
        if delete:
            (workspace / name).unlink()
        else:
            (workspace / name).write_text(f"# Contribution {run}\n")
        for path in extra:
            (workspace / path).write_text(f"# Contribution {run}\n")
        contribution(workspace, head, self.private / run / "contribution.json", journal_artifacts={})
        self.finish(run)

    def publish(self, run="one", *, publish=True):
        with patch("house.integrate.test_sandbox.run", return_value=subprocess.CompletedProcess([], 0)):
            return integrate.integrate(self.record, run, "bob", publish=publish)

    def batch_due(self):
        activated = self.record.read_state()["maintenance"]["migrations"][INSTALL_AFTER_REVIEW]["at"]
        return activated + renovation.INSTALL_INTERVAL_SECONDS

    def install(self, now=None):
        if now is None:
            now = self.batch_due()
        with patch("house.home.time.time", return_value=now), \
                patch("house.test_sandbox.run", side_effect=AssertionError("no install-time suite")), \
                patch("house.renovation.drained", side_effect=AssertionError("no drain")):
            return self.coordinator.renovate()

    def start_launched(self, run, resident="fresh-reviewer", **assignment):
        _, workspace = self.start(run, resident, **assignment)
        self.record.append("arrive", resident, {"name": resident})
        self.record.append("life", CONTROLLER, {"kind": "run-launched", "run": run, "pgid": 12345})
        for name in ("stdout.jsonl", "stderr.log"):
            (self.private / run / name).touch()
        return workspace

    def test_fixed_channel_integration_installs_exact_commit_with_resident_active(self):
        self.migrate()
        self.candidate()
        workspace = self.start_launched("reviewer")
        before = self.record.read_state()["rule_revision"]
        argv = ["integrate", "one", "--as", "fresh-reviewer", "--publish"]
        with patch("house.integrate.test_sandbox.run", return_value=subprocess.CompletedProcess([], 0)):
            receipt = execute(self.record, workspace, "fresh-reviewer", "reviewer", argv, "review")
        self.assertEqual(receipt["status"], "integrated")
        self.assertEqual(receipt["review_install"]["status"], "queued")
        self.assertEqual(known_result(self.record, "fresh-reviewer", "reviewer", argv, "review"), receipt)
        self.assertEqual(json.loads((self.private / "one/integration.json").read_text()), receipt)
        state, events, _ = self.record.read()
        request = events[state["receipts"][receipt["review_install"]["request"]] - 1]
        self.assertEqual((request["op"], request["actor"]), ("renovation-request", CONTROLLER))
        self.assertEqual((request["data"]["run"], request["data"]["author"], request["data"]["reviewer"],
                          request["data"]["contribution"], request["data"]["commit"]),
                         ("one", "author-one", "fresh-reviewer", receipt["contribution"], receipt["candidate_head"]))
        self.assertFalse(self.install(self.batch_due() - 1))
        self.assertEqual(runtime.selected(self.record), self.active)
        self.assertTrue(self.install())
        self.assertTrue(self.coordinator.stopping)
        self.assertEqual(runtime.selected(self.record)["source_head"], receipt["candidate_head"])
        state = self.record.read_state()
        install = state["maintenance"]["renovations"][request["id"]]
        self.assertEqual(install["test_count"], 0)
        self.assertEqual(state["life"]["runs"]["reviewer"]["status"], "active")
        self.assertEqual(renovation.pending(state), [])
        self.assertEqual(state["rule_revision"], before)

    def test_only_independent_integrated_receipts_queue(self):
        self.migrate()
        self.candidate()
        self.record.append("wake", "author-one", {})
        with self.assertRaisesRegex(ValueError, "different, awake"):
            integrate.integrate(self.record, "one", "author-one", publish=True)
        reviewed = self.publish(publish=False)
        self.assertEqual(reviewed["status"], "reviewed")
        self.assertNotIn("review_install", reviewed)
        self.assertEqual(renovation.pending(self.record.read_state()), [])
        self.assertFalse(any(event["op"] == "renovation-request" for event in self.record.read()[1]))

    def test_review_refuses_steward_only_changes_before_testing_or_publishing(self):
        self.migrate()
        self.candidate(name="house/view.py", extra=("house/council.py",))
        base = git(self.repo, "rev-parse", "HEAD")
        with patch("house.integrate.test_sandbox.run") as suite:
            for publish in (False, True):
                with self.assertRaisesRegex(ValueError, "need the Steward.*house/council.py, house/view.py"):
                    integrate.integrate(self.record, "one", "bob", publish=publish)
            suite.assert_not_called()
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), base)
        self.assertFalse((self.private / "one/integration.json").exists())
        self.assertEqual(renovation.pending(self.record.read_state()), [])

    def test_review_refuses_steward_only_candidate_prepared_before_migration(self):
        self.candidate(name="house/view.py")
        with patch.object(integrate, "publish_prepared", side_effect=OSError("stopped before publish")):
            with self.assertRaisesRegex(OSError, "stopped before publish"):
                self.publish()
        path = self.private / "one/integration.json"
        original = path.read_bytes()
        self.assertEqual(json.loads(original)["status"], "prepared")
        base = git(self.repo, "rev-parse", "HEAD")
        self.migrate()
        with self.assertRaisesRegex(ValueError, "need the Steward.*house/view.py"):
            self.publish()
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), base)
        self.assertEqual(path.read_bytes(), original)

    def test_publish_refuses_reversion_of_steward_change_since_the_room_base(self):
        self.migrate()
        base, workspace = self.start("one", "author-one")
        self.record.append("arrive", "author-one", {"name": "Author"})
        protected = workspace / "house/view.py"
        original = protected.read_bytes()
        (self.repo / "house/view.py").write_text("# Later Steward change\n")
        self.commit("Steward change")
        main = git(self.repo, "rev-parse", "HEAD")
        git(workspace, "fetch", str(self.repo), main)
        git(workspace, "merge", "--ff-only", main)
        protected.write_bytes(original)
        (workspace / "house/example.py").write_text("# Ordinary resident change\n")
        report = contribution(workspace, base, self.private / "one/contribution.json", journal_artifacts={})
        self.finish("one")
        self.assertEqual(report["paths"], ["house/example.py"])
        with self.assertRaisesRegex(ValueError, "need the Steward.*house/view.py"):
            self.publish()
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), main)
        self.assertEqual(renovation.pending(self.record.read_state()), [])

    def test_preexisting_steward_only_delta_still_blocks_review_install(self):
        self.migrate()
        self.assertNotIn("house/view.py", maintenance.protected_manifest(self.record.read_state()))
        (self.repo / "house/view.py").write_text("# Owner change still awaiting owner install\n")
        self.commit("Steward source change")
        self.candidate()
        receipt = self.publish()
        outcome = receipt["review_install"]
        self.assertEqual((receipt["status"], outcome["status"]), ("integrated", "refused"))
        self.assertIn("Steward-only files differ from the active runtime: house/view.py", outcome["reason"])
        self.assertEqual(json.loads((self.private / "one/integration.json").read_text())["review_install"], outcome)
        self.assertEqual(renovation.pending(self.record.read_state()), [])

    def test_packaged_module_deletion_survives_coalescing_replay_and_install(self):
        self.migrate(extra=("house/example.py",))
        self.candidate(delete=True)
        self.assertEqual(self.publish()["review_install"]["status"], "queued")
        self.candidate("later", "house/another.py")
        later = self.publish("later")
        state = Record(self.repo).read_state()
        pending = renovation.pending_review(state)
        self.assertEqual(pending["commit"], later["candidate_head"])
        self.assertIsNone(pending["files"]["house/example.py"])
        self.assertTrue(self.install())
        manifest = maintenance.protected_manifest(Record(self.repo).read_state())
        self.assertNotIn("house/example.py", manifest)
        with zipfile.ZipFile(runtime.selected(self.record)["entry"]) as archive:
            self.assertNotIn("house/example.py", archive.namelist())
            self.assertIn("house/another.py", archive.namelist())

    def test_off_main_target_is_refused(self):
        self.migrate()
        git(self.repo, "switch", "-c", "side")
        self.candidate("side")
        self.assertIn("clean main tip", self.publish("side")["review_install"]["reason"])
        self.assertEqual(renovation.pending(self.record.read_state()), [])

    def test_docs_only_integration_leaves_the_install_queue_empty(self):
        self.migrate()
        self.candidate(name="docs/note.md")
        self.assertEqual(self.publish()["review_install"]["status"], "skipped")
        self.assertEqual(renovation.pending(self.record.read_state()), [])

    def test_target_made_dirty_after_the_fast_forward_is_refused(self):
        self.migrate()
        self.candidate()
        request = renovation.request_after_review

        def dirty(*args):
            (self.repo / "docs/local.md").write_text("Local work\n")
            return request(*args)

        with patch.object(renovation, "request_after_review", side_effect=dirty):
            outcome = self.publish()["review_install"]
        self.assertEqual(outcome["status"], "refused")
        self.assertIn("clean main tip", outcome["reason"])
        self.assertEqual(renovation.pending(self.record.read_state()), [])

    def test_newer_integration_coalesces_and_includes_all_changed_modules(self):
        self.migrate()
        self.candidate()
        first = self.publish()
        self.candidate("two", "house/another.py")
        second = self.publish("two")
        state = self.record.read_state()
        self.assertEqual(renovation.pending(state), [second["review_install"]["request"]])
        queued = renovation.pending_review(state)
        self.assertNotEqual(queued["commit"], first["candidate_head"])
        self.assertEqual(queued["commit"], second["candidate_head"])
        self.assertEqual(set(queued["files"]), {"house/another.py", "house/example.py"})
        self.assertFalse(self.install(self.batch_due() - 1))
        self.assertEqual(runtime.selected(self.record), self.active)
        self.assertTrue(self.install())
        self.assertEqual(runtime.selected(self.record)["source_head"], second["candidate_head"])

    def test_batch_clock_uses_all_install_receipts_but_ignores_delivery_reconciliation(self):
        interval = renovation.INSTALL_INTERVAL_SECONDS
        state = {"at": 44, "maintenance": {"migrations": {INSTALL_AFTER_REVIEW: {"at": 40}},
                 "renovations": {"legacy": {"at": 41}, "review": {"at": 42},
                                 "delivered": {"at": 44, "owner_migration": "owner"}}}}
        self.assertFalse(renovation.review_due(state, 42 + interval - 1))
        self.assertTrue(renovation.review_due(state, 42 + interval))
        state["maintenance"]["migrations"]["owner"] = {"at": 43}
        self.assertFalse(renovation.review_due(state, 42 + interval))
        self.assertTrue(renovation.review_due(state, 43 + interval))

    def test_integration_restoring_active_bytes_clears_pending_install_on_replay(self):
        self.migrate()
        original = (self.repo / "house/example.py").read_bytes()
        self.candidate()
        self.assertEqual(self.publish()["review_install"]["status"], "queued")
        base, workspace = self.start("restore", "author-restore")
        self.record.append("arrive", "author-restore", {"name": "Restoring resident"})
        (workspace / "house/example.py").write_bytes(original)
        contribution(workspace, base, self.private / "restore/contribution.json", journal_artifacts={})
        self.finish("restore")
        restored = self.publish("restore")
        self.assertEqual(restored["review_install"]["status"], "cleared")
        state, events, head = self.record.read()
        event = events[state["receipts"]["review-install:restore"] - 1]
        self.assertEqual((event["op"], event["data"]["status"], event["data"]["files"]),
                         ("renovation-request", "cleared", {}))
        self.assertIsNone(renovation.pending_review(Record(self.repo).read_state()))
        self.assertEqual(self.publish("restore"), restored)
        self.assertFalse(self.install())
        self.assertEqual(self.record.read()[2], head)
        self.assertEqual(runtime.selected(self.record), self.active)

    def test_owner_upgrade_has_priority_over_a_review_install(self):
        self.migrate()
        self.candidate()
        self.publish()
        atomic_json(self.private / REQUEST, {"scope": "owner-priority"})
        with patch("house.owner_upgrade.install_requested", return_value={"installed": True}) as owner, \
                patch("house.renovation.install") as review:
            self.assertTrue(self.coordinator.renovate())
        owner.assert_called_once()
        review.assert_not_called()

    def queue_owner(self):
        with patch.object(owner_upgrade, "authenticate_owner"):
            return owner_upgrade.request_install(self.record, "alice", "upgrade-20261204-owner-fixture", "Owner fixture")

    def test_owner_upgrade_installs_immediately_without_drain_or_suite(self):
        self.migrate()
        (self.repo / "house/council.py").write_text("# An authorized owner change\n")
        self.commit("Owner change")
        run = "a" * 32
        self.start_launched(run)
        queued = self.queue_owner()
        argv = ["council", "--as", "fresh-reviewer", "status"]
        job = mailbox_jobs.enqueue(self.record, run, argv, "queued-before-restart")
        with patch("house.home.group_members", return_value=["native " + run]):
            self.assertEqual(self.coordinator.recover(), [])
        with patch("house.publication_worker.drained", return_value=False):
            self.assertNotIn("draining", owner_upgrade.status(self.record))
            self.assertFalse(self.install(self.batch_due() - 1))
            self.assertFalse(self.coordinator.stopping)
            self.assertTrue((self.private / REQUEST).exists())
        with patch("house.home.kill_group") as kill, patch("house.mailbox_jobs.recover") as recover_jobs:
            self.assertTrue(self.install(self.batch_due() - 1))
            self.coordinator.close()
            kill.assert_not_called()
            recover_jobs.assert_not_called()
        selected = runtime.selected(self.record)
        self.assertEqual(selected["source_head"], queued["source_commit"])
        self.assertTrue(Path(self.active["entry"]).is_file())
        state = self.record.read_state()
        self.assertEqual(state["life"]["runs"][run]["status"], "active")
        self.assertEqual(state["maintenance"]["migrations"][queued["scope"]]["test_count"], 0)
        self.assertEqual(mailbox_jobs.jobs(self.record)[0]["id"], job)
        Coordinator(self.record, Path(selected["entry"]))
        with patch("house.mailbox_jobs.start", return_value=True) as launch:
            mailbox_jobs.tick(self.record)
        launched = launch.call_args.args[1]
        self.assertEqual(launched["runtime"], selected["entry"])
        self.assertEqual(launched["runtime_sha256"], selected["runtime_sha256"])

    def test_review_install_waits_for_running_jobs_and_publisher_without_holding_admissions(self):
        self.migrate()
        self.candidate()
        receipt = self.publish()
        with patch("house.mailbox_jobs.jobs", return_value=[{"status": "running"}]):
            self.assertFalse(self.install())
        with patch("house.mailbox_jobs.jobs", return_value=[{"status": "queued"}]), \
                patch("house.publication_worker.drained", return_value=False):
            self.assertFalse(self.install())
            self.assertFalse(self.coordinator.stopping)
            self.assertEqual(runtime.selected(self.record), self.active)
            self.assertEqual(renovation.pending(self.record.read_state()), [receipt["review_install"]["request"]])
        with patch("house.mailbox_jobs.jobs", return_value=[{"status": "queued"}]):
            self.assertTrue(self.install())
        self.assertEqual(runtime.selected(self.record)["source_head"], receipt["candidate_head"])

    def test_due_review_installs_after_worker_finishes_without_refilling_its_slot(self):
        self.migrate()
        self.candidate()
        accepted = self.publish()
        run = "a" * 32
        self.start_launched(run)
        argv = ["council", "--as", "fresh-reviewer", "status"]
        running = mailbox_jobs.enqueue(self.record, run, argv, "running-during-batch")
        queued = mailbox_jobs.enqueue(self.record, run, argv, "queued-during-batch")
        job_path = self.private / "jobs" / running / "job.json"
        now = self.batch_due()
        item = mailbox_jobs.read(job_path)
        item.update(status="running", started_at=now - 1)
        mailbox_jobs.write(job_path, item)
        process = Mock()
        process.poll.return_value = None
        self.record._mailbox_processes = {running: process}
        self.coordinator.publish = True
        self.record.append("life", "bob", {"kind": "help", "request": "new-resident", "reason": "Work while waiting"})

        with patch("house.home.time.time", return_value=now), \
                patch("house.mailbox_jobs.start") as launch, \
                patch("house.publication_worker.tick") as publisher, \
                patch.object(self.coordinator, "start", return_value=None) as admit:
            self.coordinator.tick(poll=False)
            self.assertFalse(self.coordinator.stopping)
            admit.assert_called_once()
            publisher.assert_called_once()
            self.assertFalse(publisher.call_args.kwargs["launch_new"])
            launch.assert_not_called()

            process.poll.return_value = 0
            mailbox_jobs.write(job_path.with_name("result.json"), {"ok": True, "result": {}})
            self.coordinator.tick(poll=False)
            launch.assert_not_called()
        self.assertTrue(self.coordinator.restarting)
        self.assertEqual(runtime.selected(self.record)["source_head"], accepted["candidate_head"])
        self.assertIsNone(mailbox_jobs.result(self.record, queued))
        self.assertEqual(mailbox_jobs.read(self.private / "jobs" / queued / "job.json")["status"], "queued")

    def test_pending_owner_upgrade_pauses_action_launches_before_the_batch_is_due(self):
        self.migrate()
        self.queue_owner()
        run = "a" * 32
        self.start_launched(run)
        argv = ["council", "--as", "fresh-reviewer", "status"]
        queued = mailbox_jobs.enqueue(self.record, run, argv, "waiting-for-owner-install")
        with patch("house.home.time.time", return_value=self.batch_due() - 1), \
                patch("house.mailbox_jobs.start") as launch:
            self.coordinator.tick(poll=False)
        launch.assert_not_called()
        self.assertTrue(self.coordinator.restarting)
        self.assertIsNone(mailbox_jobs.result(self.record, queued))

    def test_owner_install_refuses_steward_only_and_ordinary_drift_after_request(self):
        self.migrate()
        for name, reason in (("house/council.py", "Steward-only house code changed"),
                             ("house/example.py", "runtime code changed after the request"),
                             ("docs/WATCH_PROMPT.md", "runtime code changed after the request")):
            with self.subTest(name=name):
                self.queue_owner()
                (self.repo / name).write_text("# Drift after owner approval\n")
                self.commit("Change after request")
                self.assertFalse(self.install())
                error = json.loads((self.private / "owner-install-error.json").read_text())
                self.assertIn(reason, error["reason"])
                self.assertEqual(runtime.selected(self.record), self.active)
                self.assertIsNone(owner_upgrade.pending_install(self.private))

    def test_owner_install_includes_resident_work_that_leaves_the_runtime_unchanged(self):
        self.migrate()
        request = self.queue_owner()
        self.candidate("one", "docs/note.md")
        self.assertEqual(self.publish()["status"], "integrated")
        self.assertTrue(self.install())
        result = json.loads((self.private / "owner-install-result.json").read_text())
        head = git(self.repo, "rev-parse", "HEAD")
        self.assertNotEqual(head, request["source_commit"])
        self.assertEqual(result["source_head"], head)
        self.assertEqual(runtime.selected(self.record)["source_head"], head)
        self.assertEqual(result["included_resident_changes"], [])
        self.assertIsNone(owner_upgrade.pending_install(self.private))

    def test_owner_install_refuses_resident_runtime_changes_after_request(self):
        self.migrate()
        self.queue_owner()
        self.candidate("one", "house/example.py")
        self.assertEqual(self.publish()["status"], "integrated")
        self.assertFalse(self.install())
        error = json.loads((self.private / "owner-install-error.json").read_text())
        self.assertIn("runtime code changed after the request (house/example.py)", error["reason"])
        self.assertEqual(runtime.selected(self.record), self.active)
        self.assertIsNone(owner_upgrade.pending_install(self.private))

    def test_owner_install_sees_runtime_renames_and_unusual_names_after_request(self):
        self.migrate()
        for change in ("rename", "space"):
            with self.subTest(change=change):
                request = owner_upgrade.request_install
                with patch.object(owner_upgrade, "authenticate_owner"):
                    request(self.record, "alice", f"upgrade-20261204-owner-{change}", "Owner fixture")
                if change == "rename":
                    git(self.repo, "mv", "house/example.py", "docs/example.txt")
                else:
                    (self.repo / "house/with space é.py").write_text("# Later runtime module\n")
                self.commit("Later change")
                self.assertFalse(self.install())
                error = json.loads((self.private / "owner-install-error.json").read_text())
                self.assertIn("runtime code changed after the request", error["reason"])
                self.assertEqual(runtime.selected(self.record), self.active)

    def test_live_group_reconnects_and_its_original_client_still_works(self):
        self.migrate()
        self.candidate()
        self.publish()
        run = "a" * 32
        workspace = self.start_launched(run)
        launch_archive = self.private / "launch-client.pyz"
        with zipfile.ZipFile(launch_archive, "w") as archive:
            for module in (SOURCE / "house").glob("*.py"):
                archive.write(module, f"house/{module.name}")
        old_client = client(self.record, workspace, "fresh-reviewer", launch_archive)
        self.assertTrue(self.install())
        fresh = Coordinator(self.record, Path(runtime.selected(self.record)["entry"]))
        with patch("house.home.group_members", return_value=["native " + run]), \
                patch("house.home.kill_group") as kill:
            self.assertEqual(fresh.recover(), [])
            self.assertIsNone(fresh.running[run].process)
            process = subprocess.Popen([str(old_client), "say", "Still home", "--as", "fresh-reviewer"],
                                       cwd=workspace, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                deadline = time.monotonic() + 5
                while process.poll() is None and time.monotonic() < deadline:
                    self.assertEqual(fresh.reap(), [])
                    time.sleep(0.02)
                output, errors = process.communicate(timeout=1)
                self.assertEqual(process.returncode, 0, (output, errors))
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()
            kill.assert_not_called()
        log = self.private / run / "stdout.jsonl"
        log.write_text('{"type":"turn.completed","usage":{"input_tokens":3}}\n')
        with patch("house.home.group_members", return_value=[]), patch("house.home.kill_group") as kill:
            self.assertEqual(fresh.reap(), [run])
            kill.assert_not_called()
        state, events, _ = self.record.read()
        self.assertTrue(any(event["data"].get("text") == "Still home" for event in events))
        result = state["life"]["runs"][run]
        self.assertEqual((result["outcome"], result["exit_code"], result["usage"]),
                         ("success", None, {"input_tokens": 3}))
        self.assertTrue(launch_archive.is_file())

    def test_reconnected_group_without_terminal_output_finishes_interrupted(self):
        self.migrate()
        self.start_launched("runner")
        with patch("house.home.group_members", side_effect=[["native runner"], []]):
            self.assertEqual(self.coordinator.recover(), [])
            self.assertEqual(self.coordinator.reap(), ["runner"])
        result = self.record.read_state()["life"]["runs"]["runner"]
        self.assertEqual((result["outcome"], result["exit_code"]), ("interrupted", None))

    def test_group_gone_at_startup_finishes_interrupted(self):
        self.migrate()
        self.start_launched("runner")
        with patch("house.home.group_members", return_value=[]), patch("house.home.kill_group") as kill:
            self.assertEqual(self.coordinator.recover(), ["runner"])
            kill.assert_not_called()
        self.assertEqual(self.record.read_state()["life"]["runs"]["runner"]["outcome"], "interrupted")

    def test_reconnected_leftover_group_stops_before_finish_and_unknown_group_stays_unsignalled(self):
        self.migrate()
        self.start_launched("runner")
        with patch("house.home.group_members", return_value=["native runner"]):
            self.assertEqual(self.coordinator.recover(), [])
        (self.private / "runner/stdout.jsonl").write_text('{"type":"turn.completed"}\n')
        with patch("house.home.group_members", return_value=["ordinary child"]), \
                patch("house.home.kill_group") as kill, \
                patch("house.home.group_stopped", side_effect=[False, True]) as stopped, \
                patch.object(self.coordinator, "finish", wraps=self.coordinator.finish) as finish:
            with self.assertRaisesRegex(ValueError, "resident group has not stopped"):
                self.coordinator.reap()
            finish.assert_not_called()
            self.assertEqual(self.coordinator.reap(), ["runner"])
            self.assertEqual(kill.call_count, 2)
            self.assertEqual(stopped.call_count, 2)
            kill.reset_mock()
            self.start_launched("later-run", "later-reviewer")
            self.assertEqual(self.coordinator.recover(), ["later-run"])
            kill.assert_not_called()
        runs = self.record.read_state()["life"]["runs"]
        self.assertEqual(runs["runner"]["outcome"], "success")
        self.assertEqual(runs["later-run"]["outcome"], "interrupted")
        leftover = json.loads((self.private / "later-run/leftover-process-group.json").read_text())
        self.assertEqual((leftover["pgid"], leftover["members"]), (12345, 1))

    def test_reconnect_startup_sets_a_cooldown_from_stderr_with_no_exit_code(self):
        self.migrate()
        self.start_launched("runner")
        (self.private / "runner/stderr.log").write_text("HTTP 401: authentication failed\n")
        with patch("house.home.group_members", return_value=[]):
            self.assertEqual(self.coordinator.recover(), ["runner"])
        life = self.record.read_state()["life"]
        self.assertEqual(life["runs"]["runner"]["outcome"], "failed")
        self.assertIsNone(life["runs"]["runner"]["exit_code"])
        budget = life["budgets"]["codex"]
        self.assertEqual(budget["reason"], "credentials unavailable")
        self.assertGreater(budget["until"] - budget["at"], 86390)

    def test_group_finishing_during_restart_keeps_usage_and_resolves_help(self):
        self.migrate()
        self.record.append("life", "bob", {"kind": "help", "request": "help-bob", "reason": "A short handoff"})
        self.start_launched("runner", help_request="help-bob")
        self.record.append("sleep", "fresh-reviewer", {"through": self.record.read_state()["sequence"],
                                                       "note": "Completed the handoff"})
        (self.private / "runner/stdout.jsonl").write_text(
            '{"type":"turn.completed","usage":{"input_tokens":7,"output_tokens":2}}\n')
        with patch("house.home.group_members", return_value=[]), patch("house.home.kill_group") as kill:
            self.assertEqual(self.coordinator.recover(), ["runner"])
            kill.assert_not_called()
        life = self.record.read_state()["life"]
        result = life["runs"]["runner"]
        self.assertEqual((result["outcome"], result["exit_code"], result["usage"]),
                         ("success", None, {"input_tokens": 7, "output_tokens": 2}))
        self.assertEqual(life["requests"]["help-bob"]["status"], "resolved")

    def test_before_migration_startup_kills_identified_live_group(self):
        self.start_launched("runner")
        with patch("house.home.group_members", return_value=["ordinary child"]), \
                patch("house.home.kill_group") as kill:
            with self.assertRaisesRegex(ValueError, "unidentified resident process group"):
                self.coordinator.recover()
            kill.assert_not_called()
        with patch("house.home.group_members", return_value=["native runner"]), \
                patch("house.home.kill_group") as kill, patch("house.home.group_stopped", return_value=True):
            self.assertEqual(self.coordinator.recover(), ["runner"])
            kill.assert_called_once_with(12345)
        self.assertEqual(self.record.read_state()["life"]["runs"]["runner"]["outcome"], "interrupted")

    def lose_runtime_pointer_write(self, path, value):
        if path.name == "active-runtime.json":
            raise OSError("interrupted after the install receipt")
        atomic_json(path, value)

    def test_startup_completes_recorded_review_install_without_appending(self):
        self.migrate()
        self.candidate()
        accepted = self.publish()
        with patch.object(owner_upgrade, "atomic_json", side_effect=self.lose_runtime_pointer_write):
            self.assertTrue(self.install())
        self.assertTrue(self.coordinator.restarting)
        self.assertEqual(runtime.selected(self.record), self.active)
        head = self.record.read()[2]
        target = self.private / f"runtime-{accepted['candidate_head']}.pyz"
        original = target.read_bytes()
        target.write_bytes(original + b"changed")
        coordinator = Coordinator(self.record, Path(self.active["entry"]))
        self.assertEqual(coordinator.recover(), [])
        self.assertFalse(coordinator.restarting)
        self.assertEqual(runtime.selected(self.record), self.active)
        self.assertIn("archive bytes changed", (self.private / "runtime-recovery-error.json").read_text())
        target.write_bytes(original)
        with patch("house.mailbox_jobs.recover") as jobs:
            self.assertEqual(coordinator.recover(), [])
            jobs.assert_not_called()
        self.assertTrue(coordinator.restarting)
        self.assertEqual(runtime.selected(self.record)["source_head"], accepted["candidate_head"])
        self.assertEqual(self.record.read()[2], head)

    def test_startup_completes_recorded_owner_install_and_clears_its_stale_request(self):
        self.migrate()
        (self.repo / "house/council.py").write_text("# Authorized owner source\n")
        self.commit("Owner change")
        request = self.queue_owner()
        with patch.object(owner_upgrade, "atomic_json", side_effect=self.lose_runtime_pointer_write):
            self.assertTrue(self.install())
        self.assertEqual(runtime.selected(self.record), self.active)
        recorded = self.record.read_state()["maintenance"]["migrations"][request["scope"]]
        # A hard crash can also leave the request that install_requested would have removed.
        atomic_json(self.private / REQUEST, request)
        head = self.record.read()[2]
        coordinator = Coordinator(self.record, Path(self.active["entry"]))
        self.assertEqual(coordinator.recover(), [])
        self.assertTrue(coordinator.restarting)
        selected = runtime.selected(self.record)
        self.assertEqual(selected["runtime_sha256"], recorded["runtime_sha256"])
        self.assertEqual(selected["attestation"]["owner_migration"], request["scope"])
        self.assertIsNone(owner_upgrade.pending_install(self.private))
        self.assertEqual(self.record.read()[2], head)

    def test_startup_clears_the_stale_request_of_an_owner_install_past_the_requested_commit(self):
        self.migrate()
        request = self.queue_owner()
        (self.repo / "docs/later.md").write_text("Resident prose after the request\n")
        self.commit("Later prose")
        with patch.object(owner_upgrade, "atomic_json", side_effect=self.lose_runtime_pointer_write):
            self.assertTrue(self.install())
        recorded = self.record.read_state()["maintenance"]["migrations"][request["scope"]]
        self.assertNotEqual(recorded["source_head"], request["source_commit"])
        atomic_json(self.private / REQUEST, request)
        coordinator = Coordinator(self.record, Path(self.active["entry"]))
        self.assertEqual(coordinator.recover(), [])
        self.assertEqual(runtime.selected(self.record)["runtime_sha256"], recorded["runtime_sha256"])
        self.assertIsNone(owner_upgrade.pending_install(self.private))

    def test_startup_preserves_a_later_council_runtime_activation(self):
        self.migrate()
        (self.repo / "docs/another.md").write_text("Later reviewed source\n")
        self.commit("Later council runtime source")
        snapshot = wake_policy.source_snapshot(self.repo)
        with patch("house.runtime.refresh_gate", return_value=snapshot):
            active = runtime.activate(self.record, "alice", "tested-task", "later-run")
        coordinator = Coordinator(self.record, Path(active["entry"]))
        head = self.record.read()[2]
        self.assertEqual(coordinator.recover(), [])
        self.assertFalse(coordinator.restarting)
        self.assertEqual(runtime.selected(self.record), active)
        self.assertEqual(self.record.read()[2], head)

    def assert_failed_install(self, reason):
        self.assertFalse(self.coordinator.stopping)
        self.assertEqual(runtime.selected(self.record), self.active)
        state, events, _ = self.record.read()
        self.assertEqual(renovation.pending(state), [])
        self.assertEqual(events[-1]["op"], "renovation-failed")
        self.assertIn(reason, events[-1]["data"]["reason"])
        self.assertFalse(self.coordinator.renovate())

    def test_failed_integration_suite_never_queues_an_install(self):
        self.migrate()
        self.candidate()
        with patch("house.integrate.test_sandbox.run", return_value=subprocess.CompletedProcess([], 1)):
            receipt = integrate.integrate(self.record, "one", "bob", publish=True)
        self.assertEqual(receipt["status"], "tests-failed")
        self.assertEqual(renovation.pending(self.record.read_state()), [])
        self.assertFalse(self.install())
        self.assertEqual(runtime.selected(self.record), self.active)

    def test_source_drift_during_archive_preparation_installs_nothing(self):
        self.migrate()
        self.candidate()
        self.publish()

        def drift(*args):
            target = prepare_runtime(*args)
            (self.repo / "docs/later.md").write_text("Source drift\n")
            self.commit("Source drift")
            return target

        with patch("house.watch_recovery.prepare_runtime", side_effect=drift):
            self.assertFalse(self.install())
        self.assert_failed_install("clean main tip")

    def test_merge_interruption_is_recovered_by_the_coordinator(self):
        self.migrate()
        self.candidate()
        self.assertFalse(self.install(self.batch_due() - 1))  # Cache the source tip before the merge.
        with patch("house.integrate.save_result", side_effect=OSError("interrupted before integrated receipt")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self.publish()
        target = git(self.repo, "rev-parse", "HEAD")
        self.assertNotEqual(target, self.active["source_head"])
        path = self.private / "one/integration.json"
        interrupted = json.loads(path.read_text())
        self.assertEqual(interrupted["status"], "prepared")
        self.assertTrue(interrupted["review_install_pending"])
        self.assertEqual(renovation.pending(self.record.read_state()), [])
        self.assertFalse(self.install(self.batch_due() - 1))
        self.assertEqual(renovation.pending_review(self.record.read_state())["commit"], target)
        self.assertTrue(self.install())
        recovered = json.loads(path.read_text())
        self.assertEqual((recovered["status"], recovered["review_install"]["status"]), ("integrated", "queued"))
        self.assertNotIn("review_install_pending", recovered)
        self.assertFalse((self.private / "review-install-handoff.json").exists())

    def test_startup_recovers_fast_forward_before_finalizing_the_mailbox_reply(self):
        self.migrate()
        self.candidate()
        run = "a" * 32
        workspace = self.start_launched(run)
        argv = ["integrate", "one", "--as", "fresh-reviewer", "--publish"]
        job = mailbox_jobs.enqueue(self.record, run, argv, "publish-before-crash")
        path = self.private / "jobs" / job / "job.json"
        item = mailbox_jobs.read(path)
        item.update(status="running", pgid=23456)
        mailbox_jobs.write(path, item)
        with patch("house.integrate.test_sandbox.run", return_value=subprocess.CompletedProcess([], 0)), \
                patch("house.integrate.save_result", side_effect=OSError("stopped after the fast-forward")):
            with self.assertRaisesRegex(OSError, "stopped after the fast-forward"):
                execute(self.record, workspace, "fresh-reviewer", run, argv, item["requestid"])
        self.assertIsNone(known_result(self.record, "fresh-reviewer", run, argv, item["requestid"]))

        coordinator = Coordinator(Record(self.repo), Path(self.active["entry"]))
        recover_receipts = integrate.recover_review_installs

        def after_worker_stops(*args):
            kill.assert_called_once_with(23456)
            stopped.assert_called_once_with(23456)
            self.assertIsNone(mailbox_jobs.result(self.record, job))
            recover_receipts(*args)

        with patch("house.mailbox_jobs.group_members", return_value=["worker " + job]), \
                patch("house.mailbox_jobs.kill_group") as kill, \
                patch("house.mailbox_jobs.group_stopped", return_value=True) as stopped, \
                patch("house.integrate.recover_review_installs", side_effect=after_worker_stops), \
                patch("house.home.group_members", return_value=["native " + run]):
            self.assertEqual(coordinator.recover(), [])
        reply = mailbox_jobs.result(self.record, job)
        self.assertTrue(reply["ok"])
        self.assertEqual(reply["result"]["candidate_head"], git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual(reply["result"]["review_install"]["status"], "queued")

    def test_interruption_before_fast_forward_keeps_the_prepared_candidate(self):
        self.migrate()
        self.candidate()
        base = git(self.repo, "rev-parse", "HEAD")
        path = self.private / "one/integration.json"
        run = subprocess.run

        def interrupted(command, *args, **kwargs):
            if command[:3] == ["git", "merge", "--ff-only"]:
                self.assertTrue(json.loads(path.read_text())["review_install_pending"])
                raise OSError("stopped before fast-forward")
            return run(command, *args, **kwargs)

        with patch("house.integrate.subprocess.run", side_effect=interrupted):
            with self.assertRaisesRegex(OSError, "stopped before fast-forward"):
                self.publish()
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), base)
        self.assertFalse(self.install(self.batch_due() - 1))
        self.assertEqual(renovation.pending(self.record.read_state()), [])
        prepared = json.loads(path.read_text())
        self.assertEqual(prepared["status"], "prepared")
        self.assertNotIn("review_install_pending", prepared)
        self.assertEqual(self.publish()["review_install"]["status"], "queued")

    def test_lost_queue_reply_recovers_idempotently_and_replays_without_private_receipts(self):
        self.migrate()
        self.candidate()
        persist = integrate.persist_result

        def interrupted(path, receipt):
            if "review_install" in receipt:
                raise OSError("interrupted after the request")
            persist(path, receipt)

        with patch("house.integrate.persist_result", side_effect=interrupted):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self.publish()
        state, _, head = self.record.read()
        saved = json.loads((self.private / "one/integration.json").read_text())
        self.assertEqual(saved["status"], "integrated")
        self.assertTrue(saved["review_install_pending"])
        recovered = self.publish()
        self.assertEqual(recovered["review_install"]["status"], "queued")
        self.assertNotIn("review_install_pending", recovered)
        self.assertEqual(self.record.read()[2], head)
        (self.private / "one/integration.json").unlink()
        (self.private / "one/contribution.json").unlink()
        self.assertEqual(canonical(Record(self.repo).read_state()), canonical(state))

    def test_before_migration_publication_keeps_legacy_receipt_and_creates_no_request(self):
        self.candidate(name="house/view.py")
        receipt = self.publish()
        self.assertEqual(receipt["status"], "integrated")
        self.assertNotIn("review_install", receipt)
        self.assertNotIn("review_install_pending", receipt)
        state, events, head = self.record.read()
        self.assertEqual(renovation.pending(state), [])
        self.assertEqual(events[-1]["op"], "say")
        self.assertTrue(events[-1]["data"]["text"].startswith("house-integration-v1 "))
        self.assertEqual(canonical(Record(self.repo).read_state()), canonical(state))
        request = {"run": "one", "author": "author-one", "reviewer": "bob", "commit": receipt["candidate_head"],
                   "contribution": receipt["contribution"], "status": "queued", "files": {"house/example.py": "c" * 64}}
        with self.assertRaisesRegex(ValueError, "not enabled"):
            self.record.append("renovation-request", CONTROLLER, request, renovation.review_request_id("one"))
        self.assertEqual(self.record.read()[2], head)
        self.migrate()
        self.assertEqual(self.publish(), receipt)
        self.assertEqual(renovation.pending(self.record.read_state()), [])
