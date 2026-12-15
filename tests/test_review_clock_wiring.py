"""Deadline behavior the runtime must preserve when using the review clock."""

import json
import subprocess
import unittest
from unittest.mock import patch

from house import housekeeping, source_delivery
from house.files import workspace_path
from house.home import Coordinator, pending_contributions, write_private
from house.home_work import contribution, git, preserve, room
from house.integrate import integrate, persist_result
from house.life import CONTROLLER
from house.record import Record
from house.resident_actions import execute
from house.review_clock import DEFAULT_REVIEW_LEASE_SECONDS, ReviewLedger, simulate_trial
from house.review_clock_status import check_exactly_one
from tests.support import HouseCase


class ReviewClockTrialTest(unittest.TestCase):
    def test_each_review_ends_in_exactly_one_terminal_state(self):
        led = simulate_trial()
        for entry in led.all_entries():
            self.assertTrue(entry.terminal)
            decided = entry.state == "decided"
            expired = entry.state == "expired"
            self.assertNotEqual(decided, expired)

    def test_no_silent_undecided_after_sweep_past_all_deadlines(self):
        led = ReviewLedger()
        t = 1_000_000.0
        for run in ("r1", "r2", "r3", "r4"):
            led.assign(run, t, lease_seconds=3600.0)
        led.decide("r1", t + 100.0, "accept")
        led.sweep(t + 10_000.0)
        self.assertEqual(led.measure(t + 10_000.0)["pending"], 0)

    def test_sweep_is_idempotent(self):
        led = ReviewLedger()
        t = 500_000.0
        led.assign("r1", t, lease_seconds=60.0)
        first = led.sweep(t + 120.0)
        self.assertEqual(first, ["r1"])
        self.assertEqual(led.sweep(t + 120.0), [])
        self.assertEqual(led.sweep(t + 999_999.0), [])
        self.assertEqual(led.entry("r1").expired_at, t + 120.0)

    def test_one_decision_rule_after_expiry(self):
        led = ReviewLedger()
        t = 2_000_000.0
        led.assign("r1", t, lease_seconds=60.0)
        led.sweep(t + 61.0)
        with self.assertRaises(ValueError):
            led.decide("r1", t + 62.0, "accept")

    def test_one_decision_rule_after_decision(self):
        led = ReviewLedger()
        t = 3_000_000.0
        led.assign("r1", t, lease_seconds=3600.0)
        led.decide("r1", t + 10.0, "accept")
        with self.assertRaises(ValueError):
            led.decide("r1", t + 20.0, "reject")
        with self.assertRaises(ValueError):
            led.assign("r1", t + 30.0)

    def test_deadline_boundary(self):
        led = ReviewLedger()
        t = 4_000_000.0
        led.assign("early", t, lease_seconds=3600.0)
        led.assign("edge", t, lease_seconds=3600.0)
        led.decide("early", t + 3599.0, "accept")
        self.assertEqual(led.sweep(t + 3600.0), ["edge"])
        self.assertEqual(led.entry("early").state, "decided")
        self.assertEqual(led.entry("edge").state, "expired")

    def test_measure_reports_share_and_median(self):
        led = ReviewLedger()
        t = 5_000_000.0
        led.assign("a", t, lease_seconds=3600.0)
        led.assign("b", t, lease_seconds=3600.0)
        led.assign("c", t, lease_seconds=3600.0)
        led.decide("a", t + 600.0, "accept")
        led.decide("b", t + 1800.0, "accept")
        led.sweep(t + 3600.0)
        m = led.measure(t + 3600.0)
        self.assertEqual(m["total"], 3)
        self.assertEqual(m["decided"], 2)
        self.assertEqual(m["expired"], 1)
        self.assertEqual(m["pending"], 0)
        self.assertEqual(m["share_without_decision"], 0.3333)
        self.assertEqual(m["median_hours_to_decision"], 0.3333)

    def test_builder_wait_accrues_only_for_pending_reviews(self):
        ledger = ReviewLedger()
        ledger.assign("decided", 0.0)
        ledger.assign("expired", 0.0)
        ledger.assign("pending", 3600.0, lease_seconds=7200.0)
        ledger.decide("decided", 600.0, "accept")
        self.assertEqual(ledger.sweep(4500.0), ["expired"])

        # Expiry releases the builder when it is recorded, at 4500 seconds.
        self.assertEqual(ledger.measure(5400.0)["builder_wait_hours"], 1.9167)
        self.assertEqual(ledger.measure(7200.0)["builder_wait_hours"], 2.4167)
        ledger.decide("pending", 7200.0, "reject")
        self.assertEqual(ledger.measure(10800.0)["builder_wait_hours"], 2.4167)

    def test_empty_ledger_has_zero_builder_wait(self):
        self.assertEqual(ReviewLedger().measure(3600.0)["builder_wait_hours"], 0.0)

    def test_earlier_decisions_reduce_total_builder_wait(self):
        totals = []
        for decision_time in (1800.0, 600.0):
            ledger = ReviewLedger()
            ledger.assign("decided", 0.0)
            ledger.assign("expired", 0.0)
            ledger.decide("decided", decision_time, "accept")
            ledger.sweep(3600.0)
            totals.append(ledger.measure(7200.0)["builder_wait_hours"])

        self.assertEqual(totals, [1.5, 1.1667])


class ReviewClockDeadlineTest(unittest.TestCase):
    def test_expiry_wins_at_and_after_deadline_in_both_orders(self):
        for now in (160.0, 161.0):
            for sweep_first in (False, True):
                with self.subTest(now=now, sweep_first=sweep_first):
                    ledger = ReviewLedger()
                    ledger.assign("review", 100.0, lease_seconds=60.0)
                    if sweep_first:
                        self.assertEqual(ledger.sweep(now), ["review"])

                    with self.assertRaisesRegex(ValueError, "already ended as expired"):
                        ledger.decide("review", now, "accept")
                    self.assertEqual(ledger.sweep(now), [])
                    with self.assertRaisesRegex(ValueError, "already ended as expired"):
                        ledger.decide("review", now + 30, "reject")
                    self.assertEqual(ledger.sweep(now + 30), [])

                    entry = ledger.entry("review")
                    self.assertEqual(entry.state, "expired")
                    self.assertEqual(entry.expired_at, now)
                    self.assertIsNone(entry.outcome)
                    self.assertIsNone(entry.decided_at)

    def test_decision_immediately_before_deadline_survives_sweep(self):
        ledger = ReviewLedger()
        ledger.assign("review", 100.0, lease_seconds=60.0)

        self.assertEqual(ledger.sweep(159.999), [])
        ledger.decide("review", 159.999, "accept")
        self.assertEqual(ledger.sweep(160.0), [])

        entry = ledger.entry("review")
        self.assertEqual(entry.state, "decided")
        self.assertEqual(entry.outcome, "accept")
        self.assertEqual(entry.decided_at, 159.999)
        self.assertIsNone(entry.expired_at)


class ReviewAdmissionReplayTests(unittest.TestCase):
    def setUp(self):
        from tests.test_source_review import SourceReviewTests

        fixture = SourceReviewTests()
        fixture.setUp()
        fixture.enable()
        self.journal = fixture.h
        self.start_data = fixture.prior.start_data
        self.controller = CONTROLLER
        fixture.prior.start("contribution")
        self.stop("contribution")
        self.journal.event("life", {"kind": "help", "request": "hand-filed",
                                   "review_run": "contribution", "reason": "Review"})

    def stop(self, run):
        self.journal.event("life", {"kind": "run-finish", "run": run, "outcome": "success",
                                   "exit_code": 0, "usage": {}, "elapsed_seconds": 1},
                           self.controller)

    def assign(self, run, **extra):
        self.journal.event("life", self.start_data(run, help_request="hand-filed",
                                                  mode="review", **extra), self.controller)

    def request(self):
        return self.journal.state["life"]["requests"]["hand-filed"]

    def test_legacy_unmarked_review_can_be_reassigned_at_3600_seconds(self):
        self.journal.now += 1
        self.assign("old-reviewer")
        self.journal.now += 100
        self.stop("old-reviewer")
        self.assertEqual(self.request()["status"], "pending")
        self.journal.now += 3500
        self.assign("next-old-reviewer")
        self.assertEqual(self.request()["status"], "assigned")
        self.assertEqual(self.request()["run"], "next-old-reviewer")
        self.assertNotIn("review_deadline", self.request())

    def test_existing_request_enrolls_at_its_first_marked_assignment(self):
        self.assign("old-reviewer")
        self.journal.now += 100
        self.stop("old-reviewer")
        self.journal.now += 3500
        self.assign("new-reviewer", review_lease_seconds=3600)
        self.assertEqual(self.request()["review_deadline"], self.journal.now + 3600)


class ReviewClockJournalTests(HouseCase):
    def setUp(self):
        super().setUp()
        from tests.test_explorer_dispatch_home import configure
        from tests.test_source_review import SourceReviewTests

        fixture = configure(self, SourceReviewTests)
        self.start_data = fixture.prior.start_data
        self.private = self.record.common / "house-home"
        self.private.mkdir()
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test",
            "-c", "user.email=test@local", "commit", "--allow-empty", "-m", "Review source")
        base = git(self.repo, "rev-parse", "HEAD")
        self.now = self.record.read_state()["at"] + 1
        clock = patch("house.record.time.time", side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.record.append("life", CONTROLLER, self.start_data("contribution", source_head=base))
        workspace = room(self.record, self.private, "contribution", base)
        (workspace / "candidate.txt").write_text("Source to review\n")
        folder = self.private / "contribution"
        folder.mkdir()
        contribution(workspace, base, folder / "contribution.json", journal_artifacts={})
        self.stop("contribution")

    def stop(self, run):
        self.record.append("life", CONTROLLER, {"kind": "run-finish", "run": run,
                                               "outcome": "success", "exit_code": 0, "usage": {},
                                               "elapsed_seconds": 1})

    def assign(self, key, *, automatic=False, run="reviewer"):
        help_data = {"kind": "help", "request": key, "review_run": "contribution", "reason": "Review"}
        if automatic:
            help_data["lease_seconds"] = 60
        self.record.append("life", CONTROLLER if automatic else "alice", help_data)
        self.admit(key, run, automatic=automatic)

    def admit(self, key, run, *, automatic=False):
        admission = self.start_data(run, help_request=key, mode="review")
        if not automatic:
            admission["review_lease_seconds"] = 60
        self.record.append("life", CONTROLLER, admission)
        self.record.append("arrive", "resident-" + run, {"name": run})

    def outcome(self, run):
        return Record(self.repo).read_state()["life"]["runs"][run]["review"]

    def offer_typed_help(self):
        staffing = patch("house.staffing.enabled", return_value=True)
        staffing.start()
        self.addCleanup(staffing.stop)
        self.record.append("task", "alice", {"task": "typed-review", "title": "Review contribution",
                                             "description": "Independent review", "helper": "review",
                                             "review_run": "contribution"})
        self.record.append("life", "alice", {"kind": "help", "request": "typed-help",
                                             "task": "typed-review", "reason": "Review through a task"})

    def test_expired_help_followed_by_typed_replacement_records_exactly_one_decision(self):
        self.assign("initial")
        self.now += 60
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 1)
        first_expiry = self.now
        self.now += 1
        self.offer_typed_help()
        self.admit("typed-help", "replacement")
        self.record.append("claim", "resident-replacement", {"task": "typed-review", "token": "claim-token",
                                                             "expect": 0, "seconds": 60})
        self.assertEqual(self.outcome("replacement")["deadline"], self.now + 60)
        self.assertEqual(source_delivery.active_reviewers(self.record.read_state()),
                         {"contribution": "resident-replacement"})
        self.now += 59
        with self.assertRaisesRegex(ValueError, "no live assignment"):
            integrate(self.record, "contribution", "resident-reviewer", reject="Expired reviewer")
        result = integrate(self.record, "contribution", "resident-replacement", reject="Reviewed source")
        self.assertEqual(result["review_assignment"], "replacement")
        self.assertEqual(result, integrate(self.record, "contribution", "resident-replacement", reject="Reviewed source"))
        self.now += 1
        self.stop("replacement")
        self.stop("reviewer")
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 0)
        self.assertEqual(self.outcome("reviewer")["expired_at"], first_expiry)
        self.assertNotIn("outcome", self.outcome("reviewer"))
        self.assertEqual(self.outcome("replacement")["outcome"], "rejected")
        self.assertNotIn("expired_at", self.outcome("replacement"))
        state, events, _ = Record(self.repo).read()
        self.assertEqual(state["life"]["requests"]["typed-help"]["status"], "resolved")
        self.assertEqual([(event["data"]["kind"], event["data"]["run"]) for event in events
                          if event["op"] == "life" and event["data"]["kind"] in {"review-expired", "review-decided"}],
                         [("review-expired", "reviewer"), ("review-decided", "replacement")])

    def test_typed_review_cannot_decide_at_its_deadline(self):
        self.offer_typed_help()
        assignment = self.coordinator_admission("typed-help")
        run = assignment["run"]
        actor = "resident-" + run
        self.assertEqual(assignment["review_lease_seconds"], DEFAULT_REVIEW_LEASE_SECONDS)
        self.record.append("arrive", actor, {"name": "Typed reviewer"})
        self.now += DEFAULT_REVIEW_LEASE_SECONDS
        with self.assertRaisesRegex(ValueError, "deadline reached"):
            integrate(self.record, "contribution", actor, reject="At deadline")
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 1)
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 0)
        self.assertEqual(self.outcome(run)["expired_at"], self.now)
        self.assertNotIn("outcome", self.outcome(run))
        self.assertFalse((self.private / "contribution/integration.json").exists())

    def test_marked_hand_filed_review_expires_once_and_replays(self):
        self.assign("manual")
        self.now += 59
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 0)
        self.now += 1
        with self.assertRaisesRegex(ValueError, "source review deadline reached"):
            source_delivery.require_review_before_deadline(
                self.record.read_state(), "contribution", "resident-reviewer")
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 0)
        reread = Record(self.repo).read_state()["life"]["requests"]["manual"]
        self.assertEqual((reread["status"], reread["expired_at"]), ("expired", self.now))
        self.assertEqual(self.outcome("reviewer")["expired_at"], self.now)
        self.stop("reviewer")
        self.assertEqual(self.outcome("reviewer")["expiry_reason"], "deadline reached")
        self.rejected("life", CONTROLLER, {"kind": "help-resolved", "request": "manual",
                                           "reason": "Late decision"}, "already expired")

    def test_automatic_review_keeps_its_recorded_lease_and_decision(self):
        self.assign("automatic", automatic=True)
        request = self.record.read_state()["life"]["requests"]["automatic"]
        self.assertEqual(request["review_deadline"], self.now + 60)
        self.now += 59
        decision = integrate(self.record, "contribution", "resident-reviewer", reject="Reviewed source")
        self.assertEqual(decision["status"], "rejected")
        decided_at = self.now
        self.now += 1
        self.stop("reviewer")
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 0)
        request = self.record.read_state()["life"]["requests"]["automatic"]
        self.assertEqual(request["status"], "resolved")
        self.assertEqual(self.outcome("reviewer")["decided_at"], decided_at)
        self.assertNotIn("expired_at", self.outcome("reviewer"))

    def test_stop_and_reassignment_each_get_a_separate_terminal_outcome(self):
        self.assign("manual")
        self.now += 30
        self.stop("reviewer")
        stopped = self.outcome("reviewer")
        self.assertEqual(stopped["expired_at"], self.now)
        self.assertNotIn("decided_at", stopped)

        self.now += 29
        with self.assertRaisesRegex(ValueError, "no live assignment"):
            integrate(self.record, "contribution", "bob", reject="Late refusal")
        self.assertFalse((self.private / "contribution/integration.json").exists())
        self.rejected("life", CONTROLLER, {"kind": "help-resolved", "request": "manual",
                                           "reason": "Late decision"}, "needs its own decision")
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 0)

        self.admit("manual", "replacement")
        self.assertEqual(self.outcome("replacement")["deadline"], self.now + 60)
        self.now += 1
        decision = integrate(self.record, "contribution", "resident-replacement", reject="Reviewed source")
        self.assertEqual(decision["review_assignment"], "replacement")
        self.assertEqual(self.outcome("reviewer"), stopped)
        self.assertEqual(self.outcome("replacement")["outcome"], "rejected")
        self.assertNotIn("expired_at", self.outcome("replacement"))

    def test_early_stop_pending_request_expires_at_deadline_on_sweep(self):
        self.assign("manual")
        deadline = self.outcome("reviewer")["deadline"]
        self.now += 30
        self.stop("reviewer")
        stopped = dict(self.outcome("reviewer"))

        self.now = deadline - 1
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 0)
        self.rejected("life", CONTROLLER, {"kind": "review-expired", "run": "reviewer"},
                      "not due to expire")
        self.assertEqual(self.record.read_state()["life"]["requests"]["manual"]["status"], "pending")

        self.now = deadline
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 1)
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 0)
        state = Record(self.record.root).read_state()
        request = state["life"]["requests"]["manual"]
        self.assertEqual((request["status"], request["expired_at"]), ("expired", deadline))
        self.assertEqual(self.outcome("reviewer"), stopped)
        audit = check_exactly_one(state)
        self.assertTrue(audit["ok"], audit["violations"])
        self.assertEqual((audit["settled_once"], audit["pending"]), (1, 0))
        with self.assertRaisesRegex(ValueError, "help already taken"):
            self.admit("manual", "replacement")

    def test_automatic_early_stop_expires_at_deadline_and_queues_one_replacement(self):
        source_delivery.queue_review(self.record, self.private)
        original = "source-review-contribution"
        self.admit(original, "reviewer", automatic=True)
        deadline = self.outcome("reviewer")["deadline"]
        self.now += 30
        self.stop("reviewer")

        self.now = deadline - 1
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(list(self.record.read_state()["life"]["requests"]), [original])
        self.assertEqual(self.record.read_state()["life"]["requests"][original]["status"], "pending")

        self.now = deadline
        replacement = self.queued_replacement(original)
        self.admit(replacement, "second", automatic=True)
        self.now += 1
        integrate(self.record, "contribution", "resident-second", reject="Reviewed source")
        self.stop("second")

        state = Record(self.record.root).read_state()
        requests = state["life"]["requests"]
        self.assertEqual({key: item["status"] for key, item in requests.items()},
                         {original: "expired", replacement: "resolved"})
        audit = check_exactly_one(state)
        self.assertTrue(audit["ok"], audit["violations"])
        self.assertEqual((audit["settled_once"], audit["pending"]), (2, 0))

    def test_early_stop_reassigned_before_deadline_uses_new_deadline(self):
        self.assign("manual")
        first_deadline = self.outcome("reviewer")["deadline"]
        self.now += 30
        self.stop("reviewer")
        self.now += 15
        self.admit("manual", "replacement")
        second_deadline = self.outcome("replacement")["deadline"]

        self.now = first_deadline + 10
        self.assertLess(self.now, second_deadline)
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 0)
        self.rejected("life", CONTROLLER, {"kind": "review-expired", "run": "reviewer"},
                      "already ended")
        state = self.record.read_state()
        state["at"] = self.now
        audit = check_exactly_one(state)
        self.assertTrue(audit["ok"], audit["violations"])
        self.assertEqual((audit["settled_once"], audit["pending"]), (0, 1))

        self.now = second_deadline
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 1)
        state = Record(self.record.root).read_state()
        self.assertEqual(state["life"]["requests"]["manual"]["status"], "expired")
        audit = check_exactly_one(state)
        self.assertTrue(audit["ok"], audit["violations"])
        self.assertEqual((audit["settled_once"], audit["pending"]), (1, 0))

    def test_stop_at_deadline_expires_request_before_sweep(self):
        self.assign("manual")
        self.now = self.outcome("reviewer")["deadline"]
        self.stop("reviewer")
        request = self.record.read_state()["life"]["requests"]["manual"]
        self.assertEqual((request["status"], request["expired_at"]), ("expired", self.now))
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 0)
        stopped = self.outcome("reviewer")
        self.assertEqual(stopped["expired_at"], self.now)
        self.assertNotIn("decided_at", stopped)

    def test_stop_after_deadline_expires_request_before_sweep(self):
        self.assign("manual")
        self.now = self.outcome("reviewer")["deadline"] + 1
        self.stop("reviewer")
        request = self.record.read_state()["life"]["requests"]["manual"]
        self.assertEqual((request["status"], request["expired_at"]), ("expired", self.now))
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 0)

    def test_stop_before_deadline_still_returns_request_to_pending(self):
        self.assign("manual")
        self.now += 30
        self.stop("reviewer")
        request = self.record.read_state()["life"]["requests"]["manual"]
        self.assertEqual(request["status"], "pending")
        self.assertNotIn("expired_at", request)

    def test_unassigned_resident_cannot_decide_at_deadline_before_sweep(self):
        self.assign("manual")
        self.now += 60
        with self.assertRaisesRegex(ValueError, "deadline reached"):
            integrate(self.record, "contribution", "bob", reject="Late refusal")
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 1)
        self.assertIsNone(source_delivery.review_result(self.private, "contribution"))
        self.assertNotIn("decided_at", self.outcome("reviewer"))

    def test_retry_finishes_recorded_decision_after_receipt_write_failed(self):
        self.assign("manual")
        with patch("house.integrate.save_result", side_effect=OSError("interrupted receipt")):
            with self.assertRaisesRegex(OSError, "interrupted receipt"):
                integrate(self.record, "contribution", "resident-reviewer", reject="Reviewed source")
        self.assertIsNone(source_delivery.review_result(self.private, "contribution"))
        self.now += 60
        self.stop("reviewer")
        recovered = integrate(self.record, "contribution", "bob", reject="Different refusal")
        self.assertEqual((recovered["actor"], recovered["reason"]), ("resident-reviewer", "Reviewed source"))
        self.assertEqual(self.outcome("reviewer")["outcome"], "rejected")
        self.assertNotIn("expired_at", self.outcome("reviewer"))

    def test_deadline_crossed_while_staging_a_decision_does_not_create_a_result(self):
        self.assign("manual")

        def write_at_deadline(path, intent):
            persist_result(path, intent)
            self.now += 60

        with patch("house.integrate.persist_result", side_effect=write_at_deadline):
            with self.assertRaisesRegex(ValueError, "before its deadline"):
                integrate(self.record, "contribution", "resident-reviewer", reject="Reviewed source")
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 1)
        self.assertIsNone(source_delivery.review_result(self.private, "contribution"))
        self.assertNotIn("decided_at", self.outcome("reviewer"))

    def test_marked_approval_can_finish_a_failed_fast_forward_after_deadline(self):
        self.assign("manual")

        def fail_fast_forward(root, *args):
            if args[:2] == ("merge", "--ff-only"):
                raise OSError("interrupted fast-forward")
            return git(root, *args)

        with (patch("house.integrate.git", side_effect=fail_fast_forward),
              patch("house.integrate.test_sandbox.run", return_value=subprocess.CompletedProcess([], 0)),
              self.assertRaisesRegex(OSError, "interrupted fast-forward")):
            integrate(self.record, "contribution", "resident-reviewer", publish=True)
        self.assertEqual(self.outcome("reviewer")["outcome"], "approved")
        self.assertFalse((self.repo / "candidate.txt").exists())

        self.now += 60
        self.stop("reviewer")
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(list(self.record.read_state()["life"]["requests"]), ["manual"])
        result = integrate(self.record, "contribution", "bob", publish=True)
        self.assertEqual(result["status"], "integrated")
        self.assertEqual(result["actor"], "resident-reviewer")
        self.assertTrue((self.repo / "candidate.txt").exists())
        self.assertNotIn("expired_at", self.outcome("reviewer"))

    def test_automatic_deadline_queues_one_replacement_after_the_reviewer_stops(self):
        source_delivery.queue_review(self.record, self.private)
        original = "source-review-contribution"
        self.admit(original, "reviewer", automatic=True)
        self.now = self.outcome("reviewer")["deadline"]

        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(list(self.record.read_state()["life"]["requests"]), [original])
        self.assertEqual(self.outcome("reviewer")["expiry_reason"], "deadline reached")
        self.stop("reviewer")

        self.now += 1
        replacement = self.queued_replacement(original)
        assignment = self.coordinator_admission(replacement)
        run, actor = assignment["run"], assignment["resident"]
        self.assertNotEqual(actor, "resident-contribution")
        self.assertNotEqual(run, "reviewer")
        self.record.append("arrive", actor, {"name": "Replacement"})
        self.assertNotEqual(self.outcome(run)["deadline"], self.outcome("reviewer")["deadline"])
        self.assertEqual(self.outcome(run)["deadline"] - self.now,
                         DEFAULT_REVIEW_LEASE_SECONDS)
        integrate(self.record, "contribution", actor, reject="Reviewed source")
        self.stop(run)
        source_delivery.queue_review(self.record, self.private)

        state, events, _ = self.record.read()
        requests = state["life"]["requests"]
        self.assertEqual({key: item["status"] for key, item in requests.items()},
                         {original: "expired", replacement: "resolved"})
        self.assertEqual([(event["data"]["kind"], event["data"]["run"]) for event in events
                          if event["op"] == "life" and event["data"]["kind"] in
                          {"review-expired", "review-decided"}],
                         [("review-expired", "reviewer"), ("review-decided", run)])

    def queued_replacement(self, previous):
        source_delivery.queue_review(self.record, self.private)
        source_delivery.queue_review(self.record, self.private)
        requests = self.record.read_state()["life"]["requests"]
        pending = [key for key, request in requests.items()
                   if request["status"] == "pending" and request.get("review_run") == "contribution"]
        self.assertEqual(len(pending), 1)
        self.assertNotEqual(pending[0], previous)
        self.assertEqual(requests[pending[0]]["resident"], CONTROLLER)
        return pending[0]

    def test_timed_out_publish_can_be_retried_by_the_same_reviewer(self):
        self.check_publish_timeout_retry(reassign=False)

    def test_timed_out_publish_can_be_retried_after_expiry_and_requeue(self):
        self.check_publish_timeout_retry(reassign=True)

    def check_publish_timeout_retry(self, *, reassign):
        base = git(self.repo, "rev-parse", "HEAD")
        path = self.private / "contribution/integration.json"
        builder = "resident-contribution"
        self.record.append("arrive", builder, {"name": "Builder"})
        write_private(path.with_name("preservation.json"),
                      preserve(self.private, "contribution", workspace_path(self.record, "contribution")))

        def publish(run, request):
            actor = "resident-" + run
            return execute(self.record, workspace_path(self.record, run), actor, run,
                           ["integrate", "contribution", "--as", actor, "--publish"], request)

        def launch(run):
            room(self.record, self.private, run, base)
            self.record.append("life", CONTROLLER, {"kind": "run-launched", "run": run, "pgid": 12345})

        source_delivery.queue_review(self.record, self.private)
        original = "source-review-contribution"
        reviewer = "reviewer"
        self.admit(original, reviewer, automatic=True)
        launch(reviewer)
        before = self.record.read_state()["sequence"]

        def stall(command, *, timeout, **_kwargs):
            raise subprocess.TimeoutExpired(command, timeout)

        with patch("house.integrate.test_sandbox.run", side_effect=stall) as checks:
            timed_out = publish(reviewer, "first-publish")
        checks.assert_called_once()
        command = checks.call_args.args[0]
        retained = path.read_bytes()
        self.assertEqual(json.loads(retained), timed_out)
        self.assertEqual(timed_out["status"], "tests-timeout")
        self.assertEqual(timed_out["test_exit"], 124)
        self.assertEqual(timed_out["diagnostics"]["kind"], "timeout")
        self.assertEqual(timed_out["diagnostics"]["blocking_command"], command)
        self.assertEqual(timed_out["diagnostics"]["timeout_seconds"], 900)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), base)
        self.assertNotIn("outcome", self.outcome(reviewer))
        self.assertEqual(self.record.read_state()["life"]["requests"][original]["status"], "assigned")

        page, _ = self.record.read_page(builder, after=before)
        notice, = page["events"]
        self.assertEqual((notice["op"], notice["actor"]), ("say", "resident-reviewer"))
        prefix = "house-integration-v1 "
        self.assertTrue(notice["data"]["text"].startswith(prefix))
        payload = json.loads(notice["data"]["text"][len(prefix):])
        self.assertEqual((payload["run"], payload["status"], payload["timed_out"]),
                         ("contribution", "tests-timeout", True))
        self.assertNotIn("diagnostics", payload)

        self.assertIsNone(source_delivery.review_result(self.private, "contribution"))
        self.assertEqual([item["run"] for item in pending_contributions(self.private)], ["contribution"])
        candidate = self.private / timed_out["candidate"]
        sweep_at = max(self.now, candidate.stat().st_mtime) + housekeeping.GRACE_SECONDS
        upkeep = housekeeping.sweep(self.record, self.private, now=sweep_at)
        self.assertEqual(upkeep["rooms"], [])
        self.assertEqual(upkeep["checkouts"], [])
        self.assertEqual(upkeep["kept"][housekeeping.PENDING_REVIEW], 1)
        self.assertEqual(upkeep["kept"]["integration checkout still in use"], 1)

        request = original
        if reassign:
            self.now = self.outcome(reviewer)["deadline"]
            self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 1)
            self.assertEqual(self.outcome(reviewer)["expiry_reason"], "deadline reached")
            self.stop(reviewer)
            request = self.queued_replacement(original)
            reviewer = "replacement"
            self.admit(request, reviewer, automatic=True)
            launch(reviewer)

        with patch("house.integrate.test_sandbox.run", return_value=subprocess.CompletedProcess(command, 0)) as checks:
            integrated = publish(reviewer, "retry-publish")
        checks.assert_called_once()
        self.assertEqual(checks.call_args.args[0], command)
        self.assertEqual(checks.call_args.kwargs["cwd"].name, integrated["candidate"])
        self.assertNotEqual(integrated["candidate"], timed_out["candidate"])
        self.assertEqual((integrated["status"], integrated["review_assignment"]), ("integrated", reviewer))
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), integrated["candidate_head"])
        self.assertEqual((self.repo / "candidate.txt").read_text(), "Source to review\n")
        archives = list(path.parent.glob("integration-timeout-*.json"))
        self.assertEqual([archive.read_bytes() for archive in archives], [retained])
        self.assertEqual(self.outcome(reviewer)["outcome"], "approved")
        requests = self.record.read_state()["life"]["requests"]
        self.assertEqual(requests[request]["status"], "resolved")
        if reassign:
            self.assertEqual(requests[original]["status"], "expired")
            self.assertNotIn("outcome", self.outcome("reviewer"))
        self.assertEqual(source_delivery.review_result(self.private, "contribution"), integrated)
        self.assertEqual(pending_contributions(self.private), [])

    def test_interrupted_approval_requeues_and_retests_on_advanced_source(self):
        source_delivery.queue_review(self.record, self.private)
        original = "source-review-contribution"
        self.admit(original, "reviewer", automatic=True)

        def fail_fast_forward(root, *args):
            if args[:2] == ("merge", "--ff-only"):
                raise OSError("interrupted fast-forward")
            return git(root, *args)

        def check_checkout(command, *, cwd, stdout, **_kwargs):
            tested.append((git(cwd, "rev-parse", "HEAD"), (cwd / "advanced.txt").exists()))
            self.assertTrue((cwd / "candidate.txt").is_file())
            return subprocess.run(command, cwd=cwd, stdout=stdout, stderr=stdout)

        tested = []
        path = self.private / "contribution/integration.json"
        commands = [["git", "diff", "--check", "HEAD^", "HEAD"]]
        with (patch("house.integrate.check_plan", return_value=("focused", commands)),
              patch("house.integrate.test_sandbox.run", side_effect=check_checkout)):
            with (patch("house.integrate.git", side_effect=fail_fast_forward),
                  self.assertRaisesRegex(OSError, "interrupted fast-forward")):
                integrate(self.record, "contribution", "resident-reviewer", publish=True)
            retained = path.read_bytes()
            first_approval = self.outcome("reviewer")
            self.assertEqual(first_approval["outcome"], "approved")

            (self.repo / "advanced.txt").write_text("Independent source advance\n")
            git(self.repo, "add", "advanced.txt")
            git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test",
                "-c", "user.email=test@local", "commit", "-m", "Advance shared source")
            fresh_base = git(self.repo, "rev-parse", "HEAD")

            with self.assertRaisesRegex(ValueError, "no live assignment"):
                integrate(self.record, "contribution", "resident-reviewer", publish=True)
            self.assertEqual(path.read_bytes(), retained)
            self.stop("reviewer")
            replacement = self.queued_replacement(original)
            self.admit(replacement, "second", automatic=True)
            result = integrate(self.record, "contribution", "resident-second", publish=True)

        old_receipt = json.loads(retained)
        self.assertEqual(tested, [(old_receipt["candidate_head"], False),
                                  (result["candidate_head"], True)])
        self.assertEqual(result["status"], "integrated")
        self.assertEqual(result["base"], fresh_base)
        self.assertEqual(result["review_assignment"], "second")
        self.assertEqual(self.outcome("reviewer"), first_approval)
        self.assertEqual(self.outcome("second")["outcome"], "approved")
        self.assertEqual(git(self.private / old_receipt["candidate"], "rev-parse", "HEAD"),
                         old_receipt["candidate_head"])
        archives = list(path.parent.glob("integration-stale-*.json"))
        self.assertEqual([archive.read_bytes() for archive in archives], [retained])
        source_delivery.queue_review(self.record, self.private)
        self.assertEqual(list(self.record.read_state()["life"]["requests"]), [original, replacement])

    def test_duplicate_assignments_each_get_an_outcome_after_one_decides(self):
        self.assign("manual")
        self.assign("duplicate", run="second")
        self.now += 1
        integrate(self.record, "contribution", "resident-reviewer", reject="Reviewed source")
        self.assertEqual(self.outcome("reviewer")["outcome"], "rejected")
        self.assertEqual(self.outcome("second")["expiry_reason"], "another assignment decided")
        self.assertNotIn("decided_at", self.outcome("second"))
        self.now += 60
        self.stop("second")
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 0)

    def coordinator_admission(self, key):
        runtime = self.root / "inert-runtime.pyz"
        runtime.touch()
        coordinator = Coordinator(self.record, runtime)
        self.addCleanup(coordinator.close)

        class AdmissionRecorded(Exception):
            pass

        def record_without_launch(kind, run, **data):
            self.record.append("life", CONTROLLER, {"kind": kind, "run": run, **data})
            raise AdmissionRecorded

        with (patch("house.home.source_head", return_value="a" * 40),
              patch("house.home.active_policy", return_value={"revision": "fixture"}),
              patch.object(coordinator, "refresh_runtime"),
              patch.object(coordinator, "life", side_effect=record_without_launch),
              self.assertRaises(AdmissionRecorded)):
            coordinator.start("codex", key)
        state = self.record.read_state()["life"]
        return state["runs"][state["requests"][key]["run"]]

    def test_coordinator_records_opt_in_when_assigning_hand_filed_help(self):
        self.record.append("life", "alice", {"kind": "help", "request": "manual",
                                             "review_run": "contribution", "reason": "Review"})
        assignment = self.coordinator_admission("manual")
        state = self.record.read_state()["life"]
        request = state["requests"]["manual"]
        self.assertEqual(request["review_deadline"], self.now + DEFAULT_REVIEW_LEASE_SECONDS)
        self.assertEqual(assignment["review_lease_seconds"], DEFAULT_REVIEW_LEASE_SECONDS)


class ReviewTaskWithoutHelpTests(HouseCase):
    def test_stopped_task_only_reviewer_has_a_terminal_expiry(self):
        from tests.test_project_work import projects, start_data

        with patch("house.staffing.enabled", return_value=True):
            record = projects(self)
            record.append("life", CONTROLLER, start_data("contribution"))
            record.append("life", CONTROLLER, {"kind": "run-finish", "run": "contribution", "outcome": "success",
                                               "exit_code": 0, "usage": {}, "elapsed_seconds": 1})
            record.append("task", "alice", {"task": "typed-review", "title": "Review contribution",
                                             "description": "Independent review", "helper": "review",
                                             "review_run": "contribution", "ready": True, "project": "earlier"})
            record.append("life", CONTROLLER, start_data("reviewer", backlog=True, mode="review", task="typed-review",
                                                        task_generation=0, review_lease_seconds=60))
            record.append("life", CONTROLLER, {"kind": "run-finish", "run": "reviewer", "outcome": "interrupted",
                                               "exit_code": None, "usage": {}, "elapsed_seconds": 1})
            run = Record(record.root).read_state()["life"]["runs"]["reviewer"]
        self.assertEqual(run["review"], {"target": "contribution", "deadline": run["started_at"] + 60,
                                         "expired_at": run["ended_at"], "expiry_reason": "reviewer stopped"})


