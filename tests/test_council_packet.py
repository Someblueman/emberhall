import json
import unittest
from unittest.mock import patch

from scripts import council_packet as packet


def event(seq, op, *, at=None, request=None, **data):
    return {"sequence": seq, "at": seq if at is None else at, "op": op,
            "actor": "councillor", "id": request or f"request-{seq}", "data": data}


class Pages:
    def __init__(self, events):
        self.events = events
        self.calls = []

    def __call__(self, after, limit):
        self.calls.append((after, limit))
        latest = len(self.events)
        through = min(after + limit, latest)
        return {"events": self.events[after:through], "latest": latest, "through": through}


class CouncilPacketTests(unittest.TestCase):
    @patch.object(packet.subprocess, "run")
    def test_mailbox_read_requests_full_events(self, run):
        page = Pages([event(1, "wake")])(0, 1)
        run.return_value.returncode = 0
        run.return_value.stdout = json.dumps(page)

        self.assertEqual(packet.read_mailbox("councillor", 0, 1), page)
        run.assert_called_once_with(
            ["./.house-client", "read", "--raw", "--as", "councillor",
             "--after", "0", "--limit", "1"],
            capture_output=True, text=True, encoding="utf-8",
        )

    def test_categories_and_anchors_cross_page_boundaries(self):
        report = packet.INTEGRATION_NOTICE + json.dumps({
            "actor": "councillor", "run": "run-a", "status": "rejected", "reason": "Wrong base",
        })
        pages = Pages([
            event(1, "life", kind="run-finish", run="run-a", outcome="failed", exit_code=1),
            event(2, "say", request="9c5a77af-0f1a-4995-8e52-e91c0d814569", text=report),
            event(3, "learn", lesson="keep-bytes", claim="Compare\nthe stored bytes."),
            event(4, "owner-migrate", scope="preserve-room"),
            event(5, "say", text="The review queue got stuck."),
            event(6, "say", request="mailbox-speech", text=report),
            event(7, "say", text='house-home-result-v1 {"outcome": "failed"}'),
            event(8, "review", lesson="keep-bytes", evidence="Compared the bytes."),
            event(9, "say", text="Ordinary speech."),
        ])
        with patch.object(packet, "PAGE_SIZE", 4):
            output = packet.build_packet(pages, after=0, through=8)
        self.assertEqual(pages.calls, [(0, 4), (4, 4)])
        self.assertIn("Failures (1)\n- seq:1 Run run-a ended failed (exit 1)", output)
        self.assertIn("Reviews (2)\n- seq:8 Lesson keep-bytes reviewed.", output)
        self.assertIn("- seq:2 Integration reported rejected for run run-a.", output)
        self.assertIn("Lessons (1)\n- seq:3 keep-bytes. Compare the stored bytes.", output)
        self.assertIn("Steward and enacted changes (1)\n- seq:4 Owner migrate preserve-room", output)
        self.assertIn("Possible Hearth complaints (1)\n- seq:5", output)
        self.assertNotIn("seq:6", output)
        self.assertNotIn("seq:7", output)

    def test_default_day_stops_at_cutoff_and_can_be_replayed(self):
        pages = Pages([
            event(1, "learn", at=100, lesson="start", claim="First"),
            event(2, "learn", at=100 + packet.DAY - 1, lesson="inside", claim="Before cutoff"),
            event(3, "learn", at=100 + packet.DAY, lesson="outside", claim="At cutoff"),
        ])
        self.assertEqual(packet.build_packet(pages, after=0), packet.build_packet(pages, after=0, through=2))

    def test_default_head_is_fixed_before_more_events_arrive(self):
        pages = Pages([event(seq, "wake") for seq in (1, 2, 3)])

        def advancing_reader(after, limit):
            if after:
                pages.events.append(event(4, "wake"))
            return pages(after, limit)

        with patch.object(packet, "PAGE_SIZE", 2):
            output = packet.build_packet(advancing_reader, after=0)
        self.assertIn("Scanned after 0 through 3 (3 events). Latest at first read was 3.", output)
        self.assertEqual(pages.calls, [(0, 2), (2, 1)])

    def test_crowded_section_keeps_newest_and_counts_omissions(self):
        pages = Pages([event(seq, "learn", lesson="lesson", claim="x" * 200) for seq in range(1, 41)])
        output = packet.build_packet(pages, after=0).splitlines()
        rows = [line for line in output if line.startswith("- seq:")]
        self.assertEqual(len(rows), packet.ROWS_PER_SECTION)
        self.assertTrue(rows[0].startswith("- seq:40"))
        self.assertTrue(rows[0].endswith("…"))
        self.assertTrue(rows[-1].startswith("- seq:17"))
        self.assertIn("- 16 older entries omitted. Use a narrower window to read them.", output)

    def test_hearth_excerpt_keeps_the_reason_it_was_flagged(self):
        pages = Pages([event(1, "say", text="I read the record. " * 12 + "The request is stuck.")])
        output = packet.build_packet(pages, after=0)
        self.assertIn("- seq:1 councillor: …", output)
        self.assertIn("The request is stuck.", output)

    def test_missing_page_or_end_fails_without_a_partial_packet(self):
        with self.assertRaisesRegex(ValueError, "noncontiguous"):
            packet.build_packet(Pages([event(2, "wake")]), after=0)
        with self.assertRaisesRegex(ValueError, "before requested sequence 2"):
            packet.build_packet(Pages([event(1, "wake")]), after=0, through=2)
        self.assertIn("through 0 (0 events)", packet.build_packet(Pages([]), after=0, through=0))


if __name__ == "__main__":
    unittest.main()
