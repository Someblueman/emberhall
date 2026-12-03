"""Withdrawal gates and work projections on a disposable verified journal."""
from unittest.mock import patch

from house import body, home, life, maintenance, project_work, providers
from house.governance import canonical
from house.record import Record
from tests import test_course_correction, test_helper_staffing
from tests.support import HouseCase
from tests.test_explorer_dispatch_home import configure


class TaskWithdrawalTests(HouseCase):
    @classmethod
    def setUpClass(cls):
        class CourseFixture(test_course_correction.CourseMigrationTests):
            def enable(self):
                data = self.migration()
                data.pop("rule_base")
                self.h.event("owner-migrate", data)

        case = HouseCase()
        cls.addClassCleanup(case.doCleanups)
        case.setUp()
        cls.course = configure(case, CourseFixture)
        cls.bundle = case.record.bundle(case.root / "course.bundle")

    def setUp(self):
        super().setUp()
        self.repo = self.new_repo("withdrawal")
        self.record = Record(self.repo)
        self.record.restore(self.bundle["bundle"], self.bundle["anchor"])
        self.add_task("work")

    def activate(self):
        old = maintenance.protected_manifest(self.record.read_state())
        data = self.course.general(scope=providers.HOUSEKEEPING)
        data.pop("rule_base")
        self.record.append("owner-migrate", "alice", data | {
            "previous_manifest_sha256": maintenance.fingerprint(old),
            "protected_files": old | data["protected_files"]})

    def add_task(self, task, *, ready=True):
        self.record.append("task", "alice", {"task": task, "title": task,
            "description": "A bounded test", "ready": ready})

    def withdrawal(self, **extra):
        return {"task": "work", "expect": 0, "reason": "Superseded by the wider update", **extra}

    def start(self, run, **extra):
        self.record.append("life", life.CONTROLLER, test_helper_staffing.start_data(run, **extra))

    def stop(self, run):
        self.record.append("life", life.CONTROLLER, {"kind": "run-finish", "run": run,
            "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})

    def test_cli_is_gated_and_retry_replays_across_cold_and_warm_reads(self):
        args = ("withdraw", "work", "--as", "alice", "--expect", "0", "--reason", "Already delivered",
                "--request", "withdraw-work")
        self.assertIn("task withdrawal is not enabled", self.cli(*args, success=False))
        self.activate()
        self.record.read()
        first = self.cli(*args)
        self.assertFalse(first["replayed"])
        retry = self.cli(*args)
        self.assertTrue(retry["replayed"])
        self.assertEqual(first["sequence"], retry["sequence"])
        warm = self.record.read_state()
        self.assertEqual(canonical(warm), canonical(Record(self.repo).read_state()))
        self.assertEqual(warm["sequence"], first["sequence"])
        self.assertEqual(warm["tasks"]["work"]["withdrawn_by"], "alice")

    def test_any_awake_resident_can_withdraw_and_task_cannot_reopen(self):
        self.activate()
        self.record.append("withdraw", "bob", self.withdrawal())
        task = self.record.read_state()["tasks"]["work"]
        self.assertEqual((task["status"], task["ready"], task["generation"]), ("withdrawn", False, 1))
        self.assertEqual(task["withdrawal_reason"], "Superseded by the wider update")
        self.assertEqual(task["withdrawn_by"], "bob")
        self.rejected("ready", "alice", {"task": "work", "expect": 1, "ready": True}, "task is withdrawn")
        self.rejected("claim", "alice", {"task": "work", "expect": 1, "token": "new", "seconds": 60},
                      "task is withdrawn")
        self.rejected("life", "alice", {"kind": "help", "request": "late", "task": "work",
                                      "reason": "Help needed"}, "task is withdrawn")

    def test_invalid_requests_and_sleeping_resident_are_refused(self):
        self.activate()
        for reason in ("", " \n ", "x" * 2001, 10):
            with self.subTest(reason=repr(reason)[:20]):
                self.rejected("withdraw", "alice", self.withdrawal(reason=reason), "a withdrawal needs a reason")
        self.rejected("withdraw", "alice", self.withdrawal(task="missing"), "only an open, unclaimed task")
        self.rejected("withdraw", "alice", self.withdrawal(extra=True), "invalid withdrawal fields")
        self.rejected("withdraw", "alice", self.withdrawal(expect=1), "task generation changed")
        self.record.append("sleep", "bob", {"through": 0, "note": "Handoff"})
        self.rejected("withdraw", "bob", self.withdrawal(), "sleeping residents cannot withdraw tasks")

    def test_claimed_and_finished_tasks_are_refused(self):
        self.activate()
        self.record.append("claim", "alice", {"task": "work", "expect": 0, "token": "lease", "seconds": 60})
        self.rejected("withdraw", "bob", self.withdrawal(expect=1), "only an open, unclaimed task")
        expiry = self.record.read_state()["tasks"]["work"]["until"]
        with patch("house.record.time.time", return_value=expiry + 1):
            self.rejected("withdraw", "bob", self.withdrawal(expect=1), "only an open, unclaimed task")
        (self.repo / "proof.txt").write_text("Delivered")
        self.cli("finish", "work", "--as", "alice", "--token", "lease", "--result", "Delivered",
                 "--artifact", "proof.txt")
        self.rejected("withdraw", "bob", self.withdrawal(expect=1), "only an open, unclaimed task")

    def test_active_help_bound_run_refuses_withdrawal_until_it_stops(self):
        self.activate()
        self.record.append("life", "alice", {"kind": "help", "request": "build", "task": "work",
                                           "reason": "Build this task"})
        self.start("builder", help_request="build")
        self.rejected("withdraw", "bob", self.withdrawal(), "a resident was started for this task")
        self.stop("builder")
        self.record.append("withdraw", "bob", self.withdrawal())

    def test_open_review_refuses_withdrawal(self):
        for scope in (maintenance.HELPER_SCOPE, maintenance.DELIVERY_SCOPE):
            test_helper_staffing.migrate(self.record, scope)
        self.activate()
        self.start("source")
        self.stop("source")
        self.record.append("life", "alice", {"kind": "help", "request": "review", "task": "work",
            "review_run": "source", "reason": "Review the contribution", "agent": "codex", "model": "gpt-6-luna"})
        self.rejected("withdraw", "bob", self.withdrawal(), "this task carries an open source review")

    def test_construction_blocks_withdrawal_after_the_claim_is_released(self):
        self.activate()
        self.record.append("claim", "alice", {"task": "work", "expect": 0, "token": "lease", "seconds": 60})
        self.record.append("life", "alice", {"kind": "room-plan", "room": "study", "expect": 0, "floor": 0,
            "task": "work", "name": "Study", "purpose": "Read the journal", "reason": "Add a quiet room"})
        self.record.append("release", "alice", {"task": "work", "token": "lease", "note": "Plan recorded"})
        self.rejected("withdraw", "bob", self.withdrawal(expect=1), "a room is being built under this task")
        self.record.append("life", "alice", {"kind": "room-close", "room": "study", "expect": 1,
                                           "reason": "Use the archive instead"})
        self.record.append("withdraw", "bob", self.withdrawal(expect=1))

    def test_withdrawn_tasks_and_bound_help_leave_work_projections(self):
        for scope in (maintenance.CONTINUITY_SCOPE, maintenance.TARGETED_WAKE_SCOPE):
            test_helper_staffing.migrate(self.record, scope)
        self.activate()
        self.add_task("bound")
        self.start("target")
        target = "resident-target"
        self.record.append("arrive", target, {"name": "Rowan"})
        self.stop("target")
        self.record.append("life", "alice", {"kind": "help", "request": "build", "task": "bound",
            "reason": "Help with the bound task", "target_resident": target, "agent": "codex", "model": "gpt-6.1-sol"})

        before = self.record.read_state()
        self.assertIn("work", life.workload(before, before["at"])["ready_tasks"])
        self.assertTrue(project_work.available(before, "work", before["at"]))
        self.assertIn("work", self.cli("status", "--tasks")["tasks"])
        self.assertIn("work", {task["id"] for task in body.export(self.record)["frames"][-1]["tasks"]})
        self.assertIn("build", home.inspect(self.record)["pending_help"])
        self.assertIn("build", life.workload(before, before["at"])["pending_help"])
        self.assertIn("build", {item["id"] for item in self.cli("status", "--queue", "--as", target)["items"]})

        for task in ("work", "bound"):
            self.record.append("withdraw", "bob", self.withdrawal(task=task))
        state = self.record.read_state()
        self.assertNotIn("work", life.workload(state, state["at"])["ready_tasks"])
        self.assertNotIn("build", life.workload(state, state["at"])["pending_help"])
        self.assertFalse(project_work.available(state, "work", state["at"]))
        self.assertNotIn("work", self.cli("status", "--tasks")["tasks"])
        self.assertNotIn("work", {task["id"] for task in body.export(self.record)["frames"][-1]["tasks"]})
        self.assertNotIn("build", home.inspect(self.record)["pending_help"])
        self.assertNotIn("build", {item["id"] for item in self.cli("status", "--queue", "--as", target)["items"]})

        runtime = self.root / "inert.pyz"
        runtime.touch()
        coordinator = home.Coordinator(self.record, runtime)
        self.addCleanup(coordinator.close)
        coordinator.resolve_completed_help()
        state, events, _ = self.record.read()
        self.assertEqual(state["life"]["requests"]["build"]["status"], "resolved")
        self.assertEqual([event["data"]["reason"] for event in events
                          if event["data"].get("kind") == "help-resolved"], ["Bound task bound was withdrawn."])
