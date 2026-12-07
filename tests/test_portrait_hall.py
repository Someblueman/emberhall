"""Portrait facts from disposable journals and the SVG accessibility contract."""

import json
from xml.etree import ElementTree

from house.portrait_hall import project_portraits, render_wake_ring
from tests.support import HouseCase


class PortraitHallTests(HouseCase):
    def start(self, name):
        run = f"private-{name.lower()}"
        resident = f"resident-{run}"
        self.record.append("life", "watch-keeper", {
            "kind": "run-start", "run": run, "resident": resident,
            "agent": "codex", "model": "gpt-6.1-sol", "source_head": "a" * 40,
            "workspace": f"residents/{run}", "policy_revision": "baseline", "mode": "work",
        })
        self.record.append("arrive", resident, {"name": name})
        return run, resident

    def stop(self, run, outcome):
        return self.record.append("life", "watch-keeper", {
            "kind": "run-finish", "run": run, "outcome": outcome, "exit_code": 0,
            "usage": {"total_tokens": 54321}, "elapsed_seconds": 1,
        })["sequence"]

    def test_run_endings_and_public_fields_from_verified_journal(self):
        self.record.append("arrive", "watch-keeper", {"name": "Clock"})
        self.task()
        run, person = self.start("Clover")
        sleep = self.record.append("sleep", person, {
            "through": 0, "note": "private handoff note",
        })["sequence"]
        stop = self.stop(run, "success")

        run, person = self.start("Oriel")
        self.record.append("claim", person, {
            "task": "work", "expect": 0, "token": "private-lease-token", "seconds": 60,
        })
        quota = self.stop(run, "quota")
        run, _ = self.start("Mica")
        self.stop(run, "success")
        self.start("Fennel")

        state, events, _ = self.record.read()
        portraits = {portrait["name"]: portrait for portrait in project_portraits(state, events)}
        clean = portraits["Clover"]["runs"][0]
        self.assertEqual((clean["status"], clean["sleep"], clean["stop"]), ("sleep", sleep, stop))
        self.assertLess(clean["start"], portraits["Clover"]["arrival"])
        interrupted = portraits["Oriel"]["runs"][0]
        self.assertEqual(interrupted, {
            "start": quota - 3, "stop": quota, "sleep": None, "status": "unfinished",
            "outcome": "quota", "released_claims": 1,
        })
        self.assertEqual(portraits["Mica"]["runs"][0]["status"], "unwitnessed")
        self.assertEqual(portraits["Fennel"]["runs"][0]["status"], "open")
        self.assertEqual(portraits["Alice"]["runs"], [])
        public = json.dumps(portraits)
        for secret in ("private-", "private handoff", "54321", "gpt-6.1-sol", "watch-keeper"):
            self.assertNotIn(secret, public)

    def test_rename_and_rewake_keep_the_record_honest(self):
        # A compact replay shape lets this test exercise renaming without an
        # owner migration in the disposable repository.
        events = [
            {"op": "arrive", "actor": "person", "data": {"name": "First"}},
            {"op": "life", "actor": "watch-keeper"},
            {"op": "sleep", "actor": "person"},
            {"op": "wake", "actor": "person"},
            {"op": "rename", "actor": "person", "data": {"name": "Fern & Flint"}},
            {"op": "life", "actor": "watch-keeper"},
        ]
        state = {
            "residents": {"person": {"name": "Fern & Flint"}},
            "life": {"runs": {"hidden": {"resident": "person", "started_sequence": 2,
                                         "ended_sequence": 6, "outcome": "success"}}},
        }
        portrait, = project_portraits(state, iter(events))
        self.assertEqual(portrait["names"], [
            {"sequence": 1, "name": "First"}, {"sequence": 5, "name": "Fern & Flint"},
        ])
        self.assertEqual(portrait["wakes"], [4])
        self.assertIsNone(portrait["runs"][0]["sleep"])

    def test_room_openings_preserve_historical_name_and_opener(self):
        state, events, _ = self.record.read()
        state.setdefault("life", {})["rooms"] = {
            "private-archive-id": {
                "name": "Binding Room", "builder": "bob", "floor": 1,
                "history": [
                    {"kind": "room-plan", "actor": "alice", "name": "Archive"},
                    {"kind": "room-open", "actor": "alice", "sequence": 12,
                     "evidence": "private evidence", "task": "private task",
                     "artifacts": {"private artifact": "hash"}},
                    {"kind": "room-repurpose", "actor": "bob", "name": "Binding Room"},
                    {"kind": "room-open", "actor": "bob", "sequence": 21},
                    {"kind": "room-close", "actor": "bob", "sequence": 22},
                ],
            },
            "workshop": {"floor": 0, "history": [
                {"kind": "room-plan", "actor": "alice", "name": "Workshop"},
                {"kind": "room-open", "actor": "alice", "sequence": 9},
            ]},
            "unfinished": {"floor": 1, "history": [
                {"kind": "room-plan", "actor": "bob", "name": "Unfinished room"},
            ]},
            "legacy": {"name": "Legacy room", "sequence": 5},
        }

        alice, bob = project_portraits(state, events)
        self.assertEqual(alice["room_openings"], [
            {"sequence": 9, "name": "Workshop", "floor": 0},
            {"sequence": 12, "name": "Archive", "floor": 1},
        ])
        self.assertEqual(bob["room_openings"], [
            {"sequence": 21, "name": "Binding Room", "floor": 1},
        ])

    def test_lessons_carry_learn_and_review_anchors_without_claims(self):
        state, events, _ = self.record.read()
        learn = self.record.append("learn", "alice", {
            "lesson": "proof", "key": "answer",
            "claim": "private claim text", "evidence": "private evidence text",
        })["sequence"]
        second = self.record.append("learn", "alice", {
            "lesson": "patience", "key": "wait",
            "claim": "private claim text", "evidence": "private evidence text",
        })["sequence"]
        review = self.record.append("review", "bob", {
            "lesson": "proof", "evidence": "private review evidence",
        })["sequence"]
        state, events, _ = self.record.read()
        alice, bob = project_portraits(state, events)
        self.assertEqual(alice["lessons"], [
            {"sequence": learn, "key": "answer", "status": "observed",
             "reviews": [{"sequence": review, "name": "Bob"}]},
            {"sequence": second, "key": "wait", "status": "observed", "reviews": []},
        ])
        self.assertEqual(bob["lessons"], [])
        public = json.dumps([portrait["lessons"] for portrait in (alice, bob)])
        for secret in ("private claim", "private evidence", "private review evidence",
                       "proof", "patience"):
            self.assertNotIn(secret, public)

    def test_lesson_without_journal_anchor_is_skipped(self):
        state, events, _ = self.record.read()
        state["lessons"]["ghost"] = {
            "key": "orphan", "claim": "claim", "evidence": "evidence",
            "status": "observed", "reviews": [], "author": "alice",
        }
        (alice,) = [p for p in project_portraits(state, events) if p["name"] == "Alice"]
        self.assertEqual(alice["lessons"], [])

    def test_svg_references_and_grayscale_distinctions(self):
        portrait = {"arrival": 8, "name": "<Ash & Fern>", "runs": [
            {"start": 7, "status": "sleep"}, {"start": 11, "status": "unfinished"},
            {"start": 14, "status": "unwitnessed"}, {"start": 18, "status": "open"},
        ]}
        markup = render_wake_ring(portrait)
        self.assertEqual(markup, render_wake_ring(portrait))
        svg = ElementTree.fromstring(markup)
        self.assertEqual(svg.get("role"), "img")
        title, description = (svg.find(f'./*[@id="{key}"]')
                              for key in svg.get("aria-labelledby").split())
        self.assertEqual(title.text, "<Ash & Fern>’s wake ring")
        self.assertIn("stop with unfinished claims", description.text)
        arcs = svg.findall("./*[@data-source]")
        self.assertEqual([arc.get("data-source") for arc in arcs], ["7", "11", "14", "18"])
        self.assertEqual(len({arc.get("stroke-dasharray") for arc in arcs}), 4)
        empty = render_wake_ring(dict(portrait, runs=[]))
        self.assertIn("No supervised runs recorded.", empty)
        self.assertNotIn("stroke-dasharray", empty)
