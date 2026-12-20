"""Filtered waiting: one blocking request until the asked-for event appears."""
import json
import time
import unittest
from unittest.mock import patch

from house import mailbox
from house.__main__ import parser, run
from house.life import CONTROLLER
from tests.test_mailbox import MailboxCase


NOTICE = "say:house-integration-v1"


def notice(record, resident):
    """A selector-distinct event: an integration notice say."""
    reply = record.append("say", resident, {"text": 'house-integration-v1 {"ok":true}'})
    return reply["sequence"]


class FilteredWaitParseTests(MailboxCase):
    def parse(self, *argv):
        return mailbox.parse(list(argv), self.repo, self.workspace, self.resident)

    def test_wait_accepts_repeatable_kind_and_skip_bookkeeping(self):
        self.arrive()
        args = self.parse("wait", "--as", self.resident, "--after", "0", "--seconds", "30",
                          "--kind", "say", "--kind=" + NOTICE)
        self.assertEqual(args.kinds, ["say", NOTICE])
        self.assertFalse(args.skip_bookkeeping)
        args = self.parse("wait", "--as", self.resident, "--after", "0", "--skip-bookkeeping")
        self.assertEqual(args.kinds, [])
        self.assertTrue(args.skip_bookkeeping)

    def test_wait_rejects_invalid_kind_and_skip_with_kind(self):
        self.arrive()
        for extra in (("--kind", "say:BAD_KIND"), ("--kind", ".."), ("--kind", "a" * 101)):
            with self.assertRaisesRegex(ValueError, "wait --kind"):
                self.parse("wait", "--as", self.resident, "--after", "0", *extra)
        with self.assertRaisesRegex(ValueError, "cannot be combined with --kind"):
            self.parse("wait", "--as", self.resident, "--after", "0",
                       "--kind", "say", "--skip-bookkeeping")

    def test_unfiltered_wait_parse_is_unchanged(self):
        self.arrive()
        args = self.parse("wait", "--as", self.resident, "--after", "0", "--seconds", "5")
        self.assertEqual(args.kinds, [])
        self.assertFalse(args.skip_bookkeeping)


class FilteredWaitScanTests(MailboxCase):
    def scan(self, *kinds, after=0, skip_bookkeeping=False, scan_after=None):
        scan_after = after if scan_after is None else scan_after
        return mailbox.wait_first_match(
            self.record, self.resident, after, scan_after, list(kinds), skip_bookkeeping,
            through=self.record.read_state()["sequence"])

    def test_matching_after_many_skipped_events(self):
        self.arrive()
        for index in range(300):
            self.record.append("say", CONTROLLER, {"text": f"Chatter {index}"})
        target = notice(self.record, self.resident)
        event, cursor = self.scan(NOTICE)
        self.assertIsNotNone(event)
        self.assertEqual(event["sequence"], target)
        self.assertEqual(cursor, target)
        self.assertEqual(self.record.read_state()["residents"][self.resident]["cursor"], 0)

    def test_heartbeat_noise_returns_no_match_and_moves_scan_forward(self):
        self.arrive()
        baseline = self.record.read_state()["sequence"]
        for _ in range(5):
            self.record.append("say", CONTROLLER, {"text": "house-mailbox-time-v1: tick"})
        through = self.record.read_state()["sequence"]
        event, cursor = self.scan(NOTICE)
        self.assertIsNone(event)
        self.assertEqual(cursor, through)
        self.assertGreater(cursor, baseline)

    def test_integration_prefix_matches_only_exact_prefix(self):
        self.arrive()
        self.record.append("say", self.resident, {"text": "house-integration-v10 {}"})
        self.record.append("say", self.resident, {"text": 'house-integration-v1 {"x":1}'})
        event, _ = self.scan(NOTICE)
        self.assertIsNotNone(event)
        self.assertEqual(event["sequence"], self.record.read_state()["sequence"])

    def test_skip_bookkeeping_matches_first_useful_event(self):
        self.arrive()
        baseline = self.record.read_state()["sequence"]
        self.record.append("say", CONTROLLER, {"text": 'house-mailbox-time-v1 {"run": "x"}'})
        useful = self.record.append("say", self.resident, {"text": "Answer ready"})["sequence"]
        event, _ = self.scan(after=baseline, skip_bookkeeping=True)
        self.assertIsNotNone(event)
        self.assertEqual(event["sequence"], useful)

    def test_scan_cursor_resumes_without_rescanning(self):
        self.arrive()
        self.record.append("say", CONTROLLER, {"text": 'house-integration-v1 {"early":1}'})
        mid_cursor = self.record.read_state()["sequence"]
        for _ in range(10):
            self.record.append("say", CONTROLLER, {"text": "noise"})
        target = notice(self.record, self.resident)
        event, cursor = self.scan(NOTICE, scan_after=mid_cursor)
        self.assertIsNotNone(event)
        self.assertEqual(event["sequence"], target)
        self.assertGreater(cursor, mid_cursor)


class FilteredWaitProcessTests(MailboxCase):
    def test_direct_wait_drains_snapshot_after_expiry(self):
        self.arrive()
        baseline = self.record.read_state()["sequence"]
        for _ in range(2):
            self.record.append("say", CONTROLLER, {"text": "noise"})
        target = notice(self.record, self.resident)
        args = parser().parse_args(["--repo", str(self.repo), "wait", "--as", self.resident,
                                   "--after", str(baseline), "--seconds", "1", "--kind", NOTICE])
        with patch.object(mailbox, "READ_SCAN_LIMIT", 2), patch(
            "house.__main__.time.monotonic", side_effect=[0, 2]
        ):
            result = run(args, record=self.record)
        self.assertTrue(result["matched"])
        self.assertEqual(result["sequence"], target)
        self.assertEqual(self.record.read_state()["residents"][self.resident]["cursor"], 0)

    def test_present_match_returns_immediately_without_waiting_full_deadline(self):
        self.arrive()
        target = notice(self.record, self.resident)
        started = time.monotonic()
        result = self.call("wait", "--as", self.resident, "--after", "0", "--seconds", "30",
                           "--kind", NOTICE)
        self.assertTrue(result["matched"])
        self.assertEqual(result["sequence"], target)
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual(self.record.read_state()["residents"][self.resident]["cursor"], 0)

    def test_noise_then_timeout_reports_no_match(self):
        self.arrive()
        baseline = self.record.read_state()["sequence"]
        for _ in range(3):
            self.record.append("say", CONTROLLER, {"text": "house-mailbox-time-v1: tick"})
        started = time.monotonic()
        result = self.call("wait", "--as", self.resident, "--after", str(baseline),
                           "--seconds", "1", "--kind", NOTICE)
        self.assertFalse(result["matched"])
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual(result["through"], self.record.read_state()["sequence"])

    def test_noise_then_match_during_wait(self):
        self.arrive()
        baseline = self.record.read_state()["sequence"]
        waiting = self.start("wait", "--as", self.resident, "--after", str(baseline),
                             "--seconds", "30", "--kind", NOTICE)
        deadline = time.monotonic() + 5
        while not list(self.requests.glob("*.json")) and time.monotonic() < deadline:
            time.sleep(0.01)
        for _ in range(3):
            mailbox.service(self.record, self.private, self.run)
            self.record.append("say", CONTROLLER, {"text": "house-mailbox-time-v1: tick"})
        target = notice(self.record, self.resident)
        result = self.collect(waiting)
        self.assertTrue(result["matched"])
        self.assertEqual(result["sequence"], target)

    def test_expired_wait_drains_snapshot_across_service_passes(self):
        self.arrive()
        for match_in_snapshot in (True, False):
            with self.subTest(match_in_snapshot=match_in_snapshot):
                baseline = self.record.read_state()["sequence"]
                key = self.raw(["wait", "--as", self.resident, "--after", str(baseline),
                                "--seconds", "30", "--kind", NOTICE])
                response = self.responses / (key + ".json")
                mailbox.service(self.record, self.private, self.run)
                self.assertFalse(response.exists())

                for _ in range(3):
                    self.record.append("say", CONTROLLER, {"text": "noise"})
                target = notice(self.record, self.resident) if match_in_snapshot else None
                cutoff = self.record.read_state()["sequence"]
                expired = time.time() + 60
                with patch.object(mailbox, "READ_SCAN_LIMIT", 2), patch.object(
                    mailbox.time, "time", return_value=expired
                ):
                    mailbox.service(self.record, self.private, self.run)
                    self.assertFalse(response.exists())
                    notice(self.record, self.resident)
                    mailbox.service(self.record, self.private, self.run)

                result = json.loads(response.read_text())["result"]
                self.assertEqual(result["matched"], match_in_snapshot)
                self.assertEqual(result.get("sequence"), target)
                self.assertEqual(result["through"], cutoff)
                self.assertEqual(self.record.read_state()["residents"][self.resident]["cursor"], 0)

    def test_replayed_request_returns_cached_match_and_keeps_scan_cursor(self):
        self.arrive()
        notice(self.record, self.resident)
        key = "a" * 64
        argv = ["wait", "--as", self.resident, "--after", "0", "--seconds", "30",
                "--kind", NOTICE]
        self.raw(argv, key)
        saved_path = self.private / self.run / "mailbox" / (key + ".json")
        for _ in range(3):
            mailbox.service(self.record, self.private, self.run)
        saved = json.loads(saved_path.read_text())
        self.assertIn("scan_after", saved)
        first = json.loads((self.responses / (key + ".json")).read_text())
        self.assertTrue(first["ok"])
        first_result = first["result"]
        # Redeliver the same request id: the saved response replays as-is.
        (self.responses / (key + ".json")).unlink()
        self.raw(argv, key)
        for _ in range(3):
            mailbox.service(self.record, self.private, self.run)
        second = json.loads((self.responses / (key + ".json")).read_text())
        self.assertTrue(second["ok"])
        self.assertEqual(second["result"], first_result)


if __name__ == "__main__":
    unittest.main()
