"""Acceptance tests for the steward-waits summary (trouble.json).

Covers the task clause: a task released for a Steward-only reason
appears in the file, and leaves it once the blocker is cleared. Entries
carry what is needed, since when, and which task names the blocker.
"""

import json
import tempfile
import unittest
from pathlib import Path

from scripts.trouble_summary import MARKER, SECTION, build, parse_marker


class TestParseMarker(unittest.TestCase):
    def test_marked_note(self):
        self.assertEqual(
            parse_marker(f"{MARKER} live store access | 88123"),
            ("live store access", "88123"),
        )

    def test_unmarked_note(self):
        self.assertIsNone(parse_marker("Released to pick other work"))
        self.assertIsNone(parse_marker(""))


class TestBuild(unittest.TestCase):
    def test_released_steward_blocked_task_appears(self):
        state = {
            "sections": {"service alarms": [{"id": "x"}]},
            "blocked_tasks": [
                {
                    "id": "m1",
                    "status": "released",
                    "note": f"{MARKER} live store access | 88123",
                }
            ],
            "blocked_projects": [],
        }
        summary = build(state)
        entries = summary[SECTION]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["id"], "m1")
        self.assertEqual(entries[0]["kind"], "task")
        self.assertEqual(entries[0]["needed"], "live store access")
        self.assertEqual(entries[0]["since"], "88123")
        self.assertEqual(entries[0]["task"], "m1")

    def test_unmarked_released_task_stays_out(self):
        state = {
            "blocked_tasks": [
                {"id": "m2", "status": "released", "note": "Released quietly"}
            ],
            "blocked_projects": [],
        }
        self.assertEqual(build(state)[SECTION], [])

    def test_cleared_blocker_leaves(self):
        for status in ("claimed", "finished", "withdrawn", "open-ready"):
            state = {
                "blocked_tasks": [
                    {
                        "id": "m3",
                        "status": status,
                        "note": f"{MARKER} live store access | 88123",
                    }
                ],
                "blocked_projects": [],
            }
            self.assertEqual(build(state)[SECTION], [], status)

    def test_project_need_entry(self):
        state = {
            "blocked_tasks": [],
            "blocked_projects": [
                {
                    "id": "bounded-journal-study",
                    "needed": "mailbox inventory export",
                    "since": 123047,
                    "need_id": "bounded-journal-producer-mailbox-inventory",
                }
            ],
        }
        entry = build(state)[SECTION][0]
        self.assertEqual(entry["kind"], "project")
        self.assertEqual(entry["need_id"], "bounded-journal-producer-mailbox-inventory")
        self.assertEqual(entry["since"], 123047)

    def test_cleared_project_leaves(self):
        state = {
            SECTION: [
                {"id": "p1", "kind": "project", "needed": "x", "since": 1, "task": "p1"}
            ],
            "blocked_tasks": [],
            "blocked_projects": [{"id": "p1", "status": "done"}],
        }
        self.assertEqual(build(state)[SECTION], [])

    def test_rerun_keeps_entries(self):
        once = build(
            {
                "blocked_tasks": [],
                "blocked_projects": [{"id": "p2", "needed": "y", "since": 2}],
            }
        )
        twice = build(once)
        self.assertEqual(twice[SECTION], once[SECTION])

    def test_other_sections_preserved(self):
        state = {
            "sections": {"service alarms": [{"id": "x", "failures": 3}]},
            "blocked_tasks": [],
            "blocked_projects": [],
        }
        self.assertEqual(build(state)["service alarms"], [{"id": "x", "failures": 3}])


class TestFileRoundTrip(unittest.TestCase):
    def test_writes_readable_json(self):
        from scripts.trouble_summary import main

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "trouble.json"
            target.write_text(
                json.dumps(
                    {
                        "sections": {"note": "keep me"},
                        "blocked_tasks": [
                            {
                                "id": "m4",
                                "status": "released",
                                "needed": "disk space",
                                "since": "88001",
                            }
                        ],
                        "blocked_projects": [],
                    }
                )
            )
            self.assertEqual(main(["trouble_summary.py", str(target)]), 0)
            summary = json.loads(target.read_text())
        self.assertEqual(summary["note"], "keep me")
        self.assertEqual(summary[SECTION][0]["id"], "m4")
        self.assertEqual(summary[SECTION][0]["since"], "88001")


if __name__ == "__main__":
    unittest.main()
