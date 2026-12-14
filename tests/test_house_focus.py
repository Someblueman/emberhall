"""Combined house-focus read: house projects, tasks, shelf and covered state."""
import copy
import json
import unittest
from unittest.mock import patch

from house import life
from house.__main__ import parser, run
from house.house_focus import house_focus
from house.home_work import contribution, git, room
from house.source_delivery import PREREQUISITE_WAIT
from tests.support import HouseCase
from tests.test_project_work import start_data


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
                          "owner": "bob", "project": "house-proj", "until": at + 100},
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
        for kind in ("brief", "prerequisite"):
            category = reply["queue"]["categories"][kind]
            self.assertFalse(category["available"])
            self.assertTrue(category["reason"])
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

    def test_combined_view_reports_rows_hidden_by_caps(self):
        state = _state()
        for index in range(30):
            state["tasks"][f"owned-{index:02}"] = {
                "status": "claimed", "owner": "alice", "title": "Owned", "until": 1797270100.0,
            }
            state["shelf"]["choices"][f"choice-{index:02}"] = {
                "status": "open", "candidates": [], "votes": {}, "opened_sequence": index,
            }
            state["life"]["requests"][f"help-{index:02}"] = {
                "status": "pending", "resident": "bob", "at": 1797270000.0, "reason": "Check the work",
            }
        checks = [{"id": f"check-{index:02}", "title": "Idea to check"} for index in range(80)]
        with patch("house.small_status._checks", return_value=checks):
            reply = house_focus(state, "head", "alice", at=1797270000.0)

        queue = reply["queue"]
        self.assertEqual(queue["categories"]["claim"]["total"], 30)
        self.assertEqual(queue["categories"]["claim"]["shown"], 0)
        self.assertEqual(len(queue["items"]), 5)
        self.assertTrue(queue["page"]["has_more"])
        self.assertEqual(queue["next"], "status --queue --as alice --offset 5")
        tasks = reply["tasks"]
        self.assertEqual(tasks["page"]["total"], 33)
        self.assertEqual(tasks["page"]["shown"], 5)
        self.assertFalse(tasks["items"][0]["available"])
        self.assertEqual(tasks["omitted"]["done"], 2)
        self.assertEqual(tasks["next"], "status --tasks --as alice --offset 5")
        inbox = reply["help_inbox"]
        self.assertEqual(inbox["page"]["total"], 30)
        self.assertEqual(inbox["page"]["shown"], 5)
        self.assertEqual(inbox["next"], "status --help-inbox --as alice --offset 5")
        self.assertGreater(reply["choices_remaining"], 0)
        self.assertEqual(len(reply["choices"]) + reply["choices_remaining"], 30)
        self.assertGreater(reply["checks_remaining"], 0)
        self.assertEqual(len(reply["checks"]) + reply["checks_remaining"], len(checks))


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

    def test_cli_and_dedicated_queue_agree_about_pending_source(self):
        self.record.append("arrive", life.CONTROLLER, {"name": "Clock"})
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Fixture",
            "-c", "user.email=fixture@local", "commit", "--allow-empty", "-qm", "Base")
        base = git(self.repo, "rev-parse", "HEAD")
        private = self.record.common / "house-home"
        private.mkdir()
        sources = {}
        self.record.append("task", "alice", {"task": "house-work", "title": "House work",
            "description": "Own one source file.", "ready": True})
        self.record.append("life", "bob", {"kind": "help", "request": "help-with-work",
            "reason": "Another resident can take this task.", "task": "house-work"})

        for name in ("earlier", "later"):
            resident = f"resident-{name}"
            self.record.append("life", life.CONTROLLER, start_data(name, source_head=base))
            self.record.append("arrive", resident, {"name": name})
            if name == "later":
                self.record.append("life", resident, {"kind": "source-prerequisite", "run": name,
                    "prerequisite_run": "earlier", "prerequisite_source": sources["earlier"]})
            checkout = room(self.record, private, name, base)
            (checkout / f"{name}.txt").write_text(f"{name}\n")
            report = contribution(checkout, base, private / name / "contribution.json", journal_artifacts={})
            sources[name] = report["commit"]
            self.record.append("life", life.CONTROLLER, {"kind": "run-finish", "run": name,
                "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})

        def status(option, *extra):
            args = parser().parse_args(["--repo", str(self.repo), "status", option,
                                        "--as", "resident-later", *extra])
            return run(args, record=self.record)

        state, events, head = self.record.read()
        with patch("time.time", return_value=state["at"] + 1):
            combined = status("--house-focus")
            dedicated = status("--queue")
            tasks = status("--tasks")
            inbox = status("--help-inbox")

        self.assertEqual(combined["source"]["journal_head"], head)
        self.assertEqual(combined["source"], {key: dedicated["source"][key] for key in combined["source"]})
        expected_wait = {"kind": "prerequisite", "id": "later", "reason": PREREQUISITE_WAIT,
                         "prerequisite_run": "earlier", "prerequisite_source": sources["earlier"]}
        for queue in (combined["queue"], dedicated):
            self.assertEqual(queue["categories"]["prerequisite"], {"available": True, "total": 1, "shown": 1})
            self.assertIn(expected_wait, queue["items"])
        self.assertEqual(combined["tasks"]["page"]["total"], tasks["page"]["total"])
        self.assertEqual(combined["tasks"]["items"][0]["available"], tasks["tasks"]["house-work"]["available"])
        self.assertEqual(combined["help_inbox"]["items"], inbox["items"])
        self.assertEqual(self.record.read(), (state, events, head))

        for index in range(5):
            name = f"queued-{index}"
            self.record.append("task", "alice", {"task": name, "title": "Queued work",
                "description": "Own one source file."})
            self.record.append("claim", "resident-later", {"task": name, "expect": 0,
                "token": f"fixture-token-{index}", "seconds": 300})
        combined_queue = status("--house-focus")["queue"]
        self.assertEqual(combined_queue["categories"]["prerequisite"],
                         {"available": True, "total": 1, "shown": 0})
        self.assertEqual(combined_queue["next"], "status --queue --as resident-later --offset 5")
        self.assertEqual(status("--queue", "--offset", "5")["items"], [expected_wait])
