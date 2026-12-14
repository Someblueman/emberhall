"""Combined house-focus read: house projects, tasks, shelf and covered state."""
import copy
import json
import unittest

from house.house_focus import house_focus
from tests.support import HouseCase


def _state():
    at = 1797270000.0
    return {
        "house_id": "fixture", "name": "Fixture", "sequence": 10,
        "residents": {"alice": {"cursor": 0, "awake": True}, "bob": {"cursor": 0, "awake": False}},
        "shelf": {
            "ideas": {
                "h-idea": {"status": "shelved", "scale": "house", "title": "House idea",
                           "brief": {"sequence": 1, "author": "alice", "for": "house",
                                     "worth": "useful", "field": "software"}},
                "s-idea": {"status": "shelved", "scale": "small", "title": "Small idea",
                           "brief": {"sequence": 1, "author": "alice"}},
            },
            "projects": {
                "house-proj": {"idea": "h-idea", "status": "active", "slot": "house",
                               "milestone": "Build the thing", "stage": 0, "deadline": at + 86400},
                "small-proj": {"idea": "s-idea", "status": "active", "slot": "small",
                               "milestone": "Other work", "deadline": at + 86400},
            },
            "needs": {"need-1": {"for": "house-proj", "status": "open", "raised_sequence": 1}},
            "choices": {}, "rounds": {}, "generation": 5, "explorer": None,
        },
        "tasks": {
            "open-1": {"title": "Open work", "status": "open", "generation": 0,
                       "owner": None, "project": "house-proj", "ready": True,
                       "description": "Own house/example.py."},
            "claimed-1": {"title": "Claimed work", "status": "claimed", "generation": 2,
                          "owner": "bob", "project": "house-proj"},
            "done-1": {"title": "Done work", "status": "done", "finished_at": 9,
                       "project": "house-proj", "result": "ok"},
            "done-2": {"title": "Older done", "status": "done", "finished_at": 8,
                       "project": "house-proj"},
            "other": {"title": "Other", "status": "open", "generation": 0,
                      "owner": None, "project": "small-proj", "ready": True},
        },
        "life": {"requests": {}, "runs": {}},
        "maintenance": {"migrations": {}},
        "council": {"rules": {}},
    }


class HouseFocusTests(unittest.TestCase):
    def test_combines_house_projects_tasks_shelf_and_covered(self):
        state = _state()
        before = copy.deepcopy(state)
        reply = house_focus(state, "head", "alice", at=1797270000.0)
        self.assertEqual(reply["house_id"], "fixture")
        self.assertEqual(reply["source"]["journal_head"], "head")
        self.assertEqual([row["id"] for row in reply["projects"]], ["house-proj"])
        row = reply["projects"][0]
        self.assertEqual(row["waiting_on_need"], "need-1")
        self.assertEqual([t["task"] for t in row["tasks"]["open"]], ["claimed-1", "open-1"])
        self.assertEqual(row["tasks"]["open"][1]["scope"], "Own house/example.py.")
        self.assertEqual([t["task"] for t in row["tasks"]["finished"]], ["done-1", "done-2"])
        self.assertEqual(row["tasks"]["finished"][0]["read"], {"after": 8, "limit": 1})
        self.assertEqual(reply["shelf"]["generation"], 5)
        self.assertEqual(reply["shelf"]["shelved"], 2)
        self.assertEqual(reply["shelf"]["covered_work_delay"], None)
        self.assertEqual([p["covered_by"] for p in reply["shelf"]["covered_work_projects"]],
                         ["house-proj"])
        self.assertEqual(reply["shelf"]["covered_measures"]["releases"], 0)
        self.assertEqual([r["id"] for r in reply["ready"]], ["open-1", "other"])
        json.dumps(reply)
        self.assertEqual(state, before)

    def test_unknown_resident_rejected(self):
        with self.assertRaisesRegex(ValueError, "known resident"):
            house_focus(_state(), "head", "nobody", at=1797270000.0)

    def test_finished_cap_and_omitted(self):
        state = _state()
        for index in range(5):
            state["tasks"][f"done-x{index}"] = {"title": f"Done {index}", "status": "done",
                                                 "finished_at": 20 + index, "project": "house-proj"}
        reply = house_focus(state, "head", "alice", at=1797270000.0)
        tasks = reply["projects"][0]["tasks"]
        self.assertEqual(len(tasks["finished"]), 3)
        self.assertEqual(tasks["finished"][0]["task"], "done-x4")
        self.assertEqual(tasks["omitted"]["finished"], 4)


class HouseFocusCLITests(HouseCase):
    def test_cli_returns_combined_view(self):
        self.record.append("task", "alice",
                           {"task": "house-work", "title": "House work",
                            "description": "Own house/example.py."})
        reply = self.cli("status", "--house-focus", "--as", "alice")
        self.assertEqual(reply["resident"], "alice")
        self.assertIn("projects", reply)
        self.assertIn("shelf", reply)
        self.assertIn("ready", reply)
        json.dumps(reply)
