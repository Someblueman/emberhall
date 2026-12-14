"""Review retry scheduling against a disposable journal and real source rooms."""
import json
import os
import shutil
import subprocess
from unittest.mock import patch

from house import council, home, home_work, life, maintenance, providers, resident_actions, source_delivery, staffing
from house.integrate import contribution_source, inspect_contribution
from tests.support import HouseCase
from tests.test_helper_staffing import migrate
from tests.test_project_work import projects, start_data
from tests.test_wake_policy import approval as wake_approval


class HelpBackoffTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record = projects(self, supervised_owner=True)
        self.repo = self.record.root
        self.record.append("council-wake-authorize", "alice", wake_approval())
        for scope in (maintenance.BACKLOG_SCOPE, maintenance.CONTINUITY_SCOPE,
                      maintenance.PROJECT_WORK_SCOPE, maintenance.DELIVERY_SCOPE):
            migrate(self.record, scope)
        home_work.git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Fixture",
                      "-c", "user.email=fixture@local", "commit", "--allow-empty", "-qm", "Fixture source")
        self.base = home_work.git(self.repo, "rev-parse", "HEAD")
        self.upgrade(maintenance.COURSE_SCOPE)
        runtime = self.root / "inert.pyz"
        runtime.touch()
        self.coordinator = home.Coordinator(self.record, runtime)

    def upgrade(self, scope=providers.HELP_BACKOFF):
        state = self.record.read_state()
        manifest = maintenance.protected_manifest(state)
        extra = {}
        if scope == maintenance.COURSE_SCOPE:
            extra = dict.fromkeys(maintenance.COURSE_MODULES - manifest.keys(), "b" * 64)
        self.record.append("owner-migrate", "alice", {"scope": scope,
            "house": state["house_id"], "owner_id": council.OWNER_ID,
            "approval_sha256": maintenance.SOURCES.get(scope, "a" * 64),
            "source_head": self.base, "source_sha256": "b" * 64,
            "protected_files": manifest | extra, "previous_manifest_sha256": maintenance.fingerprint(manifest),
            "previous_runtime_sha256": "c" * 64, "runtime_sha256": "d" * 64,
            "test_output_sha256": "e" * 64, "test_count": 1})

    def start(self, run, **extra):
        self.record.append("life", life.CONTROLLER, start_data(run, source_head=self.base, **extra))

    def finish(self, run):
        self.record.append("life", life.CONTROLLER, {"kind": "run-finish", "run": run,
            "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 60})

    def candidate(self, run):
        self.start(run)
        private = self.coordinator.private
        room = home_work.room(self.record, private, run, self.base)
        (room / "note.txt").write_text(run + "\n")
        report = home_work.contribution(room, self.base, private / run / "contribution.json", journal_artifacts={})
        self.finish(run)
        return room, private / run / ("source-" + report["commit"] + ".git")

    def request(self, key, target):
        self.record.append("life", life.CONTROLLER, {"kind": "help", "request": key,
            "review_run": target, "reason": "Inspect stopped contribution"})

    def undecided(self, run, key):
        self.start(run, help_request=key, mode="review")
        self.finish(run)

    def next_start(self, at=None):
        if at is None:
            at = self.record.read_state()["at"]
        with patch("house.home.time.time", return_value=at), patch.object(
                self.coordinator, "start", return_value="selected") as start:
            result = self.coordinator.tick(poll=False)
        self.assertEqual(["selected"], result["started"])
        return start.call_args

    def test_backoff_from_end_and_capped(self):
        self.candidate("source")
        self.request("review", "source")
        self.upgrade()
        at = self.record.read_state()["at"]

        for count, hours in enumerate((0, 3, 6, 12, 24, 24), start=1):
            with self.subTest(count=count):
                run = f"attempt-{count}"
                with patch("house.record.time.time", return_value=at):
                    self.start(run, help_request="review", mode="review")
                    self.assertEqual({}, source_delivery.deferred_reviews(self.record, self.record.read_state(), at))
                with patch("house.record.time.time", return_value=at + 60):
                    self.finish(run)
                state = self.record.read_state()
                ended = state["life"]["runs"][run]["ended_at"]
                at = ended + hours * 3600
                if hours:
                    with patch("house.home.time.time", return_value=at - 1):
                        status = home.inspect(self.record)
                    self.assertEqual({"status": "waiting", "review_run": "source", "attempts": count,
                                      "retry_at": at}, status["deferred_reviews"]["review"])
                    self.assertNotIn("review", status["workload"]["pending_help"])
                self.assertEqual({}, source_delivery.deferred_reviews(self.record, state, at))
        self.assertEqual("review", self.next_start(at).args[1])

    def test_duplicate_request_waits_for_standing_reviewer(self):
        self.candidate("source")
        self.candidate("other-source")
        self.request("standing", "source")
        self.request("duplicate", "source")
        self.request("unrelated", "other-source")
        self.upgrade()
        self.start("reviewer", help_request="standing", mode="review")

        status = home.inspect(self.record)
        self.assertEqual("source", status["deferred_reviews"]["duplicate"]["review_run"])
        self.assertNotIn("duplicate", status["workload"]["pending_help"])
        self.assertEqual("unrelated", self.next_start().args[1])

        self.finish("reviewer")

        status = home.inspect(self.record)
        self.assertNotIn("duplicate", status["deferred_reviews"])
        self.assertIn("duplicate", status["workload"]["pending_help"])

    def test_active_reviewers_tolerates_legacy_request_without_run(self):
        runs = {"reviewer": {"status": "active", "resident": "bob", "started_sequence": 1}}
        legacy = {"review_run": "source", "status": "assigned", "resident": "alice"}
        only_legacy = {"life": {"runs": runs, "requests": {"legacy": legacy}}}
        self.assertEqual({}, source_delivery.active_reviewers(only_legacy))

        standing = {"review_run": "source", "status": "assigned", "resident": "bob", "run": "reviewer"}
        mixed = {"life": {"runs": runs, "requests": {"legacy": legacy, "standing": standing}}}
        self.assertEqual({"source": "bob"}, source_delivery.active_reviewers(mixed))

    def test_assigned_review_task_defers_other_routes_to_the_same_source(self):
        self.candidate("source")
        self.candidate("other-source")
        migrate(self.record, staffing.SCOPE)
        self.upgrade()
        for task, target in (("assigned-task", "source"), ("duplicate-task", "source"),
                             ("other-task", "other-source")):
            self.record.append("task", "alice", {"task": task, "title": "Review source",
                "description": "Review the stopped contribution", "ready": True,
                "helper": "review", "review_run": target})
        for task in ("assigned-task", "duplicate-task"):
            self.record.append("life", "alice", {"kind": "help", "request": task + "-help",
                "task": task, "reason": "Review the stopped contribution"})
        self.request("direct-help", "source")
        self.start("task-reviewer", help_request="assigned-task-help", mode="review")

        self.assertEqual({"source": "resident-task-reviewer"},
                         source_delivery.active_reviewers(self.record.read_state()))
        workload = home.inspect(self.record)["workload"]
        self.assertNotIn("direct-help", workload["pending_help"])
        self.assertNotIn("duplicate-task-help", workload["pending_help"])
        self.assertIn("other-task", workload["ready_tasks"])

        state = self.record.read_state()
        state["life"]["requests"].pop("duplicate-task-help")
        demand = life.workload(state, state["at"])
        self.assertIn("duplicate-task", demand["ready_tasks"])
        self.assertNotIn("duplicate-task", home.review_demand(
            state, demand, self.coordinator.private, False)["ready_tasks"])

        self.record.append("arrive", "resident-task-reviewer", {"name": "Task Reviewer"})
        self.start("observer")
        self.record.append("arrive", "resident-observer", {"name": "Observer"})
        self.record.append("life", life.CONTROLLER, {"kind": "run-launched", "run": "observer",
                                                     "pgid": os.getpid()})
        room = home_work.room(self.record, self.coordinator.private, "observer", self.base)
        inspect = ["integrate", "source", "--as", "resident-observer", "--inspect"]
        with self.assertRaisesRegex(ValueError, "Task Reviewer is already reviewing this change"):
            resident_actions.execute(self.record, room, "resident-observer", "observer", inspect, "inspect-busy")

        self.finish("task-reviewer")
        self.assertEqual({}, source_delivery.active_reviewers(self.record.read_state()))
        workload = home.inspect(self.record)["workload"]
        self.assertIn("direct-help", workload["pending_help"])
        self.assertIn("duplicate-task-help", workload["pending_help"])
        reply = resident_actions.execute(self.record, room, "resident-observer", "observer", inspect, "inspect-open")
        self.assertEqual("inspection", reply["status"])

    def test_backlog_review_task_appears_as_standing_assignment(self):
        state = {"life": {"runs": {"reviewer": {"status": "active", "resident": "bob",
                    "started_sequence": 1, "task": "review-task"}}},
                 "tasks": {"review-task": {"status": "open", "review_run": "source"}}}
        self.assertEqual({"source": "bob"}, source_delivery.active_reviewers(state))
        state["tasks"]["review-task"]["status"] = "done"
        self.assertEqual({}, source_delivery.active_reviewers(state))

    def test_old_migration_keeps_dispatch_and_new_migration_preserves_replay(self):
        self.start("missing")
        self.finish("missing")
        self.request("old-review", "missing")
        self.undecided("first", "old-review")
        self.undecided("second", "old-review")
        self.upgrade(providers.REVIEW_LOOP)
        previous = self.record.read_state()["life"]
        self.assertEqual("old-review", self.next_start().args[1])
        self.assertNotIn("deferred_reviews", home.inspect(self.record))

        self.upgrade()
        self.assertEqual(previous, self.record.read_state()["life"])
        # A controller admission remains valid even when the scheduler would defer it.
        self.undecided("manual", "old-review")
        self.assertEqual("pending", self.record.read_state()["life"]["requests"]["old-review"]["status"])

    def test_blocked_and_waiting_reviews_free_queue_for_a_retained_contribution(self):
        self.start("missing-report")
        self.finish("missing-report")
        self.request("blocked", "missing-report")
        self.candidate("cooling-source")
        self.request("waiting", "cooling-source")
        self.undecided("first", "waiting")
        self.undecided("second", "waiting")
        self.candidate("corrupt-report")
        (self.coordinator.private / "corrupt-report" / "contribution.json").write_text("{")
        self.request("corrupt", "corrupt-report")
        room, archive = self.candidate("missing-source")
        shutil.rmtree(room)
        shutil.rmtree(archive)
        room, _ = self.candidate("retained")
        shutil.rmtree(room)
        self.upgrade()

        with self.assertRaises(FileNotFoundError):
            inspect_contribution(self.record, "missing-report", "alice")
        with self.assertRaisesRegex(ValueError, "retained source is unavailable"):
            inspect_contribution(self.record, "missing-source", "alice")
        self.assertEqual("retained\n", inspect_contribution(self.record, "retained", "alice", "note.txt")["content"])
        status = home.inspect(self.record)["deferred_reviews"]
        self.assertEqual("blocked", status["blocked"]["status"])
        self.assertEqual("blocked", status["corrupt"]["status"])
        self.assertEqual("waiting", status["waiting"]["status"])
        self.assertEqual("source-review-retained", self.next_start().args[1])
        self.assertNotIn("source-review-missing-source", self.record.read_state()["life"]["requests"])

    def test_blocked_review_leaves_project_work_runnable(self):
        self.start("missing")
        self.finish("missing")
        self.request("blocked", "missing")
        self.record.append("task", "alice", {"task": "build", "title": "Build", "description": "A project fixture",
            "project": "earlier", "ready": True})
        self.upgrade()
        at = self.record.read_state()["at"]
        with patch("house.home.time.time", return_value=at):
            self.coordinator.record_focus("planner", "improve")
        start = self.next_start(at)
        self.assertIsNone(start.args[1])
        self.assertEqual("build", start.kwargs["task_id"])

    def test_tick_reuses_planning_probes_and_rechecks_them_next_tick(self):
        sources = ("first-source", "second-source", "third-source")
        for run in sources:
            room, _ = self.candidate(run)
            shutil.rmtree(room)
            self.request("review-" + run, run)
        self.upgrade()

        with patch.object(source_delivery, "review_evidence_wait",
                          wraps=source_delivery.review_evidence_wait) as probe:
            start = self.next_start()
            self.assertIn(start.args[1], {"review-" + run for run in sources})
            self.assertCountEqual(sources, [call.args[2] for call in probe.call_args_list])
            probe.reset_mock()
            self.next_start()
            self.assertCountEqual(sources, [call.args[2] for call in probe.call_args_list])

    def test_selected_review_rechecks_real_source_before_admission(self):
        room, _ = self.candidate("source")
        self.request("review", "source")
        self.upgrade()
        oid = home_work.git(room, "rev-parse", "HEAD:note.txt")
        blob = room / ".git" / "objects" / oid[:2] / oid[2:]
        real_start = self.coordinator.start

        def lose_evidence_before_start(*args, **kwargs):
            self.assertEqual("review", args[1])
            blob.unlink()
            return real_start(*args, **kwargs)

        with patch.object(self.coordinator, "start", side_effect=lose_evidence_before_start) as start, \
                patch.object(source_delivery, "review_evidence_wait",
                             wraps=source_delivery.review_evidence_wait) as probe, \
                patch.object(home, "source_head", side_effect=AssertionError("review reached admission")):
            result = self.coordinator.tick(poll=False)

        start.assert_called_once()
        self.assertEqual([], result["started"])
        self.assertEqual(["source", "source"], [call.args[2] for call in probe.call_args_list])
        self.assertEqual("pending", self.record.read_state()["life"]["requests"]["review"]["status"])

    def test_selected_review_bypasses_warm_probe_after_blob_corruption(self):
        room, _ = self.candidate("source")
        self.request("review", "source")
        self.upgrade()
        oid = home_work.git(room, "rev-parse", "HEAD:note.txt")
        blob = room / ".git" / "objects" / oid[:2] / oid[2:]
        original = blob.stat()
        real_start = self.coordinator.start

        def corrupt_evidence_before_start(*args, **kwargs):
            self.assertEqual("review", args[1])
            replacement = room / "corrupt-blob"
            replacement.write_bytes(b"\0" * original.st_size)
            os.utime(replacement, ns=(original.st_atime_ns, original.st_mtime_ns))
            replacement.replace(blob)
            return real_start(*args, **kwargs)

        with patch.object(self.coordinator, "start", side_effect=corrupt_evidence_before_start) as start, \
                patch.object(home, "source_head", side_effect=AssertionError("review reached admission")):
            rooms = set(self.coordinator.private.iterdir())
            result = self.coordinator.tick(poll=False)

        start.assert_called_once()
        self.assertEqual([], result["started"])
        self.assertEqual("pending", self.record.read_state()["life"]["requests"]["review"]["status"])
        self.assertFalse(any(path.is_dir() for path in set(self.coordinator.private.iterdir()) - rooms))

    def test_wait_for_current_inspection_evidence_across_restart(self):
        missing = {}
        for run in ("late", "other"):
            room, _ = self.candidate(run)
            oid = home_work.git(room, "rev-parse", "HEAD:note.txt")
            blob = room / ".git" / "objects" / oid[:2] / oid[2:]
            missing[run] = (blob, blob.read_bytes())
            blob.unlink()
            self.request("review-" + run, run)
        self.candidate("healthy")
        self.request("review-healthy", "healthy")
        self.upgrade()

        # Git can resolve the stopped HEAD and changed paths without either blob.
        contribution_source(self.record, "late", self.record.read_state())
        with self.assertRaisesRegex(ValueError, "contribution diff unavailable"):
            inspect_contribution(self.record, "late", "alice")
        self.assertEqual("review-healthy", self.next_start().args[1])
        self.start("healthy-reviewer", help_request="review-healthy", mode="review")

        self.coordinator = home.Coordinator(self.record, self.coordinator.runtime)
        private = self.coordinator.private
        report_path = private / "late" / "contribution.json"
        original = report_path.read_text()
        foreign = (private / "healthy" / "contribution.json").read_text()
        receipt = private / "late" / "integration.json"
        commit = json.loads(original)["commit"]
        report_path.write_text("{}")
        receipt.write_text(json.dumps({"run": "late", "status": "integrated"}))
        self.coordinator.resolve_completed_help()
        self.assertEqual("pending", self.record.read_state()["life"]["requests"]["review-late"]["status"])
        report_path.write_text(original)
        receipt.write_text(json.dumps({"run": "late", "status": "integrated",
                                       "contribution": json.loads(foreign)["commit"]}))
        self.coordinator.resolve_completed_help()
        self.assertEqual("pending", self.record.read_state()["life"]["requests"]["review-late"]["status"])
        self.assertEqual("Contribution diff is unavailable for inspection.",
                         home.inspect(self.record)["deferred_reviews"]["review-late"]["reason"])
        receipt.unlink()

        blob, content = missing["late"]
        blob.write_bytes(content)
        report_path.write_text(foreign)
        self.assertEqual("blocked", home.inspect(self.record)["deferred_reviews"]["review-late"]["status"])
        report_path.write_text(original)
        self.assertNotIn("review-late", home.inspect(self.record)["deferred_reviews"])
        blob.unlink()
        self.assertIn("review-late", home.inspect(self.record)["deferred_reviews"])
        blob.write_bytes(content)
        with patch("house.integrate.probe_inspection_diff",
                   side_effect=subprocess.TimeoutExpired("git diff", 2)):
            self.assertEqual("blocked", home.inspect(self.record)["deferred_reviews"]["review-late"]["status"])
        self.assertEqual("review-late", self.next_start().args[1])
        with self.assertRaisesRegex(ValueError, "source reviewer must be independent"):
            self.start("author-attempt", resident="resident-late", help_request="review-late", mode="review")
        self.start("late-reviewer", help_request="review-late", mode="review")
        self.assertNotIn("review-late", home.inspect(self.record)["workload"]["pending_help"])
        receipt.write_text(json.dumps({"run": "late", "status": "prepared", "contribution": commit}))
        self.coordinator.resolve_completed_help()
        self.assertEqual("assigned", self.record.read_state()["life"]["requests"]["review-late"]["status"])
        receipt.write_text(json.dumps({"run": "late", "status": "integrated", "contribution": commit}))
        self.coordinator.resolve_completed_help()
        life_state = self.record.read_state()["life"]
        requests = life_state["requests"]
        self.assertEqual({"review-late", "review-other", "review-healthy"}, set(requests))
        self.assertEqual("resolved", requests["review-late"]["status"])
        self.assertEqual("pending", requests["review-other"]["status"])
        self.assertEqual(["late-reviewer"], [run for run, item in life_state["runs"].items()
                                            if item.get("help_request") == "review-late"])
