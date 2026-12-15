"""Check the bounded inbox and its fixed-channel read against a disposable journal."""
import copy
import json
import subprocess
import sys
import unittest

from house.helper_inbox import REASON_LIMIT, help_page
from house.life import CONTROLLER, NOTES
from scripts.helper_inbox import brief
from tests.support import SOURCE
from tests.test_mailbox import MailboxCase


def request(at, status="pending", **fields):
    return {"resident": "alice", "reason": "Please check the handoff.", "at": at,
            "status": status} | fields


def state(requests):
    return {"sequence": 17, "life": {"requests": requests},
            "tasks": {"closed": {"status": "withdrawn"}},
            "maintenance": {"migrations": {NOTES: {}}}}


class HelpPageTests(unittest.TestCase):
    def test_order_status_and_links_match_recorded_requests(self):
        current = state({
            "latest": request(9, review_run="review-run"),
            "same-b": request(3, "assigned", task="build", target_resident="bob", run="private-run"),
            "same-a": request(3, resident="carol"),
            "note": request(1, target_resident="bob"),
            "resolved": request(0, "resolved"),
            "withdrawn-work": request(2, task="closed"),
        })
        before = copy.deepcopy(current)
        page = help_page(current, "head", limit=10, offset=0, at=8)
        oldest, assigned, review = page["items"]
        self.assertEqual([row["id"] for row in page["items"]], ["same-a", "same-b", "latest"])
        self.assertEqual((oldest["from"], oldest["status"], oldest["wait_seconds"]), ("carol", "pending", 5))
        self.assertEqual((assigned["status"], assigned["task"], assigned["target_resident"]),
                         ("assigned", "build", "bob"))
        self.assertNotIn("run", assigned)
        self.assertEqual((review["review_run"], review["wait_seconds"]), ("review-run", 0))
        self.assertEqual(page["source"], {"journal_head": "head", "sequence": 17, "as_of": 8})
        self.assertEqual(current, before)

    def test_bounded_rows_safe_reason_preview_and_continuation(self):
        reason = "  First\n\tline \x1b" + "😀" * 5000
        current = state({f"help-{i:03}": request(i, reason=reason) for i in range(53)})
        first = help_page(current, "head", limit=50, offset=0, at=70)
        self.assertEqual(first["page"], {"offset": 0, "limit": 50, "total": 53, "shown": 50,
                                        "has_more": True, "next_offset": 50})
        self.assertEqual(len(first["items"]), 50)
        preview = first["items"][0]["reason"]
        self.assertEqual(len(preview), REASON_LIMIT)
        self.assertTrue(preview.startswith("First line ?") and preview.endswith("…"))
        self.assertTrue(preview.isprintable())
        self.assertLess(len(json.dumps(first).encode()), 120_000)
        last = help_page(current, "head", limit=50, offset=first["page"]["next_offset"], at=70)
        self.assertEqual([row["id"] for row in last["items"]], ["help-050", "help-051", "help-052"])
        self.assertIsNone(last["page"]["next_offset"])

    def test_empty_and_past_end_pages(self):
        for current, offset, total in ((state({}), 0, 0), (state({"one": request(1)}), 10, 1)):
            with self.subTest(offset=offset):
                page = help_page(current, "head", limit=10, offset=offset, at=2)
                self.assertEqual(page["items"], [])
                self.assertEqual(page["page"]["total"], total)
                self.assertIn("No open help requests on this page.", brief(page))

    def test_assigned_review_names_its_holder_without_inspect(self):
        held = state({"held": request(3, "assigned", review_run="source"),
                      "free": request(4, "assigned", review_run="other")})
        held["life"]["runs"] = {"reviewer": {"status": "active", "resident": "bob",
                                              "started_sequence": 1, "task": "review-task"}}
        held["tasks"]["review-task"] = {"status": "open", "review_run": "source"}
        page = help_page(held, "head", limit=10, offset=0, at=8)
        held_row, free_row = page["items"]
        self.assertEqual(held_row["holder"], "bob")
        self.assertNotIn("holder", free_row)
        row = next(line for line in brief(page).splitlines() if line.startswith("held "))
        self.assertIn("review source, holder bob", row)

    def test_invalid_paging(self):
        for limit, offset in ((0, 0), (51, 0), (1, -1)):
            with self.subTest(limit=limit, offset=offset), self.assertRaisesRegex(ValueError, "page limit"):
                help_page(state({}), "head", limit=limit, offset=offset)


class HelpInboxMailboxTests(MailboxCase):
    def test_original_request_and_resolution_through_fixed_channel(self):
        self.arrive()
        reason = "Please check the handoff."
        original = self.call("life", "--as", self.resident, "--request", "new-help", "--data",
                             json.dumps({"kind": "help", "request": "one", "reason": reason}))
        before = self.record.read()
        args = ("status", "--help-inbox", "--as", self.resident, "--limit", "1")
        page = self.call(*args)
        trace = self.call("lens", "--resident", self.resident, "--limit", "10")
        row = next(item for item in trace["events"] if item["fields"].get("request") == "one")
        self.assertEqual(row["sequence"], original["sequence"])
        event = self.call("read", "--as", self.resident, "--full", str(row["sequence"]))["event"]
        item, = page["items"]
        self.assertEqual((item["id"], item["at"], item["from"], item["reason"], item["status"]),
                         (event["data"]["request"], event["at"], event["actor"], event["data"]["reason"], "pending"))
        self.assertEqual(page["source"]["journal_head"], before[2])
        self.assertEqual(self.record.read(), before)

        self.record.append("life", CONTROLLER, {"kind": "help-resolved", "request": "one", "reason": "Answered"})
        after = self.call(*args)
        self.assertEqual((after["items"], after["page"]["total"]), ([], 0))
        self.assertNotEqual(after["source"]["journal_head"], page["source"]["journal_head"])

    def test_other_status_modes_cannot_shadow_inbox(self):
        self.arrive()
        for args in (("--tasks",), ("--since", "0"), ("--queue",), ("--after", "one")):
            with self.subTest(args=args):
                error = self.collect(self.start("status", "--help-inbox", "--as", self.resident, *args), success=False)
                self.assertIn("status --help-inbox accepts only", error)


class HelpInboxBriefTests(unittest.TestCase):
    def test_stdin_prints_assignment_links_and_paging(self):
        page = help_page(state({"one": request(0, "assigned", target_resident="bob", task="work",
                                                review_run="run-two"), "two": request(1)}),
                         "first-head", limit=1, offset=0, at=60)
        result = self.run_formatter(json.dumps(page))
        self.assertEqual(result.returncode, 0, result.stderr)
        row, footer = result.stdout.splitlines()
        self.assertIn("one [assigned, waiting 0:01:00, from alice, to bob, task work, review run-two]", row)
        self.assertIn("Shown 1 of 2 open (offset 0, next offset 1) | journal first-head at sequence 17", footer)

    def test_invalid_json_is_a_short_error(self):
        result = self.run_formatter('{"items": []}')
        self.assertEqual(result.returncode, 2)
        self.assertTrue(result.stderr.startswith("helper_inbox:"))
        self.assertEqual(len(result.stderr.splitlines()), 1)

    def run_formatter(self, raw):
        return subprocess.run([sys.executable, str(SOURCE / "scripts/helper_inbox.py"), "-"],
                              input=raw, capture_output=True, text=True, timeout=5)
