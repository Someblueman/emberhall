"""Reasoned admissions on disposable journals with inert native processes."""
import json
import time
import unittest
from unittest.mock import patch

from house import home, integrate, life, mailbox, maintenance, project_work, providers, renovation, shelf, source_delivery, staffing, stay
from house.files import workspace_path
from house.home_work import git
from house.model import apply_event
from house.record import Record
from house.work_metrics import ASSIGNMENT_PREFIX
from tests import test_efficiency, test_home, test_house_work
from tests.test_helper_staffing import migrate
from tests.test_open_research import PART
from tests.test_project_work import projects, start_data
from tests.test_wake_policy import approval as wake_approval


class ReasonedWakeTests(unittest.TestCase):
    upgrade = test_efficiency.EfficiencyTests.upgrade
    finish_task = test_efficiency.EfficiencyTests.finish

    def setUp(self):
        self.fixture = test_home.HomeTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.record = projects(self.fixture)
        root = self.record.root
        (root / "source.txt").write_text("base\n")
        git(root, "add", "source.txt")
        git(root, "-c", "commit.gpgsign=false", "-c", "user.name=Test", "-c", "user.email=test@local",
            "commit", "-m", "Initial source")
        self.record.append("council-wake-authorize", "alice", wake_approval())
        for scope in (maintenance.BACKLOG_SCOPE, maintenance.CONTINUITY_SCOPE, maintenance.PROJECT_WORK_SCOPE,
                      maintenance.EXPLORER_SCOPE):
            migrate(self.record, scope)
        for scope in (maintenance.KEEP_MOVING_SCOPE, maintenance.COURSE_SCOPE, shelf.OPEN_RESEARCH,
                      shelf.WORTH_BUILDING, shelf.WHO_ASKED, shelf.HIGHER, shelf.SHARED, shelf.LONE, shelf.MOMENTUM,
                      shelf.HOUSE_WORK, shelf.HOUSE_SLOTS, shelf.HOUSE_REPAIRS,
                      shelf.HOUSE_WORK_MATTERS, project_work.STAGED_MILESTONES, providers.HOUSEKEEPING):
            self.upgrade(scope)
        for resident, kind in (("bob", "codex"), ("carol", "muse"), ("dana", "opencode")):
            self.record.append("life", resident, {"kind": "identity", "agent": kind, "model": providers.DEFAULTS[kind]})
        # Start at an exact second so scout interval checks cannot round down.
        self.now = 1000.0
        self.wall = self.record.read_state()["at"]
        self.clock = self.enterContext(patch.object(home, "time", wraps=time))
        self.clock.monotonic.side_effect = lambda: self.now
        self.clock.time.side_effect = lambda: max(self.wall, time.time())
        self.enterContext(patch.object(home, "group_stopped", return_value=True))
        self.coordinator = home.Coordinator(self.record, self.fixture.runtime)
        self.addCleanup(self.coordinator.close)
        self.enterContext(patch.object(self.coordinator, "disk_low", return_value=False))

    def activate(self):
        self.upgrade(project_work.REASONED_WAKES)
        self.coordinator._empty_improve_runs = home.IMPROVE_BACKOFF_THRESHOLD
        self.coordinator._last_improve_start = self.now

    def activate_ballot_work(self):
        state = self.record.read_state()
        sequence = state["maintenance"]["migrations"][project_work.REASONED_WAKES]["sequence"]
        old = maintenance.protected_manifest(state)
        self.record.append("owner-migrate", "alice", self.record.read_event(sequence)["data"] | {
            "scope": maintenance.BALLOT_SCOPE, "approval_sha256": maintenance.SOURCES[maintenance.BALLOT_SCOPE],
            "protected_files": old | {"house/ballot_work.py": "b" * 64},
            "previous_manifest_sha256": maintenance.fingerprint(old),
        })

    def shelf_event(self, kind, actor="alice", **data):
        self.record.append("shelf", actor, {"kind": kind, **data})

    def offer_ideas(self, *, keep_both=False):
        self.shelf_event("explore-start", round="house-draft", token="draft", seconds=60,
                         expect=self.record.read_state()["shelf"]["generation"])
        self.shelf_event("explore-publish", round="house-draft", token="draft", ideas=[
            test_house_work.house_idea(key) for key in ("timing", "testing")])
        for key in (("timing", "testing") if keep_both else ("timing",)):
            for resident in ("bob", "carol", "dana"):
                self.shelf_event("idea-second", actor=resident, idea=key, verdict="keep",
                                 finding=PART)
        self.wall = self.record.read_state()["at"] + 6 * 3600
        with patch("house.record.time.time", return_value=self.wall):
            self.record.append("say", "alice", {"text": "The choice wait has elapsed."})

    def choice(self, key, candidates=("timing",), owner="alice", winner=None):
        self.shelf_event("choice-open", actor=owner, choice=key, slot="house", milestones={
            item: {"milestone": f"Verify {item}"} for item in candidates})
        if winner is not None:
            for voter in ("bob", "carol", "dana"):
                self.shelf_event("choice-vote", actor=voter, choice=key, idea=winner, reason="Useful fixture")

    def task(self, key, actor="alice", **fields):
        self.record.append("task", actor, {"task": key, "title": key, "description": "Bounded fixture", **fields})

    def started(self):
        return self.coordinator.tick(poll=False)["started"]

    def run_item(self, run):
        return self.record.read_state()["life"]["runs"][run]

    def stop_fixture(self, run):
        self.record.append("life", life.CONTROLLER, {"kind": "run-finish", "run": run, "outcome": "success",
                                                     "exit_code": 0, "usage": {}, "elapsed_seconds": 1})

    def finish(self, run):
        if running := self.coordinator.running.get(run):
            running.process.wait(timeout=15)
            self.assertIn(run, self.coordinator.reap())
        self.assertEqual("completed", self.run_item(run)["status"])

    def stopped_resident(self, run, **fields):
        item = start_data(run) | fields
        self.record.append("life", life.CONTROLLER, item)
        self.record.append("arrive", item["resident"], {"name": run.title()})
        self.record.append("sleep", item["resident"], {"through": self.record.read_state()["sequence"], "note": "Ready"})
        self.stop_fixture(run)
        return item["resident"]

    def contribution(self, project, run="source"):
        resident = "resident-" + run
        self.record.append("life", life.CONTROLLER, start_data(run))
        self.record.append("arrive", resident, {"name": run.title()})
        self.task(run + "-proof", actor=resident, project=project)
        self.finish_task(run + "-proof", resident, "source.txt")
        self.stop_fixture(run)

    def queue_install(self, run, commit):
        receipt = {"run": run, "actor": "alice", "status": "integrated", "test_exit": 0,
                   "base": "a" * 40, "contribution": "b" * 40, "candidate_head": commit}
        self.record.append("say", "alice", {"text": project_work.INTEGRATION_NOTICE + json.dumps(receipt),
                                             project_work.SOURCE_CHANGE: True}, "integrated-for-review-install:" + run)
        request = renovation.review_request_id(run)
        self.record.append("renovation-request", life.CONTROLLER, {"run": run, "author": "resident-" + run,
            "reviewer": "alice", "contribution": receipt["contribution"], "commit": commit,
            "status": "queued", "files": {"house/home.py": "d" * 64}}, request)
        return request

    def review_help(self, task, source="source"):
        self.task(task, ready=True, helper="review", review_run=source)
        return self.record.append("life", "alice", {"kind": "help", "request": task + "-help", "task": task,
                                                    "reason": "Review the change"})

    def test_before_scope_starts_an_unassigned_improve_after_scope_leaves_place_empty(self):
        run, = self.started()
        self.assertEqual("improve", self.coordinator.focus_record()["focus"])
        self.assertNotIn("wake_reason", self.run_item(run))
        self.finish(run)
        self.activate()
        with patch.object(self.coordinator, "start", wraps=self.coordinator.start) as start:
            self.assertEqual([], self.started())
            start.assert_not_called()
        self.assertIsNone(self.coordinator.start("codex"))

    def test_whole_pieces_switches_the_builder_brief_and_mailbox_without_rewriting_the_prefix(self):
        self.offer_ideas()
        self.choice("measure", winner="timing")
        for scope in (providers.EFFICIENCY, shelf.DEEP_RUNS, staffing.LIGHT, providers.INSTALL_AFTER_REVIEW):
            self.upgrade(scope)
        self.activate()
        self.upgrade(project_work.INSTALL_WAIT)
        run, = self.started()
        resident = self.run_item(run)["resident"]
        workspace = workspace_path(self.record, run)
        old = (self.coordinator.private / run / "prompt.txt").read_text()
        for line in ("Finish one task, hand off and sleep", "When your piece is done, finish and sleep",
                     "Finish or release your project task", "Open one bounded --project measure"):
            self.assertIn(line, old)
        self.assertNotIn(home.WHOLE_PIECE_GUIDANCE, old)
        self.assertIn("bounded piece", home.house_work_line(self.record.read_state()))
        self.assertIn("one bounded --project task", home.house_fallback(self.record.read_state()))

        before, prefix, _ = self.record.read()
        self.upgrade(project_work.WHOLE_PIECES)
        state, events, _, replayed = Record(self.record.root).read_with_replay_base(len(prefix))
        self.assertEqual(before, replayed)
        self.assertEqual(prefix, events[:len(prefix)])
        self.assertEqual(before["life"], state["life"])
        prompt = self.coordinator.prompt(state, run, resident, workspace, workspace / ".house-client", None)
        for line in (home.WHOLE_PIECE_GUIDANCE.strip(), "outcome, owned files and acceptance check",
                     "before 40 minutes", "milestone piece with --project measure --ready"):
            self.assertIn(line, prompt)
        for line in ("Finish one task, hand off and sleep", "When your piece is done, finish and sleep",
                     "Finish or release your project task", "Open one bounded --project measure"):
            self.assertNotIn(line, prompt)
        self.assertEqual(1, prompt.count("up to about 60 minutes"))
        self.assertIn("coherent milestone piece", home.house_fallback(state))

        self.record.append("arrive", resident, {"name": "Builder"})
        self.task("build", actor=resident, project="measure")
        self.finish_task("build", resident, "source.txt")
        state = self.record.read_state()
        with (mailbox.directory(self.coordinator.private, run, "mailbox", create=True) as receipts,
              patch("house.stay.time.time", return_value=state["at"])):
            def sleep(request):
                key = mailbox.alias_id(request)
                argv = ["sleep", "--as", resident, "--through", str(state["sequence"]), "--note", "Handoff",
                        "--request", request]
                return mailbox.process(self.record, workspace, resident, run, key,
                                       {"version": 1, "id": key, "argv": argv}, receipts)

            refused = sleep("first-sleep")
            self.assertFalse(refused["ok"])
            self.assertIn("next milestone piece on project measure", refused["error"])
            self.assertEqual(state["sequence"], self.record.read_state()["sequence"])
            self.assertEqual(refused, sleep("first-sleep"))
            self.task("follow-up", actor=resident, project="measure")
            self.finish_task("follow-up", resident, "tests/check.txt")
            state = self.record.read_state()
            self.assertTrue(sleep("second-sleep")["ok"])
        self.finish(run)

    def test_backlog_start_binds_an_available_nonproject_task_after_install_wait(self):
        self.activate()
        self.task("ordinary", ready=True)
        old, = self.started()
        self.assertTrue(self.run_item(old)["backlog"])
        self.assertNotIn("task", self.run_item(old))
        self.assertNotIn("wake_reason", self.run_item(old))
        self.finish(old)

        self.upgrade(project_work.INSTALL_WAIT)
        self.assertIsNone(self.coordinator.start("codex", backlog=True))
        self.assertEqual(1, len(life.workload(self.record.read_state(), self.wall)["uncovered_task_ids"]))
        with patch.object(project_work, "available", return_value=False):
            self.assertEqual([], self.started(), "a backlog count cannot start a run without a claimable task")
        bound, = self.started()
        self.assertEqual("ordinary", self.run_item(bound)["task"])
        self.assertEqual(0, self.run_item(bound)["task_generation"])
        self.assertEqual([], self.started(), "the bound start reserves this generation")
        self.finish(bound)

    def test_ordinary_builder_on_helper_marked_build_gets_whole_piece_continuation(self):
        self.offer_ideas()
        self.choice("measure", winner="timing")
        migrate(self.record, maintenance.HELPER_SCOPE)
        for scope in (providers.EFFICIENCY, shelf.DEEP_RUNS, providers.INSTALL_AFTER_REVIEW, project_work.INSTALL_WAIT):
            self.upgrade(scope)
        self.activate()
        self.task("piece", project="measure", ready=True, helper="build")
        run, = self.started()
        item = self.run_item(run)
        self.assertEqual("piece", item["task"])
        self.assertFalse(staffing.helper(item))
        old = (self.coordinator.private / run / "prompt.txt").read_text()
        self.assertIn("Finish one task, hand off and sleep", old)

        self.upgrade(project_work.WHOLE_PIECES)
        resident = item["resident"]
        workspace = workspace_path(self.record, run)
        prompt = self.coordinator.prompt(self.record.read_state(), run, resident, workspace, workspace / ".house-client", None)
        self.assertIn(home.WHOLE_PIECE_GUIDANCE.strip(), prompt)
        self.assertNotIn("Finish one task, hand off and sleep", prompt)
        self.record.append("arrive", resident, {"name": "Builder"})
        self.finish_task("piece", resident, "source.txt")
        state, events, _ = self.record.read()
        self.assertIn("next milestone piece on project measure",
                      stay.refusal(state, events, run, "Handoff", state["at"], 0))
        self.finish(run)

    def test_unassignable_ready_review_leaves_room_for_later_work_and_council(self):
        self.activate()
        self.upgrade(project_work.INSTALL_WAIT)
        self.upgrade(providers.COUNCIL_TURN)
        migrate(self.record, maintenance.HELPER_SCOPE)
        self.stopped_resident("source")
        self.task("review", ready=True, helper="review", review_run="source")
        self.task("ordinary", ready=True)
        work, council = self.started()
        self.assertEqual("ordinary", self.run_item(work)["task"])
        self.assertEqual("council", self.run_item(council)["wake_reason"])
        self.assertEqual("open", self.record.read_state()["tasks"]["review"]["status"])
        self.finish(work)
        self.finish(council)

    def test_review_task_targeting_its_author_leaves_room_for_work_and_council(self):
        self.activate()
        self.upgrade(providers.COUNCIL_TURN)
        for scope in (maintenance.HELPER_SCOPE, maintenance.TARGETED_WAKE_SCOPE):
            migrate(self.record, scope)
        author = self.stopped_resident("source")
        self.task("review", ready=True, helper="review", review_run="source")
        self.record.append("life", "alice", {"kind": "help", "request": "to-author", "reason": "Review source",
                           "task": "review", "target_resident": author, "agent": "codex",
                           "model": self.run_item("source")["model"]})
        self.task("ordinary", ready=True)
        self.assertEqual([], self.started())

        self.upgrade(project_work.INSTALL_WAIT)
        work, council = self.started()
        self.assertEqual("ordinary", self.run_item(work)["task"])
        self.assertEqual("council", self.run_item(council)["wake_reason"])
        self.finish(work)
        self.finish(council)

    def test_unassignable_ready_review_does_not_take_the_only_helper_slot(self):
        self.activate()
        self.upgrade(providers.INSTALL_AFTER_REVIEW)
        migrate(self.record, maintenance.HELPER_SCOPE)
        self.stopped_resident("source")
        self.task("review", ready=True, helper="review", review_run="source")
        self.task("build", ready=True, helper="build")
        for key in ("ordinary-one", "ordinary-two", "ordinary-three"):
            self.record.append("life", "alice", {"kind": "help", "request": key, "reason": "Ordinary work"})
            self.record.append("life", life.CONTROLLER, start_data(key, help_request=key))
        self.assertEqual([], self.started())

        self.upgrade(project_work.INSTALL_WAIT)
        run, = self.started()
        item = self.run_item(run)
        self.assertTrue(staffing.helper(item))
        self.assertEqual("build", item["task"])
        self.finish(run)
        for key in ("ordinary-one", "ordinary-two", "ordinary-three"):
            self.stop_fixture(key)

    def test_scout_interval_in_flight_and_restart_delay(self):
        self.activate()
        self.now += home.SCOUT_INTERVAL_SECONDS - 1
        self.assertEqual([], self.started())
        self.now += 1
        first, = self.started()
        self.assertEqual("scout", self.run_item(first)["wake_reason"])
        prompt = (self.coordinator.private / first / "prompt.txt").read_text()
        self.assertIn("take one measured cost from the Steward's 9 December order", prompt)
        self.now += home.SCOUT_INTERVAL_SECONDS
        self.assertIsNone(self.coordinator.start("codex"))
        self.finish(first)
        second, = self.started()
        self.finish(second)
        self.now += home.SCOUT_INTERVAL_SECONDS - 1
        self.assertEqual([], self.started())
        self.now += 1
        restarted = home.Coordinator(Record(self.record.root), self.fixture.runtime)
        self.addCleanup(restarted.close)
        self.assertEqual([], restarted.tick(poll=False)["started"])

    def test_open_piece_is_project_specific_and_empty_retry_survives_replay(self):
        self.offer_ideas(keep_both=True)
        self.choice("measure", ("timing", "testing"), winner="timing")
        self.choice("check", ("testing",), winner="testing")
        self.activate()
        migrate(self.record, maintenance.HELPER_SCOPE)
        first = self.coordinator.start("codex")
        second = self.coordinator.start("codex")
        self.assertEqual(("open-piece", "measure"), tuple(self.run_item(first)[k] for k in ("wake_reason", "wake_project")))
        self.assertEqual("check", self.run_item(second)["wake_project"])
        self.assertIsNone(self.coordinator.start("codex"))
        prompt = (self.coordinator.private / second / "prompt.txt").read_text()
        self.assertIn("check (", prompt)
        self.assertIn("--project check --ready", prompt)
        self.assertNotIn("--project measure --ready", prompt)
        self.finish(first)
        self.finish(second)
        self.task("unrelated")
        state = Record(self.record.root).read_state()
        end = state["life"]["runs"][first]["ended_at"]
        self.assertIsNone(project_work.open_piece(state, end + 2 * 3600 - 1))
        self.assertEqual("measure", project_work.open_piece(state, end + 2 * 3600))

    def test_project_events_release_its_retry_and_open_need_blocks_it(self):
        self.offer_ideas()
        self.choice("measure", winner="timing")
        self.activate()
        run, = self.started()
        self.finish(run)
        self.assertEqual([], self.started())
        self.shelf_event("need-raise", need="answer", need_kind="other", **{"for": "measure"}, ask="Decide",
                         unlocks=PART, without=PART, tried=PART, cost="None")
        self.assertEqual([], self.started())
        self.shelf_event("need-withdraw", need="answer", reason="A local trial now suffices")
        next_run, = self.started()
        self.assertEqual("measure", self.run_item(next_run)["wake_project"])
        resident = self.run_item(next_run)["resident"]
        self.record.append("arrive", resident, {"name": "Builder"})
        self.task("piece", actor=resident, project="measure")
        state = self.record.read_state()
        self.assertIsNone(project_work.open_piece(state, state["at"]))
        self.record.append("withdraw", resident, {"task": "piece", "expect": 0, "reason": "Superseded before work"})
        self.finish(next_run)
        state = self.record.read_state()
        self.assertEqual("measure", project_work.open_piece(state, state["at"]))

    def test_need_changes_during_open_piece_clear_retry_but_keep_reservation(self):
        self.offer_ideas()
        self.choice("measure", winner="timing")
        self.activate()
        run, = self.started()
        self.shelf_event("need-raise", actor="bob", need="answer", need_kind="other", **{"for": "measure"},
                         ask="Decide", unlocks=PART, without=PART, tried=PART, cost="None")
        self.shelf_event("need-withdraw", actor="bob", need="answer", reason="A local trial now suffices")
        self.assertIsNone(self.coordinator.start("codex"))
        self.finish(run)
        next_run, = self.started()
        self.assertEqual("measure", self.run_item(next_run)["wake_project"])
        self.finish(next_run)

    def test_review_of_unbound_project_finish_reserves_the_project(self):
        self.offer_ideas()
        self.choice("measure", winner="timing")
        migrate(self.record, maintenance.DELIVERY_SCOPE)
        self.activate()
        self.record.append("life", life.CONTROLLER, start_data("source"))
        self.record.append("arrive", "resident-source", {"name": "Source"})
        self.task("proof", actor="resident-source", project="measure")
        self.finish_task("proof", "resident-source", "source.txt")
        completed = {"kind": "run-finish", "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1}
        self.record.append("life", life.CONTROLLER, completed | {"run": "source"})
        self.record.append("life", "alice", {"kind": "help", "request": "review", "review_run": "source",
                                             "reason": "Review the change"})
        self.record.append("life", life.CONTROLLER, start_data("review", mode="review", help_request="review"))
        state = self.record.read_state()
        self.assertNotIn("task", state["life"]["runs"]["source"])
        self.assertIsNone(project_work.open_piece(state, state["at"]))
        self.record.append("life", life.CONTROLLER, completed | {"run": "review"})
        state = self.record.read_state()
        self.assertEqual("measure", project_work.open_piece(state, state["at"]))

    def test_queued_install_blocks_both_wakes_until_recorded_and_releases_retries(self):
        self.offer_ideas()
        owner = self.stopped_resident("owner", agent="muse", model=providers.DEFAULTS["muse"])
        self.record.append("wake", owner, {})
        self.choice("measure", owner=owner, winner="timing")
        self.record.append("sleep", owner, {"through": self.record.read_state()["sequence"], "note": "Ready"})
        self.activate()
        self.upgrade(providers.INSTALL_AFTER_REVIEW)
        self.contribution("measure")
        request = self.queue_install("source", "c" * 40)

        before = self.record.read_state()
        self.assertEqual("measure", project_work.open_piece(before, before["at"]))
        closing, = self.started()
        self.assertEqual("closing-owner", self.run_item(closing)["wake_reason"])
        self.finish(closing)
        piece, = self.started()
        self.assertEqual("open-piece", self.run_item(piece)["wake_reason"])
        self.finish(piece)
        self.upgrade(project_work.INSTALL_WAIT)

        waiting = Record(self.record.root).read_state()
        self.assertNotIn("measure", project_work.house_piece_projects(waiting))
        self.assertNotIn("measure", home.closing_projects(waiting))
        self.assertEqual(piece, waiting["open_piece_wakes"]["measure"])
        self.assertEqual([], self.started())

        self.record.append("renovation-install", life.CONTROLLER, {"proposal": request, "source_head": "c" * 40,
            "protected_files": renovation.target_manifest(waiting, request),
            "previous_manifest_sha256": maintenance.fingerprint(maintenance.protected_manifest(waiting)),
            "previous_runtime_sha256": "d" * 64, "runtime_sha256": "e" * 64,
            "test_count": 0, "test_output_sha256": None})
        installed = Record(self.record.root).read_state()
        self.assertEqual("measure", project_work.open_piece(installed, installed["at"]))
        self.assertEqual(owner, home.closing_owner(installed, "muse", installed["at"]))

    def test_coalesced_install_keeps_both_projects_waiting_across_activation(self):
        self.offer_ideas(keep_both=True)
        self.choice("measure", ("timing", "testing"), winner="timing")
        self.choice("check", ("testing",), winner="testing")
        self.activate()
        self.upgrade(providers.INSTALL_AFTER_REVIEW)
        self.contribution("measure")
        self.queue_install("source", "c" * 40)
        self.contribution("check", "other")
        request = self.queue_install("other", "e" * 40)
        self.upgrade(project_work.INSTALL_WAIT)
        state = Record(self.record.root).read_state()
        self.assertEqual([], project_work.house_piece_projects(state))
        self.assertEqual({}, home.closing_projects(state))

        self.record.append("renovation-failed", life.CONTROLLER, {"proposal": request, "reason": "Tip moved"})
        state = Record(self.record.root).read_state()
        self.assertEqual({"check", "measure"}, set(project_work.house_piece_projects(state)))
        self.assertEqual({"check", "measure"}, set(home.closing_projects(state)))
        replay = None
        events = self.record.read()[1]
        for event in events:
            replay = apply_event(replay, event, prior_events=events)
        self.assertEqual(state, replay)

    def test_review_queue_blocks_project_until_independent_rejection(self):
        self.offer_ideas()
        self.choice("measure", winner="timing")
        migrate(self.record, maintenance.DELIVERY_SCOPE)
        self.activate()
        self.contribution("measure")
        self.record.append("life", "alice", {"kind": "help", "request": "review", "review_run": "source",
                                             "reason": "Review the change"})
        before = self.record.read_state()
        self.assertIn("measure", home.closing_projects(before))
        self.assertEqual("measure", project_work.open_piece(before, before["at"]))
        self.upgrade(project_work.INSTALL_WAIT)
        waiting = self.record.read_state()
        self.assertNotIn("measure", home.closing_projects(waiting))
        self.assertIsNone(project_work.open_piece(waiting, waiting["at"]))

        self.record.append("life", life.CONTROLLER, start_data("review", mode="review", help_request="review",
                                                               review_lease_seconds=60))
        self.record.append("arrive", "resident-review", {"name": "Reviewer"})
        self.assertNotIn("measure", home.closing_projects(self.record.read_state()))
        self.record.append("life", life.CONTROLLER, {"kind": "review-decided", "run": "review",
                           "reviewer": "resident-review", "target": "source", "outcome": "rejected"})
        rejected = Record(self.record.root).read_state()
        self.assertEqual(rejected["sequence"], rejected["shelf"]["projects"]["measure"]["last_delivery_sequence"])
        self.assertIn("measure", home.closing_projects(rejected))
        self.assertEqual("measure", project_work.open_piece(rejected, rejected["at"]))

    def test_stale_rejection_resolves_help_that_names_only_a_review_task(self):
        self.offer_ideas()
        self.choice("measure", winner="timing")
        migrate(self.record, maintenance.HELPER_SCOPE)
        self.activate()
        self.contribution("measure")
        self.review_help("review")
        folder = self.coordinator.private / "source"
        folder.mkdir()
        (folder / "contribution.json").write_text(json.dumps({"commit": "b" * 40}))
        source_delivery.close_review(self.record, self.coordinator.private, {"run": "source", "commit": "b" * 40},
                                     "a" * 40, "Stale source")
        self.coordinator.resolve_completed_help()
        self.assertEqual("pending", self.record.read_state()["life"]["requests"]["review-help"]["status"])
        self.upgrade(project_work.INSTALL_WAIT)
        self.assertNotIn("measure", home.closing_projects(self.record.read_state()))
        self.coordinator.resolve_completed_help()
        state = Record(self.record.root).read_state()
        self.assertEqual("resolved", state["life"]["requests"]["review-help"]["status"])
        self.assertEqual("measure", project_work.open_piece(state, state["at"]))

    def test_inactive_terminal_review_tasks_stop_blocking_both_wakes_without_writes(self):
        self.offer_ideas()
        owner = self.stopped_resident("owner", agent="muse", model=providers.DEFAULTS["muse"])
        self.record.append("wake", owner, {})
        self.choice("measure", owner=owner, winner="timing")
        self.record.append("sleep", owner, {"through": self.record.read_state()["sequence"], "note": "Ready"})
        migrate(self.record, maintenance.HELPER_SCOPE)
        self.activate()
        outcomes = ("rejected", "conflict", "tests-failed")
        for outcome in outcomes:
            self.stopped_resident(outcome)
            self.task("review-" + outcome, project="measure", ready=True, helper="review", review_run=outcome)
        before, prefix, _ = self.record.read()
        cutoff = before["at"] + 6 * 3600
        self.assertNotIn("last_task_activity_at", before["shelf"]["projects"]["measure"])
        self.assertNotIn("measure", home.closing_projects(before, cutoff))
        self.assertIsNone(project_work.open_piece(before, cutoff))
        self.upgrade(project_work.INSTALL_WAIT)
        state, _, _, replayed = Record(self.record.root).read_with_replay_base(len(prefix))
        self.assertEqual(before, replayed)
        self.assertEqual(before["at"], state["shelf"]["projects"]["measure"]["last_task_activity_at"])

        for index, outcome in enumerate(outcomes, 1):
            reviewed_at = before["at"] + index * 600
            with patch("house.record.time.time", return_value=reviewed_at):
                folder = self.coordinator.private / outcome
                folder.mkdir()
                (folder / "contribution.json").write_text(json.dumps({"commit": "b" * 40}))
                integrate.save_result(self.record, "alice", folder / "integration.json", {"run": outcome,
                    "actor": "alice", "base": "a" * 40, "contribution": "b" * 40, "status": outcome})
            state = Record(self.record.root).read_state()
            self.assertEqual(reviewed_at, state["shelf"]["projects"]["measure"]["last_task_activity_at"])
        cutoff = reviewed_at + 6 * 3600
        self.assertNotIn("measure", home.closing_projects(state, cutoff - 1))
        self.assertIsNone(project_work.open_piece(state, cutoff - 1))
        self.assertIn("measure", home.closing_projects(state, cutoff))
        self.assertEqual("measure", project_work.open_piece(state, cutoff))
        self.assertEqual(state, self.record.read_state())

        self.wall = cutoff
        run, = self.started()
        self.assertEqual("closing-owner", self.run_item(run)["wake_reason"])
        prompt = (self.coordinator.private / run / "prompt.txt").read_text()
        self.assertIn("HAS STALE OPEN TASKS", prompt)
        self.finish(run)
        state = Record(self.record.root).read_state()
        self.assertTrue(all(state["tasks"]["review-" + outcome]["status"] == "open" for outcome in outcomes))

    def test_project_task_clock_tracks_claims_readiness_finishes_withdrawals_and_review(self):
        self.offer_ideas()
        self.choice("measure", winner="timing")
        migrate(self.record, maintenance.DELIVERY_SCOPE)
        self.upgrade(project_work.INSTALL_WAIT)
        self.contribution("measure")

        def activity(op, **data):
            at = self.record.read_state()["at"] + 60
            with patch("house.record.time.time", return_value=at):
                self.record.append(op, "alice", data)
            project = self.record.read_state()["shelf"]["projects"]["measure"]
            self.assertEqual(at, project["last_task_activity_at"], op)

        activity("task", task="work", title="Work", description="Fixture", project="measure")
        activity("ready", task="work", expect=0, ready=True)
        activity("claim", task="work", expect=1, token="work", seconds=180)
        proof = self.record.read_state()["tasks"]["source-proof"]
        artifacts = self.record.read_event(proof["finished_at"])["data"]["artifacts"]
        activity("finish", task="work", token="work", result="Fixture", artifacts=artifacts)
        activity("task", task="obsolete", title="Obsolete", description="Fixture", project="measure")
        activity("withdraw", task="obsolete", expect=0, reason="Fixture")
        activity("life", kind="help", request="review", review_run="source", reason="Review fixture")

    def test_live_lease_and_active_task_assignment_keep_an_inactive_project_busy(self):
        self.offer_ideas()
        self.choice("measure", winner="timing")
        self.activate()
        self.upgrade(project_work.INSTALL_WAIT)
        self.task("leased", project="measure")
        claim = self.record.append("claim", "alice", {"task": "leased", "expect": 0, "token": "lease", "seconds": 7 * 3600})
        self.task("assigned", project="measure", ready=True)
        self.record.append("life", life.CONTROLLER, start_data("builder", task="assigned", task_generation=0, backlog=True))
        state = self.record.read_state()
        lease_end = self.record.read_event(claim["sequence"])["at"] + 7 * 3600
        self.assertNotIn("measure", home.closing_projects(state, lease_end))
        self.assertIsNone(project_work.open_piece(state, lease_end))
        self.stop_fixture("builder")
        state = Record(self.record.root).read_state()
        self.assertNotIn("measure", home.closing_projects(state, lease_end - 1))
        self.assertIsNone(project_work.open_piece(state, lease_end - 1))
        self.assertIn("measure", home.closing_projects(state, lease_end))
        self.assertEqual("measure", project_work.open_piece(state, lease_end))

    def test_withdrawing_standalone_review_resets_source_project_retries(self):
        self.offer_ideas()
        self.choice("measure", winner="timing")
        migrate(self.record, maintenance.HELPER_SCOPE)
        self.activate()
        self.upgrade(project_work.INSTALL_WAIT)
        self.contribution("measure")
        piece, = self.started()
        self.finish(piece)
        self.review_help("review")
        state = self.record.read_state()
        self.assertEqual(piece, state["open_piece_wakes"]["measure"])
        self.assertNotIn("measure", home.closing_projects(state))
        withdrawal = self.record.append("withdraw", "alice", {"task": "review", "expect": 0, "reason": "Handed back"})
        state = Record(self.record.root).read_state()
        self.assertNotIn("measure", state["open_piece_wakes"])
        self.assertEqual(withdrawal["sequence"], state["shelf"]["projects"]["measure"]["last_delivery_sequence"])
        self.assertEqual("measure", project_work.open_piece(state, state["at"]))

    def test_newer_owner_install_with_matching_runtime_bytes_releases_queue(self):
        self.offer_ideas()
        self.choice("measure", winner="timing")
        self.activate()
        self.upgrade(providers.INSTALL_AFTER_REVIEW)
        self.upgrade(project_work.INSTALL_WAIT)
        self.contribution("measure")
        self.queue_install("source", "c" * 40)
        self.upgrade("upgrade-20261219-unrelated-fixture")
        state = self.record.read_state()
        self.assertNotIn("measure", home.closing_projects(state))
        prior = state["maintenance"]["migrations"]["upgrade-20261219-unrelated-fixture"]["sequence"]
        manifest = maintenance.protected_manifest(state)
        self.record.append("owner-migrate", "alice", self.record.read_event(prior)["data"] | {
            "scope": "upgrade-20261219-matching-fixture", "source_head": "e" * 40,
            "previous_manifest_sha256": maintenance.fingerprint(manifest),
            "protected_files": manifest | {"house/home.py": "d" * 64}})
        state = Record(self.record.root).read_state()
        self.assertIn("measure", home.closing_projects(state))
        self.assertEqual("measure", project_work.open_piece(state, state["at"]))

    def test_continuous_wait_expires_after_six_hours_without_a_new_event(self):
        self.offer_ideas()
        owner = self.stopped_resident("owner", agent="muse", model=providers.DEFAULTS["muse"])
        self.record.append("wake", owner, {})
        self.choice("measure", owner=owner, winner="timing")
        self.record.append("sleep", owner, {"through": self.record.read_state()["sequence"], "note": "Ready"})
        self.activate()
        migrate(self.record, maintenance.HELPER_SCOPE)
        self.upgrade(providers.INSTALL_AFTER_REVIEW)
        self.contribution("measure")
        self.review_help("first")
        since = self.record.read_state()["at"]
        self.upgrade(project_work.INSTALL_WAIT)
        with patch("house.record.time.time", return_value=since + 5 * 3600):
            self.contribution("measure", "other")
            self.queue_install("other", "c" * 40)
            self.record.append("withdraw", "alice", {"task": "first", "expect": 0, "reason": "Handed back"})
        state = Record(self.record.root).read_state()
        expiry = since + 6 * 3600
        self.assertNotIn("measure", home.closing_projects(state, expiry - 1))
        self.assertIsNone(project_work.open_piece(state, expiry - 1))
        self.assertIn("measure", home.closing_projects(state, expiry))
        self.assertEqual("measure", project_work.open_piece(state, expiry))
        self.wall = expiry
        closing, = self.started()
        self.assertEqual("closing-owner", self.run_item(closing)["wake_reason"])
        self.assertIn("YOUR PROJECT measure", (self.coordinator.private / closing / "prompt.txt").read_text())
        self.finish(closing)

    def test_delivery_wait_lookup_indexes_task_finishes_once(self):
        class CountedTasks(dict):
            scans = 0

            def values(self):
                self.scans += 1
                return super().values()

        self.offer_ideas()
        self.choice("measure", winner="timing")
        migrate(self.record, maintenance.HELPER_SCOPE)
        self.contribution("measure")
        self.contribution("measure", "other")
        self.review_help("first")
        self.review_help("second", "other")
        state = self.record.read_state()
        state["tasks"] = CountedTasks(state["tasks"])
        self.assertEqual({"measure"}, project_work.delivery_waits(state).keys())
        self.assertEqual(1, state["tasks"].scans)

    def test_expired_project_does_not_wake_before_the_next_journal_event(self):
        self.offer_ideas()
        self.choice("measure", winner="timing")
        self.activate()
        state = self.record.read_state()
        project = state["shelf"]["projects"]["measure"]
        self.assertEqual("active", project["status"])
        self.wall = shelf.project_expiry(state, project)
        self.assertEqual("measure", project_work.open_piece(state, self.wall - 1))
        with patch.object(self.coordinator, "start", wraps=self.coordinator.start) as start:
            self.assertEqual([], self.started())
            start.assert_not_called()

    def test_missing_project_in_assignment_is_ignored_and_prompt_renders(self):
        self.activate()
        self.record.append("life", life.CONTROLLER, start_data("bad-assignment"))
        self.record.append("say", life.CONTROLLER, {"text": ASSIGNMENT_PREFIX + json.dumps({
            "run": "bad-assignment", "wake_reason": "open-piece"})}, "home-bad-assignment-assignment")
        state = Record(self.record.root).read_state()
        self.assertNotIn("wake_reason", state["life"]["runs"]["bad-assignment"])
        self.assertNotIn("open_piece_wakes", state)
        self.coordinator.focus = "improve"
        prompt = self.coordinator.prompt(state, "bad-assignment", "resident-bad-assignment", self.record.root,
                                         self.record.root / ".house-client", None)
        self.assertIn("HOUSE FOCUS for this run (improve)", prompt)

    def test_helper_help_starts_in_idle_house_after_migration(self):
        migrate(self.record, maintenance.HELPER_SCOPE)
        self.task("helper-work", ready=True, helper="build")
        model = staffing.HELPER_MODELS[0]
        self.record.append("life", "alice", {"kind": "help", "request": "helper-help", "reason": "Build fixture",
                                             "task": "helper-work", "agent": "codex", "model": model})
        state = self.record.read_state()
        self.assertEqual(0, staffing.capacity(state)["regular"])
        self.assertIsNone(staffing.select(state, state["at"], life.workload(state, state["at"])))
        with self.assertRaisesRegex(ValueError, "helper capacity changed"):
            self.record.append("life", life.CONTROLLER, start_data("early", model=model, help_request="helper-help",
                                                                   task="helper-work", task_generation=0))
        self.activate()
        self.task("unrequested", ready=True, helper="build")
        with self.assertRaisesRegex(ValueError, "helper capacity changed"):
            self.record.append("life", life.CONTROLLER, start_data("unassigned-helper", model=model, backlog=True,
                                                                   task="unrequested", task_generation=0))
        self.record.append("withdraw", "alice", {"task": "unrequested", "expect": 0, "reason": "Fixture complete"})
        run, = self.started()
        item = self.run_item(run)
        self.assertEqual((model, "helper-help", "helper-work"), (item["model"], item["help_request"], item["task"]))
        self.assertEqual(0, staffing.capacity(self.record.read_state())["regular"])
        self.finish(run)

    def test_early_helper_leaves_room_for_a_second_ordinary_codex_run(self):
        migrate(self.record, maintenance.HELPER_SCOPE)
        self.upgrade(staffing.LIGHT)
        self.activate()
        self.record.append("life", life.CONTROLLER, start_data("ordinary-one"))
        model = staffing.HELPER_MODELS[0]
        for key in ("first", "second"):
            self.task(key, ready=True, helper="build")
            self.record.append("life", "alice", {"kind": "help", "request": key, "reason": "Build fixture",
                                                 "task": key, "agent": "codex", "model": model})
        first, = self.started()
        self.assertEqual("first", self.run_item(first)["help_request"])
        state = self.record.read_state()
        self.assertTrue(staffing.codex_room(state))
        self.assertIsNone(staffing.select(state, state["at"], life.workload(state, state["at"])))
        with self.assertRaisesRegex(ValueError, "helper capacity changed"):
            self.record.append("life", life.CONTROLLER, start_data("early-second", model=model, help_request="second",
                                                                   task="second", task_generation=0))
        self.record.append("life", life.CONTROLLER, start_data("ordinary-two"))
        resident = self.run_item(first)["resident"]
        self.record.append("arrive", resident, {"name": "First helper"})
        self.finish_task("first", resident, "source.txt")
        self.finish(first)
        second, = self.started()
        self.assertEqual("second", self.run_item(second)["help_request"])
        self.finish(second)

    def test_ready_task_help_and_review_take_available_places(self):
        self.offer_ideas()
        self.choice("measure", winner="timing")
        self.activate()
        self.task("build", project="measure", ready=True)
        run, = self.started()
        self.assertEqual("build", self.run_item(run)["task"])
        self.assertNotIn("wake_reason", self.run_item(run))
        self.finish(run)
        self.finish_task("build", "alice", "source.txt")
        self.record.append("life", "alice", {"kind": "help", "request": "help", "reason": "Help with fixture"})
        help_run, = self.started()
        self.assertEqual("help", self.run_item(help_run)["help_request"])
        resident = self.run_item(help_run)["resident"]
        self.record.append("arrive", resident, {"name": "Helper"})
        self.record.append("sleep", resident, {"through": self.record.read_state()["sequence"], "note": "Done"})
        self.finish(help_run)
        self.enterContext(patch("house.source_delivery.enabled", return_value=True))
        self.record.append("life", "alice", {"kind": "help", "request": "review", "review_run": run,
                                             "reason": "Review the change"})
        review, = self.started()
        self.assertEqual("review", self.run_item(review)["help_request"])
        self.assertEqual("review", self.run_item(review)["mode"])
        self.finish(review)

    def test_closing_owner_is_selected_on_its_route_without_waiting_for_scout(self):
        self.offer_ideas()
        owner = self.stopped_resident("owner", agent="muse", model=providers.DEFAULTS["muse"])
        self.record.append("wake", owner, {})
        self.choice("measure", owner=owner, winner="timing")
        self.record.append("sleep", owner, {"through": self.record.read_state()["sequence"], "note": "Ready"})
        self.task("proof", project="measure")
        self.finish_task("proof", "alice", "source.txt")
        self.activate()
        run, = self.started()
        item = self.run_item(run)
        self.assertEqual(("closing-owner", owner, "muse"), (item["wake_reason"], item["resident"], item["agent"]))
        prompt = (self.coordinator.private / run / "prompt.txt").read_text()
        self.assertIn("YOUR PROJECT measure", prompt)
        self.assertIn("If build work remains, open one bounded piece", prompt)
        self.record.append("wake", owner, {})
        self.record.append("sleep", owner, {"through": self.record.read_state()["sequence"], "note": "Decision pending"})
        self.finish(run)
        self.upgrade(project_work.WHOLE_PIECES)
        state = self.record.read_state()
        self.assertIn("If work remains, claim or open a coherent milestone piece", home.closing_line(state, owner))
        self.assertIsNone(home.closing_owner(state, "muse", item["started_at"] + 3 * 3600 - 1))
        self.assertEqual(owner, home.closing_owner(state, "muse", item["started_at"] + 3 * 3600))

    def test_research_and_council_can_start_with_scout_asleep(self):
        self.activate()
        self.upgrade(shelf.FLOW)
        self.upgrade(shelf.HOUSE_RESEARCH)
        self.shelf_event("research-permit", rounds=1, reason="Run a staged trial")
        self.task("next", ready=True)
        explorer, backlog = self.started()
        self.assertIn("explore_generation", self.run_item(explorer))
        self.assertTrue(self.run_item(backlog)["backlog"])
        self.finish(explorer)
        self.finish(backlog)
        self.record.append("withdraw", "alice", {"task": "next", "expect": 0, "reason": "Fixture is complete"})
        self.shelf_event("explore-start", round="research", token="research", seconds=90,
                         expect=self.record.read_state()["shelf"]["generation"])
        self.upgrade(providers.COUNCIL_TURN)
        council, = self.started()
        self.assertEqual("council", self.run_item(council)["wake_reason"])
        self.assertEqual(council, self.coordinator.focus_record()["council"]["run"])
        self.finish(council)

    def test_in_flight_scout_does_not_cover_a_new_ready_task(self):
        self.activate()
        self.now += home.SCOUT_INTERVAL_SECONDS
        scout, = self.started()
        self.task("ready-work", ready=True)
        with patch.object(self.coordinator, "reap", return_value=[]):
            task_run, = self.started()
        self.assertTrue(self.run_item(task_run)["backlog"])
        self.assertEqual("active", self.run_item(scout)["status"])
        for run in (scout, task_run):
            if run in self.coordinator.running:
                self.finish(run)

    def test_open_choice_wakes_an_eligible_voter_at_baseline(self):
        self.offer_ideas()
        self.choice("measure")
        self.stopped_resident("already-voted")
        voter = self.stopped_resident("eligible", agent="muse", model=providers.DEFAULTS["muse"])
        self.record.append("wake", "resident-already-voted", {})
        self.shelf_event("choice-vote", actor="resident-already-voted", choice="measure", idea="timing", reason="Useful")
        self.record.append("sleep", "resident-already-voted", {"through": self.record.read_state()["sequence"], "note": "Voted"})
        self.activate()
        self.activate_ballot_work()
        self.record.append("life", life.CONTROLLER, start_data("busy", agent="opencode", model=providers.DEFAULTS["opencode"]))
        self.assertEqual(1, staffing.capacity(self.record.read_state())["baseline"])
        run, = self.started()
        item = self.run_item(run)
        self.assertEqual(("choice-vote", voter), (item["wake_reason"], item["resident"]))
        prompt = (self.coordinator.private / run / "prompt.txt").read_text()
        self.assertIn("A VOTE NEEDS YOU BEFORE ANY OTHER WORK: measure", prompt)
        self.finish(run)
        self.task("comparison", ready=True, ballot_choice="measure")
        bound, = self.started()
        item = self.run_item(bound)
        self.assertEqual(("comparison", voter, True), (item["task"], item["resident"], item["ballot_open"]))
        self.finish(bound)

    def test_ballot_without_available_voter_does_not_block_ready_work_or_council(self):
        self.offer_ideas()
        self.choice("measure")
        self.stopped_resident("voter", agent="muse", model=providers.DEFAULTS["muse"])
        self.activate()
        self.activate_ballot_work()
        self.upgrade(providers.COUNCIL_TURN)
        self.record.append("life", life.CONTROLLER, {"kind": "budget", "agent": "muse", "until": self.wall + 900,
                                                       "reason": "Fixture cooldown"})
        self.task("comparison", ready=True, ballot_choice="measure")
        self.task("build", ready=True)
        work, council = self.started()
        self.assertTrue(self.run_item(work)["backlog"])
        self.assertNotIn("task", self.run_item(work))
        self.assertEqual("council", self.run_item(council)["wake_reason"])
        self.assertEqual("open", self.record.read_state()["tasks"]["comparison"]["status"])
        self.finish(work)
        self.finish(council)

    def test_ballot_help_without_available_voter_does_not_block_other_admissions(self):
        self.offer_ideas()
        self.choice("measure")
        self.stopped_resident("voter", agent="muse", model=providers.DEFAULTS["muse"])
        self.activate()
        self.activate_ballot_work()
        self.upgrade(providers.COUNCIL_TURN)
        self.record.append("life", life.CONTROLLER, {"kind": "budget", "agent": "muse", "until": self.wall + 900,
                                                       "reason": "Fixture cooldown"})
        self.task("comparison", ready=True, ballot_choice="measure")
        self.record.append("life", "alice", {"kind": "help", "request": "ballot-help", "reason": "Compare ideas",
                                             "task": "comparison"})
        self.record.append("life", "alice", {"kind": "help", "request": "ordinary-help", "reason": "Help with fixture"})
        self.task("build", ready=True)
        state = self.record.read_state()
        demand = life.workload(state, state["at"])
        self.assertEqual(["ballot-help", "ordinary-help"], demand["pending_help"])
        self.assertEqual(["build"], demand["uncovered_task_ids"])
        help_run, work, council = self.started()
        self.assertEqual("ordinary-help", self.run_item(help_run)["help_request"])
        self.assertTrue(self.run_item(work)["backlog"])
        self.assertEqual("council", self.run_item(council)["wake_reason"])
        self.assertEqual("pending", self.record.read_state()["life"]["requests"]["ballot-help"]["status"])
        for run in (help_run, work, council):
            self.finish(run)

    def test_interactive_wake_before_voter_admission_is_a_clean_refusal(self):
        self.offer_ideas()
        self.choice("measure")
        voter = self.stopped_resident("voter", agent="muse", model=providers.DEFAULTS["muse"])
        self.activate()
        append_life = self.coordinator.life

        def wake_first(kind, run, **data):
            if kind == "run-start":
                self.assertEqual(voter, data["resident"])
                self.record.append("wake", voter, {})
            return append_life(kind, run, **data)

        rooms = set(self.coordinator.private.iterdir())
        with patch.object(self.coordinator, "life", side_effect=wake_first) as append:
            self.assertEqual([], self.started())
            append.assert_called_once()
        self.assertFalse(self.coordinator.running)
        self.assertFalse(any(path.is_dir() for path in set(self.coordinator.private.iterdir()) - rooms))
        self.assertTrue(self.record.read_state()["residents"][voter]["awake"])

    def test_choice_opening_takes_a_free_place(self):
        self.offer_ideas()
        self.activate()
        run, = self.started()
        self.assertEqual("choice-open", self.run_item(run)["wake_reason"])
        self.assertIsNone(self.coordinator.start("codex"))
        prompt = (self.coordinator.private / run / "prompt.txt").read_text()
        self.assertIn("A HOUSE CHOICE CAN OPEN NOW", prompt)
        self.finish(run)

    def test_parked_task_and_spinning_project_do_not_offer_open_pieces(self):
        self.offer_ideas(keep_both=True)
        self.choice("measure", ("timing", "testing"), winner="timing")
        self.choice("check", ("testing",), winner="testing")
        self.activate()
        self.task("parked", project="measure")
        for index in range(4):
            key = f"evidence-{index}"
            self.task(key, project="check")
            self.finish_task(key, "alice", f"evidence/{key}.md")
        self.assertEqual({"check"}, project_work.spinning_projects(self.record.read_state()))
        self.assertEqual([], self.started())

    def test_planning_takes_a_free_place_before_open_piece(self):
        self.offer_ideas()
        owner = self.stopped_resident("planner")
        self.record.append("wake", owner, {})
        self.choice("measure", owner=owner, winner="timing")
        self.record.append("sleep", owner, {"through": self.record.read_state()["sequence"], "note": "Ready"})
        self.upgrade(providers.REVIEW_LOOP)
        self.activate()
        run, = self.started()
        self.assertEqual("measure", self.run_item(run)["planning_project"])
        self.assertNotIn("wake_reason", self.run_item(run))
        self.assertIn("Plan its first building slice", (self.coordinator.private / run / "prompt.txt").read_text())
        self.finish(run)
        self.upgrade(project_work.WHOLE_PIECES)
        workspace = workspace_path(self.record, run)
        prompt = self.coordinator.prompt(self.record.read_state(), run, owner, workspace,
                                         workspace / ".house-client", None)
        self.assertIn("first coherent milestone piece with --project measure --ready", prompt)
        self.assertNotIn("first building slice", prompt)
