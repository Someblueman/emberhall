"""Status snapshot checks through the normal CLI and fixed mailbox."""

import base64
import hashlib
import json
from unittest.mock import patch

from house import mailbox
from house.__main__ import briefing
from tests.support import HouseCase
from tests.test_mailbox import MailboxCase


class StatusSnapshotCLITests(HouseCase):
    def test_page_matches_normal_cli_bytes_and_checks_options(self):
        normal = self.process("status")
        out, err = normal.communicate(timeout=10)
        self.assertEqual(normal.returncode, 0, err)
        page = self.cli("status", "--snapshot")
        self.assertEqual(base64.b64decode(page["data_base64"]), out.encode())
        self.assertIsNone(page["continuation"])
        for options in (("--tasks",), ("--offset", "0"), ("--idea", "alpha"), ("bad-token",)):
            error = self.cli("status", "--snapshot", *options, success=False)
            self.assertIn("status", error)


class StatusSnapshotMailboxTests(MailboxCase):
    def raw_reply(self, *args):
        request_id = self.raw(list(args))
        mailbox.service(self.record, self.private, self.run)
        raw = (self.responses / (request_id + ".json")).read_bytes()
        self.assertLess(len(raw), mailbox.MAX_RESPONSE)
        return json.loads(raw)

    def raw_bytes(self, *args):
        request_id = self.raw(list(args))
        mailbox.service(self.record, self.private, self.run)
        return (self.responses / (request_id + ".json")).read_bytes()

    def test_large_single_record_round_trips_through_bounded_mailbox_replies(self):
        original = briefing(self.record.read_state())
        # One oversized record also rules out a design that pages only by rows.
        original["life"]["oversized"] = "λ" * (mailbox.MAX_RESPONSE // 6 + 1000)
        expected = (json.dumps(original, indent=2, sort_keys=True) + "\n").encode()
        self.assertGreater(len(expected), mailbox.MAX_RESPONSE)
        head = self.record.read()[2]
        output = bytearray()
        with patch("house.__main__.briefing", return_value=original):
            raw = self.raw_bytes("status")
            # Bare status answers with a compact summary instead of erroring.
            self.assertLess(len(raw), 8192)
            full = json.loads(raw)
            self.assertTrue(full["ok"], full.get("error"))
            page = full["result"]
            self.assertEqual(page["head"], head)
            self.assertEqual(page["total_bytes"], len(expected))
            self.assertEqual(page["sha256"], hashlib.sha256(expected).hexdigest())
            self.assertNotIn("data_base64", page)
            self.assertTrue(page["summary"])
            self.assertIn("status --snapshot", page["retry"])
            cursor = page["continuation"]
            command = ["status", "--snapshot", cursor] if cursor else []
            while command:
                response = self.raw_reply(*command)
                self.assertTrue(response["ok"], response.get("error"))
                page = response["result"]
                self.assertEqual(page["head"], head)
                self.assertEqual(page["total_bytes"], len(expected))
                self.assertEqual(page["offset"], len(output))
                output.extend(base64.b64decode(page["data_base64"], validate=True))
                cursor = page["continuation"]
                command = ["status", "--snapshot", cursor] if cursor else []
        # The retry through the cursor returns the exact paged status bytes.
        self.assertEqual(bytes(output), expected)
        self.assertEqual(page["sha256"], hashlib.sha256(expected).hexdigest())
        self.assertEqual(self.record.read()[2], head)

    def test_compact_summary_cursor_refuses_after_head_change(self):
        original = briefing(self.record.read_state())
        original["life"]["oversized"] = "λ" * (mailbox.MAX_RESPONSE // 6 + 1000)
        with patch("house.__main__.briefing", return_value=original):
            summary = self.raw_reply("status")["result"]
            cursor = summary["continuation"]
            self.assertIsNotNone(cursor)
        self.record.append("say", "alice", {"text": "head moves on"})
        stale = self.raw_reply("status", "--snapshot", cursor)
        self.assertFalse(stale["ok"])
        self.assertIn("head changed", stale["error"])

    def test_oversized_shelf_keeps_bound_error(self):
        # The shelf page (~2.3KB) exceeds a bound the ~250B error reply fits:
        # --shelf must keep the bound error, never the compact summary.
        with patch.object(mailbox, "MAX_RESPONSE", 1000):
            response = self.raw_reply("status", "--shelf")
            self.assertFalse(response["ok"])
            self.assertIn("response exceeds mailbox bound", response["error"])

    def test_lease_observation_is_pinned_and_head_changes_are_refused(self):
        self.record.append("task", "alice", {
            "task": "work", "title": "Work", "description": "A bounded test",
        })
        self.record.append("claim", "alice", {
            "task": "work", "expect": 0, "token": "test-token", "seconds": 30,
        })
        until = self.record.read_state()["tasks"]["work"]["until"]
        with patch("house.status_snapshot.PAGE_BYTES", 128):
            with patch("house.status_snapshot.time.time", return_value=until - 1):
                first = self.raw_reply("status", "--snapshot")["result"]
            token = first["continuation"]
            self.assertIsNotNone(token)
            with patch("house.status_snapshot.time.time", return_value=until + 1):
                second = self.raw_reply("status", "--snapshot", token)["result"]
                fresh = self.raw_reply("status", "--snapshot")["result"]
            self.assertEqual(first["sha256"], second["sha256"])
            self.assertNotEqual(second["sha256"], fresh["sha256"])
            self.record.append("say", "alice", {"text": "An intervening event"})
            stale = self.raw_reply("status", "--snapshot", token)
            self.assertFalse(stale["ok"])
            self.assertIn("head changed", stale["error"])
