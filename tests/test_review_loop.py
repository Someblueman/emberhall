"""Review-loop migration against disposable journals and private source rooms."""
import hashlib
import json
from unittest.mock import patch

from house import council, home, home_work, life, maintenance, project_work, providers, source_delivery
from house.model import apply_event
from house.record import Record
from tests.support import HouseCase
from tests.test_helper_staffing import migrate
from tests.test_project_work import projects, start_data
from tests.test_wake_policy import approval as wake_approval


class ReviewLoopTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record = projects(self, supervised_owner=True)
        self.repo = self.record.root
        self.record.append("council-wake-authorize", "alice", wake_approval())
        for scope in (maintenance.BACKLOG_SCOPE, maintenance.CONTINUITY_SCOPE,
                      maintenance.PROJECT_WORK_SCOPE, maintenance.DELIVERY_SCOPE):
            migrate(self.record, scope)
        (self.repo / "evidence").mkdir()
        (self.repo / "evidence/old.md").write_text("Old note\n")
        home_work.git(self.repo, "add", "evidence/old.md")
        home_work.git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Fixture",
                      "-c", "user.email=fixture@local", "commit", "-qm", "Fixture source")
        self.base = home_work.git(self.repo, "rev-parse", "HEAD")
        self.upgrade(maintenance.COURSE_SCOPE)
        self.runtime = self.root / "inert.pyz"
        self.runtime.touch()
        self.coordinator = home.Coordinator(self.record, self.runtime)

    def upgrade(self, scope=providers.REVIEW_LOOP):
        state = self.record.read_state()
        manifest = maintenance.protected_manifest(state)
        extra = {}
        if scope == maintenance.COURSE_SCOPE:
            extra = {name: "b" * 64 for name in maintenance.COURSE_MODULES - manifest.keys()}
        self.record.append("owner-migrate", "alice", {"scope": scope,
            "house": state["house_id"], "owner_id": council.OWNER_ID,
            "approval_sha256": maintenance.SOURCES.get(scope, "a" * 64),
            "source_head": self.base, "source_sha256": "b" * 64,
            "protected_files": manifest | extra, "previous_manifest_sha256": maintenance.fingerprint(manifest),
            "previous_runtime_sha256": "c" * 64, "runtime_sha256": "d" * 64,
            "test_output_sha256": "e" * 64, "test_count": 1})

    def start(self, run, **data):
        self.record.append("life", life.CONTROLLER, start_data(run) | {"source_head": self.base} | data)

    def finish(self, run):
        self.record.append("life", life.CONTROLLER, {"kind": "run-finish", "run": run,
            "outcome": "interrupted", "exit_code": None, "usage": {}, "elapsed_seconds": 1})

    def task(self, key, project, *, ready=True, **metadata):
        self.record.append("task", "alice", {"task": key, "title": key, "description": "A bounded fixture",
            "ready": ready, "project": project, **metadata})

    def capture(self, run, mode, *, edit=False, delete=False, mixed=False):
        self.start(run, mode=mode)
        (self.coordinator.private / run).mkdir()
        workspace = home_work.room(self.record, self.coordinator.private, run, self.base)
        (workspace / "evidence/note.md").write_text("Mailbox did not return\n")
        (workspace / "research").mkdir()
        (workspace / "research/detail.json").write_text("{}\n")
        if edit:
            (workspace / "evidence/old.md").write_text("Changed note\n")
        if delete:
            (workspace / "evidence/old.md").unlink()
        if mixed:
            (workspace / "runtime.py").write_text("VALUE = 1\n")
        self.coordinator.finish(run, {"outcome": "interrupted", "exit_code": None, "usage": {}, "elapsed_seconds": 1})
        path = self.coordinator.private / run / "contribution.json"
        return json.loads(path.read_text())

    def test_review_notes_stay_private_but_mixed_changes_and_work_notes_queue(self):
        old = self.capture("old-review", "review")
        self.assertEqual("pending-review", old["status"])
        source_delivery.queue_review(self.record, self.coordinator.private)
        self.assertIn("source-review-old-review", self.record.read_state()["life"]["requests"])
        self.record.append("life", life.CONTROLLER, {"kind": "help-resolved", "request": "source-review-old-review",
            "reason": "Fixture review complete"})
        self.assertEqual("pending-review", self.capture("unqueued-review", "review")["status"])
        self.upgrade()
        self.assertIn("unqueued-review", self.coordinator.reclassify_recorded()["recorded"])

        note = self.capture("new-review", "review")
        self.assertEqual(home_work.PRIVATE_REVIEW_NOTE, note["status"])
        self.assertEqual({"evidence/note.md", "research/detail.json"}, set(note["paths"]))
        archive = self.coordinator.private / "new-review" / ("source-" + note["commit"] + ".git")
        self.assertEqual("Mailbox did not return", home_work.git(archive, "show", "HEAD:evidence/note.md"))

        for run, mode, options in (("mixed-review", "review", {"mixed": True}),
                                   ("edited-note", "review", {"edit": True}),
                                   ("deleted-note", "review", {"delete": True}),
                                   ("work-note", "work", {})):
            with self.subTest(run=run):
                self.assertEqual("pending-review", self.capture(run, mode, **options)["status"])
                source_delivery.queue_review(self.record, self.coordinator.private)
                state = self.record.read_state()
                self.assertIn("source-review-" + run, state["life"]["requests"])
                self.assertNotIn("source-review-new-review", state["life"]["requests"])
                self.assertNotIn("source-review-unqueued-review", state["life"]["requests"])
                self.record.append("life", life.CONTROLLER, {"kind": "help-resolved", "request": "source-review-" + run,
                    "reason": "Fixture review complete"})

    def test_submodule_update_needs_review_even_when_git_config_hides_it(self):
        git = home_work.git
        commit = ("-c", "commit.gpgsign=false", "-c", "user.name=Fixture", "-c", "user.email=fixture@local", "commit")
        git(self.repo, "update-index", "--add", "--cacheinfo", f"160000,{self.base},vendor")
        git(self.repo, *commit, "-qm", "Add gitlink")
        base = git(self.repo, "rev-parse", "HEAD")
        (self.repo / "vendor").mkdir()
        git(self.repo, "update-index", "--cacheinfo", f"160000,{base},vendor")
        note = "evidence/review.md"
        body = b"Fixture review note\n"
        (self.repo / note).write_bytes(body)
        git(self.repo, "add", note)
        git(self.repo, *commit, "-qm", "Update gitlink and add review note")
        git(self.repo, "config", "diff.ignoreSubmodules", "all")
        self.assertEqual(note, git(self.repo, "diff", "--name-only", base, "HEAD"))

        destination = self.coordinator.private / "gitlink-review" / "contribution.json"
        report = home_work.contribution(self.repo, base, destination, private_review_notes=True, wide_reports=True,
            journal_artifacts={note: {"sha256": hashlib.sha256(body).hexdigest()}})
        self.assertEqual("pending-review", report["status"])
        self.assertEqual({note, "vendor"}, set(report["paths"]))

    def tick_one(self, index):
        def admit(agent, help_id, **kwargs):
            run = f"turn-{index}"
            model = kwargs.get("helper_model") or providers.default(self.record.read_state(), agent)
            data = {"help_request": help_id, "mode": "review"} if help_id else {"mode": "work"}
            if kwargs.get("backlog"):
                data.update(backlog=True, task=kwargs["task_id"], task_generation=kwargs["task_generation"])
            if "planning_project" in kwargs:
                data.update(resident="resident-planner", planning_project=kwargs["planning_project"])
            self.start(run, agent=agent, model=model, **data)
            return run  # Stop the tick after one real admission, before any native launch.

        with patch.object(self.coordinator, "start", side_effect=admit):
            result = self.coordinator.tick(poll=False)
        self.assertEqual([f"turn-{index}"], result["started"])
        return self.record.read_state()["life"]["runs"][f"turn-{index}"]

    def test_project_starts_every_third_admission_with_constant_reviews_across_restart(self):
        self.task("source-task", "earlier")
        self.task("build", "earlier")
        self.task("parked", "later", ready=False)
        self.start("source", backlog=True, task="source-task", task_generation=0)
        self.finish("source")
        self.record.append("ready", "alice", {"task": "source-task", "expect": 0, "ready": False})

        def turn(index):
            key = f"review-{index}"
            self.record.append("life", life.CONTROLLER, {"kind": "help", "request": key,
                "review_run": "source", "reason": "Continuously replenished review"})
            item = self.tick_one(index)
            self.finish(f"turn-{index}")
            if item.get("help_request"):
                self.record.append("life", life.CONTROLLER, {"kind": "help-resolved",
                    "request": item["help_request"], "reason": "Fixture review complete"})
            return item

        self.assertEqual(["review"] * 3, [turn(i)["mode"] for i in range(3)])
        before = self.record.read_state()["life"]["runs"]
        self.upgrade()
        self.start("unassigned-work")
        state = self.record.read_state()
        self.assertEqual([], life.workload(state, state["at"])["uncovered_task_ids"])
        actual = []
        for i in range(3, 9):
            if i == 5:
                self.record = Record(self.repo)
                self.coordinator = home.Coordinator(self.record, self.runtime)
            item = turn(i)
            actual.append((item["mode"], item.get("building_project")))
        self.assertEqual([("review", None), ("review", None), ("work", "earlier")] * 2, actual)
        state, events, _ = self.record.read()
        self.assertEqual(before, {key: state["life"]["runs"][key] for key in before})
        replay = None
        for event in events:
            replay = apply_event(replay, event)
        self.assertEqual(state, replay)
        self.record.append("ready", "alice", {"task": "build", "expect": 0, "ready": False})
        self.assertEqual(["review"] * 4, [turn(i)["mode"] for i in range(9, 13)])

    def fill_ordinary_roster(self):
        migrate(self.record, maintenance.HELPER_SCOPE)
        self.upgrade(providers.REVIEW_LOAD)
        self.upgrade()
        for index in (1, 2):
            self.start(f"prior-review-{index}", mode="review")
            self.finish(f"prior-review-{index}")
        for index in (1, 2, 3):
            key = f"ordinary-{index}"
            self.record.append("life", life.CONTROLLER, {"kind": "help", "request": key, "reason": "Occupied"})
            self.start(key, help_request=key)
        self.record.append("life", life.CONTROLLER, {"kind": "help", "request": "queued-review",
            "review_run": "prior-review-1", "reason": "Review the stopped contribution"})

    def test_full_ordinary_roster_uses_a_project_helper_or_continues_reviews(self):
        self.fill_ordinary_roster()
        self.task("build", "earlier")
        self.task("parked", "later", ready=False)

        review = self.tick_one(1)
        self.assertEqual(("review", "queued-review"), (review["mode"], review["help_request"]))
        self.finish("turn-1")
        self.record.append("ready", "alice", {"task": "build", "expect": 0, "ready": True, "helper": "build"})

        builder = self.tick_one(2)
        self.assertEqual(("work", "build", "earlier"),
                         (builder["mode"], builder["task"], builder["building_project"]))
        self.assertIn(builder["model"], home.staffing.HELPER_MODELS)

    def test_due_project_helper_starts_while_a_reviewer_occupies_capacity(self):
        self.fill_ordinary_roster()
        self.task("build", "earlier", helper="build")
        self.start("active-review", mode="review", help_request="queued-review")
        self.record.append("life", life.CONTROLLER, {"kind": "help", "request": "next-review",
            "review_run": "prior-review-2", "reason": "Review another stopped contribution"})

        builder = self.tick_one(1)
        self.assertEqual(("work", "build"), (builder["mode"], builder.get("task")))
        self.assertIn(builder["model"], home.staffing.HELPER_MODELS)
        state = self.record.read_state()["life"]
        self.assertEqual("active", state["runs"]["active-review"]["status"])
        self.assertEqual("pending", state["requests"]["next-review"]["status"])

    def test_due_project_helper_skips_a_request_with_a_cooling_model(self):
        self.upgrade(life.QUOTA_REST)
        self.fill_ordinary_roster()
        self.task("named-task", "earlier", helper="build")
        self.task("ready-task", "later", helper="build")
        self.record.append("life", life.CONTROLLER, {"kind": "help", "request": "named-helper",
            "task": "named-task", "agent": "codex", "model": "gpt-6-luna", "reason": "Use this specific model"})
        self.record.append("life", life.CONTROLLER, {"kind": "budget", "agent": "codex", "model": "gpt-6-luna",
            "until": self.record.read_state()["at"] + 3600, "reason": "Fixture model cooldown"})

        builder = self.tick_one(1)
        self.assertEqual(("work", "ready-task", "gpt-6.1-terra"),
                         (builder["mode"], builder.get("task"), builder["model"]))
        requests = self.record.read_state()["life"]["requests"]
        self.assertEqual("pending", requests["named-helper"]["status"])
        self.assertEqual("pending", requests["queued-review"]["status"])

    def test_taskless_project_wakes_its_owner_once_and_stops_after_first_task(self):
        self.task("parked", "later", ready=False)
        state = self.record.read_state()
        self.assertNotIn("planning_projects", life.workload(state, state["at"]))
        self.rejected("life", life.CONTROLLER, start_data("pre-planner") | {"resident": "resident-planner",
            "planning_project": "earlier"}, "invalid life fields")
        self.upgrade()
        state = self.record.read_state()
        self.assertEqual({"earlier": ("codex", "gpt-6.1-sol")}, life.workload(state, state["at"])["planning_projects"])
        state["life"]["budgets"]["codex"] = {"until": state["at"] + 60}
        self.assertEqual({}, life.workload(state, state["at"])["planning_projects"])

        def end_before_launch(*args, **kwargs):
            current = self.record.read_state()
            self.assertIsNone(project_work.planning_route(current, "earlier", current["at"]))
            self.assertIsNone(self.coordinator.start("codex", planning_project="earlier"))
            self.task("first-slice", "earlier")
            raise ValueError("Stop before launching any native process")

        with patch("house.providers.command", side_effect=end_before_launch) as command, \
                patch("house.home.time.time", return_value=state["at"]):
            result = self.coordinator.tick(poll=False)
        command.assert_called_once()
        run, = result["started"]
        state = self.record.read_state()
        item = state["life"]["runs"][run]
        self.assertEqual(("work", "resident-planner", "earlier"),
                         (item["mode"], item["resident"], item["planning_project"]))
        prompt = (self.coordinator.private / run / "prompt.txt").read_text()
        self.assertIn("Your project earlier has no tasks. Plan its first building slice", prompt)
        self.assertIn("--project earlier and --ready", prompt)
        self.assertEqual({}, life.workload(state, state["at"])["planning_projects"])
        self.assertIsNone(project_work.planning_route(state, "earlier", state["at"] + 3600))

    def test_planning_retries_back_off_and_an_active_plan_blocks_another_owner(self):
        self.upgrade()
        planning = {"resident": "resident-planner", "planning_project": "earlier"}
        self.start("plan-one", **planning)
        state = self.record.read_state()
        # A transfer can leave the previous owner's planning run active.
        state["life"]["runs"]["plan-one"]["resident"] = "previous-owner"
        self.assertTrue(life.return_eligible(state, "resident-planner", "codex", "gpt-6.1-sol", state["at"]))
        self.assertIsNone(project_work.planning_route(state, "earlier", state["at"]))

        self.finish("plan-one")
        state = self.record.read_state()
        ended = state["life"]["runs"]["plan-one"]["ended_at"]
        self.assertIsNone(project_work.planning_route(state, "earlier", ended + 3 * 3600 - 1))
        self.assertEqual(("codex", "gpt-6.1-sol"), project_work.planning_route(state, "earlier", ended + 3 * 3600))

        # The journal must still accept immediate retries recorded under the old scheduler.
        self.start("plan-two", **planning)
        self.finish("plan-two")
        state = Record(self.repo).read_state()
        ended = state["life"]["runs"]["plan-two"]["ended_at"]
        self.assertIsNone(project_work.planning_route(state, "earlier", ended + 6 * 3600 - 1))
        self.assertEqual(("codex", "gpt-6.1-sol"), project_work.planning_route(state, "earlier", ended + 6 * 3600))

    def test_workload_skips_taskless_projects_with_missing_or_unknown_owners(self):
        self.upgrade()
        state = self.record.read_state()
        projects = state["shelf"]["projects"]
        del projects["earlier"]["owner"]
        projects["later"]["owner"] = "departed-resident"
        self.assertEqual({}, life.workload(state, state["at"])["planning_projects"])
