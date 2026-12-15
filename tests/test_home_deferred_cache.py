"""The admission deferred-review cache never serves a stale decision."""

import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from house import home, source_delivery
from house.maintenance import DELIVERY_SCOPE
from house.providers import HELP_BACKOFF, REVIEW_QUEUE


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
        return home._cached_deferred(self.record, state, at, self.probe, cache)

    def signature(self, state, at):
        return home._deferred_signature(self.record, state, at)

    def test_unchanged_inputs_share_one_scan(self):
        state = self.state()
        at = state["at"]
        cache = {}
        with patch.object(source_delivery, "deferred_reviews",
                          side_effect=source_delivery.deferred_reviews) as scan:
            results = [self.cached(state, at, cache) for _ in range(5)]
        self.assertEqual(1, scan.call_count)
        self.assertTrue(all(result == results[0] for result in results))

    def test_coordinator_shares_queue_scan_until_a_request_changes(self):
        state = self.state()
        state["maintenance"]["migrations"] = {
            scope: {} for scope in (DELIVERY_SCOPE, HELP_BACKOFF, REVIEW_QUEUE)
        }
        self.record.read_state = lambda: state
        runtime = self.record.root / "test-runtime.pyz"
        runtime.touch()
        coordinator = home.Coordinator(self.record, runtime)
        coordinator.recorded_checked = True

        for change_request, expected_scans in ((False, 1), (True, 2)):
            with self.subTest(change_request=change_request):
                changed = False

                def service():
                    nonlocal changed
                    # The mailbox step after queue_review may have changed the journal
                    # before admission reads it.
                    if change_request and scan.call_count and not changed:
                        requests = state["life"]["requests"]
                        requests["help-2"] = {"status": "pending", "review_run": "target-2"}
                        changed = True

                with (
                    patch.object(coordinator, "reap", return_value=[]),
                    patch.object(coordinator, "resolve_completed_help"),
                    patch.object(coordinator, "observe_allowance"),
                    patch.object(coordinator, "renovate", return_value=False),
                    patch.object(coordinator, "service_mailboxes", side_effect=service),
                    patch.object(coordinator, "service_light_mailboxes"),
                    patch.object(home.staffing, "capacity", return_value={"total_limit": 1}),
                    patch.object(home, "workload", return_value={}),
                    patch.object(home, "review_demand", return_value={"wanted_starts": 0}) as demand,
                    patch.object(source_delivery, "review_evidence_wait", return_value="Unreadable"),
                    patch.object(source_delivery, "deferred_reviews",
                                 wraps=source_delivery.deferred_reviews) as scan,
                ):
                    self.assertEqual([], coordinator.tick(poll=False)["started"])
                self.assertEqual(expected_scans, scan.call_count)
                expected_keys = {"help-1", "help-2"} if change_request else {"help-1"}
                self.assertEqual(expected_keys, set(demand.call_args.args[4]))

    def test_receipt_written_during_scan_is_seen_on_next_lookup(self):
        state = self.state()
        at = state["at"]
        cache = {}
        room = self.common / "house-home" / "target-1"
        room.mkdir()
        (room / "contribution.json").write_text(json.dumps({"commit": "abc"}))

        def integrate_during_probe(record, current, run):
            (room / "integration.json").write_text(json.dumps({
                "run": run, "contribution": "abc", "status": "integrated",
            }))
            return "Unreadable"

        first = home._cached_deferred(self.record, state, at, integrate_during_probe, cache)
        self.assertIn("help-1", first)
        self.assertEqual({}, self.cached(state, at, cache))

    def test_unrelated_state_churn_still_shares(self):
        state = self.state()
        at = state["at"]
        cache = {}
        first = self.cached(state, at, cache)
        state["life"]["requests"]["closed"] = {"status": "resolved", "review_run": "old"}
        state["life"]["runs"]["old"] = {"status": "completed", "ended_at": at}
        state["life"]["runs"]["builder"] = {"status": "active", "task": "ordinary"}
        state["tasks"]["ordinary"] = {"status": "claimed"}
        with patch.object(source_delivery, "deferred_reviews",
                          side_effect=AssertionError("unrelated history forced a scan")):
            self.assertEqual(first, self.cached(state, at, cache))
            state["life"]["runs"]["builder"].update(status="completed", ended_at=at)
            state["tasks"]["ordinary"]["status"] = "done"
            self.assertEqual(first, self.cached(state, at, cache))

    def test_assigned_task_becoming_a_review_invalidates(self):
        state = self.state()
        at = state["at"]
        cache = {}
        requests = state["life"]["requests"]
        requests["assign-2"] = {"status": "assigned", "task": "possible-review",
                                "run": "reviewer-run"}
        del state["life"]["runs"]["reviewer-run"]["review"]
        task = state["tasks"]["possible-review"] = {"status": "open"}
        self.assertEqual({}, self.cached(state, at, cache))
        task["review_run"] = "target-1"
        self.assertIn("help-1", self.cached(state, at, cache))
        task["status"] = "done"
        self.assertEqual({}, self.cached(state, at, cache))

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

    def test_closed_review_file_changes_keep_pending_result_cached(self):
        state = self.state()
        at = state["at"]
        state["life"]["requests"]["closed"] = {"status": "resolved", "review_run": "old"}
        old = self.common / "house-home" / "old"
        old.mkdir()
        cache = {}
        expected = self.cached(state, at, cache)
        (old / "integration.json").write_text("{}")
        (old / "contribution.json").write_text("{}")
        with patch.object(source_delivery, "deferred_reviews",
                          side_effect=AssertionError("closed review forced a scan")):
            self.assertEqual(expected, self.cached(state, at, cache))

    def test_no_pending_reviews_skip_signature_file_reads(self):
        state = self.state()
        del state["life"]["requests"]["help-1"]
        with patch.object(Path, "read_bytes", side_effect=AssertionError("unused review file")):
            self.assertEqual({}, self.cached(state, state["at"], {}))

    def test_prerequisite_receipt_refreshes_cached_wait(self):
        state = self.state()
        at = state["at"]
        cache = {}
        source, accepted = "a" * 40, "b" * 40
        state["life"]["runs"]["target-1"]["source_prerequisite"] = {
            "run": "target-2", "source": source,
        }
        self.assertEqual(source_delivery.PREREQUISITE_WAIT,
                         self.cached(state, at, cache)["help-1"]["reason"])

        earlier = self.common / "house-home" / "target-2"
        earlier.mkdir()
        (earlier / "contribution.json").write_text(json.dumps({"commit": source}))
        (earlier / "integration.json").write_text(json.dumps({
            "run": "target-2", "contribution": source, "status": "integrated",
            "candidate_head": accepted, "actor": "alice", "test_exit": 0,
        }))
        with patch("house.source_delivery.ancestor", return_value=True):
            fresh = source_delivery.deferred_reviews(
                self.record, state, at, evidence_wait=self.probe)
            self.assertEqual({}, fresh)
            self.assertEqual(fresh, self.cached(state, at, cache))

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

    def test_retry_time_changes_with_latest_attempt(self):
        state = self.state()
        at = state["at"]
        cache = {}
        runs = state["life"]["runs"]
        runs["attempt-1"] = {"status": "completed", "help_request": "help-1", "ended_at": at - 20}
        runs["attempt-2"] = {"status": "completed", "help_request": "help-1", "ended_at": at - 10}
        before = self.cached(state, at, cache)["help-1"]["retry_at"]
        runs["attempt-2"]["ended_at"] += 5
        after = self.cached(state, at, cache)["help-1"]["retry_at"]
        self.assertEqual(before + 5, after)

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
