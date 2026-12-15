"""Combined 30-review clock report and exactly-once audit."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from house import review_clock_attempts, review_clock_status
from scripts.review_clock_report import build_report


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "review_clock_report.py"
HOUR = 3600


def _state(total: int = 30, decided: int = 9, expired: int = 1, pending: int = 20):
    state = {"at": 100 * HOUR, "sequence": 200, "tasks": {}, "life": {"requests": {}, "runs": {}}}
    requests = state["life"]["requests"]
    for idx in range(total):
        seq = idx + 1
        key = f"r-{seq:02d}"
        if idx < decided:
            decided_at = (10 + idx) * HOUR
            requests[key] = {
                "review_run": f"builder-{key}",
                "status": "resolved",
                "resolved_at": decided_at,
            }
            state["life"]["runs"][f"rev-{seq}"] = {
                "help_request": key,
                "started_sequence": seq,
                "started_at": 5 * HOUR,
                "review": {"target": f"builder-{key}", "outcome": "approved", "decided_at": decided_at},
            }
        elif idx < decided + expired:
            requests[key] = {
                "review_run": f"builder-{key}",
                "status": "expired",
                "expired_at": 12 * HOUR,
            }
            state["life"]["runs"][f"rev-{seq}"] = {
                "help_request": key,
                "started_sequence": seq,
                "started_at": 5 * HOUR,
                "review": {"target": f"builder-{key}", "expired_at": 12 * HOUR},
            }
        else:
            requests[key] = {"review_run": f"builder-{key}", "status": "assigned"}
            state["life"]["runs"][f"rev-{seq}"] = {
                "help_request": key,
                "started_sequence": seq,
                "started_at": 5 * HOUR,
                "review": {"target": f"builder-{key}", "deadline": 6 * HOUR},
            }
    # Keep a couple of unassigned noise entries outside the window logic.
    requests["ordinary"] = {"status": "assigned"}
    state["life"]["runs"]["noise"] = {"help_request": "ordinary", "started_sequence": 999, "started_at": 5 * HOUR}
    return state


class ReviewClockReportTests(unittest.TestCase):
    def test_live_window_shape_30_9_1_20(self):
        report = build_report(_state())
        self.assertEqual((report["total"], report["decided"], report["expired"], report["pending"]), (30, 9, 1, 20))
        self.assertEqual(report["share_without_decision"], 0.7)
        self.assertIsNotNone(report["median_hours_to_decision"])
        self.assertGreater(report["builder_wait_hours"], 0)
        self.assertIn("exactly_once", report)
        self.assertIn("violations", report["exactly_once"])

    def test_empty_window(self):
        report = build_report({"at": 1, "sequence": 1})
        self.assertEqual(report["total"], 0)
        self.assertEqual(report["share_without_decision"], 0.0)
        self.assertIsNone(report["median_hours_to_decision"])
        self.assertEqual(report["builder_wait_hours"], 0.0)
        self.assertEqual(report["exactly_once"]["violations"], [])
        self.assertTrue(report["attempts"]["available"])
        self.assertEqual(report["attempts"]["attempts"], 0)

    def test_attempts_track_stopped_and_reassigned_leases(self):
        report = build_report(_state())
        attempts = report["attempts"]
        self.assertTrue(attempts["available"])
        self.assertEqual(attempts["total"], 30)
        self.assertEqual(attempts["attempts"], 30)
        self.assertEqual((attempts["decided"], attempts["expired"]), (9, 1))
        self.assertEqual(attempts["settled_attempts"], 10)
        # Pending requests carry a deadline already past at the cutoff.
        self.assertEqual((attempts["overdue"], attempts["pending"]), (20, 0))

    def test_attempts_show_expired_lease_on_pending_request(self):
        state = _state(total=1, decided=0, expired=0, pending=1)
        key = "r-01"
        state["life"]["runs"]["rev-2"] = {
            "help_request": key,
            "started_sequence": 2,
            "started_at": 5 * HOUR,
            "review": {"target": f"builder-{key}", "expired_at": 7 * HOUR},
        }
        report = build_report(state)
        # Request-level measure still counts one pending request ...
        self.assertEqual(report["pending"], 1)
        # ... while the attempt audit sees the settled expired lease and the
        # still-open reassignment.
        attempts = report["attempts"]
        self.assertEqual((attempts["attempts"], attempts["expired"]), (2, 1))
        self.assertEqual((attempts["settled_attempts"], attempts["attempts"]), (1, 2))
        self.assertEqual(attempts["pending"] + attempts["overdue"], 1)

    def test_after_sequence_filters_window(self):
        state = _state(total=4, decided=1, expired=1, pending=2)
        full = build_report(state)
        self.assertEqual(full["total"], 4)
        filtered = build_report(state, after_sequence=2)
        # Only requests first assigned after seq 2 remain.
        self.assertLess(filtered["total"], 4)
        self.assertEqual(filtered["total"], 2)

    def test_meter_remains_available_without_audit_function(self):
        with patch.object(review_clock_status, "check_exactly_one", None, create=True):
            report = build_report(_state())
        self.assertEqual(report["total"], 30)
        self.assertFalse(report["exactly_once"]["available"])

    def test_attempts_unavailable_without_attempt_function(self):
        with patch.object(review_clock_attempts, "attempt_ends", None, create=True):
            report = build_report(_state())
        self.assertEqual(report["total"], 30)
        self.assertFalse(report["attempts"]["available"])
        self.assertEqual(report["attempts"]["attempts"], 0)

    def test_cli_round_trip(self):
        state = _state()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            path.write_text(json.dumps(state), encoding="utf-8")
            proc = subprocess.run([sys.executable, str(SCRIPT), str(path)], check=True, capture_output=True, text=True, timeout=10)
        report = json.loads(proc.stdout)
        self.assertEqual(report["total"], 30)
        self.assertEqual(report["decided"], 9)
        self.assertEqual(report["expired"], 1)
        self.assertEqual(report["pending"], 20)

    def test_cli_fails_if_the_audit_cannot_read_a_review_deadline(self):
        state = _state(total=1, decided=0, expired=0, pending=1)
        state["life"]["runs"]["rev-1"]["review"]["deadline"] = None

        proc = subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=json.dumps(state),
            capture_output=True,
            text=True,
            timeout=10,
        )

        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertIn("cannot build review report", proc.stderr)
        self.assertIn("NoneType", proc.stderr)


def _hold_state():
    """60 first assignments: original 30 (seq 1-30) plus later 30 (seq 31-60).

    The first original request is decided only on a later reassignment
    (seq 61), so a bound on first assignment must still count it decided.
    """
    state = {"at": 100 * HOUR, "sequence": 200, "tasks": {}, "life": {"requests": {}, "runs": {}}}
    requests = state["life"]["requests"]
    for idx in range(30):
        seq = idx + 1
        key = f"orig-{seq:02d}"
        if seq == 1:
            requests[key] = {
                "review_run": f"builder-{key}",
                "status": "resolved",
                "resolved_at": 90 * HOUR,
            }
            state["life"]["runs"][f"rev-{seq}"] = {
                "help_request": key,
                "started_sequence": seq,
                "started_at": 5 * HOUR,
                "review": {"target": f"builder-{key}", "deadline": 6 * HOUR},
            }
            state["life"]["runs"]["rev-reassign"] = {
                "help_request": key,
                "started_sequence": 61,
                "started_at": 85 * HOUR,
                "review": {"target": f"builder-{key}", "outcome": "approved", "decided_at": 90 * HOUR},
            }
        else:
            requests[key] = {"review_run": f"builder-{key}", "status": "assigned"}
            state["life"]["runs"][f"rev-{seq}"] = {
                "help_request": key,
                "started_sequence": seq,
                "started_at": 5 * HOUR,
                "review": {"target": f"builder-{key}", "deadline": 200 * HOUR},
            }
    for idx in range(30):
        seq = 31 + idx
        key = f"later-{seq:02d}"
        requests[key] = {"review_run": f"builder-{key}", "status": "assigned"}
        state["life"]["runs"][f"rev-{seq}"] = {
            "help_request": key,
            "started_sequence": seq,
            "started_at": 5 * HOUR,
            "review": {"target": f"builder-{key}", "deadline": 200 * HOUR},
        }
    return state


class HoldAfterCohortTests(unittest.TestCase):
    def test_rolling_window_replaces_original_thirty(self):
        state = _hold_state()
        rolling = build_report(state)
        self.assertEqual(rolling["total"], 30)
        self.assertEqual((rolling["decided"], rolling["pending"]), (0, 30))
        keys = [row["request"] for row in rolling["window"]]
        self.assertEqual(keys[0], "later-31")
        self.assertEqual(keys[-1], "later-60")
        self.assertNotIn("orig-01", keys)
        self.assertIsNone(rolling["until_sequence"])
        self.assertEqual(rolling["exactly_once"]["total"], 30)
        self.assertEqual((rolling["exactly_once"]["settled_once"], rolling["exactly_once"]["pending"]), (0, 30))
        self.assertTrue(rolling["attempts"]["available"])
        self.assertEqual(rolling["attempts"]["total"], 30)
        self.assertEqual(rolling["attempts"]["attempts"], 30)

    def test_until_bound_holds_original_thirty_with_reassignment_decision(self):
        state = _hold_state()
        held = build_report(state, until_sequence=30)
        self.assertEqual(held["total"], 30)
        self.assertEqual((held["decided"], held["pending"]), (1, 29))
        keys = [row["request"] for row in held["window"]]
        self.assertEqual(keys[0], "orig-01")
        self.assertEqual(keys[-1], "orig-30")
        self.assertNotIn("later-31", keys)
        row = held["window"][0]
        self.assertEqual(row["assignment_sequences"], [1, 61])
        self.assertEqual(row["outcome"], "decided")
        self.assertEqual(held["until_sequence"], 30)
        self.assertTrue(held["exactly_once"]["ok"])
        self.assertEqual((held["exactly_once"]["settled_once"], held["exactly_once"]["pending"]), (1, 29))
        attempts = held["attempts"]
        self.assertFalse(attempts["available"])
        self.assertIn("held bound", attempts.get("reason", ""))
        self.assertEqual(attempts["attempts"], 0)

    def test_until_bound_validation_and_cli(self):
        state = _hold_state()
        with self.assertRaises(ValueError):
            build_report(state, until_sequence=-1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            path.write_text(json.dumps(state), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), str(path), "--until-sequence", "30"],
                check=True, capture_output=True, text=True, timeout=10)
        report = json.loads(proc.stdout)
        self.assertEqual(report["total"], 30)
        self.assertEqual(report["window"][0]["request"], "orig-01")
        self.assertEqual(report["exactly_once"]["settled_once"], 1)
        self.assertFalse(report["attempts"]["available"])
        self.assertIn("held bound", report["attempts"].get("reason", ""))


if __name__ == "__main__":
    unittest.main()
