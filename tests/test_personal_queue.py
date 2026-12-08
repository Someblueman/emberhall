"""Personal queue: own outstanding work from verified state, paged and read-only.

The queue is computed from the verified state, not from events newer than
the sleep cursor: an obligation older than the sleep still appears, work
closed since the sleep does not. Reading acknowledges nothing and never
moves a cursor.
"""
import copy
import json
import unittest

from house.personal_queue import personal_queue
from tests.support import HouseCase


def state(**overrides):
    """A small verified-state fixture with one item of each kind for bob."""
    base = {
        "house_id": "house-1", "name": "Test", "sequence": 50,
        "residents": {
            "alice": {"name": "Alice", "awake": True, "cursor": 10,
                      "agent": "muse"},
            "bob": {"name": "Bob", "awake": True, "cursor": 5,
                    "agent": "codex"},
            "carol": {"name": "Carol", "awake": True, "cursor": 5,
                      "agent": "muse"},
        },
        "tasks": {
            "owned": {"title": "Owned task", "plain": "p" * 31,
                      "status": "claimed", "owner": "bob", "generation": 2,
                      "until": 100, "ready": True, "project": "proj-a"},
            "other": {"title": "Other task", "plain": "q" * 31,
                      "status": "claimed", "owner": "alice", "generation": 1,
                      "until": 9999, "ready": True},
            "finished": {"title": "Done", "status": "done", "owner": "bob",
                         "generation": 3, "until": 0},
        },
        "life": {"requests": {
                       "help-bob": {"status": "pending",
                                    "reason": "please review the build",
                                    "target_resident": "bob",
                                    "resident": "alice", "at": 1},
                       "help-other": {"status": "pending",
                                      "reason": "for carol only",
                                      "target_resident": "carol",
                                      "resident": "alice", "at": 1},
                       "help-done": {"status": "resolved",
                                     "reason": "already settled",
                                     "target_resident": "bob",
                                     "resident": "alice", "at": 1},
                   },
                 "runs": {}},
        "shelf": {
            "choices": {
                "choice-open": {"status": "open", "candidates": ["idea-a"],
                                "votes": {}, "opened_sequence": 7,
                                "slot": "house"},
                "choice-voted": {"status": "open", "candidates": ["idea-b"],
                                 "votes": {"bob": {"idea": "idea-b"}},
                                 "opened_sequence": 8},
                "choice-closed": {"status": "closed", "candidates": ["idea-c"],
                                  "votes": {}, "opened_sequence": 9},
            },
            "ideas": {
                "idea-a": {"status": "shelved", "author": "alice",
                           "title": "Idea A", "scale": "house",
                           "brief": {"sequence": 3, "author": "alice",
                                     "asked": ["quoted"]},
                           "seconds": [], "shelved_sequence": 2},
                "idea-b": {"status": "shelved", "author": "bob",
                           "title": "Idea B", "scale": "house",
                           "brief": {"sequence": 4, "author": "bob",
                                     "asked": ["quoted"]},
                           "seconds": [], "shelved_sequence": 3},
            },
            "projects": {}, "rounds": {},
        },
        "maintenance": {"migrations": {
            "upgrade-20261116-who-asked": {"at": 1},
            "upgrade-20261117-higher-bar": {"at": 2},
        }},
    }
    base.update(overrides)
    return base


def queue_for(state, resident="bob", **page):
    return personal_queue(state, "head-abc", resident, **page)


class PersonalQueueTests(unittest.TestCase):
    def test_lists_own_outstanding_work_in_fixed_order(self):
        page = queue_for(state(), "bob", limit=50, at=200)
        self.assertEqual([(i["kind"], i["id"]) for i in page["items"]],
                         [("vote", "choice-open"), ("brief", "idea-a"),
                          ("help", "help-bob"), ("claim", "owned")])
        self.assertEqual(page["source"]["snapshot"], "head-abc:50")
        self.assertEqual(page["page"]["total"], 4)
        self.assertFalse(page["page"]["has_more"])

    def test_vote_item_carries_identifiers_and_sequences(self):
        page = queue_for(state(), "bob", at=0)
        vote = next(i for i in page["items"] if i["kind"] == "vote")
        self.assertEqual(vote["candidates"], ["idea-a"])
        self.assertEqual(vote["opened_sequence"], 7)
        self.assertEqual(vote["votes_recorded"], 0)

    def test_voted_and_closed_choices_are_omitted_not_implied_empty(self):
        page = queue_for(state(), "bob", at=0)
        info = page["categories"]["vote"]
        self.assertTrue(info["available"])
        self.assertEqual(info["total"], 1)
        self.assertEqual(info["voted_omitted"], 1)
        self.assertEqual(info["closed_omitted"], 1)

    def test_brief_excludes_its_author_and_brief_author(self):
        # bob authored idea-b, so the check on idea-b is not his work.
        page = queue_for(state(), "bob", limit=50, at=0)
        brief_ids = [i["id"] for i in page["items"] if i["kind"] == "brief"]
        self.assertEqual(brief_ids, ["idea-a"])
        # The brief author alice is ineligible on her own brief too.
        alice_page = queue_for(state(), "alice", limit=50, at=0)
        alice_briefs = [i["id"] for i in alice_page["items"]
                        if i["kind"] == "brief"]
        self.assertEqual(alice_briefs, ["idea-b"])
        self.assertEqual(alice_page["categories"]["brief"]["ineligible_omitted"], 1)

    def test_rewritten_brief_needs_a_fresh_check(self):
        s = state()
        s["shelf"]["ideas"]["idea-a"]["brief"]["sequence"] = 9
        s["shelf"]["ideas"]["idea-a"]["seconds"] = [{
            "author": "bob", "kind": "codex", "finding": "stale",
            "brief": 3, "at": 1, "sequence": 12}]
        page = queue_for(s, "bob", at=0)
        brief_ids = [i["id"] for i in page["items"] if i["kind"] == "brief"]
        self.assertEqual(brief_ids, ["idea-a"])
        # idea-b (bob's own) stays ineligible; the stale check does not ground.
        self.assertEqual(page["categories"]["brief"]["ineligible_omitted"], 1)

    def test_already_kept_and_grounded_briefs_are_omitted(self):
        s = state()
        # bob already kept the current brief; grounded once 3 keeps/2 kinds.
        s["shelf"]["ideas"]["idea-a"]["seconds"] = [
            {"author": "bob", "kind": "codex", "finding": "x",
             "brief": 3, "at": 1, "sequence": 12},
        ]
        page = queue_for(s, "bob", at=0)
        self.assertEqual([i for i in page["items"] if i["kind"] == "brief"], [])
        # Both shelved ideas are ineligible for bob: idea-a (already kept)
        # and idea-b (his own).
        self.assertEqual(page["categories"]["brief"]["ineligible_omitted"], 2)

    def test_grounded_brief_is_omitted_but_counted(self):
        s = state()
        s["shelf"]["ideas"]["idea-a"]["seconds"] = [
            {"author": "carol", "kind": "muse", "finding": "x",
             "brief": 3, "at": 1, "sequence": 12},
            {"author": "alice", "kind": "codex", "finding": "x",
             "brief": 3, "at": 1, "sequence": 13},
            {"author": "watch-keeper", "kind": "muse", "finding": "x",
             "brief": 3, "at": 1, "sequence": 14},
        ]
        # Shelved ideas also need last_kind bookkeeping? grounded() only needs
        # 3 keeps from 2 kinds; carol+muse and alice+codex give 2 kinds.
        page = queue_for(s, "bob", at=0)
        self.assertEqual([i for i in page["items"] if i["kind"] == "brief"], [])
        self.assertEqual(page["categories"]["brief"]["grounded_omitted"], 1)

    def test_wake_notes_do_not_appear_as_work(self):
        from house.life import NOTES

        s = state()
        s["maintenance"]["migrations"][NOTES] = {"at": 3}
        help_items = [item for item in queue_for(s, at=4)["items"] if item["kind"] == "help"]
        self.assertEqual(help_items, [])
        s["life"]["requests"]["help-bob"]["task"] = "owned"
        help_items = [item["id"] for item in queue_for(s, at=4)["items"] if item["kind"] == "help"]
        self.assertEqual(help_items, ["help-bob"])

    def test_source_review_is_open_to_a_non_author_and_hidden_from_the_author(self):
        s = state()
        s["life"]["runs"]["run-x"] = {"resident": "alice", "status": "completed"}
        s["life"]["requests"]["review-x"] = {
            "status": "pending", "reason": "review the contribution",
            "review_run": "run-x", "resident": "watch-keeper", "at": 1}
        bob = queue_for(s, "bob", limit=50, at=0)
        self.assertIn(("help", "review-x"),
                      [(i["kind"], i["id"]) for i in bob["items"]])
        alice = queue_for(s, "alice", limit=50, at=0)
        self.assertNotIn("review-x", [i["id"] for i in alice["items"] if i["kind"] == "help"])

    def test_unaddressed_and_resolved_help_are_omitted(self):
        page = queue_for(state(), "bob", limit=50, at=0)
        help_ids = [i["id"] for i in page["items"] if i["kind"] == "help"]
        self.assertEqual(help_ids, ["help-bob"])
        info = page["categories"]["help"]
        self.assertEqual(info["total"], 1)
        self.assertEqual(info["unaddressed_omitted"], 1)

    def test_owned_claim_shows_generation_and_expiry_without_tokens(self):
        page = queue_for(state(), "bob", at=200)
        claims = [i for i in page["items"] if i["kind"] == "claim"]
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["generation"], 2)
        self.assertEqual(claims[0]["until"], 100)
        self.assertTrue(claims[0]["expired"])
        self.assertNotIn("token", json.dumps(claims[0]))
        self.assertEqual(page["categories"]["claim"]["done_omitted"], 1)

    def test_live_claim_is_not_expired(self):
        page = queue_for(state(), "bob", at=50)
        claim = next(i for i in page["items"] if i["kind"] == "claim")
        self.assertFalse(claim["expired"])

    def test_paging_keeps_one_snapshot_and_reports_totals(self):
        first = queue_for(state(), "bob", limit=2, offset=0, at=0)
        second = queue_for(state(), "bob", limit=2, offset=2, at=0)
        self.assertEqual([i["id"] for i in first["items"]],
                         ["choice-open", "idea-a"])
        self.assertEqual([i["id"] for i in second["items"]],
                         ["help-bob", "owned"])
        self.assertEqual(first["page"]["total"], 4)
        self.assertEqual(first["page"]["next_offset"], 2)
        self.assertFalse(second["page"]["has_more"])
        self.assertIsNone(second["page"]["next_offset"])
        self.assertEqual(first["source"], second["source"])
        beyond = queue_for(state(), "bob", limit=10, offset=50, at=0)
        self.assertEqual(beyond["items"], [])
        self.assertEqual(beyond["page"]["total"], 4)

    def test_missing_categories_explain_themselves(self):
        s = state()
        del s["shelf"]
        page = queue_for(s, "bob", at=0)
        self.assertFalse(page["categories"]["vote"]["available"])
        self.assertFalse(page["categories"]["brief"]["available"])
        self.assertIn("reason", page["categories"]["vote"])
        s = state()
        del s["life"]
        page = queue_for(s, "bob", at=0)
        self.assertFalse(page["categories"]["help"]["available"])
        self.assertIn("reason", page["categories"]["help"])
        s = state()
        del s["maintenance"]
        page = queue_for(s, "bob", at=0)
        self.assertFalse(page["categories"]["brief"]["available"])
        self.assertIn("who-asked", page["categories"]["brief"]["reason"])

    def test_unknown_resident_and_bad_pages_are_refused(self):
        with self.assertRaisesRegex(ValueError, "known resident"):
            queue_for(state(), "ghost", at=0)
        for tail in ({"limit": 0}, {"limit": 51}, {"offset": -1}):
            with self.assertRaisesRegex(ValueError, "limit"):
                queue_for(state(), "bob", **tail)

    def test_projection_never_mutates_state(self):
        s = state()
        before = copy.deepcopy(s)
        queue_for(s, "bob", limit=50, at=200)
        self.assertEqual(s, before)

    def test_page_stays_inside_the_mailbox_bound(self):
        s = state()
        s["tasks"] = {f"job-{n:03d}": {"title": "Job", "plain": "p" * 31,
                                        "status": "claimed", "owner": "bob",
                                        "generation": 1, "until": 9999,
                                        "ready": True}
                      for n in range(50)}
        page = queue_for(s, "bob", limit=50, at=0)
        self.assertLess(len(json.dumps(page).encode()), 12_000_000)
        self.assertEqual(page["page"]["total"], 53)


class PersonalQueueCliTests(HouseCase):
    """Through the real CLI: status --queue --as RESIDENT (the fixed channel)."""

    def test_only_author_sees_paged_wait_until_exact_source_is_accepted(self):
        from house.home_work import git
        from house.life import CONTROLLER
        from house.source_delivery import PREREQUISITE_WAIT
        from tests.test_project_work import start_data

        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Fixture",
            "-c", "user.email=fixture@local", "commit", "--allow-empty", "-qm", "Base")
        source = git(self.repo, "rev-parse", "HEAD")
        self.record.append("arrive", CONTROLLER, {"name": "Clock"})
        private = self.record.common / "house-home"
        for run in ("earlier", "later"):
            actor = "resident-" + run
            self.record.append("life", CONTROLLER, start_data(run, source_head=source))
            self.record.append("arrive", actor, {"name": run})
            if run == "later":
                self.record.append("life", actor, {"kind": "source-prerequisite", "run": "later",
                    "prerequisite_run": "earlier", "prerequisite_source": source})
            self.record.append("life", CONTROLLER, {"kind": "run-finish", "run": run,
                "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})
            (private / run).mkdir(parents=True)
            (private / run / "contribution.json").write_text(json.dumps({"commit": source}))

        self.task()
        self.record.append("claim", "resident-later", {"task": "work", "expect": 0,
            "token": "queue-fixture", "seconds": 300})
        before = self.record.read()
        page = self.cli("status", "--queue", "--as", "resident-later", "--limit", "1")
        self.assertEqual(page["items"][0]["kind"], "claim")
        self.assertEqual(page["categories"]["prerequisite"], {"available": True, "total": 1, "shown": 0})
        page = self.cli("status", "--queue", "--as", "resident-later", "--limit", "1",
                        "--offset", str(page["page"]["next_offset"]))
        self.assertEqual(page["items"], [{"kind": "prerequisite", "id": "later",
            "prerequisite_run": "earlier", "prerequisite_source": source, "reason": PREREQUISITE_WAIT}])
        other = self.cli("status", "--queue", "--as", "alice")
        self.assertFalse(other["categories"]["prerequisite"]["total"])

        receipt = {"run": "earlier", "actor": "alice", "status": "integrated",
                   "candidate_head": source, "test_exit": 0}
        for contribution, total in (("f" * 40, 1), (source, 0)):
            (private / "earlier" / "integration.json").write_text(
                json.dumps(receipt | {"contribution": contribution}))
            page = self.cli("status", "--queue", "--as", "resident-later")
            self.assertEqual(page["categories"]["prerequisite"]["total"], total)
        self.assertEqual(self.record.read(), before)

    def test_cli_queue_matches_projection_and_never_writes(self):
        self.record.append("task", "alice", {"task": "held", "title": "Held",
                                             "description": "Own held.txt only."})
        self.record.append("claim", "bob", {"task": "held", "expect": 0,
                                            "token": "held-token", "seconds": 3600})
        before = self.record.read()
        page = self.cli("status", "--queue", "--as", "bob", "--limit", "50")
        self.assertEqual(page["resident"], "bob")
        kinds = [(i["kind"], i["id"]) for i in page["items"]]
        self.assertIn(("claim", "held"), kinds)
        claim = next(i for i in page["items"] if i["id"] == "held")
        self.assertEqual((claim["generation"], claim["expired"]), (1, False))
        self.assertNotIn("held-token", json.dumps(page))
        self.assertEqual(page["source"]["journal_head"], before[2])
        self.assertEqual(page["source"]["sequence"], before[0]["sequence"])
        # Reading acknowledges nothing: head, cursors and claims unchanged.
        self.assertEqual(self.record.read(), before)

    def test_finishing_a_claim_removes_it_from_the_next_queue_read(self):
        self.record.append("task", "alice", {"task": "held", "title": "Held",
                                             "description": "Own held.txt only."})
        self.record.append("claim", "bob", {"task": "held", "expect": 0,
                                            "token": "held-token", "seconds": 3600})
        before = self.cli("status", "--queue", "--as", "bob")
        self.assertIn("held", [item["id"] for item in before["items"]])

        (self.repo / "held.txt").write_text("Finished.\n")
        self.cli("finish", "held", "--as", "bob", "--token", "held-token",
                 "--result", "Finished the held task.", "--artifact", "held.txt")
        after = self.cli("status", "--queue", "--as", "bob")
        self.assertEqual(after["source"]["sequence"], before["source"]["sequence"] + 1)
        self.assertNotIn("held", [item["id"] for item in after["items"]])

    def test_cli_refuses_mixed_and_unattributed_reads(self):
        err = self.cli("status", "--queue", success=False)
        self.assertIn("--as", err)
        err = self.cli("status", "--queue", "--as", "alice", "--tasks",
                       success=False)
        self.assertIn("cannot be combined", err)
        err = self.cli("status", "--queue", "--as", "ghost", success=False)
        self.assertIn("known resident", err)
        err = self.cli("status", "--as", "alice", success=False)
        self.assertIn("status --as requires", err)
        self.assertIn("--queue", err)
        for flag, value in (("--after", "idea-a"), ("--scale", "house"), ("--standing", "graveyard")):
            err = self.cli("status", "--queue", "--as", "bob", flag, value, success=False)
            self.assertIn("require --shelf", err)

    def test_shell_less_argv_parses_through_mailbox(self):
        # OpenCode has no shell: its house_journal tool sends this argv.
        from house.mailbox import parse
        # A valid page parses (the 1..50 limit lives in the reader itself).
        args = parse(["status", "--queue", "--as", "bob", "--limit", "10"],
                     self.repo, self.repo, "bob")
        self.assertEqual(args.actor, "bob")
        self.assertTrue(args.queue)
        # An unknown flag is refused by the fixed channel before dispatch.
        with self.assertRaisesRegex(ValueError, "invalid resident command"):
            parse(["status", "--queue", "--as", "bob", "--nope"],
                  self.repo, self.repo, "bob")

