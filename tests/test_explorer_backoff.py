"""Automatic Explorer admission across the backoff migration and round closures."""
import unittest

from house import life, maintenance, project_work, shelf
from tests import test_course_correction, test_shelf
from tests.test_project_work import start_data

MINUTE = 60


class ExplorerBackoffTests(unittest.TestCase):
    def setUp(self):
        fixture = test_course_correction.CourseMigrationTests()
        fixture.setUp()
        self.h = fixture.h
        self.migration = fixture.migration()
        self.migration.pop("rule_base")
        self.h.event("owner-migrate", self.migration)
        self.install(maintenance.EXPLORER_SCOPE)
        self.h.event("life", {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})

    def install(self, scope=life.EXPLORER_BACKOFF):
        old = maintenance.protected_manifest(self.h.state)
        self.h.event("owner-migrate", self.migration | {
            "scope": scope, "approval_sha256": maintenance.SOURCES.get(scope, "a" * 64),
            "protected_files": old, "previous_manifest_sha256": maintenance.fingerprint(old)})

    def explore(self, key):
        generation = self.h.state.get("shelf", {}).get("generation", 0)
        self.h.event("shelf", {"kind": "explore-start", "round": key, "token": key,
                              "expect": generation, "seconds": 5 * MINUTE})

    def release(self, key):
        self.h.now += MINUTE
        self.h.event("shelf", {"kind": "explore-release", "round": key, "token": key,
                              "reason": "The idea is already covered."})

    def demand(self, at=None):
        return life.explorer_demand(self.h.state, self.h.now if at is None else at)

    def assert_backoff(self, minutes):
        retry = self.h.now + minutes * MINUTE
        self.assertIsNone(self.demand(retry - 1))
        self.assertEqual(self.h.state["shelf"]["generation"], self.demand(retry))

    def test_no_backoff_before_migration(self):
        self.explore("old")
        self.release("old")
        self.assertEqual(1, self.demand())
        self.h.event("life", start_data("historical", explore_generation=1), life.CONTROLLER)
        self.assertIn("historical", self.h.state["life"]["runs"])

    def test_release_blocks_demand_for_thirty_minutes(self):
        self.install()
        self.explore("first")
        self.release("first")
        migration = self.h.state["maintenance"]["migrations"][life.EXPLORER_BACKOFF]
        self.assertEqual(self.h.now - MINUTE, migration["at"])
        self.assertIsNone(self.demand())
        self.assert_backoff(30)

    def test_repeated_releases_and_expiries_double_then_cap_the_delay(self):
        self.install()
        self.explore("first")
        self.release("first")
        self.h.now += 30 * MINUTE
        self.explore("expired")
        self.h.now += 5 * MINUTE
        self.h.event("say", {"text": "Record the elapsed lease."})
        self.assertEqual("expired", self.h.state["shelf"]["rounds"]["expired"]["status"])
        self.assert_backoff(60)
        for index, delay in ((3, 60), (4, 120)):
            with self.subTest(round_number=index):
                self.h.now += delay * MINUTE
                key = f"round-{index}"
                self.explore(key)
                self.release(key)
                self.assert_backoff(120)

    def test_publication_resets_the_streak_in_closure_order(self):
        self.install()
        self.explore("z-released")
        self.release("z-released")
        self.explore("a-published")
        self.h.event("shelf", {"kind": "explore-publish", "round": "a-published",
                              "token": "a-published", "ideas": [test_shelf.idea(key) for key in ("a", "b")]})
        store = self.h.state["shelf"]
        store["rounds"] = dict(sorted(store["rounds"].items()))
        self.assertEqual(2, self.demand())
        self.explore("next")
        self.release("next")
        self.assert_backoff(30)

    def test_live_steward_research_permit_bypasses_backoff(self):
        for scope in (shelf.FLOW, shelf.HOUSE_REPAIRS, shelf.HOUSE_RESEARCH, life.EXPLORER_BACKOFF):
            self.install(scope)
        self.h.state["maintenance"]["migrations"][project_work.STAGED_MILESTONES] = {"at": self.h.now}
        self.explore("first")
        self.release("first")
        self.assertIsNone(self.demand())
        self.h.event("shelf", {"kind": "research-permit", "rounds": 1, "reason": "Stage a trial."})
        self.assertEqual(1, self.demand())
        self.explore("permitted")
        self.release("permitted")
        self.assertIsNone(self.demand())

    def test_only_closures_at_or_after_install_count(self):
        self.explore("old")
        self.release("old")
        self.h.now += MINUTE
        self.install()
        self.assertEqual(1, self.demand())
        self.explore("new")
        self.h.event("shelf", {"kind": "explore-release", "round": "new", "token": "new",
                              "reason": "Already covered."})
        self.assertIsNone(self.demand())
        self.assert_backoff(30)

    def test_run_start_rechecks_backoff_at_admission(self):
        self.install()
        self.explore("first")
        self.release("first")
        self.assertIsNone(life.workload(self.h.state, self.h.now)["explore_generation"])
        data = start_data("retry", explore_generation=1)
        self.h.reject("life", data, "Explorer demand changed", life.CONTROLLER)
        self.h.now += 30 * MINUTE
        self.h.event("life", data, life.CONTROLLER)
        self.assertIn("retry", self.h.state["life"]["runs"])
