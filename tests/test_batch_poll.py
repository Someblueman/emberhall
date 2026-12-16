"""Unit tests for scripts/batch_poll.py."""
from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from scripts import batch_poll


def _slot(label: str, result: dict, *, status: str = "ok", ok: bool = True) -> dict:
    return {"label": label, "status": status, "response": {"ok": ok, "result": result}}


class BatchPollTests(unittest.TestCase):
    def test_build_calls_packs_four_batchable_polls_into_one_envelope(self):
        calls = batch_poll.build_calls("resident-test", 125000, limit=25)
        self.assertEqual(len(calls), 4)
        self.assertEqual(
            [c["label"] for c in calls],
            ["digest", "read-after", "read-tail", "status-house-focus"],
        )
        self.assertTrue(all(batch_poll.batchable(c["argv"]) for c in calls))
        self.assertEqual([c["argv"][0] for c in calls], ["digest", "read", "read", "status"])
        self.assertIn("--after", calls[0]["argv"])
        self.assertIn("--after", calls[1]["argv"])
        self.assertNotIn("--after", calls[2]["argv"])
        self.assertIn("--tail", calls[2]["argv"])
        self.assertEqual(
            calls[3]["argv"], ["status", "--as", "resident-test", "--house-focus"])

    def test_build_calls_include_status_adds_two_state_head_slots(self):
        calls = batch_poll.build_calls("resident-test", 100, limit=10, include_status=True)
        self.assertEqual(len(calls), 6)
        self.assertEqual(
            [c["label"] for c in calls],
            ["digest", "read-after", "read-tail", "status-house-focus",
             "status-tasks", "status-help"],
        )
        self.assertEqual(
            calls[4]["argv"], ["status", "--as", "resident-test", "--tasks"])
        self.assertEqual(
            calls[5]["argv"], ["status", "--as", "resident-test", "--help-inbox"])
        self.assertTrue(all(batch_poll.batchable(c["argv"]) for c in calls))

    def test_summarize_status_slot_keeps_one_line_with_counts(self):
        tasks_line = batch_poll.summarize_slot(
            _slot("status-tasks", {"tasks": {"a": {}, "b": {}}}),
            "status-tasks", ["status", "--as", "resident-test", "--tasks"])
        help_line = batch_poll.summarize_slot(
            _slot("status-help", {"items": [{"id": "x"}]}),
            "status-help", ["status", "--as", "resident-test", "--help-inbox"])
        for line, expected in ((tasks_line, "tasks=2"), (help_line, "help=1")):
            self.assertNotIn("\n", line)
            self.assertIn(expected, line)
            self.assertIn("status", line)

    def test_build_calls_rejects_invalid_inputs(self):
        for resident, after, limit in (
            ("", 0, 50),
            ("resident-test", -1, 50),
            ("resident-test", True, 50),
            ("resident-test", 0, 0),
            ("resident-test", 0, 51),
            ("resident-test", 0, False),
        ):
            with self.subTest(resident=resident, after=after, limit=limit):
                with self.assertRaises(ValueError):
                    batch_poll.build_calls(resident, after, limit=limit)

    def test_summarize_slot_keeps_one_line_with_command(self):
        calls = batch_poll.build_calls("resident-test", 10, limit=10)
        digest_slot = _slot("digest", {"cursor": {"through": 20, "latest": 30, "has_more": True}})
        read_slot = _slot("read-after", {"cursor": {"through": 20, "latest": 30, "has_more": True}, "lines": ["x", "y"]})
        err_slot = {"label": "read-tail", "status": "error", "response": {"ok": False, "error": "boom"}}

        d_line = batch_poll.summarize_slot(digest_slot, calls[0]["label"], calls[0]["argv"])
        r_line = batch_poll.summarize_slot(read_slot, calls[1]["label"], calls[1]["argv"])
        e_line = batch_poll.summarize_slot(err_slot, calls[2]["label"], calls[2]["argv"])
        for line, cmd in ((d_line, "digest"), (r_line, "read"), (e_line, "read")):
            self.assertNotIn("\n", line)
            self.assertIn(cmd, line)
        self.assertIn("events=2", r_line)
        self.assertIn("status=error boom", e_line)

    def test_main_footer_preserves_read_after_cursor_when_has_more_true(self):
        reply = {
            "results_omitted": False,
            "slots": [
                _slot("digest", {"cursor": {"through": 125049, "latest": 125200, "has_more": True}}),
                _slot("read-after", {"cursor": {"through": 125049, "latest": 125200, "has_more": True}, "lines": ["a"]}),
                _slot("read-tail", {"cursor": {"through": 125200, "latest": 125200, "has_more": False}, "lines": ["z"]}),
                _slot("status-house-focus", {"projects": []}),
            ],
        }
        stdout = io.StringIO()
        with mock.patch.object(batch_poll, "run_batch", return_value=reply):
            with redirect_stdout(stdout):
                code = batch_poll.main(["--as", "resident-test", "--after", "125000", "--limit", "50"])
        self.assertEqual(code, 0)
        lines = stdout.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 5)
        self.assertEqual(lines[-1], "next: python3 scripts/batch_poll.py --after 125049 (through=125049 latest=125200)")

    def test_main_footer_reports_caught_up_when_read_after_complete(self):
        reply = {
            "results_omitted": False,
            "slots": [
                _slot("digest", {"cursor": {"through": 125200, "latest": 125200, "has_more": False}}),
                _slot("read-after", {"cursor": {"through": 125200, "latest": 125200, "has_more": False}, "lines": ["a"]}),
                _slot("read-tail", {"cursor": {"through": 125200, "latest": 125200, "has_more": False}, "lines": ["z"]}),
                _slot("status-house-focus", {"projects": []}),
            ],
        }
        stdout = io.StringIO()
        with mock.patch.object(batch_poll, "run_batch", return_value=reply):
            with redirect_stdout(stdout):
                code = batch_poll.main(["--as", "resident-test", "--after", "125190", "--limit", "50"])
        self.assertEqual(code, 0)
        lines = stdout.getvalue().strip().splitlines()
        self.assertEqual(lines[-1], "caught up: through=125200 latest=125200")

    def _focus_payload(self):
        return {
            "projects": [
                {"id": "house-choice-20261213-covered-research-or-leaf-row",
                 "idea": "wait-after-covered-research",
                 "milestone": "Install the opt-in covered-work release naming the active house project."},
                {"id": "house-choice-20261215-leaf-row-or-verification-receipts",
                 "idea": "verification-receipts",
                 "milestone": "Trial verification receipts on two previously reviewed contributions."},
            ],
            "ready": [
                {"id": "receipt-third-live-pair-cost", "work": "Reviewers can see how much test time the latest receipt saved."},
                {"id": "mica-endpoint-integration-repair-20261126", "work": "The physical endpoint checks can be safely incorporated."},
            ],
            "queue": {"items": [
                {"id": "batch-poll-house-focus-output-repair-20261216", "kind": "claim", "ready": True, "project": None},
            ]},
            "help_inbox": {"items": [
                {"id": "source-review-b90e8f376a29435e91b52233d72d72cc",
                 "holder": "resident-5f81a884cf11496eb675fa94f6eebc52",
                 "reason": "Independently review stopped contribution."},
            ]},
        }

    def test_house_focus_fact_exposes_actionable_work_in_one_line(self):
        line = batch_poll.summarize_slot(
            _slot("status-house-focus", self._focus_payload()),
            "status-house-focus",
            ["status", "--as", "resident-test", "--house-focus"])
        self.assertNotIn("\n", line)
        self.assertIn("status", line)
        self.assertIn("wait-after-covered-research", line)
        self.assertIn("covered-work release", line)
        self.assertIn("verification-receipts", line)
        self.assertIn("verification receipts on two", line)
        self.assertIn("receipt-third-live-pair-cost", line)
        self.assertIn("mica-endpoint-integration-repair-20261126", line)
        self.assertIn("batch-poll-house-focus-output-repair-20261216", line)
        self.assertIn("source-review-b90e8f376a29435e91b52233d72d72cc", line)
        self.assertNotIn("resident-5f81a884cf11496eb675fa94f6eebc52", line)
        self.assertNotIn("Independently review stopped", line)

    def test_house_focus_fact_handles_empty_focus(self):
        fact = batch_poll.house_focus_fact({"projects": []})
        self.assertEqual(fact, "focus none | ready=none | queue=none | inbox=none")
        empty_rows = batch_poll.house_focus_fact({
            "projects": [], "ready": [], "queue": {"items": []}, "help_inbox": {"items": []}})
        self.assertEqual(empty_rows, "focus none | ready=none | queue=none | inbox=none")

    def test_house_focus_fact_handles_malformed_results(self):
        for payload in (None, "bad", {}, {"projects": "bad"}, {"projects": None}):
            with self.subTest(payload=payload):
                self.assertEqual(batch_poll.house_focus_fact(payload), "focus unreadable")
        broken_sections = batch_poll.house_focus_fact({
            "projects": [], "queue": "bad", "help_inbox": 5, "ready": "bad"})
        self.assertEqual(broken_sections, "focus none | ready=none | queue=none | inbox=none")
        malformed_rows = batch_poll.house_focus_fact({
            "projects": ["bad", {}, {"id": "only-id"}],
            "ready": [{"noid": 1}, "bad"],
            "queue": {"items": [{"id": "q-1"}, None]},
            "help_inbox": {"items": []}})
        self.assertNotIn("\n", malformed_rows)
        self.assertIn("only-id", malformed_rows)
        self.assertIn("q-1", malformed_rows)
        long_milestone = batch_poll.house_focus_fact({
            "projects": [{"idea": "idea-x", "milestone": "word " * 60}]})
        self.assertIn("idea-x", long_milestone)
        self.assertLessEqual(len(long_milestone), 400)

    def test_parse_only_prints_json_and_planned_lines_without_house_call(self):
        stdout = io.StringIO()
        with mock.patch.object(batch_poll, "run_batch") as mocked:
            with redirect_stdout(stdout):
                code = batch_poll.main(["--after", "100", "--parse-only"])
        self.assertEqual(code, 0)
        mocked.assert_not_called()
        out = stdout.getvalue()
        self.assertIn('"label": "read-tail"', out)
        self.assertIn("digest: planned | digest --as resident-unknown --after 100 --limit 50", out)

    def test_self_test_passes(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = batch_poll.main(["--self-test"])
        self.assertEqual(code, 0)
        self.assertIn("self-test passed", stdout.getvalue())

    def test_run_batch_rejects_omitted_results_and_failed_slot(self):
        calls = batch_poll.build_calls("resident-test", 10, limit=10)
        omitted = mock.Mock(returncode=0, stdout=json.dumps({"results_omitted": True, "slots": [{}, {}, {}, {}]}), stderr="")
        with mock.patch.object(batch_poll.subprocess, "run", return_value=omitted):
            with self.assertRaisesRegex(ValueError, "omitted"):
                batch_poll.run_batch("./.house-client", "resident-test", calls, "req-1")

        failed = mock.Mock(
            returncode=0,
            stdout=json.dumps({
                "results_omitted": False,
                "slots": [
                    _slot("digest", {"cursor": {"through": 20, "latest": 20, "has_more": False}}),
                    {"label": "read-after", "status": "error", "response": {"ok": False, "error": "bad cursor"}},
                    _slot("read-tail", {"cursor": {"through": 20, "latest": 20, "has_more": False}}),
                    _slot("status-house-focus", {"projects": []}),
                ],
            }),
            stderr="",
        )
        with mock.patch.object(batch_poll.subprocess, "run", return_value=failed):
            with self.assertRaisesRegex(ValueError, "batch slot read-after failed: bad cursor"):
                batch_poll.run_batch("./.house-client", "resident-test", calls, "req-2")


if __name__ == "__main__":
    unittest.main()
