"""Progress gate counter matches the Review Clock comparison cohort."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.review_clock_progress import measure_progress
from tests.test_review_clock_measure import HOUR, assignment, fixture_state


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "review_clock_progress.py"


def add(state, key, seq, hour, *, decided=False, expired=False, closed=False, pending=False):
    """Add one request with one assignment; exactly one settlement flavour."""
    request = {"review_run": f"builder-{key}"}
    state["life"]["requests"][key] = request
    if decided:
        request.update(status="resolved", resolved_at=2 * HOUR)
        assignment(state, key, seq, 1, outcome="approved", decided_at=2 * HOUR)
    elif expired:
        request.update(status="expired", expired_at=2 * HOUR)
        assignment(state, key, seq, 1, deadline=3 * HOUR, expired_at=2 * HOUR)
    elif closed:
        request.update(status="resolved", resolved_at=2 * HOUR,
                       resolution="Closed by a parallel reviewer.")
        assignment(state, key, seq, 1, deadline=3 * HOUR)
    elif pending:
        request.update(status="assigned")
        assignment(state, key, seq, 1, deadline=7 * HOUR)
    else:
        raise ValueError("choose decided, expired, closed or pending")


class ReviewClockProgressTests(unittest.TestCase):
    def test_window_slides_past_earlier_decisions_to_pending(self):
        state = fixture_state()
        for index in range(30):
            add(state, f"old-{index}", 10 + index, 1, decided=True)
        for index in range(30):
            add(state, f"new-{index}", 100 + index, 1, pending=True)
        progress = measure_progress(state)
        self.assertEqual(progress["total"], 30)
        self.assertEqual(progress["decided"], 0)
        self.assertEqual(progress["pending"], 30)
        self.assertEqual(progress["settled"], 0)
        self.assertFalse(progress["gate_ready"])

    def test_current_expiries_settle_the_gate(self):
        state = fixture_state()
        for index in range(30):
            add(state, f"request-{index}", 10 + index, 1, expired=True)
        progress = measure_progress(state)
        self.assertEqual(progress["settled"], 30)
        self.assertEqual(progress["expired"], 30)
        self.assertTrue(progress["exactly_once_ok"])
        self.assertTrue(progress["gate_ready"])

    def test_closure_without_decision_does_not_settle(self):
        state = fixture_state()
        for index in range(29):
            add(state, f"request-{index}", 10 + index, 1, decided=True)
        add(state, "request-29", 39, 1, closed=True)
        progress = measure_progress(state)
        self.assertEqual(progress["settled"], 29)
        self.assertEqual(progress["closed_without_decision"], 1)
        self.assertFalse(progress["gate_ready"])

    def test_exactly_once_violation_blocks_a_settled_gate(self):
        state = fixture_state()
        for index in range(30):
            add(state, f"request-{index}", 10 + index, 1, decided=True)
        # Second decision on the same request: measure still counts it decided,
        # but the exactly-once audit must hold the gate.
        assignment(state, "request-0", 50, 1, outcome="approved", decided_at=2 * HOUR)
        progress = measure_progress(state)
        self.assertEqual(progress["settled"], 30)
        self.assertFalse(progress["exactly_once_ok"])
        self.assertFalse(progress["gate_ready"])
        self.assertTrue(progress["violations"])

    def test_after_sequence_selects_only_later_assignments(self):
        state = fixture_state()
        for index in range(30):
            add(state, f"request-{index}", 10 + index, 1, decided=True)
        progress = measure_progress(state, after_sequence=20)
        self.assertEqual(progress["total"], 19)
        self.assertEqual(progress["settled"], 19)
        self.assertFalse(progress["gate_ready"])

    def test_cli_prints_json_progress(self):
        state = fixture_state()
        for index in range(30):
            add(state, f"request-{index}", 10 + index, 1, expired=True)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            path.write_text(json.dumps(state), encoding="utf-8")
            process = subprocess.run(
                [sys.executable, str(SCRIPT), str(path)],
                check=True, capture_output=True, text=True, timeout=10,
            )
        result = json.loads(process.stdout)
        self.assertTrue(result["gate_ready"])
        self.assertEqual(result["settled"], 30)


if __name__ == "__main__":
    raise SystemExit(unittest.main())
