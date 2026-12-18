"""Paged shelf and graveyard reads: traversal, filters and limit rejection."""
import copy
import json
import os
import subprocess
import sys
import unittest

from house import mailbox, shelf
from house.covered_research import validate_covered_by
from house.shelf_status import INVENTORY_BYTES, shelf_inventory, shelf_page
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


def house_record(status, brief=True, title="House idea"):
    entry = {"author": "alice", "status": status, "title": title, "losses": 0,
             "shelved_sequence": 5, "history": [], "scale": "house"}
    if brief:
        entry["brief"] = {"sequence": 9, "author": "alice",
                          "asked": [{"who": "w", "where": "x", "said": "secret quote"}]}
    return entry


def house_state(ids):
    ideas = {key: house_record(("shelved", "graveyard", "project")[index % 3])
             for index, key in enumerate(sorted(ids))}
    ideas["small-idea"] = record("shelved", "small")
    return {"house_id": "fixture", "name": "Fixture", "sequence": 30,
            "maintenance": {"migrations": {shelf.HOUSE_WORK: {"at": 1}}},
            "shelf": {"ideas": ideas}}


def reader_bytes(result):
    return len((mailbox.render_result(result) + "\n").encode("utf-8"))


def inventory_bytes(*pages):
    return sum(reader_bytes(page) for page in pages)


class ShelfInventoryTests(unittest.TestCase):
    def setUp(self):
        self.state = house_state([f"house-{index:03d}" for index in range(7)])

    def pages(self, state=None, **filters):
        state = self.state if state is None else state
        out, after = [], None
        while True:
            page = shelf_inventory(state, "head", after=after, **filters)
            out.append(page)
            if not page["page"]["has_more"]:
                return out
            after = page["continuation"]
            self.assertIsNotNone(after)

    def test_rows_are_exact_sorted_and_default_to_all_standings(self):
        pages = self.pages()
        self.assertEqual(len(pages), 1)
        rows = pages[0]["rows"]
        self.assertEqual([row[0] for row in rows],
                         sorted(self.state["shelf"]["ideas"].keys() - {"small-idea"}))
        self.assertEqual(pages[0]["counts"]["matching"], 7)
        # Counts cover every idea in the fixture (house rows plus one small row).
        self.assertEqual(pages[0]["counts"]["by_standing"],
                         {"shelved": 4, "graveyard": 2, "project": 2})
        self.assertEqual(pages[0]["source"]["journal_head"], "head")
        for row in rows:
            self.assertEqual(len(row), 4)
            self.assertEqual(row[3], 9)
        self.assertEqual(rows[0][2], "shelved")

    def test_rows_omit_brief_bodies_and_keep_null_revisions(self):
        self.state["shelf"]["ideas"]["house-006"] = house_record("project", brief=False)
        page = shelf_inventory(self.state, "head")
        self.assertNotIn("secret quote", json.dumps(page))
        by_id = {row[0]: row for row in page["rows"]}
        self.assertIsNone(by_id["house-006"][3])

    def test_standing_filter_narrows_rows_and_keeps_all_counts(self):
        rows = [row[0] for row in shelf_inventory(
            self.state, "head", standing="graveyard")["rows"]]
        self.assertEqual(rows, ["house-001", "house-004"])
        page = shelf_inventory(self.state, "head", standing="graveyard")
        self.assertEqual(page["counts"]["matching"], 2)
        self.assertEqual(page["counts"]["by_standing"],
                         {"shelved": 4, "graveyard": 2, "project": 2})
        baseline = shelf_page(self.state, "head", limit=50, scale="house",
                              standing="graveyard")
        self.assertEqual(rows, list(baseline["ideas"]))

    def test_rows_match_ordinary_paging_at_the_same_head(self):
        inventory = shelf_inventory(self.state, "head")["rows"]
        seen, after = [], None
        while True:
            page = shelf_page(self.state, "head", limit=2, after=after, scale="house")
            seen.extend(page["ideas"])
            if not page["page"]["has_more"]:
                break
            after = page["page"]["next_after"]
        baseline_rows = [[key, self.state["shelf"]["ideas"][key]["title"],
                          self.state["shelf"]["ideas"][key]["status"], 9] for key in seen]
        self.assertEqual(inventory, baseline_rows)

    def test_output_stays_within_24kib_and_overflow_continues_to_the_end(self):
        state = house_state([f"house-{index:03d}" for index in range(400)])
        pages = self.pages(state)
        self.assertGreater(len(pages), 1)
        for page in pages:
            self.assertLessEqual(reader_bytes(page), INVENTORY_BYTES)
        rows = [row for page in pages for row in page["rows"]]
        self.assertEqual([row[0] for row in rows],
                         sorted(key for key in state["shelf"]["ideas"]
                                if key != "small-idea"))
        self.assertEqual(len(rows), len(set(row[0] for row in rows)))
        for page in pages[:-1]:
            self.assertIsNotNone(page["continuation"])
        self.assertIsNone(pages[-1]["continuation"])

    def test_maximum_supplementary_titles_fit_emitted_replies(self):
        ids = [f"house-{index:03d}" for index in range(10)]
        state = house_state(ids)
        title = "😀" * 2000
        for key in ids:
            state["shelf"]["ideas"][key]["title"] = title
        pages = self.pages(state)
        self.assertGreater(len(pages), 1)
        for page in pages:
            envelope = {"id": "a" * 64, "sha256": "b" * 64, "ok": True, "result": page}
            for raw in (mailbox.response_bytes(envelope),
                        (mailbox.render_result(page) + "\n").encode()):
                self.assertLessEqual(len(raw), INVENTORY_BYTES)
            self.assertEqual(json.loads(mailbox.render_result(page)), page)
        rows = [row for page in pages for row in page["rows"]]
        self.assertEqual([row[0] for row in rows], ids)
        self.assertTrue(all(row[1] == title for row in rows))

    def test_stored_surrogates_continue_and_round_trip(self):
        ids = [f"house-{index:03d}" for index in range(6)]
        state = house_state(ids)
        titles = ["😀" * 2000, "\ud800" * 2000, "literal \\ud800",
                  "before \udfff after", "😀\ud800", "😀" * 2000]
        for key, title in zip(ids, titles):
            state["shelf"]["ideas"][key]["title"] = title
        # Canonical journal JSON preserves these exact strings.
        state = json.loads(json.dumps(state))
        pages = self.pages(state)
        self.assertGreater(len(pages), 1)
        self.assertEqual(len({page["row_digest"] for page in pages}), 1)
        for page in pages:
            envelope = {"id": "a" * 64, "sha256": "b" * 64, "ok": True, "result": page}
            raw = mailbox.response_bytes(envelope)
            self.assertLessEqual(len(raw), INVENTORY_BYTES)
            self.assertLessEqual(reader_bytes(page), INVENTORY_BYTES)
            self.assertEqual(json.loads(raw), envelope)
            self.assertEqual(json.loads(mailbox.render_result(page)), page)
        rows = [row for page in pages for row in page["rows"]]
        self.assertEqual([(row[0], row[1]) for row in rows], list(zip(ids, titles)))

    def test_unrelated_journal_movement_does_not_block_continuation(self):
        state = house_state([f"house-{index:03d}" for index in range(400)])
        house_ids = sorted(key for key in state["shelf"]["ideas"] if key != "small-idea")
        first = shelf_inventory(state, "head-one")
        moved = copy.deepcopy(state)
        moved["sequence"] += 1
        rest, after, seen = [], first["continuation"], [r[0] for r in first["rows"]]
        while after:
            page = shelf_inventory(moved, "head-two", after=after)
            seen.extend(row[0] for row in page["rows"])
            after = page["continuation"]
            rest.append(page)
        self.assertEqual(seen, house_ids)

    def test_changed_rows_or_filter_require_restart(self):
        state = house_state([f"house-{index:03d}" for index in range(400)])
        first = shelf_inventory(state, "head")
        changed = copy.deepcopy(state)
        changed["shelf"]["ideas"]["house-010"]["title"] = "New title"
        with self.assertRaisesRegex(ValueError, "restart"):
            shelf_inventory(changed, "head", after=first["continuation"])
        with self.assertRaisesRegex(ValueError, "restart"):
            shelf_inventory(state, "head", after=first["continuation"],
                            standing="graveyard")

    def test_malformed_continuations_are_rejected(self):
        for bad in ("bogus", "0" * 64, "0" * 64 + ":", ":house-000", "xyz:house-000"):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "malformed"):
                    shelf_inventory(self.state, "head", after=bad)

    def test_bad_standing_and_unmigrated_state_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "standing"):
            shelf_inventory(self.state, "head", standing="lost")
        unmigrated = house_state(["house-000"])
        del unmigrated["maintenance"]
        with self.assertRaisesRegex(ValueError, "unknown scale"):
            shelf_inventory(unmigrated, "head")


class ShelfInventoryCliTests(HouseCase):
    def test_cli_emits_stored_surrogate_as_json_escape(self):
        process = self.script(r"""
import sys
from unittest.mock import patch
from house.__main__ import main
from tests.test_shelf_status import house_state

state = house_state(["house-000"])
state["shelf"]["ideas"]["house-000"]["title"] = "😀 before \ud800 after"
sys.argv = ["house", "--repo", sys.argv[1], "status", "--shelf", "--slim", "--scale", "house"]
with patch("house.__main__.read_state_head", return_value=(state, "head")):
    sys.exit(main())
""")
        out, err = process.communicate(timeout=20)
        self.assertEqual(process.returncode, 0, err)
        self.assertIn(r"\ud800", out)
        self.assertIn("😀", out)
        self.assertEqual(json.loads(out)["rows"][0][1], "😀 before \ud800 after")

    def test_mailbox_client_emits_inventory_as_utf8_under_ascii(self):
        script = r"""
from pathlib import Path
from unittest.mock import patch
from house.mailbox import client_main
from house.shelf_status import shelf_inventory
from tests.test_shelf_status import house_state

state = house_state(["house-000"])
state["shelf"]["ideas"]["house-000"]["title"] = "😀" * 2000 + "\ud800 and \udfff"
result = shelf_inventory(state, "head")
argv = ["status", "--shelf", "--slim", "--scale", "house", "--as", "alice"]
with patch("house.mailbox.submit", return_value=result):
    raise SystemExit(client_main(Path.cwd(), "alice", argv))
"""
        process = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, timeout=20,
            env={**os.environ, "PYTHONIOENCODING": "ascii"},
        )
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertLessEqual(len(process.stdout), INVENTORY_BYTES)
        self.assertTrue(process.stdout.endswith(b"\n"))
        decoded = process.stdout.decode("utf-8")
        self.assertIn("😀", decoded)
        self.assertEqual(json.loads(decoded)["rows"][0][1], "😀" * 2000 + "\ud800 and \udfff")

    def test_incompatible_inventory_options_are_rejected(self):
        err = self.cli("status", "--shelf", "--slim", success=False)
        self.assertIn("requires --scale house", err)
        err = self.cli("status", "--shelf", "--slim", "--scale", "great", success=False)
        self.assertIn("requires --scale house", err)
        err = self.cli("status", "--shelf", "--slim", "--scale", "house",
                       "--limit", "5", success=False)
        self.assertIn("rejects --limit", err)
        err = self.cli("status", "--slim", success=False)
        self.assertIn("requires --idea or --tasks", err)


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
