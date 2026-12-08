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


if __name__ == "__main__":
    unittest.main()
