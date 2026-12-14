"""Measure request cohorts from disposable journal-state projections."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from house.life import CONTROLLER
from house.review_clock_status import check_exactly_one
from scripts.review_clock_measure import measure
from tests import test_mailbox


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "review_clock_measure.py"
HOUR = 3600


def fixture_state():
    return {"at": 7 * HOUR, "sequence": 120, "tasks": {}, "life": {"requests": {}, "runs": {}}}


def assignment(state, request, seq, hour, **review):
    row = {"help_request": request, "started_sequence": seq, "started_at": hour * HOUR}
    if review:
        row["review"] = {"target": f"builder-{request}", **review}
    state["life"]["runs"][f"reviewer-{seq}"] = row


class ReviewClockMeasureTests(unittest.TestCase):
    def test_reports_decisions_expiry_and_pending_wait(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "quick": {"review_run": "builder-quick", "status": "resolved", "resolved_at": 3 * HOUR},
            "slow": {"review_run": "builder-slow", "status": "resolved", "resolved_at": 4 * HOUR},
            "expired": {"review_run": "builder-expired", "status": "expired", "expired_at": 5 * HOUR},
            "pending": {"review_run": "builder-pending", "status": "assigned"},
        }
        assignment(state, "quick", 10, 2, outcome="approved", decided_at=3 * HOUR)
        assignment(state, "slow", 20, 2, outcome="rejected", decided_at=4 * HOUR)
        assignment(state, "expired", 30, 2, deadline=3 * HOUR, expired_at=5 * HOUR)
        assignment(state, "pending", 40, 3, deadline=7 * HOUR)

        report = measure(state)
        self.assertEqual((report["total"], report["decided"], report["expired"], report["pending"]),
                         (4, 2, 1, 1))
        self.assertEqual(report["assignment_outcomes"], {"decided": 2, "expired": 1, "overdue": 1})
        self.assertEqual(report["pending_by_latest_assignment"], {"overdue": 1})
        self.assertEqual(report["share_without_decision"], 0.5)
        self.assertEqual(report["median_hours_to_decision"], 1.5)
        self.assertEqual(report["builder_wait_hours"], 10.0)
        self.assertEqual([row["wait_through_at"] for row in report["window"]],
                         [3 * HOUR, 4 * HOUR, 5 * HOUR, 7 * HOUR])

    def test_reassignments_keep_first_assignment_and_reopened_requests_keep_waiting(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "reassigned": {"review_run": "builder-reassigned", "status": "resolved", "resolved_at": 6 * HOUR},
            "reopened": {"review_run": "builder-reopened", "status": "pending"},
        }
        assignment(state, "reassigned", 20, 2, expired_at=3 * HOUR)
        assignment(state, "reassigned", 80, 5, outcome="approved", decided_at=6 * HOUR)
        assignment(state, "reopened", 60, 4, expired_at=5 * HOUR)

        report = measure(state)
        self.assertEqual(report["total"], 2)
        self.assertEqual(report["window"][0]["assignment_sequences"], [20, 80])
        self.assertEqual(report["window"][1]["outcome"], "pending")
        self.assertEqual(report["assignment_outcomes"], {"expired": 2, "decided": 1})
        self.assertEqual(report["pending_by_latest_assignment"], {"expired": 1})
        self.assertEqual(report["median_hours_to_decision"], 4.0)
        self.assertEqual(report["builder_wait_hours"], 7.0)
        self.assertEqual([row["request"] for row in measure(state, after_sequence=20)["window"]],
                         ["reopened"])

    def test_legacy_receipt_counts_but_closure_from_another_reviewer_does_not(self):
        state = fixture_state()
        state["tasks"]["check-source"] = {"review_run": "builder-parallel", "status": "done"}
        state["life"]["requests"] = {
            "legacy": {"review_run": "builder-run", "status": "resolved", "resolved_at": 3 * HOUR,
                       "resolution": "The contribution has a terminal integration receipt."},
            "parallel": {"task": "check-source", "status": "resolved", "resolved_at": 4 * HOUR,
                         "resolution": "Another assignment decided this review."},
        }
        assignment(state, "legacy", 10, 1)
        assignment(state, "parallel", 20, 3, expired_at=4 * HOUR)

        report = measure(state)
        self.assertEqual((report["decided"], report["closed_without_decision"]), (1, 1))
        self.assertEqual(report["assignment_outcomes"], {"untracked": 1, "expired": 1})
        self.assertEqual(report["share_without_decision"], 0.5)
        self.assertEqual(report["median_hours_to_decision"], 2.0)
        self.assertEqual(report["builder_wait_hours"], 3.0)

    def test_assignment_audit_checks_dual_outcomes_and_the_latest_attempt(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "retry": {"review_run": "builder-retry", "status": "assigned"},
            "both": {"review_run": "builder-both", "status": "resolved", "resolved_at": 5 * HOUR},
        }
        assignment(state, "retry", 20, 3, expired_at=4 * HOUR)
        assignment(state, "retry", 30, 5, deadline=8 * HOUR)
        assignment(state, "both", 40, 3, expired_at=4 * HOUR, outcome="approved", decided_at=5 * HOUR)

        report = measure(state)
        self.assertEqual(report["assignment_outcomes"], {"expired": 1, "within_deadline": 1, "invalid": 1})
        self.assertEqual(report["pending_by_latest_assignment"], {"within_deadline": 1})

    def test_cli_prints_last_30_distinct_assigned_requests(self):
        state = fixture_state()
        requests = state["life"]["requests"]
        for seq in range(32, 0, -1):
            key = f"request-{seq}"
            requests[key] = {"review_run": f"builder-{key}", "status": "assigned"}
            if seq in (31, 32):
                decided_at = (seq - 29) * HOUR
                requests[key].update(status="resolved", resolved_at=decided_at)
                assignment(state, key, seq, 1, outcome="approved", decided_at=decided_at)
            else:
                assignment(state, key, seq, 1)
        assignment(state, "request-1", 70, 4)
        requests["unassigned"] = {"review_run": "builder-run", "status": "pending"}
        requests["ordinary-help"] = {"status": "assigned"}
        assignment(state, "ordinary-help", 80, 4)
        assignment(state, "no-help-request", 90, 4, deadline=6 * HOUR)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            path.write_text(json.dumps(state), encoding="utf-8")
            process = subprocess.run([sys.executable, str(SCRIPT), str(path)],
                                     check=True, capture_output=True, text=True, timeout=10)
        report = json.loads(process.stdout)
        self.assertEqual(report["as_of_sequence"], 120)
        self.assertEqual(report["total"], 30)
        self.assertEqual(report["window_size"], 30)
        self.assertEqual(report["assignment_outcomes"], {"untracked": 28, "decided": 2})
        self.assertEqual(report["pending_by_latest_assignment"], {"untracked": 28})
        self.assertEqual([row["request"] for row in report["window"]],
                         [f"request-{seq}" for seq in range(3, 33)])
        self.assertEqual(report["share_without_decision"], 0.9333)
        self.assertEqual(report["median_hours_to_decision"], 1.5)
        self.assertEqual(report["builder_wait_hours"], 171.0)

    def test_empty_window_reports_zero_and_has_no_median(self):
        report = measure({"at": 1, "sequence": 1})
        self.assertEqual(report["window"], [])
        self.assertEqual(report["total"], 0)
        self.assertEqual(report["share_without_decision"], 0.0)
        self.assertIsNone(report["median_hours_to_decision"])
        self.assertEqual(report["builder_wait_hours"], 0.0)


class ReviewClockExactlyOneTests(unittest.TestCase):
    def test_mix_each_ending_once_passes(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "quick": {"review_run": "builder-quick", "status": "resolved", "resolved_at": 3 * HOUR},
            "expired": {"review_run": "builder-expired", "status": "expired", "expired_at": 5 * HOUR},
            "closed": {"review_run": "builder-closed", "status": "resolved",
                       "resolved_at": 4 * HOUR, "resolution": "Another assignment decided this review."},
            "pending": {"review_run": "builder-pending", "status": "assigned"},
        }
        assignment(state, "quick", 10, 2, outcome="approved", decided_at=3 * HOUR)
        assignment(state, "expired", 30, 2, deadline=3 * HOUR, expired_at=5 * HOUR)
        assignment(state, "closed", 40, 2)
        assignment(state, "pending", 50, 3, deadline=8 * HOUR)

        report = check_exactly_one(state)
        self.assertTrue(report["ok"], report["violations"])
        self.assertEqual(report["violations"], [])
        self.assertEqual((report["total"], report["settled_once"], report["pending"]), (4, 3, 1))

    def test_paired_decision_and_resolution_is_one_end(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "paired": {"review_run": "builder-paired", "status": "resolved", "resolved_at": 3 * HOUR},
        }
        assignment(state, "paired", 10, 2, outcome="approved", decided_at=3 * HOUR)

        report = check_exactly_one(state)
        self.assertTrue(report["ok"], report["violations"])
        self.assertEqual(report["settled_once"], 1)

    def test_double_decision_is_flagged(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "twice": {"review_run": "builder-twice", "status": "resolved", "resolved_at": 4 * HOUR},
        }
        assignment(state, "twice", 10, 2, outcome="approved", decided_at=3 * HOUR)
        assignment(state, "twice", 20, 3, outcome="rejected", decided_at=4 * HOUR)

        report = check_exactly_one(state)
        self.assertFalse(report["ok"])
        self.assertEqual([(v["request"], v["kind"]) for v in report["violations"]],
                         [("twice", "double_decision")])

    def test_decision_after_expiry_is_flagged(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "late": {"review_run": "builder-late", "status": "expired", "expired_at": 5 * HOUR},
        }
        assignment(state, "late", 10, 2, outcome="approved", decided_at=6 * HOUR)

        report = check_exactly_one(state)
        self.assertFalse(report["ok"])
        self.assertEqual([(v["request"], v["kind"]) for v in report["violations"]],
                         [("late", "decision_after_expiry")])

    def test_decision_before_expiry_is_a_double_end(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "reopened": {"review_run": "builder-reopened", "status": "expired", "expired_at": 5 * HOUR},
        }
        assignment(state, "reopened", 10, 2, outcome="approved", decided_at=3 * HOUR)

        report = check_exactly_one(state)
        self.assertFalse(report["ok"])
        self.assertEqual([(v["request"], v["kind"]) for v in report["violations"]],
                         [("reopened", "double_end")])

    def test_overdue_unsettled_is_flagged_but_pending_is_not(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "overdue": {"review_run": "builder-overdue", "status": "assigned"},
            "waiting": {"review_run": "builder-waiting", "status": "assigned"},
        }
        assignment(state, "overdue", 10, 2, deadline=6 * HOUR)
        assignment(state, "waiting", 20, 3, deadline=8 * HOUR)

        report = check_exactly_one(state)
        self.assertFalse(report["ok"])
        self.assertEqual([(v["request"], v["kind"]) for v in report["violations"]],
                         [("overdue", "overdue_unsettled")])
        self.assertEqual((report["settled_once"], report["pending"]), (0, 2))

    def test_reassigned_request_within_active_lease_is_not_overdue(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "reassigned": {
                "review_run": "builder-reassigned",
                "status": "assigned",
                "review_assignment": "run-20",
                "review_deadline": 10 * HOUR,
            },
        }
        assignment(state, "reassigned", 10, 2, deadline=5 * HOUR, expired_at=3 * HOUR)
        assignment(state, "reassigned", 20, 4, deadline=10 * HOUR)

        report = check_exactly_one(state)
        self.assertTrue(report["ok"], report["violations"])
        self.assertEqual((report["settled_once"], report["pending"]), (0, 1))

    def test_pending_request_past_review_deadline_after_early_stop_is_overdue(self):
        state = fixture_state()
        state["life"]["requests"] = {
            "stale-pending": {
                "review_run": "builder-stale-pending",
                "status": "pending",
                "review_assignment": "run-10",
                "review_deadline": 6 * HOUR,
            },
        }
        assignment(state, "stale-pending", 10, 2, deadline=6 * HOUR, expired_at=3 * HOUR)

        report = check_exactly_one(state)
        self.assertFalse(report["ok"])
        self.assertEqual([(v["request"], v["kind"]) for v in report["violations"]],
                         [("stale-pending", "overdue_unsettled")])

    def test_counts_agree_with_measure(self):
        state = fixture_state()
        requests = state["life"]["requests"]
        for seq in range(32, 0, -1):
            key = f"request-{seq}"
            requests[key] = {"review_run": f"builder-{key}", "status": "assigned"}
            if seq in (31, 32):
                decided_at = (seq - 29) * HOUR
                requests[key].update(status="resolved", resolved_at=decided_at)
                assignment(state, key, seq, 1, outcome="approved", decided_at=decided_at)
            else:
                assignment(state, key, seq, 1)
        assignment(state, "request-1", 70, 4)

        expected = measure(state)
        report = check_exactly_one(state)
        self.assertEqual(report["total"], expected["total"])
        self.assertEqual(report["settled_once"], expected["decided"] + expected["expired"])
        self.assertEqual(report["pending"], expected["pending"])
        self.assertTrue(report["ok"], report["violations"])


class ReviewClockStatusMailboxTests(test_mailbox.MailboxCase):
    def test_one_reply_matches_meter_and_tracks_verified_head(self):
        self.arrive()
        with patch("house.source_delivery.enabled", return_value=True):
            self.record.append("life", CONTROLLER, {"kind": "run-start", "run": "builder",
                "resident": "builder-resident", "agent": "codex", "model": "gpt-6.1-sol",
                "source_head": self.base, "workspace": "residents/builder",
                "policy_revision": "synthetic-test-policy", "mode": "work"})
            self.record.append("life", CONTROLLER, {"kind": "run-finish", "run": "builder",
                "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})
            request = "fixture-review-request"
            opened = self.record.append("life", "alice", {"kind": "help", "request": request,
                "review_run": "builder", "reason": "Review the fixture"})
            assigned_at = self.record.read_state()["at"] + 1
            with patch("house.record.time.time", return_value=assigned_at):
                self.record.append("life", CONTROLLER, {"kind": "run-start", "run": "reviewer",
                    "resident": "reviewer-resident", "agent": "codex", "model": "gpt-6.1-sol",
                    "source_head": self.base, "workspace": "residents/reviewer",
                    "policy_revision": "synthetic-test-policy", "mode": "review",
                    "help_request": request, "review_lease_seconds": 2 * HOUR})
            with patch("house.record.time.time", return_value=assigned_at + HOUR):
                self.record.append("life", CONTROLLER, {"kind": "review-decided", "run": "reviewer",
                    "reviewer": "reviewer-resident", "target": "builder", "outcome": "approved"})

            command = ("status", "--review-clock", str(opened["sequence"]), "--as", self.resident)
            first = self.call(*command)
            self.assertEqual((first["total"], first["decided"], first["expired"]), (1, 1, 0))
            self.assertEqual(first["assignment_outcomes"], {"decided": 1})
            self.assertEqual(first["pending_by_latest_assignment"], {})
            self.assertEqual(first["median_hours_to_decision"], 1.0)
            self.assertEqual(first["builder_wait_hours"], 1.0)
            self.assertNotIn("exactly_once", first)
            self.assertNotIn(request, json.dumps(first))
            self.assertLess(len(json.dumps(first)), 1024)

            with patch("house.record.time.time", return_value=assigned_at + 2 * HOUR):
                self.record.append("say", "alice", {"text": "The journal advanced."})
            state, _, head = self.record.read()
            expected = measure(state, after_sequence=opened["sequence"])
            del expected["window"]
            self.assertEqual(self.call(*command), expected | {"journal_head": head})
            self.assertNotEqual(first["journal_head"], head)
            self.assertEqual(self.record.read()[2], head)

    def test_exactly_one_check_on_real_journal_state(self):
        self.arrive()
        with patch("house.source_delivery.enabled", return_value=True):
            self.record.append("life", CONTROLLER, {"kind": "run-start", "run": "builder",
                "resident": "builder-resident", "agent": "codex", "model": "gpt-6.1-sol",
                "source_head": self.base, "workspace": "residents/builder",
                "policy_revision": "synthetic-test-policy", "mode": "work"})
            self.record.append("life", CONTROLLER, {"kind": "run-finish", "run": "builder",
                "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})
            request = "fixture-review-request"
            opened = self.record.append("life", "alice", {"kind": "help", "request": request,
                "review_run": "builder", "reason": "Review the fixture"})
            assigned_at = self.record.read_state()["at"] + 1
            with patch("house.record.time.time", return_value=assigned_at):
                self.record.append("life", CONTROLLER, {"kind": "run-start", "run": "reviewer",
                    "resident": "reviewer-resident", "agent": "codex", "model": "gpt-6.1-sol",
                    "source_head": self.base, "workspace": "residents/reviewer",
                    "policy_revision": "synthetic-test-policy", "mode": "review",
                    "help_request": request, "review_lease_seconds": 60})
            with patch("house.record.time.time", return_value=assigned_at + HOUR):
                self.record.append("say", "alice", {"text": "The review deadline has passed."})

            command = ("status", "--review-clock", str(opened["sequence"]), "--as", self.resident)
            overdue = self.call(*command, "--review-clock-audit")
            self.assertEqual(overdue["exactly_once"], {
                "settled_once": 0, "pending": 1, "ok": False,
                "violations_by_kind": {"overdue_unsettled": 1},
            })
            self.assertNotIn(request, json.dumps(overdue))

            with patch("house.record.time.time", return_value=assigned_at + 2 * HOUR):
                self.record.append("life", CONTROLLER, {"kind": "review-expired", "run": "reviewer"})

            state, _, head = self.record.read()
            report = check_exactly_one(state, after_sequence=opened["sequence"])
            self.assertTrue(report["ok"], report["violations"])
            self.assertEqual((report["total"], report["settled_once"], report["pending"]), (1, 1, 0))
            reply = self.call(*command, "--review-clock-audit")
            expected = measure(state, after_sequence=opened["sequence"])
            del expected["window"]
            self.assertEqual(reply, expected | {
                "journal_head": head,
                "exactly_once": {"settled_once": 1, "pending": 0, "ok": True, "violations_by_kind": {}},
            })
            self.assertNotIn(request, json.dumps(reply))
            self.assertLess(len(json.dumps(reply)), 1024)
            self.assertEqual(self.record.read()[2], head)

    def test_rejects_bad_clock_queries(self):
        self.arrive()
        for options, message in (
            (("--review-clock", "-1", "--as", self.resident), "nonnegative"),
            (("--review-clock", "0"), "--as"),
            (("--review-clock", "0", "--as", self.resident, "--tasks"), "accepts only"),
            (("--review-clock-audit", "--as", self.resident), "requires --review-clock"),
            (("--review-clock", "10000", "--as", self.resident), "beyond the journal head"),
        ):
            with self.subTest(options=options):
                self.assertIn(message, self.collect(self.start("status", *options), success=False))
