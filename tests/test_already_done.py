import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scripts.already_done as already_done  # noqa: E402


EVENTS = [
    {
        "op": "task",
        "sequence": 101049,
        "id": "task-writer",
        "data": {
            "task": "narrow-ledger-separate-writer",
            "title": "Separate the journal writer from the source checkout",
            "plain": "A prepared journal can receive new entries while the "
                     "house keeps using its existing checkout for source files.",
            "description": "Own only house/record.py. Let a caller attach a "
                           "prepared bare writer to a Record while retaining "
                           "the source checkout.",
            "project": "house-choice-20261207-mallow",
        },
    },
    {
        "op": "finish",
        "sequence": 101055,
        "id": "finish-writer",
        "at": 1796635814.404234,
        "data": {
            "task": "narrow-ledger-separate-writer",
            "artifacts": {
                "house/record.py": {"sha256": "a" * 64},
                "tests/test_record_separate_writer.py": {"sha256": "b" * 64},
            },
            "result": "Record can attach a prepared bare writer.",
        },
    },
    {
        "op": "task",
        "sequence": 101050,
        "id": "task-brief",
        "data": {
            "task": "wake-brief-first-time-trial",
            "title": "First-time wake brief trial",
            "plain": "A new resident sees a full, checked account of "
                     "everything that happened while they were away.",
            "description": "Owns only evidence/native-residents/"
                           "wake-brief-first-time-trial.md.",
        },
    },
    {
        "op": "finish",
        "sequence": 101060,
        "id": "finish-brief",
        "at": 1796636000.0,
        "data": {
            "task": "wake-brief-first-time-trial",
            "artifacts": {
                "evidence/native-residents/wake-brief-first-time-trial.md":
                    {"sha256": "c" * 64},
            },
            "result": "Brief verified against the journal.",
        },
    },
    {
        "op": "task",
        "sequence": 101053,
        "id": "task-note",
        "data": {
            "task": "house-note-20261207",
            "title": "Research note for the house round",
            "plain": "A short note records what this research round looked "
                     "at and decided.",
            "description": "Own only research/explorations/note.md.",
        },
    },
]


class AlreadyDoneTests(unittest.TestCase):
    def render(self, description, paths=()):
        query = already_done.words(description)
        lines, matched = already_done.render(
            already_done.events_of([{"events": EVENTS}]), query, list(paths), "YOUR-ID")
        return "\n".join(lines), matched

    def test_words_find_the_matching_finished_task(self):
        page, matched = self.render(
            "attach bare writer to journal while keeping source checkout")
        self.assertTrue(matched)
        self.assertIn("narrow-ledger-separate-writer", page)
        self.assertIn("101055", page)
        self.assertIn("--full 101055", page)
        self.assertIn("house/record.py SHA-256 " + "a" * 64, page)
        self.assertNotIn("wake-brief", page)

    def test_shared_path_and_thin_text_overlap_do_not_match(self):
        page, matched = self.render("record journal", ["house/record.py"])
        self.assertFalse(matched)
        self.assertNotIn("narrow-ledger-separate-writer", page)

    def test_control_query_matches_nothing(self):
        page, matched = self.render(
            "balloon animals paper folding", ["paper/balloons.txt"])
        self.assertFalse(matched)
        self.assertIn("No close match", page)
        self.assertNotIn("narrow-ledger-separate-writer", page)

    def test_unfinished_task_is_never_listed(self):
        page, matched = self.render("research round note house")
        self.assertFalse(matched)
        self.assertNotIn("house-note-20261207", page)

    def test_coverage_line_is_printed(self):
        page, _ = self.render("journal writer checkout")
        self.assertIn("101049–101050, 101053, 101055, 101060 (5 events)", page)
        self.assertIn("Absence is inconclusive", page)

    def test_finish_without_artifact_hash_does_not_count(self):
        finish = EVENTS[1]
        incomplete = {**finish, "data": {**finish["data"], "artifacts": {}}}
        lines, matched = already_done.render(
            [EVENTS[0], incomplete], {"journal", "writer", "checkout"}, [], "YOUR-ID")
        self.assertFalse(matched)
        self.assertIn("No close match", "\n".join(lines))

    def test_overlapping_pages_do_not_inflate_coverage(self):
        events = already_done.events_of([{"events": EVENTS[:2]}, {"events": EVENTS[1:]}])
        self.assertEqual(len(events), len(EVENTS))
        conflicting = {**EVENTS[1], "id": "different-finish"}
        with self.assertRaisesRegex(ValueError, "disagree at sequence 101055"):
            already_done.events_of([{"events": EVENTS}, {"events": [conflicting]}])

    def test_pages_load_and_validate(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "good.json"
            good.write_text(json.dumps(
                {"events": EVENTS, "through": 101060, "latest": 101060}))
            events = already_done.events_of(already_done.load_pages([str(good)]))
            self.assertEqual(events, sorted(EVENTS, key=lambda event: event["sequence"]))
            bad = Path(tmp) / "bad.json"
            bad.write_text(json.dumps({"events": "not-a-list"}))
            with self.assertRaises(ValueError):
                already_done.events_of(
                    already_done.load_pages([str(bad)]))

    def test_fixed_client_failure_is_not_an_empty_search(self):
        args = ["--as", "YOUR-ID", "--after", "101048", "--limit", "20", "journal writer checkout"]
        with patch.object(already_done.subprocess, "run", side_effect=subprocess.TimeoutExpired("read", 1)) as run:
            with patch("sys.stderr"):
                self.assertEqual(already_done.main(args), 3)
        self.assertEqual(run.call_args.args[0][1:],
                         ["read", "--as", "YOUR-ID", "--after", "101048", "--limit", "20", "--raw"])

    def test_live_read_retries_only_a_legacy_argument_rejection(self):
        argv = [str(already_done.ROOM / ".house-client"), "read", "--as", "YOUR-ID",
                "--after", "101048", "--limit", "20"]
        complete = {"events": EVENTS}
        for error in ("house mailbox: invalid resident command arguments",
                      "house mailbox: ValueError: invalid resident command arguments"):
            with self.subTest(error=error):
                rejected = subprocess.CompletedProcess([*argv, "--raw"], 2, "", error + "\n")
                accepted = subprocess.CompletedProcess(argv, 0, json.dumps(complete), "")
                with patch.object(already_done.subprocess, "run", side_effect=[rejected, accepted]) as run:
                    self.assertEqual(already_done.fetch("YOUR-ID", 101048, 20), complete)
                self.assertEqual([call.args[0] for call in run.call_args_list], [[*argv, "--raw"], argv])

        rejected = subprocess.CompletedProcess([*argv, "--raw"], 2, "", "house mailbox: bad cursor")
        with patch.object(already_done.subprocess, "run", return_value=rejected) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                already_done.fetch("YOUR-ID", 101048, 20)
        run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
