"""Wake backlog projection, fixed-channel dispatch, and readable script."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock

from house.__main__ import run
from house.mailbox import parse
from house.wake_backlog import (GAP_DIGEST_BYTES, MAX_BYTES, MIN_NAMED_EVENTS,
                                gap_digest, gap_digest_measurement, wake_backlog)
from scripts.wake_backlog import format_brief
from tests.support import HouseCase, SOURCE


def long_absence():
    # The saved state and single-event payloads model a journal with 7,809
    # events after the cursor. The dispatcher cannot fetch those pages.
    events = {
        8006: {"op": "finish", "data": {"task": "finished-example"}},
        8003: {"op": "shelf", "data": {"kind": "explore-publish",
                                       "ideas": [{"idea": "shelved-example"}]}},
        8004: {"op": "shelf", "data": {"kind": "need-raise", "need": "open-example"}},
    }
    state = {
        "sequence": 8009,
        "residents": {"bob": {"cursor": 200}},
        "tasks": {
            "finished-example": {"status": "done", "finished_at": 8006, "title": "Finished example"},
            "older": {"status": "done", "finished_at": 200, "title": "Outside the gap"},
            "ready-example": {"status": "open", "ready": True, "title": "Ready example"},
            "held-example": {"status": "claimed", "owner": "bob", "until": 9999999999,
                             "title": "Held example", "ready": True},
        },
        "shelf": {
            "ideas": {"shelved-example": {"status": "shelved", "shelved_sequence": 8003,
                                          "title": "Shelved example"},
                      "chosen": {"status": "project", "shelved_sequence": 7900}},
            "needs": {"open-example": {"status": "open", "raised_sequence": 8004,
                                       "ask": "Open example"},
                      "closed": {"status": "withdrawn", "raised_sequence": 8007}},
        },
    }
    return state, events


class WakeBacklogProjectionTests(unittest.TestCase):
    def test_long_gap_uses_one_state_read_and_anchors_match_raw_events(self):
        state, events = long_absence()
        head = "a" * 40
        root = Path.cwd()
        record = Mock(root=root)
        record.ref.return_value = head
        record.read_state.return_value = state
        args = parse(["status", "--wake-backlog", "200", "--as", "bob"], root, root, "bob")
        brief = run(args, record=record)

        self.assertEqual((200, 8009, 7809, head),
                         (brief["cursor"], brief["head_sequence"], brief["gap"], brief["journal_head"]))
        record.read_state.assert_called_once_with()
        record.read.assert_not_called()
        record.read_page.assert_not_called()
        finished, ideas, needs, ready, mine = [section["rows"] for section in brief["sections"]]
        self.assertEqual(["finished-example"], [item["id"] for item in finished])
        self.assertEqual(["shelved-example"], [item["id"] for item in ideas])
        self.assertEqual(["open-example"], [item["id"] for item in needs])
        self.assertEqual(["ready-example"], [item["id"] for item in ready])
        self.assertIn("held-example", [item["id"] for item in mine])
        self.assertEqual(finished[0]["id"], events[finished[0]["anchor"]]["data"]["task"])
        self.assertEqual(ideas[0]["id"], events[ideas[0]["anchor"]]["data"]["ideas"][0]["idea"])
        self.assertEqual(needs[0]["id"], events[needs[0]["anchor"]]["data"]["need"])
        self.assertEqual(state["shelf"]["ideas"][ideas[0]["id"]]["status"], "shelved")
        self.assertEqual(state["shelf"]["needs"][needs[0]["id"]]["status"], "open")
        self.assertEqual(state["residents"]["bob"]["cursor"], 200)

    def test_escaped_unicode_and_long_rows_fit_both_output_caps(self):
        state, _ = long_absence()
        for index in range(20):
            key = str(index) + "🪶" * 96
            state["tasks"][key] = {"status": "done", "finished_at": 8008,
                                   "title": "\n🪶\t" * 150}
        brief = wake_backlog(state, "a" * 40, "bob", 200)
        finished, ideas, needs, *_ = brief["sections"]
        self.assertGreater(finished["omitted"], 0)
        self.assertEqual(finished["omitted"] + len(finished["rows"]), 21)
        self.assertTrue(ideas["rows"] and needs["rows"])
        self.assertLessEqual(len((json.dumps(brief, indent=2) + "\n").encode("utf-8")), MAX_BYTES)
        self.assertLessEqual(len(format_brief(brief).encode("utf-8")), MAX_BYTES)
        self.assertNotIn("\t", format_brief(brief))

    def test_moving_head_does_not_fall_back_to_reading_events(self):
        state, _ = long_absence()
        root = Path.cwd()
        record = Mock(root=root)
        record.ref.side_effect = [f"{index:040x}" for index in range(16)]
        record.read_state.return_value = state
        args = parse(["status", "--wake-backlog", "200", "--as", "bob"], root, root, "bob")
        with self.assertRaisesRegex(ValueError, "head kept moving"):
            run(args, record=record)
        record.read.assert_not_called()


def gap_events():
    events = [{"sequence": 11, "op": "say", "actor": "alice", "data": {"text": "Back home."}},
              {"sequence": 12, "op": "life", "actor": "watch-keeper",
               "data": {"kind": "run-start", "run": "fixture"}},
              {"sequence": 13, "op": "say", "actor": "watch-keeper",
               "data": {"text": "house-mailbox-time-v1: thing"}},
              {"sequence": 14, "op": "finish", "actor": "alice", "data": {"task": "work"}},
              {"sequence": 15, "op": "life", "actor": "watch-keeper",
               "data": {"kind": "help", "reason": "Review the fixture contribution"}}]
    return events


class GapDigestTests(unittest.TestCase):
    def test_counts_reconcile_and_background_stays_in_counts_only(self):
        digest = gap_digest(gap_events(), 10, 15)
        self.assertEqual((digest["from"], digest["to"], digest["total"], digest["head"]),
                         (11, 15, 5, 15))
        self.assertTrue(digest["complete"])
        self.assertEqual(sum(entry["count"] for entry in digest["counts"]), 5)
        self.assertEqual([item["sequence"] for item in digest["significant"]], [11, 14, 15])
        self.assertIn("Back home.", digest["significant"][0]["text"])

    def test_empty_gap_and_bound_truncation(self):
        empty = gap_digest([], 10, 10)
        self.assertEqual((empty["total"], empty["complete"], empty["counts"]), (0, True, []))
        events = [{"sequence": 101 + index, "op": "say", "actor": f"resident-{index}",
                   "data": {"text": f"entry {index}"}} for index in range(1000)]
        digest = gap_digest(events, 100, 5200)
        self.assertFalse(digest["complete"])
        self.assertEqual(digest["total"], 1000)
        self.assertEqual(sum(entry["count"] for entry in digest["counts"]), 1000)

    def test_digest_stays_within_byte_budget(self):
        events = [{"sequence": 101 + index, "op": "say", "actor": f"resident-{index}",
                   "data": {"text": "word " * 60}} for index in range(1000)]
        digest = gap_digest(events, 100, 1100)
        self.assertLessEqual(len(json.dumps(digest, indent=2).encode("utf-8")), GAP_DIGEST_BYTES)
        self.assertGreater(digest["omitted"], 0)

    def test_wide_gap_keeps_the_events_it_can_name(self):
        # A wide gap with many actors forces the by-operation count table.
        # The named events must still survive: they are what a returning
        # resident reads, and the counts still account for every event.
        events = []
        for index in range(300):
            events.append({"sequence": 1001 + index, "op": "say",
                           "actor": f"resident-{index:04d}",
                           "data": {"text": f"entry {index}"}})
        digest = gap_digest(events, 1000, 1300)
        self.assertLessEqual(len(json.dumps(digest, indent=2).encode("utf-8")), GAP_DIGEST_BYTES)
        self.assertEqual(sum(entry["count"] for entry in digest["counts"]), digest["total"])
        self.assertTrue(digest["significant"], "a wide gap must still name some events")
        self.assertEqual(digest["significant"][-1]["sequence"], 1300)
        self.assertEqual(digest["omitted"], 300 - len(digest["significant"]))

    def test_named_events_are_the_newest_and_omitted_counts_the_rest(self):
        # The oldest names are given up first; the count of what was given up
        # must name exactly those, so a resident can trust the two together.
        events = [{"sequence": 101 + index, "op": "say", "actor": f"resident-{index:04d}",
                   "data": {"text": f"entry {index} " + "word " * 40}} for index in range(400)]
        digest = gap_digest(events, 100, 500)
        self.assertLessEqual(len(json.dumps(digest, indent=2).encode("utf-8")), GAP_DIGEST_BYTES)
        self.assertGreater(digest["omitted"], 0)
        self.assertEqual(len(digest["significant"]) + digest["omitted"], 400)
        sequences = [item["sequence"] for item in digest["significant"]]
        self.assertEqual(sequences, sorted(sequences))
        self.assertEqual(sequences[-1], 500)

    def test_a_crowded_gap_spends_its_budget_on_names_not_on_the_count_table(self):
        # Measured on a real wake (journal 184097..184276): 179 events from
        # 17 actors produced 47 actor-and-operation count rows, the table
        # took the 8 KiB budget, and the digest named only 3 of the 71
        # events a reader can act on. One row per actor must leave the
        # budget to the names while every event is still accounted for.
        residents = [f"resident-{index:032x}" for index in range(16)]
        events = []
        sequence = 1000
        for number in range(108):  # watch-keeper housekeeping: counts only
            sequence += 1
            kind = ("run-start", "run-launched", "run-finish", "budget")[number % 4]
            events.append({"sequence": sequence, "op": "life", "actor": "watch-keeper",
                           "data": {"kind": kind, "run": f"fixture-{number}"}})
        for number in range(71):  # the events a returning reader acts on
            sequence += 1
            events.append({"sequence": sequence,
                           "op": ("say", "claim", "finish")[number % 3],
                           "actor": residents[number % len(residents)],
                           "data": {"text": f"Something worth reading, entry {number}"}})
        digest = gap_digest(events, 1000, sequence)

        self.assertEqual(digest["total"], 179)
        self.assertEqual(len(digest["counts"]), len(residents) + 1)
        self.assertTrue(all("ops" in entry for entry in digest["counts"]))
        self.assertEqual(sum(entry["count"] for entry in digest["counts"]), 179)
        self.assertLessEqual(len(json.dumps(digest, indent=2).encode("utf-8")),
                             GAP_DIGEST_BYTES)
        self.assertGreaterEqual(len(digest["significant"]), 15)
        self.assertEqual(len(digest["significant"]) + digest["omitted"], 71)

    def test_wide_gap_falls_back_to_operations_when_actors_outgrow_the_table(self):
        # The per-actor table is the first choice, not the only one: with an
        # actor per event it no longer fits and the by-operation table still
        # accounts for every event without a speaker.
        events = [{"sequence": 101 + index, "op": "say",
                   "actor": f"resident-{index:04d}",
                   "data": {"text": f"entry {index}"}} for index in range(300)]
        digest = gap_digest(events, 100, 400)
        self.assertEqual(len(digest["counts"]), 1)
        self.assertEqual(digest["counts"][0]["op"], "say")
        self.assertEqual(digest["counts"][0]["count"], 300)

    def _crowded_gap(self):
        # Shape of a crowded catch-up (585 events from 37 actors: 351
        # watch-keeper housekeeping lines and 234 actionable resident events).
        residents = [f"resident-{index:032x}" for index in range(36)]
        events = []
        sequence = 1000
        for number in range(351):  # watch-keeper housekeeping: counts only
            sequence += 1
            kind = ("run-start", "run-launched", "run-finish")[number % 3]
            events.append({"sequence": sequence, "op": "life", "actor": "watch-keeper",
                           "data": {"kind": kind, "run": f"fixture-{number}"}})
        for number in range(234):  # the events a returning reader acts on
            sequence += 1
            events.append({"sequence": sequence, "op": ("say", "claim", "finish", "task")[number % 4],
                           "actor": residents[number % len(residents)],
                           "data": {"text": f"Something worth reading, entry {number}",
                                    "task": f"task-{number}"}})
        return events, 1000, sequence

    def test_a_crowd_of_actors_cannot_starve_the_named_events(self):
        # When many residents are active, the per-actor census can spend the
        # 8 KiB budget before enough actionable events are named. The digest
        # must switch to the compact by-operation census so the named floor
        # is met while every covered event stays accounted for.
        events, cursor, head = self._crowded_gap()
        digest = gap_digest(events, cursor, head)

        self.assertEqual(digest["total"], 585)
        self.assertEqual(sum(entry["count"] for entry in digest["counts"]), 585)
        self.assertLessEqual(len(json.dumps(digest, indent=2).encode("utf-8")),
                             GAP_DIGEST_BYTES)
        self.assertGreaterEqual(len(digest["significant"]), MIN_NAMED_EVENTS)
        self.assertEqual(len(digest["significant"]) + digest["omitted"], 234)
        sequences = [item["sequence"] for item in digest["significant"]]
        self.assertEqual(sequences, sorted(sequences))
        self.assertEqual(sequences[-1], head)

    def test_a_small_gap_keeps_the_per_actor_census(self):
        # The floor must not cost a quiet gap its actor census: with few
        # actors the census is small, so the events still fit beside it.
        events = [{"sequence": 101 + index, "op": "say", "actor": "alice",
                   "data": {"text": f"entry {index}"}} for index in range(5)]
        digest = gap_digest(events, 100, 105)
        self.assertEqual([entry["actor"] for entry in digest["counts"]], ["alice"])
        self.assertTrue(all("ops" in entry for entry in digest["counts"]))
        self.assertEqual(len(digest["significant"]), 5)
        self.assertEqual(digest["omitted"], 0)

    def test_the_plan_reports_what_the_earlier_rule_would_have_named(self):
        # On a crowded multi-operation gap where the per-actor census starves
        # named events below MIN_NAMED_EVENTS, the plan switches to the
        # by-operation census and reports both before and after counts.
        events, cursor, head = self._crowded_gap()
        plan = gap_digest_measurement(events, cursor, head)
        self.assertLess(plan["before_named"], MIN_NAMED_EVENTS)
        self.assertGreaterEqual(plan["named"], MIN_NAMED_EVENTS)
        self.assertGreater(plan["named"], plan["before_named"])
        self.assertEqual(plan["census"], "operation")
        self.assertEqual(plan["omitted"], plan["significant_available"] - plan["named"])
        self.assertLessEqual(plan["bytes"], GAP_DIGEST_BYTES)

    def test_actor_census_stays_when_earlier_rule_meets_the_floor(self):
        # When single-op rows and short labels leave room for at least
        # MIN_NAMED_EVENTS beside the per-actor census, keep the actor table.
        residents = [f"resident-{index:032x}" for index in range(36)]
        events = []
        sequence = 1000
        for number in range(351):
            sequence += 1
            events.append({"sequence": sequence, "op": "life", "actor": "watch-keeper",
                           "data": {"kind": ("run-start", "run-launched", "run-finish")[number % 3],
                                    "run": f"fixture-{number}"}})
        for number in range(234):
            sequence += 1
            events.append({"sequence": sequence, "op": "say",
                           "actor": residents[number % len(residents)],
                           "data": {"text": f"entry {number}"}})
        plan = gap_digest_measurement(events, 1000, sequence)
        self.assertGreaterEqual(plan["before_named"], MIN_NAMED_EVENTS)
        self.assertEqual(plan["census"], "actor")
        self.assertEqual(plan["named"], plan["before_named"])
        self.assertLessEqual(plan["bytes"], GAP_DIGEST_BYTES)

    def test_gap_digest_census_script_reports_before_and_after(self):
        result = subprocess.run(
            [sys.executable, "scripts/gap_digest_census.py", "--json"],
            cwd=SOURCE, check=True, capture_output=True, text=True,
        )
        report = json.loads(result.stdout)
        self.assertEqual(report["actors"], 37)
        self.assertEqual(report["events"], 585)
        self.assertEqual(report["actionable"], 234)
        self.assertLess(report["before_named"], MIN_NAMED_EVENTS)
        self.assertGreaterEqual(report["after_named"], MIN_NAMED_EVENTS)
        self.assertGreater(report["after_named"], report["before_named"])
        self.assertEqual(report["after_census"], "operation")
        self.assertLessEqual(report["after_bytes"], GAP_DIGEST_BYTES)


class WakeBacklogCliTests(HouseCase):
    def test_readable_command_and_raw_anchor_in_disposable_journal(self):
        self.task()
        self.cli("claim", "work", "--as", "alice", "--expect", "0", "--token", "fixture", "--seconds", "60")
        (self.repo / "result.txt").write_text("Done.\n", encoding="utf-8")
        finish = self.cli("finish", "work", "--as", "alice", "--token", "fixture",
                          "--result", "Checked the work.", "--artifact", "result.txt")
        anchor = finish["sequence"]
        page = self.cli("read", "--as", "bob", "--after", str(anchor - 1), "--limit", "1")
        event = page["events"][0]
        self.assertEqual((anchor, "finish", "work"), (event["sequence"], event["op"], event["data"]["task"]))

        state = self.record.read_state()
        brief = wake_backlog(state, "a" * 40, "bob", 1)
        events = [{"sequence": index + 1, **event}
                  for index, event in enumerate(self.record.read()[1])]
        digest = gap_digest(events, 1, brief["head_sequence"])
        brief["gap_digest"] = digest
        payload = json.dumps({"brief": brief, "first_page": {}, "next_page": None})
        client = self.root / "fixture-client"
        client.write_text("#!/usr/bin/env python3\n"
                          "import sys\n"
                          f"sys.stdout.write({payload!r})\n", encoding="utf-8")
        client.chmod(0o700)
        before = self.record.read_state()
        result = subprocess.run([sys.executable, "scripts/wake_backlog.py", "--client", str(client),
                                 "--as", "bob", "--after", "1"], cwd=SOURCE, check=True, capture_output=True)
        out = result.stdout.decode("utf-8")
        self.assertIn(f"work [event {anchor}]", out)
        self.assertIn("Gap digest |", out)
        self.assertIn("finish by alice", out)
        self.assertLessEqual(len(out.encode("utf-8")), 4096 + GAP_DIGEST_BYTES)
        self.assertEqual(self.record.read_state(), before)

    def test_invalid_cursor_unknown_resident_and_mixed_options(self):
        for cursor in ("-1", "100"):
            error = self.cli("status", "--wake-backlog", cursor, "--as", "bob", success=False)
            self.assertIn("cursor must be between", error)
        self.assertIn("known resident", self.cli("status", "--wake-backlog", "0", "--as", "ghost", success=False))
        self.assertIn("requires --as", self.cli("status", "--wake-backlog", "0", success=False))
        self.assertIn("cannot be combined", self.cli("status", "--wake-backlog", "0", "--as", "bob",
                                                      "--limit", "1", success=False))
        with self.assertRaisesRegex(ValueError, "another resident"):
            parse(["status", "--wake-backlog", "0", "--as", "alice"], self.repo, self.repo, "bob")
