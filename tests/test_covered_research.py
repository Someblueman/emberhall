"""TDD and disposable-replay tests for opt-in covered-work Explorer admission delay.

Project: house-choice-20261213-covered-research-or-leaf-row
(Wait Briefly When Research Finds the Work Already Covered).
"""
from __future__ import annotations

import copy
import json
import os
import time
import unittest
from unittest.mock import patch

from house import body, council, covered_research, home, life, mailbox, maintenance, shelf, shelf_gate
from house import project_work
from house.__main__ import run as run_cli
from house.record import Record
from house.shelf_status import shelf_page
from tests import test_explorer_dispatch, test_explorer_dispatch_home, test_higher_bar, test_home, test_shelf
from tests.support import HouseCase
from tests.test_who_asked import HOUR


ALL_SHELF_MIGRATIONS = (
    shelf.OPEN_RESEARCH,
    shelf.WORTH_BUILDING,
    shelf.WHO_ASKED,
    shelf.SECOND_LOOK,
    shelf.SHARED,
    shelf.UNLISTED,
    shelf.HIGHER,
    shelf.LONE,
    shelf.FLOW,
    shelf.MOMENTUM,
    shelf.HOUSE_WORK,
    shelf.HOUSE_REPAIRS,
    shelf.HOUSE_RESEARCH,
    shelf.HOUSE_SLOTS,
    shelf.HOUSE_IMPROVES,
    shelf.HOUSE_WORK_MATTERS,
    maintenance.EXPLORER_SCOPE,
    maintenance.BACKLOG_SCOPE,
)


def house_brief(**changes) -> dict:
    return test_higher_bar.high("house", field="software", worth="useful", **changes)


def house_idea(key: str, **changes) -> dict:
    return test_higher_bar.idea(key, "house", field="software", worth="useful", **changes) | {"scale": "house"}


def outward_idea(key: str, scale: str = "small", **changes) -> dict:
    return test_higher_bar.idea(key, "people", **changes) | {"scale": scale}


def build_state(*, with_kept_house: bool = True, with_active_house_project: bool = True,
                house_only: bool = True, now: float = 10_000.0) -> dict:
    migrations = list(ALL_SHELF_MIGRATIONS)
    if not house_only:
        migrations = [m for m in migrations if m not in {shelf.HOUSE_REPAIRS, shelf.HOUSE_RESEARCH}]
    state = {
        "house_id": "test-house",
        "name": "Emberhall",
        "sequence": 100,
        "at": now,
        "maintenance": {"migrations": {m: {"at": 1000.0} for m in migrations}},
        "council": {
            "authorized_by": "steward",
            "rules": {
                shelf_gate.GREAT_POLICY_ID: {
                    "status": "active",
                    "text": shelf_gate.GREAT_POLICY_TEXT,
                }
            },
        },
        "tasks": {
            "milestone-proof-task": {
                "title": "Done proof",
                "description": "Completed milestone witness",
                "status": "done",
                "artifacts": {"evidence/native-residents/proof.md": "a" * 64},
            }
        },
        "residents": {
            "steward": {"awake": True, "agent": "codex"},
            "alice": {"awake": True, "agent": "codex"},
            "bob": {"awake": True, "agent": "muse"},
            "carol": {"awake": True, "agent": "agy"},
            "dave": {"awake": True, "agent": "opencode"},
            "watch-keeper": {"awake": True, "agent": "codex"},
        },
        "life": {"runs": {}, "requests": {}, "budgets": {}, "model_budgets": {}, "places": {}, "ambitions": {}},
        "shelf": shelf.empty(),
    }
    if with_active_house_project:
        state["shelf"]["ideas"]["proj-idea"] = {
            "author": "alice",
            "status": "project",
            "title": "Active House Work",
            "losses": 0,
            "shelved_sequence": 10,
            "shelved_at": 2000.0,
            "history": [],
            "scale": "house",
            "brief": house_brief() | {"author": "alice", "sequence": 10},
            "seconds": [
                {"brief": 10, "kind": k, "author": a, "finding": test_higher_bar.PART, "at": 2100.0, "sequence": 11}
                for a, k in (("bob", "muse"), ("carol", "agy"), ("dave", "opencode"))
            ],
        }
        state["shelf"]["projects"]["house-proj-1"] = {
            "idea": "proj-idea",
            "owner": "alice",
            "status": "active",
            "slot": "house",
            "milestone": "Install and verify before/after improvement",
            "deadline": now + 7 * 24 * HOUR,
            "extended": False,
            "extension_votes": {},
            "started_sequence": 20,
        }
    if with_kept_house:
        state["shelf"]["ideas"]["kept-house-1"] = {
            "author": "alice",
            "status": "shelved",
            "title": "Kept House Candidate",
            "losses": 0,
            "shelved_sequence": 30,
            "shelved_at": 3000.0,
            "history": [],
            "scale": "house",
            "brief": house_brief() | {"author": "alice", "sequence": 30},
            "seconds": [
                {"brief": 30, "kind": k, "author": a, "finding": test_higher_bar.PART, "at": 3100.0, "sequence": 31}
                for a, k in (("bob", "muse"), ("carol", "agy"), ("dave", "opencode"))
            ],
            "second": {"brief": 30, "author": "dave", "finding": test_higher_bar.PART, "at": 3100.0, "sequence": 31},
        }
    return state


def apply_shelf(state: dict, data: dict, *, actor: str = "alice", at: float | None = None) -> int:
    when = state["at"] + 1 if at is None else at
    shelf_gate.apply(state, {"actor": actor, "at": when, "data": data})
    state["sequence"] += 1
    state["at"] = when
    return state["sequence"]


def start_and_release(state: dict, *, round_id: str = "r-cov", actor: str = "alice",
                      at: float | None = None, covered_by: str | None = "house-proj-1") -> int:
    gen = state["shelf"]["generation"]
    t0 = state["at"] + 1 if at is None else at
    apply_shelf(state, {"kind": "explore-start", "round": round_id, "expect": gen,
                        "token": f"tok-{round_id}", "seconds": 3600}, actor=actor, at=t0)
    payload = {"kind": "explore-release", "round": round_id, "token": f"tok-{round_id}",
               "reason": "Active house project already covers this measured cost."}
    if covered_by is not None:
        payload["covered_by"] = covered_by
    return apply_shelf(state, payload, actor=actor, at=t0 + 60)


def need_payload(need_id: str, target: str) -> dict:
    return {
        "kind": "need-raise",
        "need": need_id,
        "need_kind": "other",
        "for": target,
        "ask": "Provide one dedicated test fixture host for isolated rerun checks.",
        "cost": "Zero extra spend using existing hardware.",
        "unlocks": "Allows independent residents to verify live isolation without touching shared coordinator state or repeating setup work across runs.",
        "without": "Residents cannot test real cross-process handoff behavior under isolated limits and must keep using synthetic unit fixtures only.",
        "tried": "Residents ran unit suites and disposable local repositories inside private sandboxes, which cannot observe host-level shared scheduling.",
        "plain": "Please set up one separate test folder on this machine so residents can check real handoffs safely.",
    }


class ResearchPermitTests(unittest.TestCase):
    def setUp(self):
        self.state = build_state()
        self.store = self.state["shelf"]
        self.store["ideas"]["kept-house-2"] = copy.deepcopy(self.store["ideas"]["kept-house-1"])
        self.migrations = self.state["maintenance"]["migrations"]
        self.payload = {"kind": "research-permit", "rounds": 2, "reason": "Stage two Explorer wakes."}

    def activate(self):
        self.migrations[project_work.STAGED_MILESTONES] = {"at": self.state["at"]}

    def grant(self, rounds=2):
        return apply_shelf(self.state, self.payload | {"rounds": rounds}, actor="steward")

    def start(self, key, *, actor="alice", at=None, seconds=3600):
        return apply_shelf(self.state, {"kind": "explore-start", "round": key, "token": key,
                                       "expect": self.store["generation"], "seconds": seconds}, actor=actor, at=at)

    def test_permit_requires_active_scope_steward_and_valid_fields(self):
        with self.assertRaisesRegex(ValueError, "unknown shelf action"):
            self.grant()
        self.activate()
        with self.assertRaisesRegex(ValueError, "only the Steward"):
            apply_shelf(self.state, self.payload)
        for rounds in (0, 3, True, 1.0):
            with self.subTest(rounds=rounds), self.assertRaisesRegex(ValueError, "invalid rounds"):
                self.grant(rounds)
        with self.assertRaisesRegex(ValueError, "empty reason"):
            apply_shelf(self.state, self.payload | {"reason": " "}, actor="steward")
        with self.assertRaisesRegex(ValueError, "real shelf"):
            apply_shelf(self.state, self.payload | {"trial": "fixture"}, actor="steward")
        self.assertNotIn("research_permit", self.store)

    def test_full_bench_opens_for_two_sequential_accepted_starts(self):
        self.activate()
        self.migrations[shelf.DEEP_RUNS] = {"at": self.state["at"]}
        self.assertIsNone(life.explorer_demand(self.state, self.state["at"]))
        granted = self.grant()
        self.assertEqual({"rounds": 2, "reason": self.payload["reason"], "sequence": granted,
                          "expires": self.state["at"] + shelf.DAY}, self.store["research_permit"])
        self.assertEqual(0, life.workload(self.state, self.state["at"])["explore_generation"])
        reserved = copy.deepcopy(self.state)
        life.apply(reserved, {"actor": life.CONTROLLER, "at": reserved["at"], "data": {
            "kind": "run-start", "run": "trial-wake", "resident": "resident-trial", "agent": "codex",
            "model": "gpt-6.1-sol", "source_head": "a" * 40, "workspace": "residents/trial-wake",
            "policy_revision": "fixture", "mode": "work", "explore_generation": 0}})
        self.assertEqual(2, reserved["shelf"]["research_permit"]["rounds"])
        self.assertIsNone(life.explorer_demand(reserved, reserved["at"]))
        with self.assertRaisesRegex(ValueError, "lease of at least 3600 seconds"):
            self.start("short", seconds=3599)
        self.assertEqual(2, self.store["research_permit"]["rounds"])

        self.start("first")
        self.assertEqual(1, self.store["research_permit"]["rounds"])
        self.assertIsNone(life.explorer_demand(self.state, self.state["at"]))
        with self.assertRaisesRegex(ValueError, "another Explorer is active"):
            self.start("second", actor="bob")
        with self.assertRaisesRegex(ValueError, "30 minutes minimum"):
            apply_shelf(self.state, {"kind": "explore-publish", "round": "first", "token": "first",
                                     "ideas": [house_idea("new")]})
        self.assertEqual(1, self.store["research_permit"]["rounds"])
        apply_shelf(self.state, {"kind": "explore-release", "round": "first", "token": "first",
                                 "reason": "First trial wake recorded."})
        self.assertEqual(1, life.explorer_demand(self.state, self.state["at"]))
        start_and_release(self.state, round_id="second", actor="bob", covered_by=None)
        self.assertEqual(0, self.store["research_permit"]["rounds"])
        self.assertIsNone(life.explorer_demand(self.state, self.state["at"]))
        with self.assertRaisesRegex(ValueError, "fewer than 2 kept house ideas"):
            self.start("third")

    def test_unused_permit_expires_at_24_hours(self):
        self.activate()
        self.grant(1)
        expires = self.store["research_permit"]["expires"]
        self.assertEqual(0, life.explorer_demand(self.state, expires - 1))
        self.assertIsNone(life.explorer_demand(self.state, expires))
        with self.assertRaisesRegex(ValueError, "fewer than 2 kept house ideas"):
            self.start("expired", at=expires)
        self.assertEqual(1, self.store["research_permit"]["rounds"])

    def test_permit_preserves_covered_work_delay(self):
        self.activate()
        self.grant()
        start_and_release(self.state)
        self.grant(1)
        at = self.state["at"]
        retry = self.store["rounds"]["r-cov"]["closed_at"] + covered_research.DELAY_SECONDS
        self.assertEqual(1, life.explorer_demand_without_covered_work_delay(self.state, at))
        self.assertIsNone(life.explorer_demand(self.state, retry - 1))
        self.assertEqual(1, life.explorer_demand(self.state, retry))

    def test_outward_exploration_leaves_permit_unused(self):
        self.activate()
        self.grant(1)
        apply_shelf(self.state, {"kind": "house-only-end", "note": "Resume outward research."}, actor="steward")
        self.assertFalse(shelf.house_research(self.state))
        self.start("outward")
        self.assertEqual(1, self.store["research_permit"]["rounds"])


class CoveredResearchReducerTests(unittest.TestCase):
    def test_house_research_explains_the_idea_threshold(self):
        state = build_state()
        ideas = state["shelf"]["ideas"]
        ideas["kept-house-2"] = copy.deepcopy(ideas["kept-house-1"])
        start = {"kind": "explore-start", "round": "bench-test", "expect": 0,
                 "token": "bench-test-token", "seconds": 3600}
        message = "house research opens when fewer than 2 kept house ideas are waiting"

        procedure = shelf_page(state, "head", at=state["at"])["procedure"]
        self.assertFalse(procedure["availability"])
        self.assertEqual(procedure["start_blocker"], message)
        with self.assertRaisesRegex(ValueError, message):
            apply_shelf(state, start)

        ideas["kept-house-2"]["status"] = "graveyard"
        procedure = shelf_page(state, "head", at=state["at"])["procedure"]
        self.assertTrue(procedure["availability"])
        self.assertIsNone(procedure["start_blocker"])
        apply_shelf(state, start)
        self.assertEqual(state["shelf"]["explorer"], "bench-test")

    def test_ordinary_explore_release_preserves_immediate_demand(self):
        state = build_state()
        start_and_release(state, round_id="r-plain", covered_by=None)
        at = state["at"] + 10
        self.assertIsNone(covered_research.admission_delay(state, at))
        self.assertIsNone(covered_research.delay_status(state, at))
        self.assertEqual(state["shelf"]["generation"], life.explorer_demand(state, at))

    def test_covered_by_validation_requires_active_house_project(self):
        state = build_state()
        state["shelf"]["ideas"]["out-proj-idea"] = {
            "author": "alice", "status": "project", "title": "Outward", "losses": 0,
            "shelved_sequence": 12, "shelved_at": 2000.0, "history": [], "scale": "small",
        }
        state["shelf"]["projects"]["out-proj"] = {
            "idea": "out-proj-idea", "owner": "alice", "status": "active", "slot": "small",
            "milestone": "Build outward tool", "deadline": state["at"] + 1000,
            "extended": False, "extension_votes": {}, "started_sequence": 15,
        }
        state["shelf"]["projects"]["done-house"] = {
            "idea": "proj-idea", "owner": "alice", "status": "done", "slot": "house",
            "milestone": "Done", "deadline": state["at"] + 1000,
            "extended": False, "extension_votes": {}, "started_sequence": 16,
            "closed_sequence": 17, "closed_at": 2500.0,
        }
        gen = state["shelf"]["generation"]
        apply_shelf(state, {"kind": "explore-start", "round": "r-val", "expect": gen,
                            "token": "tok-val", "seconds": 3600})
        for bad, pattern in (
            ("missing-proj", "active house project"),
            ("done-house", "active house project"),
            ("out-proj", "active house project"),
            (123, "covered_by"),
            ("", "covered_by"),
        ):
            with self.subTest(covered_by=bad):
                snap = copy.deepcopy(state)
                with self.assertRaisesRegex(ValueError, pattern):
                    apply_shelf(snap, {"kind": "explore-release", "round": "r-val",
                                       "token": "tok-val", "reason": "Covered", "covered_by": bad})
        with self.assertRaisesRegex(ValueError, "unexpected"):
            apply_shelf(copy.deepcopy(state), {"kind": "explore-release", "round": "r-val",
                                               "token": "tok-val", "reason": "Covered",
                                               "covered_by": "house-proj-1", "extra": 1})
        apply_shelf(state, {"kind": "explore-release", "round": "r-val", "token": "tok-val",
                            "reason": "Covered by active project", "covered_by": "house-proj-1"})
        self.assertEqual("house-proj-1", state["shelf"]["rounds"]["r-val"]["covered_by"])

    def test_short_wait_requires_a_covered_release_and_bounded_integer_seconds(self):
        state = build_state()
        apply_shelf(state, {"kind": "explore-start", "round": "r-short", "expect": 0,
                            "token": "tok-short", "seconds": 3600})
        release = {"kind": "explore-release", "round": "r-short", "token": "tok-short",
                   "reason": "Active work covers this gap."}
        with self.assertRaisesRegex(ValueError, "unexpected shelf fields"):
            apply_shelf(state, release | {"wait_seconds": 900})
        for bad in (0, -1, 1801, True, 900.0, "900", None):
            with self.subTest(wait_seconds=bad):
                with self.assertRaisesRegex(ValueError, "wait_seconds must be an integer"):
                    apply_shelf(state, release | {"covered_by": "house-proj-1", "wait_seconds": bad})
                self.assertEqual("r-short", state["shelf"]["explorer"])

    def test_unchanged_covered_release_delays_admission_until_30_minutes_and_ignores_unrelated_activity(self):
        state = build_state()
        rel_seq = start_and_release(state, round_id="r-cov", covered_by="house-proj-1")
        closed_at = state["shelf"]["rounds"]["r-cov"]["closed_at"]
        retry_at = closed_at + covered_research.DELAY_SECONDS
        self.assertEqual(1800, covered_research.DELAY_SECONDS)

        # At +7m48s (468s, matching the cited 118082->118128 pair), automatic admission is deferred.
        at_468 = closed_at + 468
        delay = covered_research.admission_delay(state, at_468)
        self.assertIsNotNone(delay)
        self.assertTrue(delay["active"])
        self.assertEqual("r-cov", delay["round"])
        self.assertEqual("house-proj-1", delay["covered_by"])
        self.assertEqual(rel_seq, delay["released_sequence"])
        self.assertEqual(retry_at, delay["retry_at"])
        self.assertTrue(delay["volunteer_allowed"])
        self.assertIsNone(life.explorer_demand(state, at_468))
        self.assertIsNone(life.workload(state, at_468)["explore_generation"])

        # Journal admission fence refuses premature automatic Explorer run-start.
        run_start = {
            "kind": "run-start", "run": "premature-exp", "resident": "resident-premature",
            "agent": "codex", "model": "gpt-6.1-sol", "source_head": "a" * 40,
            "workspace": "residents/premature-exp", "policy_revision": "fixture",
            "mode": "work", "explore_generation": state["shelf"]["generation"],
        }
        with self.assertRaisesRegex(ValueError, "Explorer demand changed"):
            life.apply(copy.deepcopy(state), {"actor": life.CONTROLLER, "at": at_468, "data": run_start})

        # Unrelated house events (say, tasks) do NOT clear the delay.
        state["tasks"]["other-task"] = {"title": "Other", "description": "Unrelated", "status": "open", "ready": True, "until": 0}
        state["sequence"] += 1
        self.assertIsNone(life.explorer_demand(state, retry_at - 1))

        # At exact 30-minute boundary, delay expires and automatic admission resumes.
        self.assertIsNone(covered_research.admission_delay(state, retry_at))
        status = covered_research.delay_status(state, retry_at)
        self.assertFalse(status["active"])
        self.assertEqual("expired", status["cleared_by"])
        self.assertEqual(state["shelf"]["generation"], life.explorer_demand(state, retry_at))

    def test_volunteer_lease_remains_available_and_clears_delay(self):
        state = build_state()
        release_sequence = start_and_release(state, round_id="r-cov", covered_by="house-proj-1")
        at = state["at"] + 300

        # Automatic admission is delayed, yet research_open and explore-start stay open for volunteers.
        self.assertIsNone(life.explorer_demand(state, at))
        self.assertTrue(shelf.research_open(state, state["shelf"], at, 3))
        self.assertIsNone(shelf.research_start_blocker(state, state["shelf"], at, 3))

        gen = state["shelf"]["generation"]
        apply_shelf(state, {"kind": "explore-start", "round": "r-volunteer", "expect": gen,
                            "token": "tok-vol", "seconds": 3600}, actor="bob", at=at)
        self.assertEqual("r-volunteer", state["shelf"]["explorer"])
        self.assertIsNone(covered_research.admission_delay(state, at + 1))
        delay = shelf_page(state, "head", at=at + 1)["covered_work_delay"]
        self.assertIsNotNone(delay)
        self.assertEqual("r-cov", delay["round"])
        self.assertEqual(release_sequence, delay["released_sequence"])
        self.assertFalse(delay["active"])
        self.assertEqual("newer-round", delay["cleared_by"])
        self.assertEqual(0, delay["remaining_seconds"])

        # After volunteer finishes with ordinary release, automatic demand is immediately available.
        apply_shelf(state, {"kind": "explore-release", "round": "r-volunteer", "token": "tok-vol",
                            "reason": "Volunteer finished checking lead."}, actor="bob", at=at + 60)
        self.assertIsNone(covered_research.admission_delay(state, at + 61))
        self.assertEqual(state["shelf"]["generation"], life.explorer_demand(state, at + 61))
        self.assertEqual(delay, shelf_page(state, "head", at=at + 61)["covered_work_delay"])

        next_release = start_and_release(state, round_id="r-next-covered")
        next_delay = shelf_page(state, "head", at=state["at"])["covered_work_delay"]
        self.assertTrue(next_delay["active"])
        self.assertEqual(next_release, next_delay["released_sequence"])

    def test_relevant_shelf_changes_immediately_clear_delay(self):
        base = build_state()
        start_and_release(base, round_id="r-cov", covered_by="house-proj-1")
        at = base["at"] + 120

        # 1. Changed brief on a house idea clears immediately.
        s_brief = copy.deepcopy(base)
        apply_shelf(s_brief, {"kind": "idea-brief", "idea": "kept-house-1",
                              "brief": house_brief()}, actor="bob", at=at)
        self.assertIsNone(covered_research.admission_delay(s_brief, at + 1))
        self.assertIn(covered_research.delay_status(s_brief, at + 1)["cleared_by"],
                      {"shelf-changed", "empty-bench"})
        self.assertEqual(s_brief["shelf"]["generation"], life.explorer_demand(s_brief, at + 1))

        # 2. Keep or drop on another house idea clears immediately.
        s_check = copy.deepcopy(base)
        s_check["shelf"]["ideas"]["unkept-house"] = {
            "author": "alice", "status": "shelved", "title": "Unkept House", "losses": 0,
            "shelved_sequence": 35, "shelved_at": 3500.0, "history": [], "scale": "house",
            "brief": house_brief() | {"author": "alice", "sequence": 35},
            "seconds": [],
        }
        apply_shelf(s_check, {"kind": "idea-second", "idea": "unkept-house",
                              "verdict": "keep", "finding": test_higher_bar.PART}, actor="bob", at=at)
        self.assertIsNone(covered_research.admission_delay(s_check, at + 1))
        self.assertEqual("shelf-changed", covered_research.delay_status(s_check, at + 1)["cleared_by"])

        # 3. Dropping a house idea clears immediately.
        s_drop = copy.deepcopy(base)
        s_drop["shelf"]["ideas"]["unkept-house"] = {
            "author": "alice", "status": "shelved", "title": "Unkept House", "losses": 0,
            "shelved_sequence": 35, "shelved_at": 3500.0, "history": [], "scale": "house",
            "brief": house_brief() | {"author": "alice", "sequence": 35},
            "seconds": [],
        }
        apply_shelf(s_drop, {"kind": "idea-second", "idea": "unkept-house",
                             "verdict": "drop", "finding": test_higher_bar.PART}, actor="bob", at=at)
        self.assertIsNone(covered_research.admission_delay(s_drop, at + 1))
        self.assertEqual("shelf-changed", covered_research.delay_status(s_drop, at + 1)["cleared_by"])

        # 4. Opening a house choice clears immediately.
        s_choice = copy.deepcopy(base)
        apply_shelf(s_choice, {"kind": "choice-open", "slot": "house", "choice": "house-c1",
                               "milestones": {"kept-house-1": {"milestone": "Deliver fix", "seconds": 3600}}},
                    actor="bob", at=at)
        self.assertIsNone(covered_research.admission_delay(s_choice, at + 1))
        self.assertEqual("shelf-changed", covered_research.delay_status(s_choice, at + 1)["cleared_by"])

        # 5. Predicate filter: in house-only mode, editing an outward small idea does NOT clear the delay.
        s_outward = copy.deepcopy(base)
        s_outward["shelf"]["ideas"]["out-small"] = {
            "author": "alice", "status": "shelved", "title": "Outward Small", "losses": 0,
            "shelved_sequence": 40, "shelved_at": 3600.0, "history": [], "scale": "small",
            "brief": test_higher_bar.high("people") | {"author": "alice", "sequence": 40},
            "seconds": [],
        }
        apply_shelf(s_outward, {"kind": "idea-brief", "idea": "out-small",
                                "brief": test_higher_bar.high("people")}, actor="bob", at=at)
        self.assertIsNotNone(covered_research.admission_delay(s_outward, at + 1))
        self.assertIsNone(life.explorer_demand(s_outward, at + 1))

    def test_project_changes_immediately_clear_delay(self):
        base = build_state()
        start_and_release(base, round_id="r-cov", covered_by="house-proj-1")
        at = base["at"] + 120

        # 1. Project completion (project-done).
        s_done = copy.deepcopy(base)
        apply_shelf(s_done, {"kind": "project-done", "project": "house-proj-1",
                             "evidence": "milestone-proof-task"}, actor="alice", at=at)
        self.assertIsNone(covered_research.admission_delay(s_done, at + 1))
        self.assertEqual("project-changed", covered_research.delay_status(s_done, at + 1)["cleared_by"])
        self.assertEqual(s_done["shelf"]["generation"], life.explorer_demand(s_done, at + 1))

        # 2. Project drop (project-drop).
        s_drop = copy.deepcopy(base)
        apply_shelf(s_drop, {"kind": "project-drop", "project": "house-proj-1",
                             "lesson": "Not worth continuing"}, actor="alice", at=at)
        self.assertIsNone(covered_research.admission_delay(s_drop, at + 1))
        self.assertEqual("project-changed", covered_research.delay_status(s_drop, at + 1)["cleared_by"])

        # 3. Unmaterialized project deadline expiry.
        s_exp = copy.deepcopy(base)
        s_exp["shelf"]["projects"]["house-proj-1"]["deadline"] = at + 10
        expiry = shelf.project_expiry(s_exp, s_exp["shelf"]["projects"]["house-proj-1"])
        # Move release closed_at close enough that expiry happens before 30m timeout.
        s_exp["shelf"]["rounds"]["r-cov"]["closed_at"] = expiry - 60
        self.assertIsNone(covered_research.admission_delay(s_exp, expiry))
        self.assertEqual("project-changed", covered_research.delay_status(s_exp, expiry)["cleared_by"])

    def test_need_changes_immediately_clear_delay(self):
        base = build_state()
        start_and_release(base, round_id="r-cov", covered_by="house-proj-1")
        at = base["at"] + 120

        # 1. Raising a new need for the house project clears immediately.
        s_raise = copy.deepcopy(base)
        apply_shelf(s_raise, need_payload("need-house-1", "house-proj-1"), actor="bob", at=at)
        self.assertIsNone(covered_research.admission_delay(s_raise, at + 1))
        self.assertEqual("need-changed", covered_research.delay_status(s_raise, at + 1)["cleared_by"])
        self.assertEqual(s_raise["shelf"]["generation"], life.explorer_demand(s_raise, at + 1))

        # 2. Answering an existing need after release clears immediately.
        s_ans = build_state()
        apply_shelf(s_ans, need_payload("need-pre", "house-proj-1"), actor="bob", at=s_ans["at"] + 1)
        start_and_release(s_ans, round_id="r-cov2", covered_by="house-proj-1")
        at2 = s_ans["at"] + 120
        self.assertIsNotNone(covered_research.admission_delay(s_ans, at2))
        apply_shelf(s_ans, {"kind": "need-answer", "need": "need-pre", "answer": "granted",
                            "note": "Provisioned"}, actor="steward", at=at2)
        self.assertIsNone(covered_research.admission_delay(s_ans, at2 + 1))
        self.assertEqual("need-changed", covered_research.delay_status(s_ans, at2 + 1)["cleared_by"])

    def test_empty_bench_never_holds_delay(self):
        state = build_state(with_kept_house=False, with_active_house_project=True)
        start_and_release(state, round_id="r-empty", covered_by="house-proj-1")
        at = state["at"] + 60
        self.assertIsNone(covered_research.admission_delay(state, at))
        status = covered_research.delay_status(state, at)
        self.assertIsNotNone(status)
        self.assertFalse(status["active"])
        self.assertEqual("empty-bench", status["cleared_by"])
        self.assertEqual(state["shelf"]["generation"], life.explorer_demand(state, at))

    def test_status_shelf_and_explorer_procedure_surface_delay_without_tokens(self):
        state = build_state()
        rel_seq = start_and_release(state, round_id="r-vis", covered_by="house-proj-1")
        closed_at = state["shelf"]["rounds"]["r-vis"]["closed_at"]
        at = closed_at + 300

        page = shelf_page(state, "head", at=at)
        delay = page["covered_work_delay"]
        self.assertEqual(delay, page["procedure"]["covered_work_delay"])
        self.assertTrue(delay["active"])
        self.assertEqual("r-vis", delay["round"])
        self.assertEqual("house-proj-1", delay["covered_by"])
        self.assertEqual(rel_seq, delay["released_sequence"])
        self.assertEqual(closed_at + 1800, delay["retry_at"])
        self.assertTrue(delay["volunteer_allowed"])
        self.assertTrue(page["procedure"]["availability"])
        self.assertNotIn("token", json.dumps(page["procedure"]))
        self.assertNotIn("token", json.dumps(page["covered_work_delay"]))

        text = home.explorer_procedure_text(state, at=at)
        self.assertIn("covered_by", text)
        self.assertIn("house-proj-1", text)
        self.assertIn(f"sequence {rel_seq}", text)

    def test_shelf_distinguishes_an_active_delay_from_blocked_explorer_demand(self):
        state = build_state()
        self.assertFalse(shelf_page(state, "head", at=state["at"])["covered_work_blocks_explorer_demand"])
        start_and_release(state)
        closed_at = state["at"]
        state["life"] = {"runs": {"earlier-admission": {
            "status": "active", "started_at": closed_at - 60, "explore_generation": 0,
        }}}
        reservation_expires = closed_at - 60 + life.EXPLORER_ADMISSION_SECONDS
        delay_expires = closed_at + covered_research.DELAY_SECONDS

        for at, active, blocks, demand in (
            (reservation_expires - 1, True, False, None),
            (reservation_expires, True, True, None),
            (delay_expires, False, False, 1),
        ):
            with self.subTest(at=at):
                page = shelf_page(state, "head", at=at)
                self.assertEqual(active, page["covered_work_delay"]["active"])
                self.assertEqual(blocks, page["covered_work_blocks_explorer_demand"])
                self.assertEqual(demand, life.explorer_demand(state, at))


def _seed_house_journal(now: float, *, empty_bench: bool = False):
    """Return an apply_event wrapper that seeds a realistic active house-project journal at foundation."""
    def seed(state, event, **kwargs):
        projected = body.apply_event(state, event, **kwargs)
        if event["op"] == "found":
            projected.setdefault("maintenance", {})["migrations"] = {
                m: {"at": event["at"]} for m in ALL_SHELF_MIGRATIONS
            }
            projected.setdefault("council", {}).setdefault("rules", {})[shelf_gate.GREAT_POLICY_ID] = {
                "status": "active",
                "text": shelf_gate.GREAT_POLICY_TEXT,
            }
            projected["residents"].update({
                "steward": {"awake": True, "agent": "codex"},
                "carol": {"awake": True, "agent": "agy", "model": "gemini-4-neon-high"},
                "dave": {"awake": True, "agent": "opencode", "model": "glm-5"},
            })
            projected["shelf"] = shelf.empty() | {
                "ideas": {
                    "proj-idea": {
                        "author": "alice", "status": "project", "title": "Active House Work",
                        "losses": 0, "shelved_sequence": 1, "shelved_at": event["at"],
                        "history": [], "scale": "house",
                        "brief": house_brief() | {"author": "alice", "sequence": 1},
                        "seconds": [
                            {"brief": 1, "kind": k, "author": a, "finding": test_higher_bar.PART,
                             "at": event["at"], "sequence": 1}
                            for a, k in (("bob", "muse"), ("carol", "agy"), ("dave", "opencode"))
                        ],
                        "second": {"brief": 1, "author": "dave", "finding": test_higher_bar.PART,
                                   "at": event["at"], "sequence": 1},
                    },
                    "kept-house-1": {
                        "author": "alice", "status": "shelved", "title": "Kept House Idea",
                        "losses": 0, "shelved_sequence": 1, "shelved_at": event["at"],
                        "history": [], "scale": "house",
                        "brief": house_brief() | {"author": "alice", "sequence": 1},
                        "seconds": [
                            {"brief": 1, "kind": k, "author": a, "finding": test_higher_bar.PART,
                             "at": event["at"], "sequence": 1}
                            for a, k in (("bob", "muse"), ("carol", "agy"), ("dave", "opencode"))
                        ],
                        "second": {"brief": 1, "author": "dave", "finding": test_higher_bar.PART,
                                   "at": event["at"], "sequence": 1},
                    },
                },
                "projects": {
                    "house-proj-1": {
                        "idea": "proj-idea", "owner": "alice", "status": "active", "slot": "house",
                        "milestone": "Verify live house improvement",
                        "deadline": now + 7 * 24 * HOUR, "extended": False,
                        "extension_votes": {}, "started_sequence": 1,
                    }
                },
            }
            if empty_bench:
                del projected["shelf"]["ideas"]["kept-house-1"]
        return projected
    return seed


class CoveredResearchJournalAndCoordinatorTests(HouseCase):
    def test_disposable_journal_replay_across_restart_and_cli_shelf_status(self):
        now = time.time()
        seed = _seed_house_journal(now)
        with patch("house.record.apply_event", side_effect=seed):
            record = Record(self.repo)
            record.append("life", "alice", {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})
            record.append("life", "bob", {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})
            with patch("house.record.time.time", return_value=now):
                record.append("shelf", "alice", {
                    "kind": "explore-start", "round": "r-j1", "expect": 0, "token": "t-j1", "seconds": 3600,
                })
            with patch("house.record.time.time", return_value=now + 60):
                release = {
                    "kind": "explore-release", "round": "r-j1", "token": "t-j1",
                    "reason": "Active project house-proj-1 covers this gap.",
                    "covered_by": "house-proj-1", "wait_seconds": 900,
                }
                rel = run_cli(
                    mailbox.parse(["shelf", "--as", "alice", "--data", json.dumps(release)],
                                  self.repo, self.root, "alice"),
                    record=record,
                )
            # Simulate full coordinator restart by constructing a brand-new Record from disk.
            restarted = Record(self.repo)
            state, _, head = restarted.read()
            check_at = now + 60 + 468  # +7m48s, matching cited repeat interval
            page = shelf_page(state, head, at=check_at)
            self.assertTrue(page["covered_work_delay"]["active"])
            self.assertEqual(rel["sequence"], page["covered_work_delay"]["released_sequence"])
            self.assertEqual("house-proj-1", page["covered_work_delay"]["covered_by"])
            retry_at = now + 60 + 900
            self.assertEqual(retry_at, page["covered_work_delay"]["retry_at"])
            self.assertTrue(page["procedure"]["availability"])
            self.assertIn("wait_seconds", page["procedure"]["release"]["optional_fields"])
            self.assertIsNone(life.explorer_demand(state, check_at))

            # Fixed-channel CLI `status --shelf` surfaces the same covered_work_delay without tokens.
            with patch("house.shelf_status.time.time", return_value=check_at):
                cli_page = run_cli(
                    mailbox.parse(["status", "--shelf", "--as", "alice"], self.repo, self.root, "alice"),
                    record=restarted,
                )
            self.assertEqual(page["covered_work_delay"], cli_page["covered_work_delay"])
            self.assertTrue(cli_page["covered_work_blocks_explorer_demand"])
            self.assertNotIn("token", json.dumps(cli_page["covered_work_delay"]))

            # The explicit wait survives replay and expires at exactly 15 minutes.
            self.assertIsNone(life.explorer_demand(state, retry_at - 1))
            self.assertEqual(1, life.explorer_demand(state, retry_at))

            # Volunteer can still start a round during the delay via the journal.
            with patch("house.record.time.time", return_value=check_at):
                restarted.append("shelf", "bob", {
                    "kind": "explore-start", "round": "r-vol", "expect": 1, "token": "t-vol", "seconds": 3600,
                })
            self.assertEqual("r-vol", Record(self.repo).read_state()["shelf"]["explorer"])

    def test_empty_bench_short_pause_trial(self):
        now = Record(self.repo).read_state()["at"]
        seed = _seed_house_journal(now, empty_bench=True)
        candidate_lookup = covered_research.kept_house_candidates

        def candidate_gate(state, shelf_state, at):
            # Prototype the admission rule on this disposable journal only.
            # The explicitly selected trial arm has a 900-second covered release.
            release = covered_research.latest_covered_release(state)
            if release and release["retry_at"] - release["released_at"] == 900:
                return ["trial-pause"]
            return candidate_lookup(state, shelf_state, at)

        with patch("house.record.apply_event", side_effect=seed):
            record = Record(self.repo)
            with patch("house.record.time.time", return_value=now + 1):
                record.append("life", "alice", {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})
                record.append("shelf", "alice", {
                    "kind": "explore-start", "round": "trial", "expect": 0,
                    "token": "trial-start", "seconds": 3600,
                })
                record.append("shelf", "alice", {
                    "kind": "explore-release", "round": "trial", "token": "trial-start",
                    "reason": "Stage the recorded short release", "covered_by": "house-proj-1",
                    "wait_seconds": 900,
                })
            restarted = Record(self.repo)
            state, _, _ = restarted.read()
            released = now + 1

            def demand(at):
                row = life.workload(state, released + at)
                return row["explore_generation"], row["wanted_starts"]

            baseline = [demand(offset) for offset in (33, 899, 900)]
            with patch.object(covered_research, "kept_house_candidates", side_effect=candidate_gate):
                candidate = [demand(offset) for offset in (33, 899, 900)]
                self.assertIsNone(candidate[0][0])
                self.assertIsNone(candidate[1][0])
                self.assertEqual(baseline[2], candidate[2])
                volunteer = copy.deepcopy(state)
                apply_shelf(volunteer, {
                    "kind": "explore-start", "round": "voluntary", "expect": 1,
                    "token": "trial-voluntary", "seconds": 3600,
                }, at=released + 33)
                self.assertEqual("voluntary", volunteer["shelf"]["explorer"])
                with patch("house.record.time.time", return_value=released + 60):
                    restarted.append("shelf", "alice", need_payload("trial-need", "house-proj-1"))
                changed = Record(self.repo).read_state()
                self.assertEqual("need-changed",
                                 covered_research.delay_status(changed, released + 60)["cleared_by"])
                self.assertEqual(1, life.explorer_demand(changed, released + 60))
            self.assertEqual([(1, 1)] * 3, baseline)
            self.assertEqual([(None, 1), (None, 1), (1, 1)], candidate)

    def test_disposable_replay_comparison_baseline_vs_covered_work_release(self):
        """Compare current (ordinary release) vs proposed (covered_by release) on the cited 7m48s case."""
        baseline = build_state(now=20_000.0)
        proposed = copy.deepcopy(baseline)

        start_and_release(baseline, round_id="r-base", covered_by=None, at=20_010.0)
        start_and_release(proposed, round_id="r-prop", covered_by="house-proj-1", at=20_010.0)
        rel_at = baseline["at"]  # 20_070.0

        # Add a ready task to verify capacity shifts to ready work while Explorer is delayed.
        for s in (baseline, proposed):
            s["tasks"]["build-next"] = {
                "title": "Build next slice", "description": "Ready work", "status": "open",
                "ready": True, "until": 0, "generation": 0,
            }

        at_cited = rel_at + 468.0  # 7m48s later, matching seq 118082 -> 118128
        base_demand = life.workload(baseline, at_cited)
        prop_demand = life.workload(proposed, at_cited)

        self.assertEqual(1, base_demand["explore_generation"])
        self.assertIsNone(prop_demand["explore_generation"])
        self.assertEqual(["build-next"], prop_demand["ready_tasks"])
        self.assertEqual(1, prop_demand["uncovered_tasks"])
        self.assertEqual(1, prop_demand["wanted_starts"])

        # After 30 minutes, proposed resumes automatic Explorer demand.
        self.assertEqual(1, life.workload(proposed, rel_at + 1800.0)["explore_generation"])


@unittest.skipIf(os.environ.get("EMBERHALL_CANDIDATE_SANDBOX") == "1",
                 "native process fixture requires host process observation")
class CoveredResearchCoordinatorAdmissionTests(unittest.TestCase):
    def test_coordinator_defers_automatic_explorer_during_delay_and_resumes_after_change(self):
        fixture = test_home.HomeTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        now = time.time()
        seed = _seed_house_journal(now)

        with patch("house.record.apply_event", side_effect=seed):
            record = Record(fixture.repo)
            record.append("life", "alice", {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})
            record.append("shelf", "alice", {
                "kind": "explore-start", "round": "r-live", "expect": 0, "token": "t-live", "seconds": 3600,
            })
            record.append("shelf", "alice", {
                "kind": "explore-release", "round": "r-live", "token": "t-live",
                "reason": "Covered by house-proj-1", "covered_by": "house-proj-1",
            })
            coordinator = home.Coordinator(record, fixture.runtime)
            self.addCleanup(coordinator.close)
            fixture.delay = 0.1
            started = coordinator.tick(poll=False)["started"]
            # Coordinator may start a baseline house-focus builder, NEVER an automatic Explorer.
            runs = record.read_state()["life"]["runs"]
            for run_id in started:
                self.assertNotIn("explore_generation", runs[run_id])
            fixture.drain(coordinator)

            # A brief change on the kept house idea immediately clears the delay and resumes Explorer admission.
            record.append("shelf", "bob", {
                "kind": "idea-brief", "idea": "kept-house-1", "brief": house_brief(),
            })
            resumed = coordinator.tick(poll=False)["started"]
            self.assertTrue(any("explore_generation" in record.read_state()["life"]["runs"][r]
                                for r in resumed))
            fixture.drain(coordinator)


if __name__ == "__main__":
    unittest.main()
