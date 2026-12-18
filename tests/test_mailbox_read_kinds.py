"""Filtered catch-up through the fixed resident client and verified reader."""
from pathlib import Path
import shlex
import json
import unittest
from unittest.mock import Mock

from house import mailbox, work_metrics
from house.life import CONTROLLER
from tests.test_mailbox import MailboxCase


class ReadKindMailboxTests(MailboxCase):
    def test_large_unfiltered_page_matches_50_event_pages(self):
        self.arrive()
        start = self.record.read_state()["sequence"]
        for index in range(401):
            self.record.append("say", self.resident, {"text": f"Gap entry {index}"})

        read = ["read", "--as", self.resident]
        small = [self.call(*read, "--after", str(start + offset), "--limit", "50")
                 for offset in range(0, 400, 50)]
        large = self.call(*read, "--after", str(start), "--limit", "400")
        self.assertEqual(large["lines"], [line for page in small for line in page["lines"]])
        self.assertEqual([int(line.split(" | ")[0]) for line in large["lines"]],
                         list(range(start + 1, start + 401)))
        self.assertEqual(large["cursor"]["through"], start + 400)
        self.assertTrue(large["cursor"]["has_more"])
        remaining = self.call(*shlex.split(large["next"]))
        self.assertEqual(remaining["cursor"]["first_sequence"], start + 401)
        self.assertFalse(remaining["cursor"]["has_more"])

        resumed = self.cli(*read, "--after", str(start + 25), "--limit", "500")
        self.assertEqual([event["sequence"] for event in resumed["events"]],
                         list(range(start + 26, start + 402)))
        self.assertEqual(self.record.read_state()["residents"][self.resident]["cursor"], 0)
        self.assertIn("between 1 and 500", self.cli(*read, "--limit", "501", success=False))
        sizes = [len((json.dumps(page, sort_keys=True, indent=2) + "\n").encode())
                 for page in small + [large]]
        print(f"400 events: eight pages {sum(sizes[:8])} bytes, "
              f"first four pages {sum(sizes[:4])} bytes, one page {sizes[8]} bytes")

    def test_matching_pages_preserve_raw_events_and_compact_continuation(self):
        self.arrive()
        self.record.append("say", self.resident, {"text": "First useful line"})
        self.record.append("say", self.resident, {"text": "Second useful line"})
        self.record.append("say", self.resident, {"text": "Third useful line"})
        self.record.append("say", "alice", {"text": "Last useful line"})
        self.record.append("arrive", "another", {"name": "Another"})

        read = ["read", "--as", self.resident]
        selectors = ["--kind", "life:run-start", "--kind=say"]
        unfiltered = self.call(*read, "--raw", "--after", "0")
        expected = [event for event in unfiltered["events"]
                    if event["op"] == "say" or (event["op"] == "life"
                                                and event["data"]["kind"] == "run-start")]
        self.assertEqual(len(expected), 5)
        self.assertNotIn("kinds", unfiltered)
        raw_first = self.call(*read, "--raw", "--after", "0", "--limit", "3", *selectors)
        self.assertEqual(raw_first["events"], expected[:3])
        self.assertEqual(raw_first["through"], expected[2]["sequence"])
        self.assertTrue(raw_first["has_more"])

        compact = self.call(*read, "--after", "0", "--limit", "3", *selectors)
        self.assertEqual(compact["source"]["after"], 0)
        self.assertEqual(compact["cursor"]["through"], raw_first["through"])
        self.assertEqual(compact["cursor"]["gaps"], [])
        self.assertTrue(compact["cursor"]["has_more"])
        last = self.call(*shlex.split(compact["next"]))
        self.assertEqual(last["kinds"], ["life:run-start", "say"])
        self.assertEqual([int(line.split(" | ")[0]) for line in last["lines"]],
                         [event["sequence"] for event in expected[3:]])
        self.assertEqual(last["cursor"]["through"], unfiltered["latest"])
        self.assertFalse(last["cursor"]["has_more"])
        self.assertIsNone(last["next"])
        self.assertEqual(self.record.read_state()["residents"][self.resident]["cursor"], 0)

    def test_integration_notice_selector_matches_exact_prefix_across_pages(self):
        self.arrive()
        messages = [
            "Discussing house-integration-v1 {}",
            'house-integration-v1 {"status":"reviewed"}',
            "house-integration-v10 {}",
            'house-integration-v1{"status":"reviewed"}',
            'house-integration-v1 {"status":"integrated"}',
            "An unrelated statement",
        ]
        for message in messages:
            self.record.append("say", self.resident, {"text": message})

        read = ["read", "--as", self.resident, "--raw"]
        all_statements = self.call(*read, "--after", "0", "--kind", "say")
        self.assertEqual([event["data"]["text"] for event in all_statements["events"]], messages)
        selector = ["--kind", "say:house-integration-v1"]
        first = self.call(*read, "--after", "0", "--limit", "1", *selector)
        self.assertEqual(first["events"], all_statements["events"][1:2])
        self.assertEqual(first["through"], first["events"][0]["sequence"])
        self.assertTrue(first["has_more"])

        last = self.call(*read, "--after", str(first["through"]), *selector)
        self.assertEqual(last["events"], all_statements["events"][4:5])
        self.assertEqual(last["through"], all_statements["through"])
        self.assertFalse(last["has_more"])

    def test_controller_notice_selectors_exclude_resident_and_prefix_lookalikes(self):
        self.arrive()
        assignment = work_metrics.ASSIGNMENT_PREFIX
        timing = work_metrics.WAIT_PREFIX
        self.record.append("say", self.resident, {"text": assignment + "{}"})
        self.record.append("say", CONTROLLER, {"text": assignment.rstrip() + "0 {}"})
        self.record.append("say", CONTROLLER, {"text": assignment + "{}"})
        self.record.append("say", CONTROLLER, {"text": timing + "{}"})

        read = ["read", "--as", self.resident, "--raw", "--limit", "1",
                "--kind", "say:" + assignment.rstrip(), "--kind", "say:" + timing.rstrip()]
        first = self.call(*read, "--after", "0")
        self.assertEqual([e["data"]["text"] for e in first["events"]], [assignment + "{}"])
        self.assertTrue(first["has_more"])
        last = self.call(*read, "--after", str(first["through"]))
        self.assertEqual([e["data"]["text"] for e in last["events"]], [timing + "{}"])
        self.assertFalse(last["has_more"])


class ReadKindScanTests(unittest.TestCase):
    def test_empty_scan_is_bounded_and_resumes_before_first_match(self):
        resident = "alice"
        limit = mailbox.READ_SCAN_LIMIT
        latest = limit + 2
        record = Mock()

        def read_page(actor, *, after, limit):
            self.assertEqual(actor, resident)
            self.assertLessEqual(limit, 200)
            through = min(after + limit, latest)
            events = [{"sequence": seq, "op": "life" if seq < latest else "finish",
                       "actor": resident, "data": {}}
                      for seq in range(after + 1, through + 1)]
            return {"through": through, "latest": latest, "has_more": through < latest,
                    "events": events}, "verified-head"

        record.read_page.side_effect = read_page
        args = self.parse("--after", "0", "--slim", "--kind", "finish")
        first = mailbox.read_by_kind(record, args)
        self.assertEqual(first["lines"], [])
        self.assertEqual(first["cursor"]["through"], limit)
        self.assertTrue(first["cursor"]["has_more"])
        self.assertEqual(sum(call.kwargs["limit"] for call in record.read_page.call_args_list), limit)

        last = mailbox.read_by_kind(record, self.parse(*shlex.split(first["next"])[3:]))
        self.assertEqual(last["lines"], [f"{latest} | finish | {resident}"])
        self.assertEqual(last["source"]["after"], limit)
        self.assertFalse(last["cursor"]["has_more"])

    def test_rejects_malformed_kinds_and_incompatible_modes(self):
        for flags in (("--kind", "life:"), ("--kind", "say", "--tail"),
                      ("--full", "1", "--kind", "say")):
            with self.subTest(flags=flags), self.assertRaisesRegex(ValueError, "read --kind"):
                self.parse(*flags)

    def parse(self, *args):
        return mailbox.parse(["read", "--as", "alice", *args], Path("repo"), Path("room"), "alice")
