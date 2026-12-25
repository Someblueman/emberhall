"""The Explorer procedure: one account of the research rules from the commands' own checks.

A house-only wake told residents to bring outward ideas, and the charter printed an older cutoff
and minimum. research_procedure renders what explore-start, explore-publish, explore-release and
choice-open already decide, so the wake and status --shelf agree with command outcomes.
"""
import copy
import hashlib
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from house import body, checks, course, home, mailbox, shelf, shelf_gate
from house.__main__ import run
from house.record import Record
from house.shelf_status import shelf_page
from tests import test_higher_bar, test_shelf
from tests.support import HouseCase


def kept_idea(key, scale, shelved_at=1000.0, brief_seq=1, brief_extra=None):
    brief = {"sequence": brief_seq, "author": "alice",
             "asked": [{"who": "w", "where": "docs/X.md", "said": "secret quote here"}]}
    if brief_extra:
        brief |= brief_extra
    seconds = [{"brief": brief_seq, "kind": kind, "author": f"checker-{kind}",
                "verdict": "keep", "finding": "Opened the cited record and agreed."}
               for kind in ("muse", "codex", "agy")]
    return {"author": "alice", "status": "shelved", "title": key, "losses": 0,
            "shelved_sequence": 1, "history": [], "scale": scale, "shelved_at": shelved_at,
            "brief": brief, "seconds": seconds}


def make_state(migrations=(), ideas=None, generation=0, sequence=1,
               explorer=None, rounds=None, projects=None):
    return {"sequence": sequence, "at": 1000.0, "house_id": "h", "name": "N",
            "maintenance": {"migrations": {m: {"at": 999.0} for m in migrations}},
            "council": {"rules": {shelf_gate.GREAT_POLICY_ID: {
                "status": "active", "text": shelf_gate.GREAT_POLICY_TEXT}}},
            "tasks": {}, "residents": {"alice": {"awake": True, "agent": "muse"}},
            "shelf": {"generation": generation, "explorer": explorer, "last_kind": None,
                      "rounds": rounds or {}, "ideas": ideas or {}, "choices": {},
                      "projects": projects or {}}}


CURRENT = (shelf.OPEN_RESEARCH, shelf.WORTH_BUILDING, shelf.WHO_ASKED, shelf.SECOND_LOOK,
           shelf.SHARED, shelf.UNLISTED, shelf.HIGHER, shelf.LONE, shelf.MOMENTUM)


class ResearchProcedureTests(unittest.TestCase):
    def test_house_only_round_assigns_house_scope(self):
        state = make_state((shelf.HOUSE_WORK, shelf.HOUSE_REPAIRS, shelf.HOUSE_RESEARCH,
                            shelf.HOUSE_IMPROVES))
        proc = shelf.research_procedure(state, at=1000.0)
        self.assertEqual(proc["assigned_scope"], ["house"])
        self.assertEqual(proc["command_scales"], ["great", "small", "house"])
        self.assertIn("house_only", proc["governing"])
        text = home.explorer_procedure_text(state, at=1000.0)
        self.assertIn("Bring only the assigned scope", text)
        self.assertIn("house", text.split("Assigned scope:")[1].split(";")[0])
        self.assertNotIn("At least two of your ideas must be great-work candidates",
                         home.course_prompt(state, {"explore_generation": 0}))

    def test_full_outward_shelf_with_short_house_bench_still_opens(self):
        ideas = {f"out-{i}": kept_idea(f"out-{i}", "small") for i in range(shelf.SHELF_CEILING)}
        state = make_state((shelf.HOUSE_WORK, shelf.UNBACKED, shelf.FLOW, *CURRENT),
                           ideas=ideas)
        self.assertGreaterEqual(shelf.shelf_load(state, state["shelf"]), shelf.SHELF_CEILING)
        self.assertEqual({"house", "great"}, set(shelf.thin(state, state["shelf"])))
        page = shelf_page(state, "head", at=1000.0)
        self.assertTrue(page["procedure"]["availability"])
        self.assertEqual(["house"], page["procedure"]["assigned_scope"])
        self.assertIn("Round open now: yes", home.explorer_procedure_text(state, at=1000.0))
        shelf_gate.apply(state, {"actor": "alice", "at": 1000.0, "data": {
            "kind": "explore-start", "round": "house-bench", "expect": 0,
            "token": "fixture-token", "seconds": 3600}})
        self.assertEqual(state["shelf"]["explorer"], "house-bench")

    def test_lone_idea_opens_at_the_twelve_hour_cutoff(self):
        # Small cool is one hour under momentum: "a" is ready at 3600, a rival shelved at
        # 45000 would push it back, but the rival limit lets it open at 43200 instead.
        ideas = {"a": kept_idea("a", "small", shelved_at=0.0, brief_seq=1),
                 "b": kept_idea("b", "small", shelved_at=45000.0, brief_seq=2)}
        state = make_state((*CURRENT, shelf.HOUSE_WORK), ideas=ideas)
        before = shelf.research_procedure(state, at=43199.0)
        small = next(c for c in before["choices"] if c["scale"] == "small")
        self.assertFalse(small["open"])
        self.assertEqual(small["at"], 43200.0)
        at_cutoff = shelf.research_procedure(state, at=43200.0)
        small = next(c for c in at_cutoff["choices"] if c["scale"] == "small")
        self.assertTrue(small["open"])
        self.assertEqual(small["now"], ["a"])
        choice = {"kind": "choice-open", "slot": "small", "choice": "only-one",
                  "milestones": {"a": {"milestone": "A useful result", "seconds": 3600}}}
        with self.assertRaisesRegex(ValueError, "still inside its"):
            shelf_gate.apply(copy.deepcopy(state), {"actor": "alice", "at": 43199.0, "data": choice})
        shelf_gate.apply(state, {"actor": "alice", "at": 43200.0, "data": choice})
        self.assertEqual(state["shelf"]["choices"]["only-one"]["candidates"], ["a"])

    def test_house_only_disallows_a_ready_outward_choice(self):
        state = make_state((*CURRENT, shelf.HOUSE_WORK, shelf.HOUSE_REPAIRS, shelf.HOUSE_RESEARCH,
                            shelf.FLOW), ideas={"a": kept_idea("a", "small", shelved_at=0.0)})
        page = shelf_page(state, "head", at=3600.0)
        small = next(c for c in page["procedure"]["choices"] if c["scale"] == "small")
        self.assertEqual(small["now"], ["a"])
        self.assertFalse(small["open"])
        self.assertEqual(small["blocker"], shelf.HOUSE_ONLY_CHOICE)
        self.assertIn("small: open now no", home.explorer_procedure_text(state, at=3600.0))
        with self.assertRaisesRegex(ValueError, shelf.HOUSE_ONLY_CHOICE):
            shelf_gate.apply(state, {"actor": "alice", "at": 3600.0, "data": {
                "kind": "choice-open", "slot": "small", "choice": "outward",
                "milestones": {"a": {"milestone": "A useful result", "seconds": 3600}}}})

    def test_publication_minimum_historical_two_then_current_one(self):
        old = make_state((shelf.OPEN_RESEARCH,), {})
        self.assertEqual(shelf.research_procedure(old, at=1000.0)["publication"]["min_ideas"], 2)
        new = make_state((*CURRENT, shelf.HOUSE_WORK), {})
        self.assertEqual(shelf.research_procedure(new, at=1000.0)["publication"]["min_ideas"], 1)

    def test_floor_before_and_at(self):
        started = 1000.0
        rounds = {"r1": {"owner": "alice", "agent": "muse", "token": "t", "until": 10000.0,
                         "status": "active", "started_sequence": 1, "ideas": [],
                         "started_at": started}}
        state = make_state((shelf.OPEN_RESEARCH, shelf.DEEP_RUNS),
                           explorer="r1", rounds=rounds)
        before = shelf.research_procedure(state, at=started + shelf.RESEARCH_FLOOR_SECONDS - 1)
        self.assertFalse(before["publication"]["floor_reached"])
        at_floor = shelf.research_procedure(state, at=started + shelf.RESEARCH_FLOOR_SECONDS)
        self.assertTrue(at_floor["publication"]["floor_reached"])
        self.assertEqual(at_floor["publication"]["lease_min_seconds"],
                         shelf.RESEARCH_LEASE_SECONDS)
        self.assertEqual(at_floor["publication"]["sources_min"], shelf.SOURCES_MINIMUM)

    def test_real_commands_agree_with_the_procedure(self):
        def candidate(migrations):
            return {"sequence": 1, "at": 1000.0,
                    "maintenance": {"migrations": {m: {"at": 999.0} for m in migrations}},
                    "residents": {"alice": {"awake": True, "agent": "muse"}},
                    "shelf": shelf.empty()}

        state = candidate(CURRENT)
        proc = shelf.research_procedure(state, at=1000.0, selection_version=3)
        self.assertTrue(proc["availability"])
        shelf.apply(state, {"actor": "alice", "at": 1001.0, "data": {
            "kind": "explore-start", "round": "r1", "expect": proc["generation"],
            "token": "r1", "seconds": 3600}}, selection_version=3)
        # Current rules publish one idea; the procedure said min 1.
        self.assertEqual(proc["publication"]["min_ideas"], 1)
        shelf.apply(state, {"actor": "alice", "at": 1002.0, "data": {
            "kind": "explore-publish", "round": "r1", "token": "r1",
            "ideas": [test_higher_bar.idea("a")]}}, selection_version=3)
        self.assertIn("a", state["shelf"]["ideas"])

        # Historical rules (no SHARED, version 1) refuse one idea; the procedure said min 2.
        old = candidate((shelf.OPEN_RESEARCH,))
        old_proc = shelf.research_procedure(old, at=1000.0, selection_version=1)
        self.assertEqual(old_proc["publication"]["min_ideas"], 2)
        shelf.apply(old, {"actor": "alice", "at": 1001.0, "data": {
            "kind": "explore-start", "round": "r1", "expect": old_proc["generation"],
            "token": "r1", "seconds": 3600}}, selection_version=1)
        with self.assertRaisesRegex(ValueError, "2 to 4"):
            shelf.apply(old, {"actor": "alice", "at": 1002.0, "data": {
                "kind": "explore-publish", "round": "r1", "token": "r1",
                "ideas": [test_shelf.idea("a")]}}, selection_version=1)

    def test_floor_command_refuses_before_and_publishes_at(self):
        migrations = (*CURRENT, shelf.DEEP_RUNS)
        state = {"sequence": 1, "at": 1000.0,
                 "maintenance": {"migrations": {m: {"at": 999.0} for m in migrations}},
                 "residents": {"alice": {"awake": True, "agent": "muse"}},
                 "shelf": shelf.empty()}
        shelf.apply(state, {"actor": "alice", "at": 1001.0, "data": {
            "kind": "explore-start", "round": "r1", "expect": 0, "token": "r1",
            "seconds": 3600}}, selection_version=3)
        idea = test_higher_bar.idea("a") | {"sources": [
            "https://a.example/one", "https://b.example/two",
            "https://c.example/three", "https://d.example/four"]}
        early = copy.deepcopy(state)
        with self.assertRaisesRegex(ValueError, "30 minutes minimum"):
            shelf.apply(early, {"actor": "alice", "at": 1001.0 + shelf.RESEARCH_FLOOR_SECONDS - 1,
                                "data": {"kind": "explore-publish", "round": "r1", "token": "r1",
                                         "ideas": [idea]}},
                        selection_version=3)
        shelf.apply(state, {"actor": "alice", "at": 1001.0 + shelf.RESEARCH_FLOOR_SECONDS,
                            "data": {"kind": "explore-publish", "round": "r1", "token": "r1",
                                     "ideas": [idea]}},
                    selection_version=3)
        self.assertIn("a", state["shelf"]["ideas"])

    def test_shelf_page_carries_the_procedure_without_brief_bodies(self):
        ideas = {"apple": kept_idea("apple", "small")}
        state = make_state((shelf.OPEN_RESEARCH, shelf.WORTH_BUILDING, shelf.WHO_ASKED,
                            shelf.SECOND_LOOK, shelf.SHARED, shelf.HIGHER, shelf.HOUSE_WORK),
                           ideas=ideas, sequence=30)
        state["residents"]["alice"] = {"awake": True, "agent": "muse"}
        page = shelf_page(state, "head", at=1000.0)
        self.assertEqual(page["procedure"]["sequence"], 30)
        self.assertEqual(page["procedure"]["at"], 1000.0)
        self.assertNotIn("secret quote", json.dumps(page))
        self.assertNotIn("token", json.dumps(page["procedure"]))

    def test_wake_text_states_scope_generation_and_governing(self):
        state = make_state((*CURRENT, shelf.HOUSE_WORK, shelf.DEEP_RUNS), generation=7)
        text = home.explorer_procedure_text(state, at=1000.0)
        self.assertIn("generation 7", text)
        self.assertIn("sequence 1", text)
        self.assertIn(shelf.OPEN_RESEARCH, text)

    def test_prior_findings_keep_recent_release_reasons_and_bound_utf8(self):
        released = {"status": "released", "closed_at": 1000.0, "note": "é🔎" * 200}
        rounds = {str(seq): released | {"closed_sequence": seq} for seq in range(10, 16)}
        rounds["15"].update(note="A recorded\nreason", covered_by="active-project", token="private-token")
        rounds["14"]["covered_by"] = "finished-project"
        rounds["expired"] = released | {"status": "expired", "closed_sequence": 16}
        rounds["unlinked"] = released
        projects = {"active-project": {"status": "active"}, "finished-project": {"status": "done"}}
        state = make_state(rounds=rounds, projects=projects)
        text = home.explorer_prior_findings(state)
        self.assertLessEqual(len(text.encode("utf-8")), 2048)
        selected = [release["closed_sequence"] for release in home.explorer_recent_releases(state)]
        self.assertEqual([15, 14, 13, 12], selected)
        self.assertIn("read --as YOUR-ID --full 15 --full 14 --full 13 --full 12", text)
        self.assertEqual(selected, [
            int(line.split("seq:")[1].split()[0]) for line in text.splitlines() if line.startswith("- ")
        ])
        self.assertIn("1970-01-01 seq:15 (active project active-project) — A recorded reason", text)
        self.assertNotIn("finished-project", text)
        self.assertNotIn("private-token", text)
        self.assertTrue(text.splitlines()[-1].endswith("…"))
        shown = []
        for line in text.splitlines()[2:]:
            heading, _, excerpt = line.partition(" — ")
            _, day, sequence, *_ = heading.split()
            shown.append([int(sequence.removeprefix("seq:")), day, excerpt])
        encoded = json.dumps(shown, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.assertEqual(home.explorer_finding_observation(state), {
            "prior_finding_sequences": selected,
            "prior_finding_content_sha256": hashlib.sha256(encoded).hexdigest(),
        })
        self.assertEqual("", home.explorer_prior_findings(make_state(rounds={"expired": rounds["expired"]})))


class ResearchProcedureJournalTests(HouseCase):
    def test_full_shelf_wakes_match_the_fixed_shelf_read_and_round_start(self):
        # Seed the catalog at the disposable foundation. Subsequent reads and
        # mutations go through the journal and its normal command dispatcher.
        def seed_catalog(state, event, **kwargs):
            projected = body.apply_event(state, event, **kwargs)
            if event["op"] == "found":
                now = event["at"]
                migrations = (*CURRENT, shelf.HOUSE_WORK, shelf.UNBACKED, shelf.FLOW, course.SCOPE)
                projected["maintenance"] = {"migrations": {m: {"at": now} for m in migrations}}
                projected.setdefault("council", {}).setdefault("rules", {}).update(make_state()["council"]["rules"])
                projected["shelf"] = shelf.empty() | {"research_at": now, "ideas": {
                    f"out-{i}": kept_idea(f"out-{i}", "great" if i < 2 else "small", shelved_at=now)
                    for i in range(shelf.SHELF_CEILING)
                }}
                projected["shelf"]["rounds"]["prior"] = {
                    "token": "prior-token", "status": "released", "closed_sequence": 1,
                    "closed_at": now, "note": "Prior round recorded a polling finding.",
                }
            return projected

        with patch("house.record.apply_event", side_effect=seed_catalog):
            record = Record(self.repo)
            record.append("life", "alice", {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})

            def command(*args):
                return run(mailbox.parse(list(args), self.repo, self.root, "alice"), record=record)

            page = command("status", "--shelf", "--as", "alice")
            procedure = page["procedure"]
            self.assertTrue(procedure["availability"])
            self.assertEqual(["house"], procedure["assigned_scope"])

            state, events, head = record.read()
            self.assertFalse(shelf.house_only(state))
            self.assertFalse(state["shelf"]["projects"])
            self.assertEqual(shelf.SHELF_CEILING, shelf.shelf_load(state, state["shelf"]))
            assigned = {"agent": "codex", "model": "gpt-6.1-sol", "resident": "alice",
                        "status": "active", "explore_generation": procedure["generation"]}
            state["life"]["runs"]["research-wake"] = assigned
            state["life"]["runs"]["earlier-wake"] = {
                "run": "earlier-wake", "resident": "alice", "status": "completed",
                "outcome": "success", "started_sequence": 1,
            }
            state["tasks"][home.SLIM_DOOR_WITNESS] = {"title": "Witness", "description": "Read the wake."}
            stub = SimpleNamespace(record=SimpleNamespace(
                read_state=lambda: state,
                read_events_slice=lambda start, end=None: (state, events[start:end], head),
                read_lesson_births=lambda: (state, checks.births(events), head)),
                                   running={}, private=self.root, focus=None,
                                   gallery_offer=lambda state, run: "")
            with patch("house.home.active_prompt", return_value=""):
                for slim in (False, True):
                    with self.subTest(slim=slim):
                        if slim:
                            assigned["candidate_wake"] = {"generation": 0}
                        text = home.Coordinator.prompt(stub, state, "research-wake", "alice",
                                                       self.root, self.root / ".house-client", None)
                        self.assertIn("Assigned scope: house;", text)
                        self.assertIn("Round open now: yes", text)
                        self.assertIn("Bring a house idea", text)
                        self.assertIn("seq:1 — Prior round recorded a polling finding.", text)
                        self.assertIn("explorer-source-tally-v1 opened=N repeated=N "
                                      "unclassifiable=N searches=N failed=N", text)
                        for obsolete in ("great-work candidates", "Bring a great idea", "Bring a small idea",
                                         "four-hour gap", "fewer than ten ideas"):
                            self.assertNotIn(obsolete, text)
                del assigned["explore_generation"]
                text = home.Coordinator.prompt(stub, state, "research-wake", "alice",
                                               self.root, self.root / ".house-client", None)
                self.assertNotIn("explorer-source-tally-v1", text)

            command("shelf", "--as", "alice", "--data", json.dumps({
                "kind": "explore-start", "round": "full-outward", "expect": procedure["generation"],
                "token": "disposable-token", "seconds": procedure["publication"]["lease_min_seconds"],
            }))
            self.assertEqual("full-outward", record.read_state()["shelf"]["explorer"])

    def test_cli_live_round_refusal_and_release_match_both_readers(self):
        for actor in ("alice", "bob"):
            self.record.append("life", actor, {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})
        claim = {"kind": "explore-start", "round": "first", "expect": 0,
                 "token": "first", "seconds": 3600}
        self.cli("shelf", "--as", "alice", "--data", json.dumps(claim))
        page = self.cli("status", "--shelf", "--limit", "1")
        self.assertFalse(page["procedure"]["availability"])
        self.assertEqual(page["procedure"]["lease"], page["explorer"])
        self.assertIn("Round open now: no", home.explorer_procedure_text(self.record.read_state()))
        second = claim | {"round": "second", "expect": page["procedure"]["generation"], "token": "second"}
        refused = self.cli("shelf", "--as", "bob", "--data", json.dumps(second), success=False)
        self.assertIn(page["procedure"]["start_blocker"], refused)
        release = self.cli("shelf", "--as", "alice", "--data", json.dumps({
            "kind": "explore-release", "round": "first", "token": "first", "reason": "Fixture release"}))
        event = self.cli("read", "--as", "alice", "--full", str(release["sequence"]))["event"]
        self.assertIn(f"seq:{event['sequence']} — {event['data']['reason']}",
                      home.explorer_prior_findings(self.record.read_state()))
        self.assertTrue(self.cli("status", "--shelf")["procedure"]["availability"])
        self.assertIn("Round open now: yes", home.explorer_procedure_text(self.record.read_state()))
        self.cli("shelf", "--as", "bob", "--data", json.dumps(second))


if __name__ == "__main__":
    unittest.main()
