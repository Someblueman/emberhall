"""The efficiency order and stall report use verified journals without launching residents."""
import base64
import hashlib
import json
import runpy
from unittest.mock import patch

from house import body, checks, council, home, life, maintenance, project_work, providers, shelf
from house.history_journal import VerifiedJournal
from house.record import Record
from scripts.status_brief import summarize
from tests.support import HouseCase, SOURCE
from tests.test_helper_staffing import migrate
from tests.test_project_work import projects, start_data
from tests.test_shelf import idea
from tests.test_wake_policy import approval as wake_approval

HOUR = 3600
OWNER = "resident-planner"
WARNING = "has had no installed or integrated change"


class EfficiencyTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record = projects(self, supervised_owner=True)
        self.record.append("council-wake-authorize", "alice", wake_approval())
        for scope in (maintenance.BACKLOG_SCOPE, maintenance.CONTINUITY_SCOPE, maintenance.PROJECT_WORK_SCOPE):
            migrate(self.record, scope)
        self.upgrade(maintenance.COURSE_SCOPE)
        self.upgrade(shelf.DEEP_RUNS)
        state, events, _ = self.record.read()
        self.started = events[state["shelf"]["projects"]["later"]["started_sequence"] - 1]["at"]
        runtime = self.root / "inert.pyz"
        runtime.touch()
        self.coordinator = home.Coordinator(self.record, runtime)

    def upgrade(self, scope=providers.EFFICIENCY):
        state = self.record.read_state()
        old = maintenance.protected_manifest(state)
        extra = {}
        if scope == maintenance.COURSE_SCOPE:
            extra = dict.fromkeys(maintenance.COURSE_MODULES - old.keys(), "b" * 64)
        if scope == maintenance.KEEP_MOVING_SCOPE:
            names = {"house/shelf.py", "house/shelf_gate.py", "house/windows.py", "house/home_control.py"}
            extra = dict.fromkeys(names - old.keys(), "b" * 64)
        self.record.append("owner-migrate", "alice", {"scope": scope, "house": state["house_id"],
            "owner_id": council.OWNER_ID, "approval_sha256": maintenance.SOURCES.get(scope, "a" * 64),
            "source_head": "a" * 40, "source_sha256": "b" * 64,
            "protected_files": old | extra, "previous_manifest_sha256": maintenance.fingerprint(old),
            "previous_runtime_sha256": "c" * 64, "runtime_sha256": "d" * 64,
            "test_output_sha256": "e" * 64, "test_count": 1})

    def start(self, run, **extra):
        admission = start_data(run, **extra)
        self.record.append("life", life.CONTROLLER, admission)
        return admission["resident"]

    def end(self, run):
        self.record.append("life", life.CONTROLLER, {"kind": "run-finish", "run": run,
            "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})

    def prompt(self, run, resident):
        room = self.record.root
        return self.coordinator.prompt(self.record.read_state(), run, resident, room, room / ".house-client", None)

    def task(self, name, project):
        self.record.append("task", "alice", {"task": name, "title": "Fixture", "description": "Bounded work",
                                             "ready": True, "project": project})

    def finish(self, name, resident, *paths):
        content = b"fixture"
        artifact = {"sha256": hashlib.sha256(content).hexdigest(), "base64": base64.b64encode(content).decode()}
        self.record.append("claim", resident, {"task": name, "expect": 0, "token": name, "seconds": 300})
        self.record.append("finish", resident, {"task": name, "token": name, "result": "Complete",
                                               "artifacts": dict.fromkeys(paths, artifact)})

    def notice(self, run, status, request=None, *, source_change=None):
        receipt = {"run": run, "actor": "bob", "base": "a" * 40, "contribution": "b" * 40,
                   "status": status, "test_exit": 0}
        data = {"text": "house-integration-v1 " + json.dumps(receipt)}
        if source_change is not None:
            data[project_work.SOURCE_CHANGE] = source_change
        self.record.append("say", "bob", data, request)

    def test_order_and_owner_only_warning_are_gated(self):
        with patch("house.record.time.time", return_value=self.started + 48 * HOUR):
            self.start("old-wake", resident=OWNER)
            old = self.prompt("old-wake", OWNER)
            self.assertNotIn("Work efficiently", old)
            self.assertNotIn(WARNING, old)
            self.assertIn("finishing one task does not end it", old)
            self.assertNotIn("stalled_projects", home.inspect(self.record))
            self.end("old-wake")
            self.upgrade()
            regular = self.start("other-wake", agent="opencode", model=providers.DEFAULTS["opencode"])
            owner = self.start("owner-wake", resident=OWNER)
            for run, resident in (("other-wake", regular), ("owner-wake", owner)):
                with self.subTest(resident=resident):
                    prompt = self.prompt(run, resident)
                    # The efficiency order by its heading; newer orders are added above it.
                    orders = "5 December 2026\n" + (SOURCE / "docs/STEWARD_ORDERS.md").read_text().split(
                        "\n## 5 December 2026\n", 1)[1].split("\n## ", 1)[0]
                    for line in orders.splitlines()[2:]:
                        if line:
                            self.assertIn(line.removeprefix("- "), prompt)
                    self.assertNotIn("finishing one task does not end it", prompt)
                    self.assertNotIn("keep going past the first small piece", prompt)
            self.assertIn(f"{WARNING} for 48 hours.", self.prompt("owner-wake", owner))
            self.assertNotIn(WARNING, self.prompt("other-wake", regular))
            self.assertEqual(OWNER, home.inspect(self.record)["stalled_projects"]["later"]["owner"])

    def test_december_ninth_order_appears_after_the_recorded_upgrade(self):
        self.upgrade()
        resident = self.start("historical")
        before = self.prompt("historical", resident)
        self.assertIn("Work efficiently (Steward, 5 December).", before)
        self.assertNotIn("7–8 seconds for pickup", before)
        self.end("historical")
        _, prefix, _ = self.record.read()
        self.upgrade(shelf.HOUSE_WORK_MATTERS)
        resident = self.start("measured")
        state, events, _ = Record(self.record.root).read()
        self.assertEqual(prefix, events[:len(prefix)])
        self.assertTrue(shelf.house_work_matters(state))
        after = self.prompt("measured", resident)
        for line in ("Steward, 9 December 2026", "7–8 seconds for pickup", "Runs issue about 27",
                     "Status/read polling is 61%", "Explorer rounds use 31% of work tokens",
                     "Independent re-verification uses 11%", "Of 487 review runs, 218 ended with no decision",
                     "the cost it reduces in benefit", "measure it before and after in check",
                     "installed and in use, with before and after numbers"):
            self.assertIn(line, after)
        self.assertNotIn("Work efficiently (Steward, 5 December).", after)
        self.assertLess(len(home.EFFICIENCY_ORDER.split()), 150)

    def test_whole_pieces_also_replaces_the_december_fifth_one_task_order_for_builders(self):
        self.upgrade()
        builder = self.start("old-builder")
        self.assertIn("finish one task, hand off and sleep", self.prompt("old-builder", builder))
        self.end("old-builder")
        self.upgrade(project_work.WHOLE_PIECES)
        builder = self.start("new-builder")
        review = self.start("reviewer", mode="review", agent="opencode", model=providers.DEFAULTS["opencode"])
        prompt = self.prompt("new-builder", builder)
        self.assertIn(home.WHOLE_PIECE_GUIDANCE.strip(), prompt)
        self.assertNotIn("finish one task, hand off and sleep", prompt)
        self.assertNotIn("This replaces the November course correction", prompt)
        self.assertIn("finish one task, hand off and sleep", self.prompt("reviewer", review))
        self.assertNotIn(home.WHOLE_PIECE_GUIDANCE.strip(), self.prompt("reviewer", review))

    def test_evidence_and_unsuccessful_reviews_do_not_reset_the_clock(self):
        self.upgrade()
        with patch("house.record.time.time", return_value=self.started + 47 * HOUR):
            self.task("measure", "later")
            author = self.start("measurement")
            self.record.append("arrive", author, {"name": "Builder"})
            self.finish("measure", author, "evidence/runtime.json", "research/results.txt", "docs/notes.md")
            self.end("measurement")
            for status in ("reviewed", "rejected", "conflict", "tests-failed"):
                self.notice("measurement", status)
            self.notice("measurement", "integrated", "measurement-quoted-receipt")
            self.assertEqual({}, home.inspect(self.record)["stalled_projects"])
        with patch("house.record.time.time", return_value=self.started + 49 * HOUR):
            result = home.inspect(Record(self.record.root))["stalled_projects"]["later"]
            self.assertEqual(self.started, result["last_progress_at"])
            self.assertEqual(49, result["hours"])
            self.notice("measurement", "integrated")
            self.assertNotIn("later", home.inspect(self.record)["stalled_projects"])

    def test_staged_migration_counts_only_attested_source_integrations(self):
        for scope in (maintenance.KEEP_MOVING_SCOPE, providers.EFFICIENCY, providers.COUNCIL_STALLS,
                      shelf.HOUSE_WORK_MATTERS):
            self.upgrade(scope)
        activated = self.started + 72 * HOUR
        with patch("house.record.time.time", return_value=self.started + 47 * HOUR):
            self.task("old-notes", "later")
            author = self.start("old-scan")
            self.record.append("arrive", author, {"name": "First builder"})
            self.finish("old-notes", author, "evidence/old.md")
            self.end("old-scan")
            self.notice("old-scan", "integrated")
            before = self.record.read_state()
            self.assertEqual(self.started + 47 * HOUR, before["shelf"]["projects"]["later"]["last_progress_at"])
            self.assertNotIn("last_work_sequence", before["shelf"]["projects"]["later"])
            self.assertNotIn("later", project_work.stalled_projects(before, [], activated))
        with patch("house.record.time.time", return_value=activated):
            self.record.append("say", "alice", {"text": "Prepare a fresh stall window for the upgrade."})
            self.upgrade(project_work.STAGED_MILESTONES)
            state = Record(self.record.root).read_state()
            project = state["shelf"]["projects"]["later"]
            self.assertEqual(state["tasks"]["old-notes"]["finished_at"], project["last_work_sequence"])
            self.assertEqual(activated, project["last_progress_at"])
            self.assertNotIn("later", project_work.stalled_projects(state, [], activated))
        at = activated + 72 * HOUR
        with patch("house.record.time.time", return_value=at):
            self.start("owner-trial", resident=OWNER)
            prompt = self.prompt("owner-trial", OWNER)
            self.assertIn("no integrated source change for 72 hours", prompt)
            self.assertIn("Stage any missing trial on a real copy", prompt)
            self.assertIn("before and after numbers from use or a staged trial", prompt)
            self.assertNotIn("narrow it", prompt)
            self.end("owner-trial")
            self.task("new-notes", "later")
            author = self.start("new-scan")
            self.record.append("arrive", author, {"name": "Second builder"})
            self.finish("new-notes", author, "house/existing.py", "evidence/trial.md")
            self.end("new-scan")
            self.notice("new-scan", "integrated", source_change=False)
            self.notice("old-scan", "integrated", source_change=True)
            state = Record(self.record.root).read_state()
            self.assertEqual(activated, state["shelf"]["projects"]["later"]["last_progress_at"])
            self.assertIn("later", project_work.drop_vote_projects(state, at, "bob"))
            self.drop_vote("bob")
        with patch("house.record.time.time", return_value=at + 1):
            self.task("source", "later")
            author = self.start("build")
            self.record.append("arrive", author, {"name": "Third builder"})
            self.finish("source", author, "evidence/result.md")
            self.end("build")
            self.notice("build", "reviewed", source_change=True)
            self.assertIn("later", home.inspect(self.record)["stalled_projects"])
            self.notice("build", "integrated", source_change=True)
            state = Record(self.record.root).read_state()
            project = state["shelf"]["projects"]["later"]
            self.assertEqual(at + 1, project["last_progress_at"])
            self.assertEqual(state["sequence"], project["last_work_sequence"])
            self.assertNotIn("drop_votes", project)
            self.assertNotIn("later", project_work.drop_vote_projects(state, at + 1, "bob"))

    def test_spinning_project_only_owner_can_create_or_reattach_after_migration(self):
        self.upgrade(maintenance.KEEP_MOVING_SCOPE)
        for number in range(4):
            task = f"evidence-{number}"
            self.task(task, "later")
            self.finish(task, "alice", f"evidence/{task}.md")

        self.task("legacy-created", "later")
        self.task("legacy-reattached", "earlier")
        self.record.append("ready", "alice", {"task": "legacy-reattached", "expect": 0, "ready": True,
                                              "project": "later"})
        self.task("new-reattached", "earlier")
        before = self.record.read_state()
        for task in ("legacy-created", "legacy-reattached"):
            self.assertEqual("later", before["tasks"][task]["project"])

        self.upgrade(project_work.STAGED_MILESTONES)
        self.assertEqual({"later"}, project_work.spinning_projects(self.record.read_state()))
        creation = ("task", {"task": "new-created", "title": "Staged trial", "description": "Run the trial",
                             "ready": True, "project": "later"})
        reattachment = ("ready", {"task": "new-reattached", "expect": 0, "ready": True, "project": "later"})
        self.record.append("wake", OWNER, {})
        for op, data in (creation, reattachment):
            with self.subTest(op=op):
                self.rejected(op, "alice", data, "only its owner opens new pieces")
                self.record.append(op, OWNER, data)
                self.assertEqual("later", self.record.read_state()["tasks"][data["task"]]["project"])

    def test_withdrawing_last_open_task_lets_the_recent_owner_close(self):
        for scope in (maintenance.KEEP_MOVING_SCOPE, providers.HOUSEKEEPING):
            self.upgrade(scope)
        self.task("proof", "later")
        self.finish("proof", "alice", "house/example.py")
        self.task("last-open", "later")
        self.task("old-withdrawal", "earlier")
        self.start("owner-saw-open", resident=OWNER)
        self.end("owner-saw-open")
        prior = self.record.append("withdraw", "alice", {"task": "old-withdrawal", "expect": 0,
                                                         "reason": "No longer needed"})
        self.assertNotIn("last_work_sequence", self.record.read_state()["shelf"]["projects"]["earlier"])

        self.upgrade(project_work.STAGED_MILESTONES)
        state = self.record.read_state()
        projects = state["shelf"]["projects"]
        self.assertEqual(prior["sequence"], projects["earlier"]["last_work_sequence"])
        run = state["life"]["runs"]["owner-saw-open"]
        self.assertLess(projects["later"]["last_work_sequence"], run["started_sequence"])
        self.assertNotIn("later", home.closing_projects(state))
        self.assertIsNone(home.closing_owner(state, "codex", state["at"]))

        withdrawn = self.record.append("withdraw", "alice", {"task": "last-open", "expect": 0,
                                                              "reason": "Ready to stage the trial"})
        state = Record(self.record.root).read_state()
        self.assertEqual(withdrawn["sequence"], state["shelf"]["projects"]["later"]["last_work_sequence"])
        self.assertLess(state["at"] - run["started_at"], home.CLOSING_OWNER_RETRY_SECONDS)
        self.assertIn("later", home.closing_projects(state))
        self.assertEqual(OWNER, home.closing_owner(state, "codex", state["at"]))

    def test_staged_migration_clears_existing_drop_votes(self):
        self.upgrade(maintenance.KEEP_MOVING_SCOPE)
        self.upgrade(providers.COUNCIL_STALLS)
        at = self.started + 72 * HOUR
        with patch("house.record.time.time", return_value=at):
            self.drop_vote("bob")
            self.drop_vote("carol")
            state = self.record.read_state()
            self.assertEqual({"bob", "carol"}, set(state["shelf"]["projects"]["later"]["drop_votes"]))
            self.upgrade(project_work.STAGED_MILESTONES)
            project = Record(self.record.root).read_state()["shelf"]["projects"]["later"]
            self.assertEqual(at, project["last_progress_at"])
            self.assertNotIn("drop_votes", project)
            self.reject_drop_vote("dana", "72 hours")

        with patch("house.record.time.time", return_value=at + 72 * HOUR):
            self.drop_vote("bob")
        project = self.record.read_state()["shelf"]["projects"]["later"]
        self.assertEqual("active", project["status"])
        self.assertEqual({"bob"}, set(project["drop_votes"]))

    def test_council_tidy_replays_and_closes_only_earlier_pending_proposals(self):
        base = {"reason": "Fixture", "base": self.record.read_state()["rule_revision"]}
        self.record.append("council-propose", "alice", base | {"proposal": "rename-rule", "mode": "rule",
                           "title": "Rename rule", "text": "A bounded rule change"})
        self.record.append("council-propose", "alice", base | {"proposal": "repair-runtime", "mode": "renovation",
                           "title": "Repair runtime", "text": json.dumps({"source_commit": "a" * 40,
                           "files": {"house/home.py": "b" * 64}, "summary": "Fixture repair"})})
        self.record.append("propose", "alice", base | {"proposal": "legacy-rule", "text": "Legacy rule"})
        self.upgrade(providers.INSTALL_AFTER_REVIEW)
        before, prefix, head = self.record.read()
        self.assertEqual((before, prefix, head), Record(self.record.root).read())
        self.assertNotIn("project_run_tasks", before)
        self.assertNotIn("last_progress_at", before["shelf"]["projects"]["later"])
        self.assertIn("rename-rule", "\n".join(checks.council(before, "alice")))
        context = body.replay_context()
        old_frame = body.replay(prefix, context)[-1]
        self.assertEqual(3, old_frame["council"]["pending"])
        self.assertTrue(all(before["proposals"][name]["status"] == "pending"
                            for name in ("rename-rule", "repair-runtime", "legacy-rule")))

        self.upgrade(providers.COUNCIL_STALLS)
        state, events, _ = Record(self.record.root).read()
        self.assertEqual(self.record.read()[0], state)
        self.assertEqual(prefix, events[:-1])
        reasons = {"repair-runtime": "Installs now follow independent review and integration (4 December).",
                   "rename-rule": "Closed with the council tidy of 5 December; propose again if still wanted.",
                   "legacy-rule": "Closed with the council tidy of 5 December; propose again if still wanted."}
        frame = body.replay(events, context)[-1]
        self.assertEqual({"pending": 0, "enacted": old_frame["council"]["enacted"]}, frame["council"])
        self.assertEqual(before["council"], state["council"])
        self.assertEqual(before["rules"], state["rules"])
        public = {item["id"]: item for item in frame["voting"]["proposals"]}
        status = self.cli("status", repo=self.record.root)
        brief = summarize(status)
        for key, reason in reasons.items():
            self.assertEqual("lapsed", status["proposals"][key]["status"])
            self.assertEqual(reason, status["proposals"][key]["lapse_reason"])
            self.assertEqual("lapsed", public[key]["status"])
            self.assertEqual({"how": "lapsed", "reason": reason}, public[key]["closure"])
            self.assertNotIn(key, brief)
        self.assertFalse(checks.council(state, "alice"))
        self.rejected("council-enact", "alice", {"proposal": "rename-rule"}, "not pending")
        self.record.append("council-propose", "alice", base | {"proposal": "rename-again", "mode": "rule",
                           "title": "Rename again", "text": "A new proposal"})
        self.assertEqual("pending", Record(self.record.root).read_state()["proposals"]["rename-again"]["status"])

        tail = self.record.read()[1]
        board = runpy.run_path(str(SOURCE / "projects/waymark-review-board/waymark.py"))["read_board"]
        source = board(str(self.record.root), "alice", through=len(events))["source"]
        self.assertEqual(len(events), source["through"])
        self.assertTrue(source["incomplete_prefix"])
        recovery = runpy.run_path(str(SOURCE / "evidence/remote-recovery/verify_remote.py"))
        recovery["verify_local_prefix"](state, events, tail)

    def drop_vote(self, actor, reason="No remaining milestone", *, project="later"):
        return self.record.append("shelf", actor, {"kind": "project-drop-vote", "project": project, "reason": reason})

    def reject_drop_vote(self, actor, message, *, project="later"):
        with self.assertRaisesRegex(ValueError, message):
            self.drop_vote(actor, project=project)

    def test_three_non_owner_votes_drop_at_72_hours_and_wake_offers_it(self):
        self.upgrade(maintenance.KEEP_MOVING_SCOPE)
        self.upgrade()
        deadline = self.record.read_state()["shelf"]["projects"]["later"]["deadline"]
        with patch("house.record.time.time", return_value=deadline):
            for actor in ("bob", "carol", "dana"):
                self.record.append("shelf", actor, {"kind": "project-extend-vote", "project": "later",
                                                   "reason": "Give the owner a chance"})
        at = self.started + 72 * HOUR
        with patch("house.record.time.time", return_value=at - 1):
            self.reject_drop_vote("bob", "unknown shelf action")
            self.upgrade(providers.COUNCIL_STALLS)
            self.reject_drop_vote("bob", "72 hours")
            other = self.start("other-wake", agent="opencode", model=providers.DEFAULTS["opencode"])
            self.assertNotIn("project-drop-vote", self.prompt("other-wake", other))
        with patch("house.record.time.time", return_value=at):
            self.start("owner-wake", resident=OWNER)
            self.record.append("wake", OWNER, {})
            self.assertNotIn("project-drop-vote", self.prompt("owner-wake", OWNER))
            self.assertEqual(1, self.prompt("other-wake", other).count("Project later has stalled."))
            self.reject_drop_vote(OWNER, "owner cannot vote")
            self.drop_vote("bob", "No working first milestone")
            self.reject_drop_vote("bob", "already voted")
            self.drop_vote("carol", "No usable change to review")
            self.assertEqual("active", self.record.read_state()["shelf"]["projects"]["later"]["status"])
            result = self.drop_vote("dana", "Free the slot for another project")
        state, events, head = Record(self.record.root).read()
        self.assertEqual(self.record.read()[0], state)
        store = state["shelf"]
        project = store["projects"]["later"]
        self.assertLess(at, project["deadline"])
        lesson = "No working first milestone\nNo usable change to review\nFree the slot for another project"
        self.assertEqual(("dropped", at, result["sequence"], lesson),
                         (project["status"], project["closed_at"], project["closed_sequence"], project["lesson"]))
        dropped_idea = store["ideas"][project["idea"]]
        self.assertEqual("graveyard", dropped_idea["status"])
        self.assertEqual(lesson, dropped_idea["history"][-1]["lesson"])
        self.assertNotIn("later", project_work.stalled_projects(state, [], at))
        commits = self.record.git("rev-list", "--reverse", "--first-parent", head).decode().splitlines()
        with VerifiedJournal(self.root / "verified.sqlite3", self.record, "fixture") as journal:
            _, verified, _ = journal.read()
            self.assertEqual(events, list(verified[:]))
            self.assertEqual(state, journal.checkpoint(commits)[1])
        with patch("house.record.time.time", return_value=at + HOUR):
            self.record.append("shelf", OWNER, {"kind": "project-drop", "project": "earlier", "lesson": "Fixture"})
            self.record.append("shelf", "alice", {"kind": "explore-start", "round": "new", "expect": 1,
                                                "token": "new", "seconds": shelf.RESEARCH_LEASE_SECONDS})
            self.record.append("shelf", "alice", {"kind": "explore-publish", "round": "new", "token": "new",
                                                "ideas": [idea("new-idea"), idea("another-idea")]})
            self.record.append("shelf", "alice", {"kind": "choice-open", "choice": "new-project",
                                                "milestones": {key: {"milestone": "Working fixture"}
                                                               for key in ("new-idea", "another-idea")}})
            for actor in ("bob", "carol", "dana"):
                self.record.append("shelf", actor, {"kind": "choice-vote", "choice": "new-project",
                                                   "idea": "new-idea", "reason": "Fixture"})
        new = Record(self.record.root).read_state()["shelf"]["projects"]["new-project"]
        self.assertEqual(at + HOUR, new["last_progress_at"])

    def test_only_the_first_integration_counts_across_the_migration(self):
        self.upgrade(maintenance.KEEP_MOVING_SCOPE)
        self.upgrade()
        for task in ("first-build", "late-integration", "new-build", "new-notes"):
            self.task(task, "later")
        with patch("house.record.time.time", return_value=self.started + HOUR):
            author = self.start("first-build")
            self.record.append("arrive", author, {"name": "First builder"})
            self.finish("first-build", author, "house/change.py")
            self.end("first-build")
        with patch("house.record.time.time", return_value=self.started + 2 * HOUR):
            author = self.start("late-integration")
            self.record.append("arrive", author, {"name": "Next builder"})
            self.finish("late-integration", author, "evidence/summary.md")
            self.end("late-integration")
            self.notice("first-build", "integrated")
        at = self.started + 74 * HOUR
        with patch("house.record.time.time", return_value=at - 1):
            self.notice("first-build", "integrated")
            state, events, _ = self.record.read()
            stalls = project_work.stalled_projects(state, events, at - 1)
            self.upgrade(providers.COUNCIL_STALLS)
            state = Record(self.record.root).read_state()
            self.assertEqual(stalls, project_work.stalled_projects(state, [], at - 1))
            self.assertEqual(self.started + 2 * HOUR, stalls["later"]["last_progress_at"])
            self.reject_drop_vote("bob", "72 hours")
        with patch("house.record.time.time", return_value=at):
            self.drop_vote("bob")
            self.finish("new-notes", "dana", "docs/decision.md")
            self.notice("first-build", "integrated", "integrated-for-review-install:first-build")
            self.reject_drop_vote("bob", "already voted")
            self.notice("late-integration", "integrated", "integrated-for-review-install:late-integration")
            self.reject_drop_vote("carol", "72 hours")
            state = Record(self.record.root).read_state()
            self.assertNotIn("later", project_work.stalled_projects(state, [], at))
            self.assertEqual(at, state["shelf"]["projects"]["later"]["last_progress_at"])
        with patch("house.record.time.time", return_value=at + 72 * HOUR):
            self.drop_vote("bob")
            author = self.start("new-build")
            self.record.append("arrive", author, {"name": "New builder"})
            self.finish("new-build", author, "docs/notes.md", "house/new.py")
            self.end("new-build")
            state = Record(self.record.root).read_state()
            self.assertIn("later", project_work.stalled_projects(state, [], at + 72 * HOUR))
            self.drop_vote("carol")
            self.notice("new-build", "integrated")
        with patch("house.record.time.time", return_value=at + 73 * HOUR):
            self.notice("new-build", "integrated", "integrated-for-review-install:new-build")
            self.reject_drop_vote("carol", "72 hours")
            state = Record(self.record.root).read_state()
            project = state["shelf"]["projects"]["later"]
            self.assertEqual(at + 72 * HOUR, project["last_progress_at"])
            self.assertNotIn("drop_votes", project)

    def test_ordinary_finishes_do_not_count_but_first_integration_does(self):
        self.task("build", "later")
        self.task("other-build", "earlier")
        with patch("house.record.time.time", return_value=self.started + 2 * HOUR):
            author = self.start("builder", backlog=True, task="build", task_generation=0)
            self.record.append("arrive", author, {"name": "Builder"})
            self.finish("build", author, "house/change.py", "evidence/notes.md")
            self.end("builder")
        with patch("house.record.time.time", return_value=self.started + 49 * HOUR):
            self.upgrade()
            self.start("owner-wake", resident=OWNER)
            self.assertIn("Your project later", self.prompt("owner-wake", OWNER))
            self.assertIn("Your project earlier", self.prompt("owner-wake", OWNER))
        with patch("house.record.time.time", return_value=self.started + 52 * HOUR):
            self.assertIn("Your project later", self.prompt("owner-wake", OWNER))
            self.notice("builder", "integrated", "integrated-for-review-install:builder")
            self.assertNotIn("Your project later", self.prompt("owner-wake", OWNER))
            self.assertIn("earlier", home.inspect(Record(self.record.root))["stalled_projects"])
        with patch("house.record.time.time", return_value=self.started + 101 * HOUR):
            self.notice("builder", "integrated")
            result = home.inspect(self.record)["stalled_projects"]["later"]
            self.assertEqual(self.started + 52 * HOUR, result["last_progress_at"])
            self.assertEqual(49, result["hours"])

    def test_milestone_advances_and_completion_reset_the_stall_and_votes(self):
        self.upgrade(maintenance.KEEP_MOVING_SCOPE)
        self.upgrade()

        def send(kind, actor="alice", **data):
            self.record.append("shelf", actor, {"kind": kind, **data})

        send("explore-start", round="great", expect=1, token="great", seconds=shelf.RESEARCH_LEASE_SECONDS)
        candidates = ("first-great", "second-great")
        send("explore-publish", round="great", token="great",
             ideas=[idea(key) | {"scale": "great"} for key in candidates])
        send("choice-open", choice="great", slot="great", milestones={
            key: [{"milestone": stage} for stage in ("First", "Second", "Third")] for key in candidates})
        for actor in ("bob", "carol", "dana"):
            send("choice-vote", actor, choice="great", idea=candidates[0], reason="Useful")

        with patch("house.record.time.time", return_value=self.started + HOUR):
            send("project-done", project="great", evidence="trial")
        state, events, _ = self.record.read()
        self.assertNotIn("last_progress_at", state["shelf"]["projects"]["great"])
        self.assertNotIn("great", project_work.stalled_projects(state, events, self.started + 48 * HOUR))
        at = self.started + 73 * HOUR
        with patch("house.record.time.time", return_value=at):
            self.upgrade(providers.COUNCIL_STALLS)
            great = self.record.read_state()["shelf"]["projects"]["great"]
            self.assertEqual(self.started + HOUR, great["last_progress_at"])
            self.drop_vote("bob", project="great")
            self.drop_vote("carol", project="great")
            send("project-done", project="great", evidence="trial")
            self.reject_drop_vote("dana", "72 hours", project="great")
        great = Record(self.record.root).read_state()["shelf"]["projects"]["great"]
        self.assertEqual(("active", 2, at), (great["status"], great["stage"], great["last_progress_at"]))
        self.assertNotIn("drop_votes", great)
        with patch("house.record.time.time", return_value=at + 72 * HOUR):
            self.drop_vote("bob", project="great")
            send("project-done", project="great", evidence="trial")
        great = Record(self.record.root).read_state()["shelf"]["projects"]["great"]
        self.assertEqual(("done", at + 72 * HOUR), (great["status"], great["last_progress_at"]))
        self.assertNotIn("drop_votes", great)

    def test_owner_change_discards_all_votes_and_requires_three_current_non_owners(self):
        self.upgrade(maintenance.KEEP_MOVING_SCOPE)
        self.upgrade(shelf.SHARED)
        self.upgrade()
        self.upgrade(providers.COUNCIL_STALLS)
        for actor in ("bob", "carol", "dana"):
            self.record.append("life", actor, {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})
        at = self.started + 72 * HOUR
        with patch("house.record.time.time", return_value=at):
            self.drop_vote("bob", "Before the transfer")
            self.drop_vote("dana", "Future owner's vote")
            for actor in ("bob", "carol", "dana"):
                self.record.append("shelf", actor, {"kind": "project-vote", "project": "later", "verdict": "continue",
                                                   "reason": "The milestone is still useful and can be tested. The new owner can "
                                                             "finish the working example and ask another resident to try it."})
            self.reject_drop_vote("carol", "72 hours")
        project = Record(self.record.root).read_state()["shelf"]["projects"]["later"]
        self.assertEqual(("dana", at), (project["owner"], project["last_progress_at"]))
        self.assertNotIn("drop_votes", project)
        with patch("house.record.time.time", return_value=at + 72 * HOUR):
            self.reject_drop_vote("dana", "owner cannot vote")
            self.drop_vote("bob", "First fresh vote")
            self.drop_vote("carol", "Second fresh vote")
            self.assertEqual("active", self.record.read_state()["shelf"]["projects"]["later"]["status"])
            self.drop_vote("alice", "Third fresh vote")
        project = Record(self.record.root).read_state()["shelf"]["projects"]["later"]
        self.assertEqual("dropped", project["status"])
        self.assertEqual("First fresh vote\nSecond fresh vote\nThird fresh vote", project["lesson"])
