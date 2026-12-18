"""Paged shelf and graveyard reads: traversal, filters and limit rejection."""
import copy
import json
import unittest

from house import shelf
from house.covered_research import validate_covered_by
from house.shelf_status import shelf_page
from tests.support import HouseCase


def record(status, scale=None, brief=True):
    entry = {"author": "alice", "status": status, "title": "Title", "losses": 0,
             "shelved_sequence": 5, "history": []}
    if scale:
        entry["scale"] = scale
    if brief:
        entry["brief"] = {"sequence": 9, "author": "alice",
                          "asked": [{"who": "w", "where": "x", "said": "secret quote"}]}
    return entry


class ShelfPageTests(unittest.TestCase):
    def setUp(self):
        self.state = {"house_id": "fixture", "name": "Fixture", "sequence": 30,
                      "shelf": {"ideas": {
                          "apple": record("shelved", "small"),
                          "birch": record("graveyard", "small"),
                          "cedar": record("shelved", "great"),
                          "dune": record("project", "small"),
                          "elm": record("graveyard", "great", brief=False),
                          "fern": record("shelved"),
                          "gale": record("graveyard", "small"),
                      }}}

    def traverse(self, **filters):
        seen, after = [], None
        while True:
            page = shelf_page(self.state, "head", limit=2, after=after, **filters)
            seen.extend(page["ideas"])
            if not page["page"]["has_more"]:
                return seen, page
            after = page["page"]["next_after"]
            self.assertIsNotNone(after)

    def test_traversal_is_complete_sorted_and_nonduplicated(self):
        before = copy.deepcopy(self.state)
        seen, last = self.traverse()
        self.assertEqual(seen, sorted(self.state["shelf"]["ideas"]))
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(last["counts"]["matching"], 7)
        self.assertEqual(last["counts"]["by_standing"],
                         {"shelved": 3, "graveyard": 3, "project": 1})
        self.assertEqual(self.state, before)

    def test_entries_are_compact_without_brief_bodies(self):
        page = shelf_page(self.state, "head", limit=50)
        self.assertNotIn("secret quote", json.dumps(page))
        self.assertEqual(page["ideas"]["apple"]["brief_revision"], 9)
        self.assertIsNone(page["ideas"]["elm"]["brief_revision"])
        self.assertEqual(page["ideas"]["fern"]["scale"], "small")

    def test_scale_and_standing_filters(self):
        self.assertEqual(self.traverse(standing="graveyard")[0],
                         ["birch", "elm", "gale"])
        self.assertEqual(self.traverse(scale="great")[0], ["cedar", "elm"])
        self.assertEqual(self.traverse(scale="great", standing="shelved")[0],
                         ["cedar"])

    def test_cursor_past_the_end_is_an_empty_page(self):
        page = shelf_page(self.state, "head", after="zzz")
        self.assertEqual(page["ideas"], {})
        self.assertFalse(page["page"]["has_more"])
        self.assertIsNone(page["page"]["next_after"])

    def test_covered_work_project_references_are_available_off_the_idea_page(self):
        shelf_state = self.state["shelf"]
        shelf_state["ideas"]["house-idea"] = record("project", "house") | {"title": "Quieter wakes"}
        milestone = "Stop repeated reads."
        shelf_state["projects"] = {
            "older-house-project": {"idea": "house-idea", "status": "active", "milestone": milestone,
                                    "deadline": 1000.0},
            "outward-project": {"idea": "dune", "status": "active", "slot": "small"},
            "finished-house-project": {"idea": "house-idea", "status": "done", "slot": "house"},
            "house-project": {"idea": "house-idea", "status": "active", "slot": "house",
                              "milestone": milestone, "deadline": 1000.0},
        }

        page = shelf_page(self.state, "head", standing="graveyard", after="zzz", limit=1, at=900.0)

        self.assertEqual(page["ideas"], {})
        projects = page["covered_work_projects"]
        self.assertEqual(projects, [
            {"covered_by": "house-project", "title": "Quieter wakes", "milestone": milestone},
            {"covered_by": "older-house-project", "title": "Quieter wakes", "milestone": milestone},
        ])
        for project in projects:
            reference = project["covered_by"]
            self.assertEqual(validate_covered_by(self.state, shelf_state, reference), reference)

    def test_covered_work_project_references_follow_release_expiry(self):
        deadline = 1000.0
        for hard_deadline, expiry in ((True, deadline), (False, deadline + 7 * shelf.DAY)):
            with self.subTest(hard_deadline=hard_deadline):
                state = copy.deepcopy(self.state)
                state.update(at=900.0, residents={"alice": {"awake": True, "agent": "codex"}})
                if hard_deadline:
                    state["maintenance"] = {"migrations": {shelf.HOUSE_REPAIRS: {"at": 900.0}}}
                state["shelf"] = shelf.empty() | state["shelf"] | {
                    "explorer": "round-1",
                    "rounds": {"round-1": {"owner": "alice", "token": "test-token", "until": expiry + 1}},
                    "projects": {"house-project": {
                        "idea": "house-idea", "slot": "house", "status": "active",
                        "deadline": deadline, "extended": False,
                    }},
                }
                state["shelf"]["ideas"]["house-idea"] = record("project", "house")
                original = copy.deepcopy(state)
                release = {"actor": "alice", "data": {
                    "kind": "explore-release", "round": "round-1", "token": "test-token",
                    "reason": "Already covered", "covered_by": "house-project",
                }}

                accepted = copy.deepcopy(state)
                shelf.apply(accepted, release | {"at": expiry - 1})
                self.assertEqual(accepted["shelf"]["rounds"]["round-1"]["status"], "released")
                with self.assertRaisesRegex(ValueError, "covered_by must name an active house project"):
                    shelf.apply(copy.deepcopy(state), release | {"at": expiry})

                before = shelf_page(state, "head", at=expiry - 1)
                self.assertEqual([row["covered_by"] for row in before["covered_work_projects"]], ["house-project"])
                self.assertEqual(shelf_page(state, "head", at=expiry)["covered_work_projects"], [])
                self.assertEqual(state, original)

    def test_open_needs_follow_journal_state_even_on_an_empty_idea_page(self):
        self.state["council"] = {"authorized_by": "steward"}
        legacy_ask = "A longer description from before plain wording was required. " * 6
        detail = "The current equipment is unavailable to residents of the house. " * 3
        request = {"kind": "need-raise", "need": "legacy", "need_kind": "hardware",
                   "for": "apple", "ask": legacy_ask, "cost": "none",
                   "unlocks": detail, "without": detail}
        shelf.need_action(self.state, request, "alice", 100.0, 11)
        self.state["maintenance"] = {"migrations": {
            shelf.WHO_ASKED: {"at": 101.0}, shelf.SECOND_LOOK: {"at": 101.0},
        }}
        plain = "The house needs access to a machine that can stay on overnight."
        current = request | {"plain": plain, "tried": detail, "for": "dune"}
        for sequence, need_id in enumerate(("current", "answered", "withdrawn"), 12):
            shelf.need_action(self.state, current | {"need": need_id}, "alice", 102.0, sequence)
        shelf.need_action(self.state, {"kind": "need-answer", "need": "answered",
                                      "answer": "declined", "note": "Unavailable."},
                          "steward", 103.0, 15)
        shelf.need_action(self.state, {"kind": "need-withdraw", "need": "withdrawn",
                                      "reason": "The equipment is back."}, "alice", 103.0, 16)

        page = shelf_page(self.state, "head", limit=1, standing="graveyard", after="zzz")
        self.assertEqual(page["ideas"], {})
        self.assertEqual(page["open_needs"], [
            {"id": "current", "for": "dune", "plain": plain, "raised_sequence": 12},
            {"id": "legacy", "for": "apple", "plain": legacy_ask[:300], "raised_sequence": 11},
        ])

    def with_round(self, until, awake=True, status="active"):
        state = copy.deepcopy(self.state)
        state["residents"] = {"alice": {"awake": awake}}
        state["shelf"].update(generation=4, explorer="round-1", rounds={"round-1": {
            "owner": "alice", "agent": "muse", "token": "secret-token",
            "until": until, "status": status, "started_sequence": 12, "ideas": []}})
        return state

    def test_no_active_round_reports_generation_only(self):
        page = shelf_page(self.state, "head", at=100.0)
        self.assertEqual(page["explorer"],
                         {"generation": 0, "active": False, "round": None})
        self.assertEqual(page["source"]["as_of"], 100.0)

    def test_active_lease_is_reported_without_its_token(self):
        state = self.with_round(until=200.0)
        before = copy.deepcopy(state)
        page = shelf_page(state, "head", at=100.0)
        self.assertEqual(page["explorer"], {
            "generation": 4, "active": True, "round": "round-1", "owner": "alice",
            "agent": "muse", "until": 200.0, "started_sequence": 12,
            "status": "active", "lease_expired": False, "owner_awake": True})
        self.assertNotIn("secret-token", json.dumps(page))
        self.assertEqual(state, before)

    def test_expired_or_sleeping_lease_is_not_called_active(self):
        expired = shelf_page(self.with_round(until=100.0), "head", at=100.0)
        self.assertTrue(expired["explorer"]["lease_expired"])
        self.assertFalse(expired["explorer"]["active"])
        slept = shelf_page(self.with_round(until=200.0, awake=False), "head", at=100.0)
        self.assertFalse(slept["explorer"]["lease_expired"])
        self.assertFalse(slept["explorer"]["owner_awake"])
        self.assertFalse(slept["explorer"]["active"])

    def test_invalid_limits_and_filters_are_rejected(self):
        for bad in (0, -1, 51):
            with self.assertRaisesRegex(ValueError, "1..50"):
                shelf_page(self.state, "head", limit=bad)
        with self.assertRaisesRegex(ValueError, "standing"):
            shelf_page(self.state, "head", standing="lost")
        with self.assertRaisesRegex(ValueError, "scale"):
            shelf_page(self.state, "head", scale="enormous")

    def test_prior_findings_section_is_bounded_and_sorted(self):
        # Six released rounds with truncatable notes plus extra oldest should be cut to 6
        state = {"house_id": "fixture", "name": "Fixture", "sequence": 30, "at": 2000.0,
                 "shelf": {"ideas": {}, "projects": {"p1": {"status": "active"}}, "rounds": {}}}
        for i in range(1, 9):
            state["shelf"]["rounds"][f"r{i}"] = {
                "status": "released",
                "note": f"  note {i}  ",
                "closed_sequence": 1000 + i,
                "closed_at": 1700000000 + i * 100,
                "covered_by": "p1" if i % 2 == 0 else None,
                "owner": "alice",
            }
        # Active round must be ignored
        state["shelf"]["rounds"]["active"] = {"status": "active", "note": "ignore", "closed_sequence": 9999, "closed_at": 1700000000}
        page = shelf_page(state, "head", at=2000.0)
        findings = page["prior_findings"]
        self.assertEqual(len(findings), 6)
        self.assertEqual([f["sequence"] for f in findings], [1008, 1007, 1006, 1005, 1004, 1003])
        self.assertTrue(page["prior_findings_truncated"])
        self.assertEqual(page["prior_finding_sequences"], [1008, 1007, 1006, 1005, 1004, 1003])
        for f in findings:
            self.assertIn("day", f)
            self.assertLessEqual(len(f["reason"]), 280)
        self.assertTrue(all(f["active"] or f["covered_by"] is None for f in findings))
        # JSON cap 2KB
        import json as _json
        self.assertLessEqual(len(_json.dumps(findings, ensure_ascii=False).encode()), 2048)

    def test_prior_findings_empty_when_no_rounds(self):
        state = {"house_id": "fixture", "name": "Fixture", "sequence": 10, "at": 1000.0,
                 "shelf": {"ideas": {}, "projects": {}, "rounds": {}}}
        page = shelf_page(state, "head", at=1000.0)
        self.assertEqual(page["prior_findings"], [])
        self.assertEqual(page["prior_finding_sequences"], [])
        self.assertFalse(page["prior_findings_truncated"])


class ShelfPageCliTests(HouseCase):
    def test_empty_shelf_pages_and_bad_limit_fails_through_cli(self):
        page = self.cli("status", "--shelf", "--limit", "5")
        self.assertEqual(page["ideas"], {})
        self.assertEqual(page["counts"]["matching"], 0)
        self.assertEqual(page["covered_work_projects"], [])
        self.assertEqual(page["open_needs"], [])
        self.assertEqual(page["explorer"],
                         {"generation": 0, "active": False, "round": None})
        err = self.cli("status", "--shelf", "--limit", "0", success=False)
        self.assertIn("1..50", err)
        err = self.cli("status", "--shelf", "--tasks", success=False)
        self.assertIn("--shelf", err)
