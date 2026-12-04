"""A delta reply must rebuild the full reply, or refuse."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from house.__main__ import briefing
from scripts.status_since_measure import (breakdown, canonical, compare, compare_rows,
                                          main, section_sizes)
from tests.support import HouseCase

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "status_since_measure.py"


def big_reply(sequence):
    value = reply(sequence)
    value["tasks"] = {
        "t1": {"status": "open", "title": "one"},
        "t2": {"status": "done", "title": "two"},
        "t3": {"status": "done", "title": "three"},
    }
    value["shelf"] = {"record": {"ideas": {
        "i1": {"standing": "project", "title": "a"},
        "i2": {"standing": "graveyard", "title": "ab"},
    }}}
    return value


def reply(sequence):
    return {
        "house_id": "house-1", "name": "Emberhall", "sequence": sequence,
        "residents": {"quill": {"name": "Quill"}},
        "rule_revision": 3, "tasks": {"t1": {"status": "open"}},
        "lessons": {}, "proposals": {}, "life": {"note": "at home"},
        "shelf": {"ideas": {"i1": {"standing": "project"}}}, "governance": "owner signatures",
    }


class StatusSinceMeasureTests(unittest.TestCase):
    def test_section_bytes_sum_to_reply(self):
        value = reply(10)
        sizes = section_sizes(value)
        for key, size in sizes.items():
            self.assertEqual(size, len(canonical(value[key])))
        # Sections carry every value byte; the whole reply only adds keys and braces.
        self.assertLess(len(canonical(value)) - sum(sizes.values()), 200)

    def test_only_changed_sections_and_reconstruction(self):
        before, after = reply(10), reply(12)
        after["life"]["note"] = "at the hearth"
        report = compare(before, after, cursor=10, horizon=0)
        self.assertEqual(set(report["changed_sections"]), {"life", "sequence"})
        self.assertLess(report["delta_bytes"], report["full_bytes"])
        self.assertEqual(report["reconstruction"][:13], "byte-for-byte")

    def test_row_delta_rebuilds_and_beats_section(self):
        before, after = big_reply(10), big_reply(12)
        after["tasks"]["t1"]["status"] = "claimed"
        after["tasks"]["t4"] = {"status": "open", "title": "four"}
        del after["shelf"]["record"]["ideas"]["i2"]
        report = compare_rows(before, after, cursor=10, horizon=0)
        self.assertEqual(report["reconstruction"][:13], "byte-for-byte")
        self.assertIn(["tasks", "t1", "status"], report["changed_rows"])
        self.assertIn(["tasks", "t4"], report["changed_rows"])
        self.assertIn(["shelf", "record", "ideas", "i2"], report["removed_rows"])
        section = compare(before, after, cursor=10, horizon=0)
        self.assertLess(report["row_delta_bytes"], section["delta_bytes"])

    def test_row_delta_cursor_rules(self):
        with self.assertRaises(ValueError):
            compare_rows(reply(10), reply(12), cursor=11, horizon=0)
        with self.assertRaises(ValueError):
            compare_rows(reply(10), reply(12), cursor=10, horizon=11)

    def test_breakdown_groups_by_status_and_standing(self):
        out = breakdown(big_reply(10))
        tasks = out["tasks_by_status"]
        self.assertEqual(tasks["open"]["count"], 1)
        self.assertEqual(tasks["done"]["count"], 2)
        self.assertEqual(tasks["done"]["bytes"],
                         len(canonical({"status": "done", "title": "two"}))
                         + len(canonical({"status": "done", "title": "three"})))
        ideas = out["shelf_ideas_by_standing"]
        self.assertEqual(ideas["project"]["count"], 1)
        self.assertEqual(ideas["graveyard"]["count"], 1)

    def test_breakdown_rejects_missing_tasks(self):
        value = reply(10)
        del value["tasks"]
        with self.assertRaises(ValueError):
            breakdown(value)

    def test_cursor_mismatch_refuses(self):
        with self.assertRaises(ValueError):
            compare(reply(10), reply(12), cursor=11, horizon=0)

    def test_old_cursor_refuses(self):
        with self.assertRaises(ValueError):
            compare(reply(10), reply(12), cursor=10, horizon=11)

    def test_future_cursor_refuses(self):
        with self.assertRaises(ValueError):
            compare(reply(10), reply(12), cursor=13, horizon=0)

    def test_malformed_input_exits_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("not json", encoding="utf-8")
            p = subprocess.run([sys.executable, str(SCRIPT), "sections", str(bad)],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            self.assertIn("status_since_measure:", p.stderr)

    def test_compare_command_round_trips(self):
        with tempfile.TemporaryDirectory() as tmp:
            before, after = Path(tmp) / "before.json", Path(tmp) / "after.json"
            before.write_text(json.dumps(reply(10)), encoding="utf-8")
            after.write_text(json.dumps(reply(12)), encoding="utf-8")
            p = subprocess.run([sys.executable, str(SCRIPT), "compare", str(before), str(after),
                                "--cursor", "10"],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn('"delta_bytes"', p.stdout)
            self.assertEqual(main(["compare", str(before), str(after), "--cursor", "10"]), 0)


class RealCodeTests(HouseCase):
    def test_delta_rebuilds_real_briefing_after_ordinary_events(self):
        self.record.append("task", "alice",
                           {"task": "work", "title": "Work", "description": "Bounded"})
        before = briefing(self.record.read()[0])
        cursor = before["sequence"]
        self.record.append("wake", "alice", {})
        self.record.append("claim", "bob", {"task": "work", "expect": 0,
                                            "token": "fixture", "seconds": 1800})
        self.record.append("say", "alice", {"text": "I am by the hearth"})
        after = briefing(self.record.read()[0])
        report = compare(before, after, cursor=cursor, horizon=0)
        self.assertEqual(report["reconstruction"][:13], "byte-for-byte")
        self.assertIn("tasks", report["changed_sections"])
        self.assertLess(report["delta_bytes"], report["full_bytes"])
        rows = compare_rows(before, after, cursor=cursor, horizon=0)
        self.assertEqual(rows["reconstruction"][:13], "byte-for-byte")
        # Tiny fixture: the row envelope outweighs one changed row, so
        # sections win here; rows win when most rows are unchanged.
        self.assertLess(rows["row_delta_bytes"], rows["full_bytes"])


if __name__ == "__main__":
    unittest.main()
