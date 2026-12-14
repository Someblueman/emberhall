"""The admission deferred-review cache never serves a stale decision."""

import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from house import home, source_delivery
from house.providers import HELP_BACKOFF


class DeferredCacheTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="deferred-cache-")
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        self.common = root / "common"
        (self.common / "house-home").mkdir(parents=True)
        self.record = SimpleNamespace(common=self.common, root=root)

    def state(self):
        now = time.time()
        return {
            "at": now,
            "maintenance": {"migrations": [HELP_BACKOFF]},
            "residents": {"alice": {}, "bob": {}},
            "tasks": {},
            "life": {
                "requests": {
                    "help-1": {"status": "pending", "review_run": "target-1"},
                    "assign-2": {"status": "assigned", "review_run": "target-2",
                                 "run": "reviewer-run"},
                },
                "runs": {
                    "target-1": {"status": "completed", "started_sequence": 1,
                                 "ended_at": now - 100.0, "resident": "bob"},
                    "reviewer-run": {"status": "active", "started_sequence": 10,
                                     "resident": "alice",
                                     "review": {"target": "target-2",
                                                "deadline": now + 1000.0}},
                    "target-2": {"status": "completed", "started_sequence": 2,
                                 "ended_at": now - 50.0, "resident": "bob"},
                },
            },
        }

    def probe(self, record, state, run):
        return None

    def cached(self, state, at, cache):
        return home._cached_deferred(self.record, state, at, self.probe, cache, {})

    def signature(self, state, at):
        return home._deferred_signature(self.record, state, at, {})

    def test_unchanged_inputs_share_one_scan(self):
        state = self.state()
        at = state["at"]
        cache = {}
        with patch.object(source_delivery, "deferred_reviews",
                          side_effect=source_delivery.deferred_reviews) as scan:
            results = [self.cached(state, at, cache) for _ in range(5)]
        self.assertEqual(1, scan.call_count)
        self.assertTrue(all(result == results[0] for result in results))

    def test_unrelated_state_churn_still_shares(self):
        state = self.state()
        at = state["at"]
        cache = {}
        first = self.cached(state, at, cache)
        state = dict(state, notes={"unrelated": True})
        with patch.object(source_delivery, "deferred_reviews",
                          side_effect=AssertionError("stale recompute")):
            self.assertEqual(first, self.cached(state, at, cache))

    def test_reassigning_request_run_empties_reviewer(self):
        # The active reviewer reaches target-1 only through the assigned
        # request's run and its task, so repointing the request releases it.
        state = self.state()
        at = state["at"]
        state["tasks"]["review-target-1"] = {"status": "open", "review_run": "target-1"}
        state["life"]["runs"]["reviewer-run"]["task"] = "review-target-1"
        state["life"]["runs"]["reviewer-run"]["review"] = {
            "target": "target-2", "deadline": at + 1000.0}
        state["life"]["requests"]["assign-2"]["review_run"] = "target-1"
        cache = {}
        self.assertIn("help-1", self.cached(state, at, cache))
        state["life"]["requests"]["assign-2"]["run"] = "target-2"
        self.assertNotIn("help-1", self.cached(state, at, cache))

    def test_completed_reviewer_run_invalidates(self):
        state = self.state()
        at = state["at"]
        before = self.signature(state, at)
        state["life"]["runs"]["reviewer-run"]["status"] = "completed"
        state["life"]["runs"]["reviewer-run"]["ended_at"] = at + 100.0
        self.assertNotEqual(before, self.signature(state, at))

    def test_run_task_change_invalidates(self):
        state = self.state()
        at = state["at"]
        before = self.signature(state, at)
        state["life"]["runs"]["reviewer-run"]["task"] = "review-target-2"
        state["tasks"]["review-target-2"] = {"status": "open", "review_run": "target-2"}
        self.assertNotEqual(before, self.signature(state, at))

    def test_started_sequence_ordering_invalidates(self):
        state = self.state()
        at = state["at"]
        before = self.signature(state, at)
        state["life"]["runs"]["reviewer-run"]["started_sequence"] = 5
        self.assertNotEqual(before, self.signature(state, at))

    def test_deadline_crossing_invalidates(self):
        state = self.state()
        deadline = state["life"]["runs"]["reviewer-run"]["review"]["deadline"]
        self.assertNotEqual(self.signature(state, deadline - 10.0),
                            self.signature(state, deadline + 10.0))

    def test_new_resident_membership_invalidates(self):
        state = self.state()
        at = state["at"]
        before = self.signature(state, at)
        state["residents"]["carol"] = {}
        self.assertNotEqual(before, self.signature(state, at))

    def test_backoff_flag_change_invalidates(self):
        state = self.state()
        at = state["at"]
        before = self.signature(state, at)
        state["maintenance"] = {"migrations": []}
        self.assertNotEqual(before, self.signature(state, at))

    def test_integration_result_file_change_invalidates(self):
        state = self.state()
        at = state["at"]
        before = self.signature(state, at)
        private = self.common / "house-home" / "target-1"
        private.mkdir()
        (private / "contribution.json").write_text(json.dumps({"commit": "abc"}))
        (private / "integration.json").write_text(
            json.dumps({"run": "target-1", "contribution": "abc", "status": "integrated",
                        "actor": "alice", "test_exit": 0}))
        self.assertNotEqual(before, self.signature(state, at))

    def test_prerequisite_pin_change_invalidates(self):
        state = self.state()
        at = state["at"]
        before = self.signature(state, at)
        state["life"]["runs"]["target-1"]["source_prerequisite"] = {
            "run": "target-2", "source": "deadbeef"}
        self.assertNotEqual(before, self.signature(state, at))

    def test_attempt_backoff_change_invalidates(self):
        state = self.state()
        at = state["at"]
        before = self.signature(state, at)
        state["life"]["runs"]["attempt-1"] = (
            {"status": "completed", "help_request": "help-1", "ended_at": at - 10.0,
             "started_sequence": 3, "resident": "bob"})
        self.assertNotEqual(before, self.signature(state, at))

    def test_cached_matches_fresh_after_each_change(self):
        mutations = [
            lambda s: s["life"]["requests"]["assign-2"].update(run="target-2"),
            lambda s: s["life"]["runs"]["reviewer-run"].update(started_sequence=7),
            lambda s: s["life"]["runs"]["reviewer-run"].update(task="review-target-2"),
            lambda s: s["life"]["runs"]["reviewer-run"].update(status="completed"),
            lambda s: s["maintenance"].update(migrations=[]),
        ]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                state = self.state()
                at = state["at"]
                cache = {}
                self.cached(state, at, cache)
                mutate(state)
                expected = source_delivery.deferred_reviews(
                    self.record, state, at, evidence_wait=self.probe)
                self.assertEqual(expected, self.cached(state, at, cache))

    def test_cached_matches_fresh_at_deadline_boundary(self):
        state = self.state()
        cache = {}
        deadline = state["life"]["runs"]["reviewer-run"]["review"]["deadline"]
        for at in (state["at"], deadline - 10.0, deadline + 10.0):
            expected = source_delivery.deferred_reviews(
                self.record, state, at, evidence_wait=self.probe)
            self.assertEqual(expected, self.cached(state, at, cache))
