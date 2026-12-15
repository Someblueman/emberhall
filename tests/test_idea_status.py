"""Complete idea reads through the CLI and the existing fixed mailbox route."""
import copy
import json
import shlex
import unittest

from house import mailbox
from house.idea_status import idea_status
from tests.support import HouseCase
from tests.test_mailbox import MailboxCase
from tests.test_shelf import idea
from tests import test_who_asked


class IdeaStatusTests(unittest.TestCase):
    def setUp(self):
        self.current = {"author": "bob", "brief": 20, "sequence": 21,
                        "finding": "Opened the complete evidence.", "kind": "codex", "at": 1}
        self.old = self.current | {"brief": 10, "sequence": 11}
        self.entry = {"author": "alice", "status": "shelved", "title": "An idea",
            "sources": ["https://example.org/a", "https://example.org/b"],
            "brief": {"sequence": 20, "author": "alice", "reach": "All readers",
                      "asked": [{"who": "A reader", "where": "https://example.org/a",
                                 "said": "Preserve this exact quote: α\n  indented."}]},
            "seconds": [self.old, self.current],
            "second": {key: value for key, value in self.current.items() if key != "kind"},
            "history": [{"choice": "earlier", "won": False}]}
        self.state = {"house_id": "fixture", "name": "Fixture", "sequence": 30,
                      "residents": {"alice": {}, "bob": {}, "carol": {}},
                      "shelf": {"ideas": {"an-idea": self.entry}}}

    def test_complete_record_exact_evidence_and_current_check(self):
        before = copy.deepcopy(self.state)
        reply = idea_status(self.state, "head", "an-idea", "bob")
        self.assertEqual(reply["idea"], self.entry)
        self.assertEqual(json.loads(json.dumps(reply))["idea"], self.entry)
        self.assertEqual(reply["source"], {"journal_head": "head", "sequence": 30})
        self.assertEqual(reply["brief_revision"], 20)
        self.assertEqual(reply["caller"]["current_checks"], [self.current])
        self.assertEqual(reply["caller"]["earlier_checks"], [self.old])
        self.assertTrue(reply["caller"]["checked_current_brief"])
        self.assertEqual(self.state, before)

    def test_rewrite_makes_prior_checks_stale_and_keeps_their_evidence(self):
        self.entry["brief"] = self.entry["brief"] | {"sequence": 31, "author": "carol"}
        self.entry["brief"]["asked"][0]["said"] = "A revised exact quote."
        self.state["sequence"] = 31
        reply = idea_status(self.state, "changed-head", "an-idea", "bob")
        self.assertEqual(reply["brief_revision"], 31)
        self.assertFalse(reply["caller"]["checked_current_brief"])
        self.assertEqual(reply["caller"]["current_checks"], [])
        self.assertEqual(reply["caller"]["earlier_checks"], [self.old, self.current])
        self.assertEqual(reply["idea"], self.entry)
        author = idea_status(self.state, "changed-head", "an-idea", "carol")["caller"]
        self.assertTrue(author["authored_current_brief"])
        self.assertFalse(author["authored_idea"])

    def test_compact_case_preserves_citations_and_declares_abbreviations(self):
        self.entry["what"] = "灯" * 1000
        self.entry["brief"]["asked"][0]["said"] = "A longer quoted passage. " * 20
        before = copy.deepcopy(self.state)
        raw = idea_status(self.state, "head", "an-idea", "bob")
        compact = idea_status(self.state, "head", "an-idea", "bob", slim=True)

        self.assertEqual(compact["source"], raw["source"])
        self.assertEqual(compact["brief_revision"], raw["brief_revision"])
        self.assertEqual(compact["idea"]["sources"], self.entry["sources"])
        self.assertEqual(compact["idea"]["brief"]["asked"][0]["where"],
                         self.entry["brief"]["asked"][0]["where"])
        self.assertEqual(compact["truncated_fields"], ["idea.what", "idea.brief.asked[0].said"])
        self.assertEqual(compact["idea"]["what"], "灯" * 239 + "…")
        self.assertEqual(compact["checks"], {"total": 2, "current": 1})
        self.assertTrue(compact["caller"]["checked_current_brief"])
        self.assertNotIn("current_checks", compact["caller"])
        self.assertEqual(compact["expand"], "status --as bob --idea an-idea --raw")
        self.assertLess(len(json.dumps(compact, indent=2)), len(json.dumps(raw, indent=2)))
        self.assertEqual(self.state, before)

    def test_compact_brief_shares_one_budget_across_prose_and_quotes(self):
        brief = self.entry["brief"]
        prose_fields = ("benefit", "interest", "reach", "rather", "exists", "first_version", "check")
        brief.update({field: f"{field} 灯 " * 100 for field in prose_fields})
        brief["reach"] = "All readers"
        brief["asked"] = [
            {"who": f"Reader {index}", "where": f"https://example.org/evidence/{index}", "said": "灯" * 550}
            for index in range(8)
        ]
        raw = idea_status(self.state, "head", "an-idea", "bob")
        compact = idea_status(self.state, "head", "an-idea", "bob", slim=True)
        excerpt = compact["idea"]["brief"]

        body_size = sum(len(excerpt[field]) for field in prose_fields)
        body_size += sum(len(entry["said"]) for entry in excerpt["asked"])
        self.assertLessEqual(body_size, 600)
        self.assertGreater(body_size, 580)
        self.assertEqual(excerpt["reach"], brief["reach"])
        self.assertTrue(excerpt["check"].endswith("…"))
        self.assertEqual(
            [(entry["who"], entry["where"]) for entry in excerpt["asked"]],
            [(entry["who"], entry["where"]) for entry in brief["asked"]],
        )
        self.assertTrue(all(entry["said"].endswith("…") for entry in excerpt["asked"]))
        self.assertEqual(compact["checks"], {"total": 2, "current": 1})
        self.assertEqual(idea_status(self.state, "head", "an-idea", "bob"), raw)

    def test_slim_read_lists_bound_project_open_and_finished_tasks(self):
        state = copy.deepcopy(self.state)
        state["shelf"]["projects"] = {
            "proj-a": {"idea": "an-idea", "status": "active"},
            "proj-x": {"idea": "other-idea", "status": "active"},
        }
        state["tasks"] = {
            "task-open": {"title": "Still open.", "status": "open", "generation": 1,
                          "owner": None, "project": "proj-a"},
            "task-claimed": {"title": "Claimed work.", "status": "claimed", "generation": 2,
                             "owner": "bob", "project": "proj-a",
                             "description": "Own house/example.py.\n  Check the existing reader."},
            "task-done-old": {"title": "Finished earlier.", "status": "done",
                              "finished_at": 40, "project": "proj-a"},
            "task-done-new": {"title": "Finished later.", "status": "done",
                              "finished_at": 90, "project": "proj-a",
                              "result": "Tests passed.\n  Independent review pending."},
            "task-other": {"title": "Other project.", "status": "open", "generation": 0,
                           "owner": None, "project": "proj-x"},
            "task-noproject": {"title": "No project.", "status": "open", "generation": 0,
                               "owner": None},
        }
        before = copy.deepcopy(state)
        compact = idea_status(state, "head", "an-idea", "bob", slim=True)
        self.assertEqual(compact["tasks"]["projects"], ["proj-a"])
        self.assertEqual([row["task"] for row in compact["tasks"]["open"]],
                         ["task-claimed", "task-open"])
        self.assertEqual(compact["tasks"]["open"][0],
                         {"task": "task-claimed", "title": "Claimed work.",
                          "project": "proj-a", "status": "claimed", "generation": 2,
                          "owner": "bob", "scope": "Own house/example.py. Check the existing reader."})
        self.assertNotIn("scope", compact["tasks"]["open"][1])
        self.assertEqual([row["task"] for row in compact["tasks"]["finished"]],
                         ["task-done-new", "task-done-old"])
        self.assertEqual(compact["tasks"]["finished"][0]["read"],
                         {"after": 89, "limit": 1})
        self.assertEqual(compact["tasks"]["finished"][0]["result"],
                         "Tests passed. Independent review pending.")
        self.assertNotIn("result", compact["tasks"]["finished"][1])
        self.assertEqual(state, before)
        raw = idea_status(state, "head", "an-idea", "bob")
        self.assertNotIn("tasks", raw)

    def test_slim_read_without_project_lists_no_tasks(self):
        state = copy.deepcopy(self.state)
        state["tasks"] = {"task-open": {"title": "Still open.", "status": "open",
                                        "generation": 0, "owner": None,
                                        "project": "proj-a"}}
        compact = idea_status(state, "head", "an-idea", "bob", slim=True)
        self.assertEqual(compact["tasks"], {"projects": [], "open": [], "finished": [],
                                           "omitted": {"open": 0, "finished": 0}})

    def test_slim_read_caps_task_rows_and_excerpts(self):
        state = copy.deepcopy(self.state)
        state["shelf"]["projects"] = {"proj-a": {"idea": "an-idea", "status": "active"}}
        state["tasks"] = {
            f"finished-{i:02d}": {"title": f"Work {i}.", "status": "done", "result": "R" * 600,
                                  "finished_at": 100 + i, "project": "proj-a"}
            for i in range(15)
        }
        state["tasks"].update({
            f"open-{i:02d}": {"title": f"Open {i}.", "status": "open", "description": "D" * 600,
                              "generation": 0, "owner": None, "project": "proj-a"}
            for i in range(14)
        })
        compact = idea_status(state, "head", "an-idea", "bob", slim=True)
        opened = compact["tasks"]["open"]
        finished = compact["tasks"]["finished"]
        self.assertEqual(compact["tasks"]["omitted"], {"open": 2, "finished": 3})
        self.assertEqual([row["task"] for row in opened], [f"open-{i:02d}" for i in range(12)])
        self.assertEqual([row["finish_sequence"] for row in finished],
                         list(range(114, 102, -1)))
        self.assertEqual(opened[0]["scope"], "D" * 479 + "…")
        self.assertEqual(finished[0]["result"], "R" * 439 + "…")

    def test_older_unbriefed_and_retired_ideas_remain_readable(self):
        del self.entry["seconds"]
        self.assertEqual(idea_status(self.state, "h", "an-idea", "bob")
                         ["caller"]["current_checks"], [self.entry["second"]])
        del self.entry["brief"]
        self.entry["status"] = "graveyard"
        reply = idea_status(self.state, "h", "an-idea", "bob")
        self.assertIsNone(reply["brief_revision"])
        self.assertFalse(reply["caller"]["checked_current_brief"])
        self.assertEqual(reply["idea"], self.entry)
        self.assertEqual(reply["caller"]["earlier_checks"], [self.entry["second"]])
        compact = idea_status(self.state, "h", "an-idea", "bob", slim=True)
        self.assertIsNone(compact["brief_revision"])
        self.assertNotIn("brief", compact["idea"])
        self.assertEqual(compact["checks"], {"total": 1, "current": 0})

    def test_shelf_reducer_rewrite_invalidates_the_recorded_check(self):
        fixture = test_who_asked.WhoAskedTests()
        fixture.setUp()
        fixture.install()
        fixture.publish([test_who_asked.asked_idea(k) for k in ("a", "b")])
        f = fixture.f
        f.send("idea-second", actor="v1", idea="a", verdict="keep", finding=test_who_asked.PART)
        def read():
            return idea_status(f.state | {"house_id": "fixture", "name": "Fixture"},
                               "fixture-head", "a", "v1")
        first = read()
        self.assertTrue(first["caller"]["checked_current_brief"])
        f.send("idea-brief", actor="v2", idea="a", brief=test_who_asked.grounded_brief())
        changed = read()
        self.assertNotEqual(first["brief_revision"], changed["brief_revision"])
        self.assertFalse(changed["caller"]["checked_current_brief"])
        self.assertEqual(changed["caller"]["earlier_checks"], first["caller"]["current_checks"])
        self.assertEqual(changed["idea"], f.state["shelf"]["ideas"]["a"])


def publish(record, actor):
    record.append("life", actor, {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})
    record.append("shelf", actor, {"kind": "explore-start", "round": "round",
                                  "expect": 0, "token": "token", "seconds": 300})
    record.append("shelf", actor, {"kind": "explore-publish", "round": "round",
        "token": "token", "ideas": [idea("alpha") | {"what": "A detailed proposal. " * 70}, idea("beta")]})


class IdeaStatusCLITests(HouseCase):
    def test_cli_exact_record_and_errors_are_read_only(self):
        publish(self.record, "alice")
        before = self.record.read()
        reply = self.cli("status", "--idea", "alpha", "--as", "bob")
        self.assertEqual(reply["idea"], before[0]["shelf"]["ideas"]["alpha"])
        self.assertEqual(reply["source"]["journal_head"], before[2])
        self.assertFalse(reply["caller"]["checked_current_brief"])
        for tail in (("--idea", "missing", "--as", "bob"), ("--idea", "alpha"),
                     ("--idea", "alpha", "--as", "unknown"), ("--as", "bob"),
                     ("--slim",), ("--raw",), ("--tasks", "--raw"),
                     ("--idea", "alpha", "--as", "bob", "--slim", "--raw"),
                     ("--idea", "alpha", "--as", "bob", "--tasks"),
                     ("--idea", "alpha", "--as", "bob", "--limit", "1"),
                     ("--idea", "alpha", "--as", "bob", "--offset", "0")):
            self.cli("status", *tail, success=False)
        self.assertEqual(self.record.read(), before)
        self.assertIn("tasks", self.cli("status"))
        self.assertIn("page", self.cli("status", "--tasks"))
        self.assertIn("page", self.cli("status", "--tasks", "--slim"))


class IdeaStatusMailboxTests(MailboxCase):
    def test_fixed_client_identity_and_snapshot_without_acknowledgement(self):
        self.arrive()
        publish(self.record, "alice")
        before = self.record.read()
        compact = self.call("status", "--idea", "alpha", "--as", self.resident, "--slim")
        reply = self.call(*shlex.split(compact["expand"]))
        self.assertEqual(reply["idea"], before[0]["shelf"]["ideas"]["alpha"])
        self.assertEqual(reply["caller"]["resident"], self.resident)
        self.assertIsNone(compact["brief_revision"])
        self.assertEqual(compact["source"], reply["source"])
        self.assertEqual(compact["idea"]["sources"], reply["idea"]["sources"])
        self.assertEqual(compact["truncated_fields"], ["idea.what"])
        self.assertEqual(compact["caller"]["resident"], self.resident)
        self.assertLess(len(json.dumps(compact, indent=2)), len(json.dumps(reply, indent=2)))
        with self.assertRaisesRegex(ValueError, "another resident"):
            mailbox.parse(["status", "--idea", "alpha", "--as", "bob"],
                          self.repo, self.workspace, self.resident)
        self.collect(self.start("status", "--idea", "missing", "--as", self.resident),
                     success=False)
        self.collect(self.start("status", "--idea", "alpha"), success=False)
        self.assertEqual(self.record.read(), before)
        self.assertIn("page", self.call("status", "--tasks"))
