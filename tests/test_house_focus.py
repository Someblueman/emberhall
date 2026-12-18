"""Combined house-focus read: house projects, tasks, shelf and covered state."""
import copy
import json
import shlex
import unittest
from unittest.mock import patch

from house import life
from house.__main__ import parser, run
from house.house_focus import house_focus
from house.home_work import contribution, git, room
from house.small_status import small_status
from house.source_delivery import PREREQUISITE_WAIT
from tests.support import HouseCase
from tests.test_project_work import start_data
from tests.test_small_status import fixture as small_fixture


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
    def test_wake_summary_matches_separate_verified_reads(self):
        self.record.append("task", "alice", {
            "task": "house-work", "title": "House work",
            "description": "Own one source file.", "ready": True,
        })
        self.record.append("life", "bob", {
            "kind": "help", "request": "help-with-work",
            "reason": "Please review this work.", "task": "house-work",
        })
        ready = self.cli("status", "--now", "ready", "--counts", "--as", "alice")
        inbox = self.cli("status", "--help-inbox", "--limit", "5", "--as", "alice")
        queue = self.cli("status", "--queue", "--as", "alice")
        summary = self.cli("status", "--house-focus", "--wake-summary", "--as", "alice")

        self.assertEqual(summary["counts"]["ready"], ready["counts"]["ready"])
        self.assertEqual(summary["help_inbox_total"], inbox["page"]["total"])
        self.assertEqual([item["id"] for item in summary["help_inbox"]],
                         [item["id"] for item in inbox["items"]])
        self.assertEqual(summary["queue"], {
            kind: {"available": info["available"], "total": info["total"]}
            for kind, info in queue["categories"].items()
        })
        self.assertEqual(summary["journal_head"], queue["source"]["journal_head"])
        self.assertEqual(summary["journal_head"], inbox["source"]["journal_head"])
        self.assertEqual(summary["sequence"], ready["sequence"])
        def size(value):
            return len(json.dumps(value, indent=2).encode()) + 1

        self.assertLessEqual(size(summary), 8192)
        self.assertLess(size(summary), sum(map(size, (ready, inbox, queue))))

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


class SlimHouseFocusTests(unittest.TestCase):
    def _long_state(self):
        # Live-like proportions: three house projects with long display text.
        state = _state()
        long_text = "A long passage that carries the bytes a resident re-reads on every later step " * 12
        state["shelf"]["projects"]["house-proj"]["milestone"] = long_text
        for extra in ("p2", "p3"):
            state["shelf"]["projects"][extra] = {"idea": "h-idea", "status": "active",
                                                 "slot": "house", "milestone": long_text,
                                                 "stage": 0, "deadline": 1797600000.0}
        for pid in ("house-proj", "p2", "p3"):
            for index in range(2):
                state["tasks"][f"open-{pid}-{index}"] = {
                    "title": "Open " + long_text, "status": "open", "generation": 0,
                    "owner": None, "project": pid, "ready": True, "description": long_text}
            for index in range(4):
                state["tasks"][f"done-{pid}-{index}"] = {
                    "title": "Done " + long_text, "status": "done", "finished_at": 20 + index,
                    "project": pid, "result": long_text}
        for index in range(5):
            state["life"]["requests"][f"help-long{index}"] = {
                "status": "pending", "resident": "bob", "at": 1797270000.0 - index,
                "reason": "Please review the stopped contribution " + long_text,
                "task": "open-house-proj-0",
            }
        return state

    def test_slim_keeps_pick_and_shrinks(self):
        state = self._long_state()
        before = copy.deepcopy(state)
        full = house_focus(state, "head", "alice", at=1797270000.0)
        slim = house_focus(state, "head", "alice", at=1797270000.0, slim=True)
        full_bytes = len(json.dumps(full, indent=2).encode())
        slim_bytes = len(json.dumps(slim, indent=2).encode())
        self.assertLessEqual(slim_bytes * 5, full_bytes * 3)
        self.assertEqual([row["id"] for row in slim["projects"]], [row["id"] for row in full["projects"]])
        for srow, frow in zip(slim["projects"], full["projects"]):
            self.assertEqual([t["task"] for t in srow["tasks"]["open"]],
                             [t["task"] for t in frow["tasks"]["open"]])
            self.assertEqual(srow["tasks"]["open"][0]["generation"], frow["tasks"]["open"][0]["generation"])
            self.assertEqual(srow["tasks"]["finished"][0]["task"], frow["tasks"]["finished"][0]["task"])
            self.assertLessEqual(len(srow["tasks"]["finished"]), 1)
        for key in ("availability", "start_blocker", "generation", "shelved", "by_standing", "house_bench"):
            self.assertEqual(slim["shelf"][key], full["shelf"][key])
        self.assertEqual([r["id"] for r in slim["ready"]], [r["id"] for r in full["ready"]])
        self.assertEqual(slim["tasks"]["page"]["total"], full["tasks"]["page"]["total"])
        self.assertEqual(slim["help_inbox"]["page"]["total"], full["help_inbox"]["page"]["total"])
        self.assertEqual([i["id"] for i in slim["help_inbox"]["items"]],
                         [i["id"] for i in full["help_inbox"]["items"]])
        self.assertEqual(state, before)

    def test_slim_drops_only_display_hints(self):
        state = _state()
        state["life"]["requests"]["help-1"] = {"status": "pending", "resident": "bob",
                                                "at": 1797269900.0, "reason": "Please review this work",
                                                "task": "open-1"}
        full = house_focus(state, "head", "alice", at=1797270000.0)
        slim = house_focus(state, "head", "alice", at=1797270000.0, slim=True)
        for section in ("ready", "checks", "help", "choices"):
            for row in slim[section]:
                self.assertNotIn("next", row)
            for row in full[section]:
                if "next" in row:
                    self.assertIn("next", row)
        slim_item = slim["help_inbox"]["items"][0]
        full_item = full["help_inbox"]["items"][0]
        self.assertNotIn("at", slim_item)
        self.assertIn("at", full_item)
        self.assertEqual(slim_item["status"], full_item["status"])
        self.assertEqual(len(full["projects"][0]["tasks"]["finished"]), 2)
        self.assertEqual(len(slim["projects"][0]["tasks"]["finished"]), 1)
        self.assertEqual(slim["projects"][0]["tasks"]["finished"][0]["task"], "done-1")


class SlimHouseFocusCLITests(HouseCase):
    def test_cli_slim_returns_short_view_without_mutation(self):
        self.record.append("task", "alice",
                           {"task": "house-work", "title": "House work",
                            "description": "Own house/example.py."})
        state, events, head = self.record.read()
        full = self.cli("status", "--house-focus", "--as", "alice")
        slim = self.cli("status", "--house-focus", "--slim", "--as", "alice")
        json.dumps(slim)
        self.assertEqual(slim["resident"], "alice")
        self.assertEqual([row["id"] for row in slim["projects"]],
                         [row["id"] for row in full["projects"]])
        self.assertNotIn("next", slim["tasks"])
        self.assertIn("next", full["tasks"])
        self.assertEqual(self.record.read(), (state, events, head))

    def test_cli_rejects_raw_with_house_focus(self):
        args = parser().parse_args(["status", "--house-focus", "--raw", "--as", "alice"])
        with self.assertRaises(ValueError):
            run(args, record=self.record)


class CountsModeTests(unittest.TestCase):
    def test_small_now_counts_match_full_totals_without_rows(self):
        state = small_fixture()
        full = small_status(state, "head", "bob", at=20)
        counts = small_status(state, "head", "bob", at=20, counts=True)
        totals = {name: len(full["sections"][name]["rows"]) + full["sections"][name]["remaining"]
                  for name in ("ready", "checks", "choices", "help")}
        self.assertEqual(totals, counts["counts"])
        self.assertNotIn("sections", counts)
        self.assertNotIn("rows", json.dumps(counts))
        self.assertLess(len(json.dumps(counts, indent=2).encode()),
                        len(json.dumps(full, indent=2).encode()) // 4)
        section = small_status(state, "head", "bob", section="ready", at=20, counts=True)
        self.assertEqual({"ready": totals["ready"]}, section["counts"])

    def test_small_now_counts_reject_offset(self):
        with self.assertRaises(ValueError):
            small_status(small_fixture(), "head", "bob", section="ready",
                         offset=1, at=20, counts=True)

    def test_wake_summary_keeps_assigned_inbox_rows_within_byte_budget(self):
        state = _state()
        for number in range(8):
            state["life"]["requests"][f"request-{number}"] = {
                "status": "assigned", "resident": "bob", "target_resident": "alice",
                "at": 1797269900.0, "reason": "🌊" * 160, "task": "open-1",
            }
        summary = house_focus(state, "head", "alice", at=1797270000.0, wake_summary=True)
        rows = summary["help_inbox"]
        self.assertEqual(summary["help_inbox_total"], 8)
        self.assertGreater(len(rows), 0)
        self.assertLess(len(rows), 5)
        self.assertTrue(all(row["status"] == "assigned" for row in rows))
        self.assertTrue(summary["help_inbox_next"].endswith(f"--offset {len(rows)}"))
        self.assertLessEqual(len(json.dumps(summary, indent=2).encode()) + 1, 8192)

    def test_wake_summary_budgets_continuation_for_long_unicode_caller(self):
        from house.helper_inbox import help_page

        state = _state()
        resident = "🌊" * 100
        state["residents"][resident] = state["residents"].pop("alice")
        at = 1797270000.0
        head = "a" * 40
        for number in range(8):
            state["life"]["requests"][f"request-{number}"] = {
                "status": "pending", "resident": resident,
                "at": at - 100, "reason": "🌊" * 22, "task": "open-1",
            }
        with patch("house.small_status._gates", side_effect=AssertionError("renders gates")):
            summary = house_focus(state, head, resident, at=at, wake_summary=True)
        encoded = json.dumps(summary, indent=2).encode() + b"\n"
        self.assertLessEqual(len(encoded), 8192)
        self.assertEqual(summary["help_inbox_total"], 8)
        rows = summary["help_inbox"]
        self.assertGreater(len(rows), 0)
        command = shlex.split(summary["help_inbox_next"])
        self.assertEqual(command, ["status", "--help-inbox", "--as", resident,
                                   "--offset", str(len(rows))])
        tail = help_page(state, head, limit=10, offset=int(command[-1]), at=at)
        full = help_page(state, head, limit=10, offset=0, at=at)
        self.assertEqual(rows + tail["items"], full["items"])

    def test_house_focus_counts_match_full_totals(self):
        state = _state()
        full = house_focus(state, "head", "alice", at=1797270000.0)
        counts = house_focus(state, "head", "alice", at=1797270000.0, counts=True)
        self.assertEqual({
            "ready": len(full["ready"]) + full["ready_remaining"],
            "checks": len(full["checks"]) + full["checks_remaining"],
            "choices": len(full["choices"]) + full["choices_remaining"],
            "help": len(full["help"]) + full["help_remaining"],
        }, counts["counts"])
        self.assertNotIn("projects", counts)
        self.assertLess(len(json.dumps(counts, indent=2).encode()),
                        len(json.dumps(full, indent=2).encode()) // 10)
        slim = house_focus(state, "head", "alice", at=1797270000.0, slim=True)
        self.assertEqual(counts["counts"],
                         house_focus(state, "head", "alice", at=1797270000.0,
                                     slim=True, counts=True)["counts"])
        self.assertLess(len(json.dumps(counts, indent=2).encode()),
                        len(json.dumps(slim, indent=2).encode()) // 10)


class CountsModeCLITests(HouseCase):
    def test_cli_counts_for_both_views(self):
        now_counts = self.cli("status", "--now", "--counts", "--as", "alice")
        focus_counts = self.cli("status", "--house-focus", "--counts", "--as", "alice")
        now_full = self.cli("status", "--now", "--as", "alice")
        focus_full = self.cli("status", "--house-focus", "--as", "alice")
        for counts, full_view, keys in (
            (now_counts, now_full, ("ready", "checks", "choices", "help")),
            (focus_counts, focus_full, ("ready", "checks", "choices", "help")),
        ):
            self.assertEqual(sorted(keys), sorted(counts["counts"]))
            self.assertNotIn("rows", json.dumps(counts))
            self.assertNotIn("projects", counts)
            self.assertLess(len(json.dumps(counts, indent=2).encode()),
                            len(json.dumps(full_view, indent=2).encode()) // 4)
            for value in counts["counts"].values():
                self.assertIsInstance(value, int)
        ready_counts = self.cli("status", "--now", "ready", "--counts", "--as", "alice")
        self.assertEqual(["ready"], sorted(ready_counts["counts"]))

    def test_cli_counts_rejects_other_modes(self):
        cases = [
            (["status", "--counts", "--as", "alice"], "requires --now or --house-focus"),
            (["status", "--counts", "--tasks", "--as", "alice"], "requires --now or --house-focus"),
            (["status", "--counts", "--raw", "--house-focus", "--as", "alice"], "cannot be combined with --raw"),
            (["status", "--now", "ready", "--counts", "--offset", "1", "--as", "alice"], "takes no --offset"),
        ]
        for argv, message in cases:
            with self.subTest(argv=argv):
                self.assertIn(message, self.cli(*argv, success=False))

    def test_review_clock_without_counts_succeeds(self):
        # Regression guard: boolean --counts default False must not be treated as supplied.
        reply = self.cli("status", "--review-clock", "1", "--as", "alice")
        self.assertIn("total", reply)
        reply = self.cli("status", "--review-clock", "1", "--review-clock-audit", "--as", "alice")
        self.assertIn("total", reply)
