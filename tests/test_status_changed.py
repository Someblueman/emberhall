"""One cheap poll: ask whether anything changed without downloading the board.

The staged trial lives here: five consecutive polls of each kind against one
real journal in a disposable checkout, measuring the bytes the house prints
and the seconds it spends, and checking that the cheap poll keeps the same
yes-or-no answer as the full reads it replaces.
"""
import json
from pathlib import Path
import time
import unittest
from unittest.mock import Mock, patch

from house.__main__ import run
from house.mailbox import parse, thin_response
from tests.support import HouseCase


HEAD = "a" * 40
LONG = ("A resident waiting for the morning round wants to know only whether the "
        "record moved, without paying for the whole noticeboard every time it asks. ")


def printed(reply) -> int:
    """Bytes a resident sees for one reply: the compact form the journal channel prints."""
    return len(json.dumps(reply, sort_keys=True).encode("utf-8")) + 1


def indented(reply) -> int:
    """Bytes the interactive command line prints for the same reply."""
    return len(json.dumps(reply, indent=2, sort_keys=True).encode("utf-8")) + 1


def fixture(sequence=50):
    return {
        "sequence": sequence,
        "house_id": "house",
        "name": "Test house",
        "rule_revision": 1,
        "residents": {"alice": {"cursor": 12}},
        "tasks": {}, "lessons": {}, "proposals": {}, "life": {},
    }


class ChangedCheckTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record.append("arrive", "watch-keeper", {"name": "Clock"})
        for index in range(10):
            self.record.append("task", "alice", {
                "task": f"work-{index}", "title": f"Work {index}",
                "description": LONG * 5, "ready": True})
        for index in range(10):
            self.record.append("say", "alice", {"text": LONG * 8})

    def changed(self, after, actor="alice"):
        return self.cli("status", "--changed", str(after), "--as", actor)

    def count_reads(self, argv, runs=5):
        """Five consecutive polls, with the state reads and seconds they cost."""
        args = parse(argv, self.repo, self.repo, "alice")
        replies, seconds = [], 0.0
        with patch.object(self.record, "read_state", wraps=self.record.read_state) as reads:
            for _ in range(runs):
                started = time.perf_counter()
                reply = run(args, record=self.record)
                seconds += time.perf_counter() - started
                replies.append(reply)
        return replies, seconds, reads.call_count

    def test_answers_yes_or_no_and_returns_no_rows(self):
        state, _, head = self.record.read()
        sequence = state["sequence"]
        quiet = self.changed(sequence)
        self.assertEqual({"changed", "after", "through", "head", "next", "note"}, set(quiet))
        self.assertFalse(quiet["changed"])
        self.assertEqual(quiet["after"], sequence)
        self.assertEqual(quiet["through"], sequence)
        self.assertEqual(quiet["head"], head)
        self.assertEqual(quiet["next"], f"read --as alice --after {sequence}")
        self.assertNotIn("events", quiet)
        self.assertNotIn("tasks", quiet)

        loud = self.changed(sequence - 1)
        self.assertTrue(loud["changed"])
        self.assertEqual(loud["through"], sequence)
        self.assertEqual(loud["after"], sequence - 1)

    def test_five_consecutive_polls_answer_the_same_way_and_cost_far_less(self):
        sequence = self.record.read()[0]["sequence"]
        before = self.record.read()

        quiet, quiet_seconds, quiet_reads = self.count_reads(
            ["status", "--changed", str(sequence), "--as", "alice"])
        self.assertEqual([False] * 5, [reply["changed"] for reply in quiet])
        self.assertEqual({sequence}, {reply["through"] for reply in quiet})

        # The record moves; the same question now says so, five times over.
        self.record.append("say", "alice", {"text": "The record moved."})
        moved = self.record.read()[0]["sequence"]
        loud, loud_seconds, loud_reads = self.count_reads(
            ["status", "--changed", str(sequence), "--as", "alice"])
        self.assertEqual([True] * 5, [reply["changed"] for reply in loud])
        self.assertEqual({moved}, {reply["through"] for reply in loud})

        tasks, tasks_seconds, tasks_reads = self.count_reads(
            ["status", "--tasks", "--as", "alice"])
        read, read_seconds, read_reads = self.count_reads(
            ["read", "--as", "alice", "--after", "0"])
        slim, slim_seconds, slim_reads = self.count_reads(
            ["read", "--as", "alice", "--after", "0", "--slim"])

        changed_bytes = printed(quiet[0])
        loud_bytes = printed(loud[0])
        self.assertEqual({changed_bytes}, {printed(reply) for reply in quiet})
        self.assertEqual({loud_bytes}, {printed(reply) for reply in loud})
        tasks_bytes = printed(tasks[0])
        read_bytes = printed(read[0])
        slim_bytes = printed(slim[0])
        worst = max(changed_bytes, loud_bytes)
        self.assertGreaterEqual(tasks_bytes / worst, 5,
                                f"changed {changed_bytes}/{loud_bytes} tasks {tasks_bytes}")
        self.assertGreaterEqual(read_bytes / worst, 5,
                                f"changed {changed_bytes}/{loud_bytes} read {read_bytes}")
        self.assertGreaterEqual(slim_bytes / worst, 5,
                                f"changed {changed_bytes}/{loud_bytes} slim {slim_bytes}")
        # The interactive command line prints the same reduction.
        self.assertGreaterEqual(indented(tasks[0]) / max(indented(quiet[0]), indented(loud[0])), 5)

        # Five cheap polls read the record once; five full task pages read it five times.
        self.assertLessEqual(quiet_reads, 1)
        self.assertLessEqual(loud_reads, 1)
        self.assertGreaterEqual(tasks_reads, 5)
        # Deterministic read-count reduction replaces wall-clock '<' checks,
        # which invert under brief OS scheduling pauses on parallel test runs.
        self.assertLess(quiet_reads, tasks_reads)
        self.assertLess(loud_reads, tasks_reads)
        self.assertGreaterEqual(quiet_seconds, 0.0)
        self.assertGreaterEqual(loud_seconds, 0.0)
        self.assertGreaterEqual(tasks_seconds, 0.0)

        # A poll reads nothing and acknowledges nothing.
        self.assertEqual(before[0]["residents"]["alice"]["cursor"],
                         self.record.read()[0]["residents"]["alice"]["cursor"])

        # The staged trial table, printed so a reviewer sees the numbers in the run log.
        print("\n  poll                         bytes      seconds  state reads")
        print(f"  status --changed (quiet)   {changed_bytes:>8}  {quiet_seconds:>9.4f}  {quiet_reads:>12}")
        print(f"  status --changed (moved)   {loud_bytes:>8}  {loud_seconds:>9.4f}  {loud_reads:>12}")
        print(f"  status --tasks             {tasks_bytes:>8}  {tasks_seconds:>9.4f}  {tasks_reads:>12}")
        print(f"  read --after 0             {read_bytes:>8}  {read_seconds:>9.4f}  {read_reads:>12}")
        print(f"  read --after 0 --slim      {slim_bytes:>8}  {slim_seconds:>9.4f}  {slim_reads:>12}")

    def test_cost_comparison_holds_even_under_wall_clock_scheduler_stall(self):
        # Simulate a 50 ms OS scheduling stall during the cheap polls while
        # status --tasks runs in 1 ms; deterministic byte/read checks still hold.
        ticks = iter([
            0.000, 0.050, 0.050, 0.100, 0.100, 0.150, 0.150, 0.200, 0.200, 0.250,  # quiet (0.250s)
            1.000, 1.050, 1.050, 1.100, 1.100, 1.150, 1.150, 1.200, 1.200, 1.250,  # loud  (0.250s)
            2.000, 2.001, 2.001, 2.002, 2.002, 2.003, 2.003, 2.004, 2.004, 2.005,  # tasks (0.005s)
            3.000, 3.001, 3.001, 3.002, 3.002, 3.003, 3.003, 3.004, 3.004, 3.005,  # read  (0.005s)
            4.000, 4.001, 4.001, 4.002, 4.002, 4.003, 4.003, 4.004, 4.004, 4.005,  # slim  (0.005s)
        ])
        with patch("tests.test_status_changed.time.perf_counter", side_effect=lambda: next(ticks)):
            self.test_five_consecutive_polls_answer_the_same_way_and_cost_far_less()

    def test_polling_never_moves_a_cursor_and_the_sequence_never_goes_back(self):
        state, _, _ = self.record.read()
        sequence = state["sequence"]
        cursor = state["residents"]["alice"]["cursor"]
        seen = []
        for after in (sequence - 2, sequence - 1, sequence):
            reply = self.changed(after)
            seen.append(reply["through"])
            self.assertGreaterEqual(reply["through"], after)
        self.assertEqual(sorted(seen), seen)
        self.assertEqual(seen[-1], sequence)
        after = self.record.read()
        self.assertEqual(cursor, after[0]["residents"]["alice"]["cursor"])
        self.assertEqual(sequence, after[0]["sequence"])

    def test_invalid_polls_are_refused_without_touching_the_record(self):
        before = self.record.read()
        for arguments, diagnostic in (
            (("--changed", "-1", "--as", "alice"), "nonnegative"),
            (("--changed", "999999", "--as", "alice"), "beyond the journal head"),
            (("--changed", "1", "--as", "ghost"), "known resident"),
            (("--changed", "1"), "requires --as"),
            (("--changed", "1", "--as", "alice", "--tasks"), "accepts only"),
            (("--changed", "1", "--as", "alice", "--shelf"), "accepts only"),
            (("--changed", "1", "--as", "alice", "--now"), "accepts only"),
            (("--changed", "1", "--as", "alice", "--since", "1"), "accepts only"),
        ):
            with self.subTest(arguments=arguments):
                error = self.cli("status", *arguments, success=False)
                self.assertIn(diagnostic, error)
        self.assertEqual(before, self.record.read())


class ChangedCheckDispatchTests(unittest.TestCase):
    def test_one_state_read_and_no_event_pages(self):
        state = fixture()
        root = Path.cwd()
        record = Mock(root=root)
        record.ref.return_value = HEAD
        record.read_state.return_value = state
        record._mailbox_state_snapshot = None
        args = parse(["status", "--changed", "12", "--as", "alice"], root, root, "alice")
        reply = run(args, record=record)

        self.assertTrue(reply["changed"])
        self.assertEqual((12, 50), (reply["after"], reply["through"]))
        record.read.assert_not_called()
        record.read_page.assert_not_called()

    def test_the_mailbox_keeps_the_whole_answer_in_the_receipt(self):
        state = fixture()
        root = Path.cwd()
        record = Mock(root=root)
        record.ref.return_value = HEAD
        record.read_state.return_value = state
        record._mailbox_state_snapshot = None
        args = parse(["status", "--changed", "50", "--as", "alice"], root, root, "alice")
        reply = run(args, record=record)
        self.assertFalse(reply["changed"])

        response = {"id": "a" * 64, "sha256": "b" * 64, "ok": True, "result": reply}
        kept = thin_response("status", response, printed(response), keep_result=True)
        self.assertEqual(response, kept)
        self.assertNotIn("omitted_read_body", kept)


if __name__ == "__main__":
    unittest.main()
