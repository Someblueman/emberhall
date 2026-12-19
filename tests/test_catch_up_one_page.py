"""Regression tests for the one-page catch-up repair.

The rejected contribution accepted a cursor ahead of the journal head,
hid incomplete windows and budget-trimmed assignments without a witnessed
failure, and could loop forever trimming the morning-round reply while a
failure marker stayed. These tests fail on those rejected paths and pass
on the repair; the journal-backed cases use real journal events.
"""
import unittest

from house import digest as digest_module
from house.digest import build_digest
from house.morning_round import MAX_REPLY_BYTES, fit_lines
from tests.support import HouseCase
from tests.test_small_status import fixture as status_fixture


def _event(sequence, op="say", actor="alice", text="note"):
    return {"sequence": sequence, "op": op, "actor": actor,
            "data": {"text": text}, "id": f"ev-{sequence}"}


class CursorAheadOfHeadTests(unittest.TestCase):
    def test_cursor_through_ahead_of_latest_is_rejected_without_other_errors(self):
        # No gaps, no has_more: only the cursor itself is wrong.
        page = {"events": [_event(1), _event(2), _event(3)],
                "through": 9, "latest": 3, "has_more": False}
        with self.assertRaisesRegex(ValueError, "ahead of journal latest"):
            build_digest([page])

    def test_event_ahead_of_latest_is_rejected(self):
        page = {"events": [_event(1), _event(99)],
                "through": 99, "latest": 99, "has_more": False,
                "gaps": []}
        # Event 99 exists but latest claims 99; tighten latest to 2 instead:
        page["latest"] = 2
        with self.assertRaisesRegex(ValueError, "ahead of journal latest"):
            build_digest([page])

    def test_cursor_at_head_is_accepted(self):
        page = {"events": [_event(1), _event(2)],
                "through": 2, "latest": 2, "has_more": False}
        result = build_digest([page])
        self.assertFalse(result["cursor"]["has_more"])
        self.assertEqual(result["errors_and_failures"], [])


class WitnessedFailureTests(unittest.TestCase):
    def test_incomplete_window_surfaces_a_witnessed_failure(self):
        page = {"events": [_event(1)], "through": 1, "latest": 5, "has_more": True}
        result = build_digest([page])
        failures = [item for item in result["errors_and_failures"] if item["op"] == "digest"]
        self.assertEqual(len(failures), 1)
        self.assertIn("incomplete", failures[0]["detail"])

    def test_gaps_surface_a_witnessed_failure(self):
        page = {"events": [_event(1), _event(3)], "through": 3, "latest": 3, "has_more": False}
        result = build_digest([page])
        failures = [item for item in result["errors_and_failures"] if item["op"] == "digest"]
        self.assertEqual(len(failures), 1)
        self.assertIn("gaps", failures[0]["detail"])

    def test_budget_trim_of_assignments_surfaces_a_witnessed_failure(self):
        state = status_fixture()
        for i in range(8):
            state["life"]["requests"][f"help-{i}"] = {
                "status": "pending", "target_resident": "bob",
                "reason": "Pending help", "task": "ready",
            }
        snap = digest_module.build_wake_snapshot(state, "bob", at=20, max_bytes=900)
        self.assertGreater(snap["help"]["remaining"], 0)
        page = {"events": [], "through": 50, "latest": 50, "has_more": False}
        result = build_digest([page], wake_snapshot=snap)
        failures = [item for item in result["errors_and_failures"] if item["op"] == "digest"]
        self.assertEqual(len(failures), 1)
        self.assertIn("help", failures[0]["detail"])

    def test_complete_digest_has_no_witnessed_failures(self):
        state = status_fixture()
        snap = digest_module.build_wake_snapshot(state, "bob", at=20)
        page = {"events": [_event(1)], "through": 1, "latest": 1, "has_more": False}
        result = build_digest([page], wake_snapshot=snap)
        self.assertEqual(result["errors_and_failures"], [])


class MorningRoundTrimTests(unittest.TestCase):
    def test_terminates_with_failure_marker_present(self):
        lines = ["Verified record observed at 2026-01-01. Last event 1.",
                 "Disk needs attention. The disk is full. " + "x" * 900,
                 "Ready tasks 1. Expired claims 2. " + "y" * 900]
        fitted = fit_lines(lines, attention=True, limit=200)
        self.assertLessEqual(sum(len(l) for l in fitted), 200)
        self.assertTrue(any("needs attention" in line for line in fitted))

    def test_marker_only_lines_collapse_to_one_short_marker(self):
        lines = ["Disk needs attention. " + "x" * 2000,
                 "Disk needs attention. " + "y" * 2000]
        fitted = fit_lines(lines, attention=True, limit=200)
        self.assertLessEqual(sum(len(l) for l in fitted), 200)

    def test_fitting_lines_pass_through_unchanged(self):
        lines = ["Record line.", "Mailbox probe.", "Disk has 9.0 GiB free.", "Ready tasks 0."]
        self.assertEqual(fit_lines(lines, attention=False, limit=MAX_REPLY_BYTES), lines)


class RealJournalCoverageTests(HouseCase):
    def test_real_pages_surface_incomplete_window_once(self):
        self.task()
        self.record.append("say", "bob", {"text": "Real note."})
        whole, _ = self.record.read_page("alice", after=0, limit=10)
        full = build_digest([whole])
        self.assertFalse(full["cursor"]["has_more"])
        self.assertEqual([i for i in full["errors_and_failures"] if i["op"] == "digest"], [])
        short, _ = self.record.read_page("alice", after=0, limit=1)
        paged = build_digest([short])
        self.assertTrue(paged["cursor"]["has_more"])
        failures = [i for i in paged["errors_and_failures"] if i["op"] == "digest"]
        self.assertEqual(len(failures), 1)
        self.assertIn("incomplete", failures[0]["detail"])

    def test_real_journal_cursor_ahead_is_rejected_offline(self):
        self.task()
        page, _ = self.record.read_page("alice", after=0, limit=10)
        ahead = dict(page, through=page["latest"] + 5)
        with self.assertRaisesRegex(ValueError, "ahead of journal latest"):
            build_digest([ahead])


if __name__ == "__main__":
    unittest.main()
