"""Two-resident disposable trial and clock-audit tests for claiming open reviews."""
from __future__ import annotations

import json
from unittest.mock import patch

from house import (
    house_focus,
    life,
    mailbox,
    project_work,
    review_clock_attempts,
    review_clock_status,
    source_delivery,
)
import unittest
from house.__main__ import parser, run as dispatch
from house.files import workspace_path
from house.helper_inbox import help_page
from house.home import pending_contributions
from house.home_work import contribution, git, room
from house.integrate import integrate
from house.life import CONTROLLER, workload
from house.personal_queue import _help_items, personal_queue
from house.resident_actions import execute
from house.review_clock import DEFAULT_REVIEW_LEASE_SECONDS
from tests import test_source_review
from tests.support import HouseCase
from tests.test_explorer_dispatch_home import configure


class ClaimOpenReviewTests(HouseCase):
    def setUp(self):
        super().setUp()
        fixture = configure(self, test_source_review.SourceReviewTests)
        self.start_data = fixture.prior.start_data
        private = self.record.common / "house-home"
        private.mkdir()
        self.private = private
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test",
            "-c", "user.email=test@local", "commit", "--allow-empty", "-m", "Trial base")
        base = git(self.repo, "rev-parse", "HEAD")
        self.now = self.record.read_state()["at"] + 1
        clock = patch("house.record.time.time", side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        sd_clock = patch("house.source_delivery.time.time", side_effect=lambda: self.now)
        sd_clock.start()
        self.addCleanup(sd_clock.stop)
        self.record.append("life", CONTROLLER, self.start_data("candidate", source_head=base))
        source = room(self.record, private, "candidate", base)
        self.candidate = "research/explorations/trial.md"
        note = source / self.candidate
        note.parent.mkdir(parents=True)
        note.write_text("Trial contribution\n")
        folder = private / "candidate"
        folder.mkdir()
        contribution(source, base, folder / "contribution.json", journal_artifacts={})
        self.stop("candidate")
        self.open_help("initial")
        self.record.append("life", CONTROLLER, self.start_data("previous", help_request="initial", mode="review"))
        self.now += DEFAULT_REVIEW_LEASE_SECONDS
        self.stop("previous")
        self.open_help("retry")
        self.opened_at = self.now
        for run in ("one", "two"):
            self.record.append("life", CONTROLLER, self.start_data(run))
            self.record.append("life", CONTROLLER, {"kind": "run-launched", "run": run, "pgid": 42})
            self.record.append("arrive", "resident-" + run, {"name": run})
        self.receipts = self.root / "receipts"
        self.receipts.mkdir()

    def open_help(self, key: str, **extra):
        self.record.append(
            "life",
            CONTROLLER,
            {"kind": "help", "request": key, "review_run": "candidate",
             "lease_seconds": DEFAULT_REVIEW_LEASE_SECONDS, "reason": "Review", **extra},
        )

    def stop(self, run: str):
        self.record.append(
            "life",
            CONTROLLER,
            {"kind": "run-finish", "run": run, "outcome": "success",
             "exit_code": 0, "usage": {}, "elapsed_seconds": 1},
        )

    def call(self, run: str, *argv: str, alias: str | None = None):
        actor = "resident-" + run
        alias = alias or run
        key = mailbox.alias_id(alias)
        with mailbox.directory(self.receipts) as fd:
            return mailbox.process(
                self.record,
                self.root,
                actor,
                run,
                key,
                {"version": 1, "id": key, "argv": [*argv, "--as", actor, "--request", alias]},
                fd,
            )

    def claim(self, run: str, request: str = "retry", *, alias: str | None = None):
        return self.call(run, "claim-review", request, alias=alias)

    def queue(self, run: str):
        return _help_items(self.record.read_state(), "resident-" + run, at=self.now)[0]

    def wake_offered_runs(self, resident: str) -> list[str]:
        state = self.record.read_state()
        requests = state["life"]["requests"]
        assigned_elsewhere = {
            target for target, reviewer in source_delivery.active_reviewers(state, at=self.now).items()
            if reviewer != resident
        }
        candidates = pending_contributions(self.private, requests=requests)
        return [c["run"] for c in candidates if c["run"] not in assigned_elsewhere]

    def assert_clock_clean(self):
        state = self.record.read_state()
        audit = review_clock_status.check_exactly_one(state)
        self.assertTrue(audit["ok"], audit)
        attempts = review_clock_attempts.attempt_ends(state)
        self.assertEqual(attempts["double_end"], 0, attempts)
        self.assertEqual(attempts["overdue"], 0, attempts)

    def test_two_offers_two_refusals_then_one_claim_and_one_publication(self):
        # Before claiming: both residents see the open review in queues and wake suggestions,
        # and neither ordinary run can publish.
        for run, delay in (("one", 10), ("two", 20)):
            self.now = self.opened_at + delay
            self.assertEqual([(item["id"], item["owned"]) for item in self.queue(run)], [("retry", False)])
            self.assertIn("candidate", self.wake_offered_runs("resident-" + run))
            with self.assertRaisesRegex(ValueError, "no live assignment"):
                integrate(self.record, "candidate", "resident-" + run, publish=True)

        # Claiming atomically assigns ownership and a 1h deadline to run one.
        self.now = self.opened_at + 21
        first = self.claim("one")
        self.assertTrue(first["ok"], first)
        # Replaying with the same local receipts cache returns the identical reply.
        self.assertEqual(self.claim("one"), first)
        # Replaying after a lost local mailbox receipt hits journal replay and stays idempotent.
        fresh_receipts = self.root / "fresh-receipts"
        fresh_receipts.mkdir()
        key_one = mailbox.alias_id("one")
        with mailbox.directory(fresh_receipts) as fd:
            replayed = mailbox.process(
                self.record,
                self.root,
                "resident-one",
                "one",
                key_one,
                {"version": 1, "id": key_one,
                 "argv": ["claim-review", "retry", "--as", "resident-one", "--request", "one"]},
                fd,
            )
        self.assertTrue(replayed["ok"], replayed)
        self.assertTrue(replayed["result"]["replayed"])
        self.assertEqual(replayed["result"]["sequence"], first["result"]["sequence"])
        # Reusing the same alias for a different help request is rejected.
        mismatch_receipts = self.root / "mismatch-receipts"
        mismatch_receipts.mkdir()
        with mailbox.directory(mismatch_receipts) as fd:
            mismatched = mailbox.process(
                self.record,
                self.root,
                "resident-one",
                "one",
                key_one,
                {"version": 1, "id": key_one,
                 "argv": ["claim-review", "other-request", "--as", "resident-one", "--request", "one"]},
                fd,
            )
        self.assertFalse(mismatched["ok"])
        self.assertIn("does not match", mismatched["error"])

        # Second resident cannot claim the assigned request or a duplicate pending request.
        second_claim = self.claim("two")
        self.assertFalse(second_claim["ok"])
        self.open_help("second-offer")
        competing = self.claim("two", "second-offer", alias="competing")
        self.assertFalse(competing["ok"])
        self.assertIn("already has an owner", competing["error"])

        # Queues, house-focus, helper-inbox, workload, and wake suggestions reflect exclusive ownership.
        state, _, head = self.record.read()
        self.assertEqual([(item["id"], item["owned"]) for item in self.queue("one")], [("retry", True)])
        self.assertEqual(self.queue("two"), [])
        self.assertIn("candidate", self.wake_offered_runs("resident-one"))
        self.assertNotIn("candidate", self.wake_offered_runs("resident-two"))

        q_one = personal_queue(state, head, "resident-one", at=self.now)
        help_one = [i for i in q_one["items"] if i["kind"] == "help"]
        self.assertEqual([(i["id"], i["owned"]) for i in help_one], [("retry", True)])

        focus_one = house_focus.house_focus(state, head, "resident-one", at=self.now, record=self.record)
        focus_help_one = [i for i in focus_one["queue"]["items"] if i["kind"] == "help"]
        self.assertEqual([(i["id"], i["owned"]) for i in focus_help_one], [("retry", True)])
        focus_two = house_focus.house_focus(state, head, "resident-two", at=self.now, record=self.record)
        self.assertEqual([i for i in focus_two["queue"]["items"] if i["kind"] == "help"], [])

        inbox = help_page(state, head, limit=10, offset=0, at=self.now)
        retry_row = next(i for i in inbox["items"] if i["id"] == "retry")
        self.assertEqual(retry_row["holder"], "resident-one")

        pending = workload(state, self.now)["pending_help"]
        self.assertNotIn("retry", pending)
        self.assertNotIn("second-offer", pending)
        self.assertEqual(source_delivery.active_reviewers(state, at=self.now), {"candidate": "resident-one"})

        # Resident two is refused both inspect and publish while resident one holds the claim.
        with self.assertRaisesRegex(ValueError, "already reviewing"):
            execute(self.record, workspace_path(self.record, "two"), "resident-two", "two",
                    ["integrate", "candidate", "--as", "resident-two", "--inspect"], "two-inspect")
        with self.assertRaisesRegex(ValueError, "no live assignment"):
            integrate(self.record, "candidate", "resident-two", publish=True)

        # Resident one publishes and seals the decision.
        self.now = self.opened_at + 22
        result = execute(self.record, workspace_path(self.record, "one"), "resident-one", "one",
                         ["integrate", "candidate", "--as", "resident-one", "--publish"], "trial-publish")
        self.assertEqual(result["status"], "integrated")
        self.assertEqual((self.repo / self.candidate).read_text(), "Trial contribution\n")

        state = self.record.read_state()
        review = state["life"]["runs"]["one"]["review"]
        self.assertEqual(review["outcome"], "approved")
        self.assertEqual(review["decided_at"] - self.opened_at, 22)
        self.assertEqual(review["decided_at"] - review["claimed_at"], 1)
        self.assertEqual(state["life"]["requests"]["retry"]["status"], "resolved")
        self.assertEqual(state["life"]["requests"]["second-offer"]["status"], "resolved")

        # Review-clock audit and measurement remain exact.
        self.assert_clock_clean()
        measured = review_clock_status.measure(state)
        retry_entry = next(w for w in measured["window"] if w["request"] == "retry")
        self.assertEqual(retry_entry["first_assigned_at"], self.opened_at + 21)
        self.assertEqual(retry_entry["wait_through_at"] - retry_entry["first_assigned_at"], 1)

    def test_reject_and_security_guards(self):
        # Generic life mail cannot forge review-claimed.
        body = json.dumps({"kind": "review-claimed", "run": "one", "request": "retry"})
        with self.assertRaisesRegex(ValueError, "not a resident life command"):
            self.call("two", "life", "--data", body)

        # Direct CLI without mailbox_run is refused.
        args = parser().parse_args(["--repo", str(self.repo), "claim-review", "retry", "--as", "resident-one"])
        with self.assertRaisesRegex(ValueError, "mailbox"):
            dispatch(args, record=self.record)

        # Author cannot claim their own contribution review.
        self.record.append("life", CONTROLLER, self.start_data("author-run", resident="resident-candidate"))
        self.record.append("life", CONTROLLER, {"kind": "run-launched", "run": "author-run", "pgid": 43})
        self.record.append("arrive", "resident-candidate", {"name": "candidate"})
        with mailbox.directory(self.receipts) as fd:
            author_res = mailbox.process(
                self.record,
                self.root,
                "resident-candidate",
                "author-run",
                mailbox.alias_id("self-claim"),
                {"version": 1, "id": mailbox.alias_id("self-claim"),
                 "argv": ["claim-review", "retry", "--as", "resident-candidate", "--request", "self-claim"]},
                fd,
            )
        self.assertFalse(author_res["ok"])
        self.assertIn("independent", author_res["error"])

        # Claiming lets integrate --reject seal a rejection, and blocks a second claim on the same run.
        self.now = self.opened_at + 5
        self.assertTrue(self.claim("one", "retry", alias="one-first")["ok"])
        self.open_help("second-review")
        second = self.claim("one", "second-review", alias="one-second")
        self.assertFalse(second["ok"])
        self.assertIn("already has a help or review assignment", second["error"])

        self.now = self.opened_at + 10
        result = execute(self.record, workspace_path(self.record, "one"), "resident-one", "one",
                         ["integrate", "candidate", "--as", "resident-one", "--reject", "Needs fix"], "trial-reject")
        self.assertEqual(result["status"], "rejected")
        state = self.record.read_state()
        self.assertEqual(state["life"]["runs"]["one"]["review"]["outcome"], "rejected")
        self.assertEqual(state["life"]["requests"]["retry"]["status"], "resolved")
        self.assertEqual(state["life"]["requests"]["second-review"]["status"], "resolved")
        self.assert_clock_clean()

    def test_early_stop_without_reclaim_or_stop_at_deadline_expires_cleanly(self):
        # Early stop without reclaim: past-deadline claim is refused and sweep settles once.
        self.assertTrue(self.claim("one")["ok"])
        self.now += 60
        self.stop("one")
        self.now += DEFAULT_REVIEW_LEASE_SECONDS
        late = self.claim("two", alias="late-claim")
        self.assertFalse(late["ok"])
        self.assertIn("deadline", late["error"])
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 1)
        self.assertEqual(self.record.read_state()["life"]["requests"]["retry"]["status"], "expired")
        self.assert_clock_clean()

        # Fresh retry claimed by two, then two stops at exact deadline: expires immediately and cleanly.
        source_delivery.queue_review(self.record, self.private)
        state = self.record.read_state()
        fresh = next(k for k, r in state["life"]["requests"].items()
                     if r.get("review_run") == "candidate" and r["status"] == "pending")
        self.assertTrue(self.claim("two", fresh, alias="two-at-deadline")["ok"])
        self.now += DEFAULT_REVIEW_LEASE_SECONDS
        self.stop("two")
        self.assertEqual(self.record.read_state()["life"]["requests"][fresh]["status"], "expired")
        self.assert_clock_clean()


    def test_deadline_expiry_settles_once_and_requeues_retry_for_second_resident(self):
        self.assertTrue(self.claim("one")["ok"])
        self.now += DEFAULT_REVIEW_LEASE_SECONDS

        # At exact deadline, publication is refused.
        with self.assertRaisesRegex(ValueError, "no live assignment"):
            integrate(self.record, "candidate", "resident-one", publish=True)

        # Before sweep settles run one, a competing duplicate pending request cannot be claimed.
        self.open_help("duplicate-before-sweep")
        premature = self.claim("two", "duplicate-before-sweep", alias="premature")
        self.assertFalse(premature["ok"])
        self.assertIn("already has an owner", premature["error"])

        # Sweep expires run one and settles retry exactly once (idempotent).
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 1)
        self.assertEqual(source_delivery.sweep_expired_reviews(self.record, self.private), 0)
        state = self.record.read_state()
        self.assertEqual(state["life"]["requests"]["retry"]["status"], "expired")
        self.assertIn("expired_at", state["life"]["runs"]["one"]["review"])
        self.assert_clock_clean()

        # Queue review opens a fresh retry request; resident two claims it and publishes.
        self.record.append("life", CONTROLLER, {"kind": "help-resolved", "request": "duplicate-before-sweep",
                                                "reason": "Superseded"})
        source_delivery.queue_review(self.record, self.private)
        state = self.record.read_state()
        retry_ids = [k for k, r in state["life"]["requests"].items()
                     if r.get("review_run") == "candidate" and r["status"] == "pending"]
        self.assertEqual(len(retry_ids), 1)
        fresh = retry_ids[0]
        self.assertEqual([item["id"] for item in self.queue("two")], [fresh])
        self.assertTrue(self.claim("two", fresh, alias="two-fresh")["ok"])

        # Stopping the old expired claimant must not disturb the new claim.
        self.stop("one")
        self.assertEqual(self.queue("two")[0]["status"], "assigned")
        self.now += 5
        result = execute(self.record, workspace_path(self.record, "two"), "resident-two", "two",
                         ["integrate", "candidate", "--as", "resident-two", "--publish"], "two-publish")
        self.assertEqual(result["status"], "integrated")
        self.assert_clock_clean()

    def test_early_stop_releases_for_immediate_reclaim_and_publish(self):
        self.assertTrue(self.claim("one")["ok"])
        self.now += 60
        self.stop("one")
        state = self.record.read_state()
        self.assertEqual(state["life"]["requests"]["retry"]["status"], "pending")
        self.assertIn("expired_at", state["life"]["runs"]["one"]["review"])
        self.assertEqual([(i["id"], i["owned"]) for i in self.queue("two")], [("retry", False)])

        self.now += 5
        self.assertTrue(self.claim("two")["ok"])
        self.now += 5
        result = execute(self.record, workspace_path(self.record, "two"), "resident-two", "two",
                         ["integrate", "candidate", "--as", "resident-two", "--publish"], "reclaimed-publish")
        self.assertEqual(result["status"], "integrated")
        self.assert_clock_clean()


class ClaimOpenReviewUnitTests(unittest.TestCase):
    def test_addressed_review_cannot_be_claimed_by_another_resident(self):
        from house.maintenance import DELIVERY_SCOPE
        state = {
            "sequence": 10,
            "at": 100.0,
            "tasks": {},
            "maintenance": {"migrations": {DELIVERY_SCOPE: {"at": 1.0}}},
            "residents": {
                "resident-a": {"awake": True},
                "resident-b": {"awake": True},
                "resident-author": {"awake": False},
            },
            "life": {
                "runs": {
                    "cand": {"status": "completed", "resident": "resident-author", "started_at": 1.0, "started_sequence": 1},
                    "run-b": {"status": "active", "resident": "resident-b", "started_at": 50.0, "started_sequence": 5},
                },
                "requests": {
                    "addr": {"status": "pending", "review_run": "cand", "target_resident": "resident-a",
                             "lease_seconds": 3600, "at": 60.0},
                },
            },
        }
        event = {"op": "life", "actor": "resident-b", "at": 110.0,
                 "data": {"kind": "review-claimed", "run": "run-b", "request": "addr"}}
        with self.assertRaisesRegex(ValueError, "addressed to another resident"):
            life.apply(state, event)

    def test_project_work_recognizes_review_claimed_activity(self):
        event = {"op": "life", "data": {"kind": "review-claimed", "run": "one", "request": "retry"}, "at": 100.0}
        self.assertTrue(project_work.delivery_change(event))

    def test_helper_inbox_and_queue_respect_as_of_clock_across_review_deadline(self):
        # Use a far-future deadline so wall-clock time.time() is strictly earlier than deadline;
        # querying with at >= deadline must drop both inbox holder and queue owned flag.
        deadline = 1e12
        state = {
            "sequence": 20,
            "at": 100.0,
            "tasks": {},
            "residents": {
                "resident-a": {"awake": True},
                "resident-b": {"awake": True},
                "resident-author": {"awake": False},
            },
            "life": {
                "runs": {
                    "cand": {"status": "completed", "resident": "resident-author", "started_at": 1.0, "started_sequence": 1},
                    "run-a": {
                        "status": "active", "resident": "resident-a",
                        "started_at": 50.0, "started_sequence": 5,
                        "help_request": "req-1",
                        "review": {"target": "cand", "deadline": deadline, "claimed_at": 90.0, "claimed_sequence": 15},
                    },
                },
                "requests": {
                    "req-1": {
                        "status": "assigned", "resident": "watch-keeper", "reason": "Review cand",
                        "review_run": "cand", "run": "run-a", "review_assignment": "run-a",
                        "review_assigned_at": 90.0, "review_deadline": deadline,
                        "lease_seconds": 3600, "at": 60.0,
                    },
                },
            },
        }
        before = help_page(state, "0" * 40, limit=10, offset=0, at=deadline - 10.0)
        self.assertEqual(before["items"][0].get("holder"), "resident-a")
        after = help_page(state, "0" * 40, limit=10, offset=0, at=deadline + 10.0)
        self.assertNotIn("holder", after["items"][0])

        q_before = personal_queue(state, "0" * 40, "resident-a", at=deadline - 10.0)
        help_before = [i for i in q_before["items"] if i["kind"] == "help"]
        self.assertEqual([(i["id"], i["owned"]) for i in help_before], [("req-1", True)])

        q_after = personal_queue(state, "0" * 40, "resident-a", at=deadline + 10.0)
        help_after = [i for i in q_after["items"] if i["kind"] == "help"]
        self.assertEqual([(i["id"], i["owned"]) for i in help_after], [("req-1", False)])
