"""The efficiency order and stall report use verified journals without launching residents."""
import base64
import hashlib
import json
from unittest.mock import patch

from house import council, home, life, maintenance, providers, shelf
from house.record import Record
from tests.support import HouseCase, SOURCE
from tests.test_helper_staffing import migrate
from tests.test_project_work import projects, start_data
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
