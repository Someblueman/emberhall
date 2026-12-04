"""Review retry scheduling against a disposable journal and real source rooms."""
import shutil
from unittest.mock import patch

from house import council, home, home_work, life, maintenance, providers, source_delivery
from house.integrate import inspect_contribution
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
