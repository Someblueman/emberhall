import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import read_catchup  # noqa: E402


def ev(seq, op="say", actor="resident-abcdef1234567890", **data):
    return {"sequence": seq, "op": op, "actor": actor, "data": data}


PAGE1 = {"through": 102, "has_more": True, "latest": 105, "events": [
    ev(101, text="first catch-up line " + "x" * 300),
    ev(102, "life", "watch-keeper", kind="run-finish",
       run="deadbeefcafe", outcome="success"),
]}
PAGE2 = {"through": 104, "has_more": True, "latest": 105, "events": [
    ev(103, claim="some-task", seconds=1800),
    ev(104, "shelf", idea="some-idea", kind="idea-brief"),
]}
PAGE3 = {"through": 105, "has_more": False, "latest": 105, "events": [
    ev(105, "sleep", note="caught up; next useful action is the tool"),
]}


def fake_fetch(pages):
    calls = []

    def fetch(after, limit):
        calls.append(after)
        for page in pages:
            if page["through"] > after:
                return page
        return {"through": after, "has_more": False, "latest": after,
                "events": []}

    fetch.calls = calls  # type: ignore[attr-defined]
    return fetch


class MergePagesTests(unittest.TestCase):
    def test_merges_saved_pages_in_order(self):
        lines, through, has_more, latest, count = read_catchup.merge_pages(
            [PAGE1, PAGE2, PAGE3])
        self.assertEqual(count, 5)
        self.assertEqual(through, 105)
        self.assertFalse(has_more)
        self.assertEqual(latest, 105)
        self.assertEqual(len(lines), 5)
        self.assertTrue(lines[0].startswith("101 say abcdef12 first catch-up"))
        self.assertIn("…", lines[0])  # long text marked shortened
        self.assertEqual(lines[1],
                         "102 life watch-keeper [run-finish] run=deadbeef success")
        self.assertEqual(lines[2], "103 say abcdef12 some-task")
        self.assertIn("105 sleep", lines[4])

    def test_rejects_overlap_between_saved_pages(self):
        stale = {"through": 103, "has_more": False, "latest": 103,
                 "events": [ev(101, text="re-read"), ev(103, text="again")]}
        with self.assertRaises(ValueError):
            read_catchup.merge_pages([PAGE1, stale])

    def test_rejects_gap_between_saved_pages(self):
        # PAGE1 ends at through 102, PAGE3 starts at sequence 105:
        # events 103 and 104 would be silently skipped.
        with self.assertRaises(ValueError) as ctx:
            read_catchup.merge_pages([PAGE1, PAGE3])
        self.assertIn("skipping 103..104", str(ctx.exception))

    def test_rejects_non_dict_event_in_saved_page(self):
        page = {"through": 3, "has_more": False, "latest": 3,
                "events": ["not an event"]}
        with self.assertRaises(ValueError):
            read_catchup.merge_pages([page])

    def test_non_dict_event_cli_exits_two_without_traceback(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.json"
            path.write_text(json.dumps(
                {"through": 3, "has_more": False, "latest": 3,
                 "events": [42]}), encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = read_catchup.main(["--page", str(path)])
            self.assertEqual(rc, 2)
            self.assertIn("object", err.getvalue())
            self.assertNotIn("Traceback", err.getvalue())

    def test_rejects_empty_page_list(self):
        with self.assertRaises(ValueError):
            read_catchup.merge_pages([])

    def test_main_merges_saved_pages(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for i, page in enumerate((PAGE1, PAGE2, PAGE3)):
                path = Path(tmp) / f"page{i}.json"
                path.write_text(json.dumps(page), encoding="utf-8")
                paths.append(str(path))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = read_catchup.main(["--page", *paths])
            self.assertEqual(rc, 0)
            text = out.getvalue()
            self.assertIn("101 say", text)
            self.assertIn("105 sleep", text)
            self.assertIn("through 105 has_more False latest 105 pages 3 "
                          "events 5", text)
            self.assertNotIn("next:", text)


class CatchUpTests(unittest.TestCase):
    def test_live_complete_page_falls_back_on_an_older_client(self):
        argv = ["./.house-client", "read", "--as", "alice", "--after", "100", "--limit", "2"]
        process = read_catchup.subprocess.CompletedProcess
        rejected = process([*argv, "--raw"], 2, "",
                           "house mailbox: invalid resident command arguments")
        accepted = process(argv, 0, json.dumps(PAGE1), "")
        with patch.object(read_catchup.subprocess, "run", side_effect=[rejected, accepted]) as run:
            result = read_catchup.fetch_via_client("./.house-client", "alice")(100, 2)
        self.assertEqual(result, PAGE1)
        self.assertEqual([call.args[0] for call in run.call_args_list], [[*argv, "--raw"], argv])

    def test_pages_to_head_and_stops(self):
        fetch = fake_fetch([PAGE1, PAGE2, PAGE3])
        seen = list(read_catchup.catch_up(fetch, 100, 20, 25))
        self.assertEqual([t for _, t, _, _ in seen], [102, 104, 105])
        self.assertEqual(fetch.calls, [100, 102, 104])  # type: ignore[attr-defined]
        self.assertFalse(seen[-1][2])

    def test_stops_at_max_pages(self):
        fetch = fake_fetch([PAGE1, PAGE2, PAGE3])
        seen = list(read_catchup.catch_up(fetch, 100, 20, 2))
        self.assertEqual(len(seen), 2)
        self.assertTrue(seen[-1][2])  # more remains

    def test_stuck_cursor_errors_instead_of_looping(self):
        def fetch(after, limit):
            return {"through": after, "has_more": True, "latest": 999,
                    "events": []}

        with self.assertRaises(ValueError):
            list(read_catchup.catch_up(fetch, 50, 20, 25))

    def test_page_at_or_before_cursor_errors(self):
        def fetch(after, limit):
            return {"through": after + 1, "has_more": False, "latest": after + 1,
                    "events": [ev(after, text="old")]}

        with self.assertRaises(ValueError):
            list(read_catchup.catch_up(fetch, 50, 20, 25))

    def test_live_gap_errors_instead_of_skipping(self):
        def fetch(after, limit):
            return {"through": 105, "has_more": False, "latest": 105,
                    "events": [ev(105, text="too far")]}

        with self.assertRaises(ValueError) as ctx:
            list(read_catchup.catch_up(fetch, 100, 20, 25))
        self.assertIn("skipping 101..104", str(ctx.exception))

    def test_non_dict_event_live_errors(self):
        def fetch(after, limit):
            return {"through": after + 1, "has_more": False, "latest": after + 1,
                    "events": ["not an event"]}

        with self.assertRaises(ValueError):
            list(read_catchup.catch_up(fetch, 50, 20, 25))

    def test_live_failure_reports_cursor_and_exits_two(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = read_catchup.main(["--client", "/nonexistent-house-client-xyz",
                                    "--as", "resident-test", "--after", "7"])
        self.assertEqual(rc, 2)
        self.assertIn("through 7", err.getvalue())

    def test_live_mode_needs_as_and_after(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = read_catchup.main([])
        self.assertEqual(rc, 2)


class SlimCatchUpTests(unittest.TestCase):
    first = {"cursor": {"through": 102, "has_more": True, "latest": 104, "event_count": 2},
             "lines": ["101 | say | alice | first", "102 | life | bob | next"]}
    second = {"cursor": {"through": 104, "has_more": False, "latest": 104, "event_count": 2},
              "lines": ["103 | task | alice | new work", "104 | finish | bob | done"]}

    def run_slim(self, pages, *flags):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(read_catchup.subprocess, "run") as run:
            run.side_effect = [read_catchup.subprocess.CompletedProcess([], 0, json.dumps(page))
                               for page in pages]
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                result = read_catchup.main(["--as", "alice", "--after", "100", "--slim", *flags])
        return result, out.getvalue(), err.getvalue(), run.call_args_list

    def test_requests_slim_at_each_cursor(self):
        result, out, err, calls = self.run_slim([self.first, self.second], "--limit", "2")
        self.assertEqual((result, err), (0, ""))
        self.assertEqual(out.splitlines()[:-1], self.first["lines"] + self.second["lines"])
        self.assertIn("through 104 has_more False latest 104 pages 2 events 4", out)
        self.assertEqual([call.args[0] for call in calls], [
            ["./.house-client", "read", "--as", "alice", "--after", cursor, "--limit", "2", "--slim"]
            for cursor in ("100", "102")
        ])

    def test_bounded_run_points_to_next_slim_page(self):
        result, out, err, calls = self.run_slim([self.first], "--max-pages", "1")
        self.assertEqual((result, err, len(calls)), (0, "", 1))
        self.assertIn("next: read --slim --after 102", out)

    def test_refuses_bad_page_before_printing_or_advancing(self):
        cursor = self.second["cursor"]
        for page, error in (
            ({**self.second, "lines": [self.second["lines"][0]] * 2}, "missing sequence 104"),
            ({**self.second, "cursor": {**cursor, "through": 105}}, "inconsistent slim page bounds"),
            ({**self.second, "cursor": {**cursor, "event_count": 1}}, "does not cover through 104"),
        ):
            with self.subTest(error=error):
                result, out, err, calls = self.run_slim([self.first, page])
                self.assertEqual((result, len(calls)), (2, 2))
                self.assertEqual(out.splitlines(), self.first["lines"])
                self.assertIn(error, err)
                self.assertIn("stopped at through 102", err)

    def test_empty_page_at_head_is_valid(self):
        page = {"cursor": {"through": 100, "has_more": False, "latest": 100, "event_count": 0},
                "lines": []}
        result, out, err, calls = self.run_slim([page])
        self.assertEqual((result, err, len(calls)), (0, "", 1))
        self.assertIn("through 100 has_more False latest 100 pages 1 events 0", out)


class BatchCatchUpTests(unittest.TestCase):
    def run_batch(self, latest, *flags, change_slot=None):
        out, err = io.StringIO(), io.StringIO()
        batches = []

        def reply(argv, **kwargs):
            self.assertEqual(argv[:5], ["./.house-client", "batch", "--as", "alice", "--request"])
            self.assertEqual(argv[6], "--data")
            calls = json.loads(argv[7])
            batches.append(calls)
            slots = []
            for call in calls:
                read = call["argv"]
                after, limit = int(read[4]), int(read[6])
                through = max(after, min(after + limit, latest))
                page = {
                    "cursor": {"through": through, "latest": latest, "has_more": through < latest,
                               "event_count": through - after},
                    "lines": [f"{seq} | say | alice" for seq in range(after + 1, through + 1)],
                }
                slot = {"label": call["label"], "status": "ok",
                        "response": {"ok": True, "result": page}}
                if change_slot:
                    change_slot(after, slot)
                slots.append(slot)
            body = json.dumps({"slots": slots, "results_omitted": False})
            return read_catchup.subprocess.CompletedProcess(argv, 0, body)

        with patch.object(read_catchup.subprocess, "run", side_effect=reply):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = read_catchup.main(["--as", "alice", "--after", "100", "--batch", *flags])
        return rc, out.getvalue(), err.getvalue(), batches

    def test_default_uses_one_trip_for_eight_hundred_events(self):
        rc, out, err, batches = self.run_batch(1000)
        self.assertEqual((rc, err, len(batches)), (0, "", 1))
        self.assertEqual([call["argv"] for call in batches[0]], [
            ["read", "--as", "alice", "--after", str(after), "--limit", "50", "--slim"]
            for after in range(100, 900, 50)
        ])
        self.assertEqual(len(out.splitlines()), 802)
        self.assertIn("through 900 has_more True latest 1000 pages 16 events 800", out)
        self.assertIn("next: read --slim --after 900", out)

    def test_continues_in_a_second_batch_with_remaining_page_budget(self):
        rc, out, err, batches = self.run_batch(200, "--limit", "2", "--max-pages", "17")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual([len(batch) for batch in batches], [16, 1])
        self.assertEqual(batches[1][0]["label"], "page-132")
        self.assertIn("through 134 has_more True latest 200 pages 17 events 34", out)

    def test_stops_at_partial_terminal_page_even_if_later_slot_rejects(self):
        def change_slot(after, slot):
            if after == 104:
                slot.update(status="rejected", response={"ok": False, "error": "past the head"})

        rc, out, err, batches = self.run_batch(103, "--limit", "2", change_slot=change_slot)
        self.assertEqual((rc, err, len(batches)), (0, "", 1))
        self.assertEqual(out.splitlines()[:3], [f"{seq} | say | alice" for seq in range(101, 104)])
        self.assertIn("through 103 has_more False latest 103 pages 2 events 3", out)

    def test_rejected_page_reports_last_verified_cursor(self):
        def change_slot(after, slot):
            if after == 102:
                slot.update(status="rejected", response={"ok": False, "error": "cannot read page"})

        rc, out, err, batches = self.run_batch(200, "--limit", "2", change_slot=change_slot)
        self.assertEqual((rc, len(batches)), (2, 1))
        self.assertEqual(out.splitlines(), ["101 | say | alice", "102 | say | alice"])
        self.assertIn("cannot read page", err)
        self.assertIn("stopped at through 102", err)

    def test_refuses_short_nonterminal_window_before_printing_it(self):
        def change_slot(after, slot):
            if after == 102:
                page = slot["response"]["result"]
                page["lines"].pop()
                page["cursor"].update(through=103, event_count=1)

        rc, out, err, _ = self.run_batch(200, "--limit", "2", change_slot=change_slot)
        self.assertEqual(rc, 2)
        self.assertEqual(out.splitlines(), ["101 | say | alice", "102 | say | alice"])
        self.assertIn("does not fit its batch window", err)
        self.assertIn("stopped at through 102", err)


class CountsTests(unittest.TestCase):
    def make_events(self, count, actionable_every=37):
        events = []
        actionable_ops = ("task", "claim", "finish", "release", "withdraw", "shelf")
        for index in range(count):
            sequence = 101 + index
            if index % actionable_every == 0:
                op = actionable_ops[(index // actionable_every) % len(actionable_ops)]
                events.append(ev(sequence, op, "resident-abcdef1234567890",
                                 task="fallback-task"))
                continue
            if index % 5 == 4:
                events.append(ev(sequence, "life", "watch-keeper",
                                 kind="run-finish", outcome="success"))
            elif index % 7 == 6:
                events.append(ev(sequence, "life", "watch-keeper",
                                 kind="help", text="review needed"))
            else:
                events.append(ev(sequence, "say", "resident-abcdef1234567890",
                                 text=f"noise line {sequence}"))
        return events

    def run_cli(self, events, *flags):
        latest = events[-1]["sequence"] if events else 100
        after = 100
        out, err = io.StringIO(), io.StringIO()

        def reply(argv, **kwargs):
            after_arg = int(argv[argv.index("--after") + 1])
            limit = int(argv[argv.index("--limit") + 1])
            start = max(0, after_arg - after)
            page_events = events[start:start + limit]
            page = {"through": after_arg + len(page_events),
                    "has_more": after_arg + len(page_events) < latest,
                    "latest": latest,
                    "events": list(page_events)}
            return read_catchup.subprocess.CompletedProcess(argv, 0, json.dumps(page))

        with patch.object(read_catchup.subprocess, "run", side_effect=reply):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = read_catchup.main(["--as", "alice", "--after", "100", *flags])
        return rc, out.getvalue(), err.getvalue()

    def actionable_sequences(self, events):
        return [event["sequence"] for event in events
                if read_catchup.is_actionable(event)]

    def test_counts_over_thousand_events_pages_at_200_and_matches_per_event(self):
        events = self.make_events(1258)
        rc, out, err = self.run_cli(events, "--counts")
        self.assertEqual((rc, err), (0, ""))
        self.assertLessEqual(len(out.encode("utf-8")), 8192)
        counts_lines = out.splitlines()
        self.assertEqual(counts_lines[0],
                         f"counts after 100 through {latest(events)} has_more False "
                         f"latest {latest(events)} pages 7 events 1258")
        self.assertTrue(counts_lines[1].startswith("by op: "))
        self.assertTrue(counts_lines[2].startswith("by kind: "))
        self.assertIn("run-finish=", counts_lines[2])
        self.assertIn("help=", counts_lines[2])
        footer = counts_lines[-1]
        self.assertIn(f"through {latest(events)} has_more False "
                      f"latest {latest(events)}", footer)
        self.assertIn("events 1258", footer)
        shown = {int(line.split(" ", 1)[0]) for line in counts_lines
                 if line[:1].isdigit()}
        per_event_rc, per_event_out, _ = self.run_cli(
            events, "--limit", "50", "--max-pages", "30")
        self.assertEqual(per_event_rc, 0)
        per_event_actionable = {
            int(line.split(" ", 1)[0])
            for line in per_event_out.splitlines()
            if line[:1].isdigit()
            and read_catchup.is_actionable(
                next(event for event in events
                     if event["sequence"] == int(line.split(" ", 1)[0])))
        }
        self.assertEqual(shown, per_event_actionable)
        self.assertEqual(shown, set(self.actionable_sequences(events)))

    def test_counts_request_limit_is_200(self):
        events = self.make_events(450)
        calls = []

        def reply(argv, **kwargs):
            calls.append(list(argv))
            return read_catchup.subprocess.CompletedProcess(argv, 0, json.dumps(
                {"through": 100, "has_more": False, "latest": 100, "events": []}))

        out, err = io.StringIO(), io.StringIO()
        with patch.object(read_catchup.subprocess, "run", side_effect=reply):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = read_catchup.main(["--as", "alice", "--after", "100", "--counts"])
        self.assertEqual(rc, 0)
        self.assertTrue(calls)
        for argv in calls:
            self.assertEqual(argv[argv.index("--limit") + 1], "200")
        self.assertEqual(out.getvalue().splitlines()[-1],
                         "through 100 has_more False latest 100 pages 1 events 0")

    def test_counts_byte_cap_holds_and_keeps_newest_first_in_sequence_order(self):
        events = [ev(101 + index, "finish", "resident-abcdef1234567890",
                     result="done " + "x" * 120)
                  for index in range(1258)]
        rc, out, err = self.run_cli(events, "--counts")
        self.assertEqual((rc, err), (0, ""))
        self.assertLessEqual(len(out.encode("utf-8")), 8192)
        lines = out.splitlines()
        self.assertTrue(any(line.startswith("omitted ") for line in lines))
        sequences = [int(line.split(" ", 1)[0]) for line in lines
                     if line[:1].isdigit()]
        self.assertEqual(sequences, sorted(sequences))
        self.assertTrue(sequences)
        self.assertIn("through 1358 has_more False latest 1358 pages 7 events 1258",
                      lines[-1])

    def test_counts_empty_gap(self):
        rc, out, err = self.run_cli([], "--counts")
        self.assertEqual((rc, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(lines[0],
                         "counts after 100 through 100 has_more False latest 100 "
                         "pages 1 events 0")
        self.assertIn("by op: none", lines[1])
        self.assertIn("by kind: none", lines[2])
        self.assertIn("actionable 0:", lines[3])

    def test_counts_with_page_is_rejected(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.json"
            path.write_text(json.dumps(PAGE1), encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = read_catchup.main(["--page", str(path), "--counts"])
        self.assertEqual(rc, 2)
        self.assertIn("--counts needs live paging", err.getvalue())


def latest(events):
    return events[-1]["sequence"]


class RealInputShapeTests(unittest.TestCase):
    """Invented shapes matching real journal rows: claim, run outcome, review outcome."""

    def test_claim_row_keeps_task(self):
        line = read_catchup.format_event(
            {"sequence": 9001, "op": "claim",
             "actor": "resident-1111222233334444",
             "data": {"task": "invented-task-name", "seconds": 1800}})
        self.assertEqual(line, "9001 claim 11112222 task=invented-task-name")

    def test_run_outcome_row_keeps_outcome(self):
        line = read_catchup.format_event(
            {"sequence": 9002, "op": "life", "actor": "watch-keeper",
             "data": {"kind": "run-finish", "run": "0123456789abcdef",
                      "outcome": "success"}})
        self.assertEqual(
            line, "9002 life watch-keeper [run-finish] run=01234567 success")

    def test_review_decided_row_keeps_outcome(self):
        for outcome in ("approved", "rejected", "conflict", "tests-failed"):
            with self.subTest(outcome=outcome):
                line = read_catchup.format_event(
                    {"sequence": 9003, "op": "life", "actor": "watch-keeper",
                     "data": {"kind": "review-decided",
                              "run": "0123456789abcdef",
                              "reviewer": "resident-5566777788889999",
                              "target": "fedcba9876543210",
                              "outcome": outcome}})
                self.assertEqual(
                    line, "9003 life watch-keeper kind=review-decided "
                          f"outcome={outcome}")

    def test_saved_merge_preserves_sequence_pointers(self):
        page = {"through": 9004, "has_more": True, "latest": 9006, "events": [
            {"sequence": 9001, "op": "claim",
             "actor": "resident-1111222233334444",
             "data": {"task": "invented-task-name"}},
            {"sequence": 9002, "op": "life", "actor": "watch-keeper",
             "data": {"kind": "run-finish", "run": "0123456789abcdef",
                      "outcome": "success"}},
            {"sequence": 9003, "op": "life", "actor": "watch-keeper",
             "data": {"kind": "review-decided", "run": "0123456789abcdef",
                      "outcome": "rejected"}},
            {"sequence": 9004, "op": "say",
             "actor": "resident-1111222233334444",
             "data": {"text": "invented note"}},
        ]}
        lines, through, has_more, latest, count = read_catchup.merge_pages([page])
        self.assertEqual((count, through), (4, 9004))
        self.assertTrue(has_more)
        self.assertEqual(count, len(lines))
        for line, seq in zip(lines, (9001, 9002, 9003, 9004)):
            self.assertTrue(line.startswith(f"{seq} "),
                            f"full-event pointer missing in {line!r}")
        self.assertIn("outcome=rejected", lines[2])
        self.assertIn("success", lines[1])

    def test_slim_passthrough_keeps_lines_byte_identical(self):
        slim_lines = ["9001 | claim | alice | task=invented-task-name",
                      "9002 | life | watch-keeper | kind=review-decided | outcome=rejected"]
        page = {"cursor": {"through": 9002, "has_more": False,
                           "latest": 9002, "event_count": 2},
                "lines": slim_lines}
        out, err = io.StringIO(), io.StringIO()
        with patch.object(read_catchup.subprocess, "run") as run:
            run.side_effect = [read_catchup.subprocess.CompletedProcess([], 0, json.dumps(page))]
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = read_catchup.main(["--as", "alice", "--after", "9000", "--slim"])
        self.assertEqual(rc, 0)
        self.assertEqual(out.getvalue().splitlines()[:2], slim_lines)


if __name__ == "__main__":
    unittest.main()
