"""The efficiency order and stall report use verified journals without launching residents."""
import base64
import hashlib
import json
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

    def notice(self, run, status, request=None):
        receipt = {"run": run, "actor": "bob", "base": "a" * 40, "contribution": "b" * 40,
                   "status": status, "test_exit": 0}
        self.record.append("say", "bob", {"text": "house-integration-v1 " + json.dumps(receipt)}, request)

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
                    orders = (SOURCE / "docs/STEWARD_ORDERS.md").read_text().split("\n## ", 2)[1]
                    for line in orders.splitlines()[2:]:
                        if line:
                            self.assertIn(line.removeprefix("- "), prompt)
                    self.assertNotIn("finishing one task does not end it", prompt)
                    self.assertNotIn("keep going past the first small piece", prompt)
            self.assertIn(f"{WARNING} for 48 hours.", self.prompt("owner-wake", owner))
            self.assertNotIn(WARNING, self.prompt("other-wake", regular))
            self.assertEqual(OWNER, home.inspect(self.record)["stalled_projects"]["later"]["owner"])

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

    def drop_vote(self, actor, reason="No remaining milestone"):
        return self.record.append("shelf", actor, {"kind": "project-drop-vote", "project": "later", "reason": reason})

    def reject_drop_vote(self, actor, message):
        with self.assertRaisesRegex(ValueError, message):
            self.drop_vote(actor)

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

    def test_historical_and_new_progress_use_the_same_stall_clock(self):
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
            self.reject_drop_vote("bob", "already voted")
            self.notice("late-integration", "integrated", "integrated-for-review-install:late-integration")
            self.reject_drop_vote("carol", "72 hours")
            state = Record(self.record.root).read_state()
            self.assertNotIn("later", project_work.stalled_projects(state, [], at))
            self.assertEqual(at, state["shelf"]["projects"]["later"]["last_progress_at"])
        with patch("house.record.time.time", return_value=at + 72 * HOUR):
            self.drop_vote("bob")
            self.finish("new-build", "dana", "docs/notes.md", "house/new.py")
            self.reject_drop_vote("carol", "72 hours")
            state = Record(self.record.root).read_state()
            self.assertNotIn("later", project_work.stalled_projects(state, [], at + 72 * HOUR))
            self.assertNotIn("drop_votes", state["shelf"]["projects"]["later"])
            self.notice("measurement", "integrated")
            self.assertNotIn("later", home.inspect(self.record)["stalled_projects"])

    def test_real_finish_and_later_integration_count_as_progress(self):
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
            self.assertNotIn("Your project later", self.prompt("owner-wake", OWNER))
            self.assertIn("Your project earlier", self.prompt("owner-wake", OWNER))
        with patch("house.record.time.time", return_value=self.started + 52 * HOUR):
            self.assertIn("Your project later", self.prompt("owner-wake", OWNER))
            self.notice("builder", "integrated", "integrated-for-review-install:builder")
            self.assertNotIn("Your project later", self.prompt("owner-wake", OWNER))
            self.assertIn("earlier", home.inspect(Record(self.record.root))["stalled_projects"])
        with patch("house.record.time.time", return_value=self.started + 101 * HOUR):
            result = home.inspect(self.record)["stalled_projects"]["later"]
            self.assertEqual(self.started + 52 * HOUR, result["last_progress_at"])
            self.assertEqual(49, result["hours"])
