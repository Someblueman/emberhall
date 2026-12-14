"""Bounded Morning Round snapshots, one-probe reporting, and incident replay."""
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import Mock, patch

from house.__main__ import run
from house.home import LOW_DISK_BYTES
from house.mailbox import parse, service
from house.morning_round import MAX_REPLY_BYTES, covered_measures, disk_line, health_snapshot, report, review_clock_measures, review_wait, session_cost
from house.pulse import recent_session_inputs
from scripts.morning_round import PROBE_TIMEOUT, probe
from tests.support import SOURCE
from tests.test_mailbox import MailboxCase


def snapshot_fixture():
    return {
        "residents": {"resident": {"cursor": 12}},
        "sequence": 42,
        "at": 100,
        "tasks": {
            "ready": {"status": "open", "ready": True},
            "unqueued": {"status": "open"},
            "expired": {"status": "claimed", "ready": True, "until": 200},
            "active": {"status": "claimed", "ready": True, "until": 201},
            **{str(i): {"status": "done", "description": "private detail" * 100}
               for i in range(500)},
        },
        "shelf": {
            "ideas": {"waiting": {"status": "shelved"}, "past": {"status": "graveyard"}},
            "choices": {"voting": {"status": "open"}, "past": {"status": "closed"}},
            "projects": {"building": {"status": "active"}, "past": {"status": "done"}},
        },
    }


class MorningRoundTests(unittest.TestCase):
    def test_verified_projection_is_bounded_and_keeps_ready_and_expired_separate(self):
        root = Path.cwd()
        record = Mock(root=root, common=root / ".git")
        record.ref.return_value = "a" * 40
        record.read_state.return_value = snapshot_fixture()
        args = parse(["status", "--morning-round", "--as", "resident"], root, root, "resident")
        with patch("house.morning_round.time.time", return_value=200), \
                patch("house.morning_round.shutil.disk_usage") as usage:
            usage.return_value.free = LOW_DISK_BYTES - 1
            result = run(args, record=record)
        usage.assert_called_once_with(record.common)
        record.read_state.assert_called_once_with()
        record.read.assert_not_called()
        record.read_page.assert_not_called()
        self.assertEqual((42, 100, 200),
                         (result["sequence"], result["last_event_at"], result["observed_at"]))
        self.assertEqual((1, 1, 1, 1, 1), tuple(result[field] for field in
                         ("ready", "expired", "shelved", "open_choices", "active_projects")))
        body = (json.dumps(result, indent=2) + "\n").encode()
        self.assertLessEqual(len(body), MAX_REPLY_BYTES)
        self.assertNotIn(b"private detail", body)
        lines, attention = report(result, "One probe.")
        self.assertTrue(attention)
        self.assertIn("below the warning floor", lines[2])
        self.assertIn("Ready tasks 1. Expired claims 1.", lines[3])

    def test_pulse_numbers_come_from_runs_install_queue_and_review_requests(self):
        state = snapshot_fixture()
        del state["tasks"]["expired"]
        state["life"] = {
            "runs": {
                "old": {"status": "completed", "ended_sequence": 1, "usage": {"input_tokens": 100}},
                "mid": {"status": "completed", "ended_sequence": 2, "usage": {"input_tokens": 300}},
                "new": {"status": "completed", "ended_sequence": 3, "usage": {"input_tokens": 200}},
                "launched": {"status": "launched", "ended_sequence": 4, "usage": {"input_tokens": 99999}},
                "quiet": {"status": "completed", "ended_sequence": 5, "usage": {}},
            },
            "requests": {
                "review-a": {"status": "pending", "review_run": "run-a", "at": 120},
                "review-b": {"status": "assigned", "review_run": "run-b", "at": 170},
                "note": {"status": "pending", "target_resident": "resident", "at": 130},
                "resolved": {"status": "resolved", "review_run": "run-c", "at": 110},
            },
        }
        state["maintenance"] = {"review_install": {"request": "review-install:run-a"}}
        with patch("house.morning_round.time.time", return_value=200), \
                patch("house.morning_round.shutil.disk_usage") as usage:
            usage.return_value.free = LOW_DISK_BYTES + 7_000_000_000
            result = health_snapshot(state, "a" * 40, "resident", Path("."))
        self.assertEqual((200, 3, 1, 2, 80),
                         (result["session_median"], result["session_runs"], result["install_queued"],
                          result["waiting_reviews"], result["oldest_review_wait"]))
        body = (json.dumps(result, indent=2) + "\n").encode()
        self.assertLessEqual(len(body), MAX_REPLY_BYTES)
        lines, attention = report(result, "One probe.")
        self.assertFalse(attention)
        self.assertIn("Recent session median input 200 tokens (3 of 4 finished sessions reporting).", lines[3])
        self.assertIn("Install queue 1. Reviews waiting 2, oldest 80 seconds.", lines[3])

    def test_pulse_shares_the_input_window_and_keeps_total_usage_separate(self):
        state = snapshot_fixture()
        del state["tasks"]["expired"]
        runs = {str(n): {"status": "completed", "ended_sequence": n, "usage": {"total_tokens": n * 10}}
                for n in range(1, 24)}
        runs["23"]["usage"].clear()
        runs["active"] = {"status": "active", "usage": {"input_tokens": 999, "total_tokens": 999}}
        for sequence, tokens in ((1, 100), (2, 100), (21, 0), (22, 25)):
            runs[str(sequence)]["usage"]["input_tokens"] = tokens
        state["life"] = {"runs": runs, "requests": {
            "pending": {"status": "pending", "review_run": "run-a", "at": 0},
        }}
        state["maintenance"] = {"review_install": {"request": "review-install:run-b"}}
        with patch("house.morning_round.time.time", return_value=200), \
                patch("house.morning_round.shutil.disk_usage") as usage:
            usage.return_value.free = LOW_DISK_BYTES + 7_000_000_000
            result = health_snapshot(state, "a" * 40, "resident", Path("."))
            inputs = recent_session_inputs(state)
            for sequence in (21, 22):
                del runs[str(sequence)]["usage"]["input_tokens"]
            without_inputs = health_snapshot(state, "a" * 40, "resident", Path("."))

        self.assertEqual((12.5, 2, 20), tuple(inputs[field] for field in
                         ("median_input_tokens", "reported_sessions", "finished_sessions")))
        self.assertEqual((12.5, 2, 20), tuple(result[field] for field in
                         ("session_median", "session_runs", "session_finished")))
        self.assertEqual((125, 20), (result["median_session_tokens"], result["runs_sampled"]))
        self.assertEqual((None, 0, 20), tuple(without_inputs[field] for field in
                         ("session_median", "session_runs", "session_finished")))
        for snapshot, median, reported in ((result, "12.5", 2), (without_inputs, "unknown", 0)):
            with self.subTest(reported=reported):
                lines, attention = report(snapshot, "One probe.")
                self.assertFalse(attention)
                self.assertIn(f"Recent session median input {median} tokens "
                              f"({reported} of 20 finished sessions reporting).", lines[3])
                self.assertIn("Median total 125 tokens over 20 reporting sessions.", lines[3])
                self.assertIn("Ready tasks 1.", lines[3])
                self.assertIn("Install queue 1. Reviews waiting 1, oldest 200 seconds.", lines[3])
                self.assertLessEqual(len((json.dumps(snapshot, indent=2) + "\n").encode()), MAX_REPLY_BYTES)

    def test_pulse_distinguishes_missing_review_history_from_an_empty_queue(self):
        state = snapshot_fixture()
        del state["tasks"]["expired"]
        self.assertEqual((None, 0), session_cost(state))
        self.assertEqual((None, None), review_wait(state, 200))
        self.assertEqual((0, None), review_wait({"life": {"requests": {}}}, 200))
        with patch("house.morning_round.time.time", return_value=200), \
                patch("house.morning_round.shutil.disk_usage") as usage:
            usage.return_value.free = LOW_DISK_BYTES + 7_000_000_000
            missing = health_snapshot(state, "a" * 40, "resident", Path("."))
            state["life"] = {"requests": {}}
            empty = health_snapshot(state, "a" * 40, "resident", Path("."))
        lines, attention = report(missing, "One probe.")
        self.assertTrue(attention)
        self.assertIn("Install queue 0. Reviews waiting unknown.", lines[3])
        lines, attention = report(empty, "One probe.")
        self.assertFalse(attention)
        self.assertIn("Install queue 0. Reviews waiting 0.", lines[3])

    def test_resident_binding_and_status_mode_validation(self):
        root = Path.cwd()
        with self.assertRaisesRegex(ValueError, "another resident"):
            parse(["status", "--morning-round", "--as", "ghost"], root, root, "resident")
        record = Mock(root=root, common=root / ".git")
        record.ref.return_value = "a" * 40
        record.read_state.return_value = snapshot_fixture()
        for options, message in (
            ([], "known resident"),
            (["--as", "ghost"], "known resident"),
            (["--as", "resident", "--tasks"], "other status options"),
        ):
            args = parse(["status", "--morning-round", *options], root, root, options[1] if options else "resident")
            with self.assertRaisesRegex(ValueError, message):
                run(args, record=record)

    def test_unavailable_disk_and_shelf_remain_unknown(self):
        state = snapshot_fixture()
        del state["shelf"]
        with patch("house.morning_round.shutil.disk_usage", side_effect=OSError):
            result = health_snapshot(state, "a" * 40, "resident", Path("."))
        self.assertIsNone(result["free_bytes"])
        self.assertEqual(result["warning_floor_bytes"], LOW_DISK_BYTES)
        lines, attention = report(result, "One probe.")
        self.assertTrue(attention)
        self.assertIn("Verified record", lines[0])
        self.assertIn("Free bytes unknown", lines[2])
        self.assertIn("Shelf counts unknown", lines[3])

    def test_quiet_verified_read_can_be_healthy_with_a_week_of_storage_buffer(self):
        snapshot = {
            "observed_at": 86400 * 365, "last_event_at": 100, "sequence": 42,
            "free_bytes": LOW_DISK_BYTES + 7_000_000_000,
            "warning_floor_bytes": LOW_DISK_BYTES,
            "ready": 0, "expired": 0, "shelved": 0, "open_choices": 0, "active_projects": 0,
        }
        lines, attention = report(snapshot, "One probe.")
        self.assertFalse(attention)
        self.assertIn("Verified record", lines[0])
        self.assertIn("Last event 42 at 1970-01-01T00:01:40+00:00", lines[0])
        self.assertIn("meets the warning floor", lines[2])

    def test_storage_advisory_warns_before_the_wake_pause(self):
        for buffer in (0, 6_999_999_999):
            with self.subTest(buffer=buffer):
                line, attention = disk_line({
                    "free_bytes": LOW_DISK_BYTES + buffer,
                    "warning_floor_bytes": LOW_DISK_BYTES,
                })
                self.assertTrue(attention)
                self.assertIn("mailbox growth seen before packing", line)
                self.assertIn("before new wakes pause would last less than a week", line)

    def test_failed_probes_stay_failed_without_retry(self):
        results = (
            (subprocess.TimeoutExpired("fixture", PROBE_TIMEOUT), "timed out"),
            (subprocess.CompletedProcess([], 2, b"", b"rejected"), "failed"),
            (subprocess.CompletedProcess([], 0, b"broken", b""), "unreadable"),
            (subprocess.CompletedProcess([], 0, b" " * (MAX_REPLY_BYTES + 1), b""), "size limit"),
        )
        for result, message in results:
            with self.subTest(message=message), patch("scripts.morning_round.subprocess.run") as call:
                if isinstance(result, Exception):
                    call.side_effect = result
                else:
                    call.return_value = result
                snapshot, mailbox = probe(Path("fixture"), "resident")
                call.assert_called_once()
                self.assertIsNone(snapshot)
                lines, attention = report(snapshot, mailbox, checked_at=200)
                self.assertTrue(attention)
                self.assertIn("Record read failed", lines[0])
                self.assertIn(message, lines[1])
                self.assertIn("one probe", lines[1])

    def test_review_clock_measures_show_last_30_without_a_separate_command(self):
        state = snapshot_fixture()
        hour = 3600
        state["at"] = 7 * hour
        state["life"] = {
            "runs": {
                "rev-1": {"status": "completed", "ended_sequence": 11, "help_request": "quick", "started_sequence": 10, "started_at": 2 * hour,
                          "review": {"target": "builder-quick", "outcome": "approved", "decided_at": 3 * hour}},
                "rev-2": {"status": "active", "help_request": "pending", "started_sequence": 20, "started_at": 3 * hour,
                          "review": {"target": "builder-pending", "deadline": 6 * hour}},
            },
            "requests": {
                "quick": {"review_run": "builder-quick", "status": "resolved", "resolved_at": 3 * hour, "at": 2 * hour},
                "pending": {"review_run": "builder-pending", "status": "assigned", "at": 3 * hour},
            },
        }
        state["tasks"] = {}
        with patch("house.morning_round.time.time", return_value=7 * hour), \
                patch("house.morning_round.shutil.disk_usage") as usage:
            usage.return_value.free = LOW_DISK_BYTES + 7_000_000_000
            result = health_snapshot(state, "a" * 40, "resident", Path("."))
        self.assertEqual((2, 1, 1), (result["review_clock_total"], result["review_clock_decided"],
                                     result["review_clock_pending"]))
        self.assertEqual(result["review_clock_share"], 0.5)
        self.assertEqual(result["review_clock_median_hours"], 1.0)
        body = (json.dumps(result, indent=2) + "\n").encode()
        self.assertLessEqual(len(body), MAX_REPLY_BYTES)
        lines, attention = report(result, "One probe.")
        self.assertEqual(len(lines), 4)
        self.assertIn("Review clock last 2: 1 decided, 50% without decision, median 1.00 hours, builder wait", lines[3])

    def test_review_clock_unknown_when_state_cannot_be_measured(self):
        state = snapshot_fixture()
        del state["at"]
        measures = review_clock_measures(state)
        self.assertEqual((None, None, None), (measures["total"], measures["share_without_decision"],
                                              measures["builder_wait_hours"]))
        self.assertIn("Review clock unknown.", report({
            "observed_at": 1, "last_event_at": 1, "sequence": 1, "ready": 0, "expired": 0,
            "shelved": 0, "open_choices": 0, "active_projects": 0, "free_bytes": LOW_DISK_BYTES + 7_000_000_000,
            "warning_floor_bytes": LOW_DISK_BYTES, "session_median": 1, "install_queued": 0,
            "waiting_reviews": 0, "expired_reviews": 0,
        }, "Mailbox.")[0][3])

    def covered_state(self, *, at=1000.0, covered_by="p1", closed_at=900.0):
        return {
            "sequence": 100, "at": at, "tasks": {},
            "maintenance": {"migrations": {}},
            "shelf": {
                "ideas": {"h1": {"status": "shelved", "scale": "house"}},
                "projects": {"p1": {"status": "active", "slot": "house", "started_sequence": 10, "deadline": 1000000.0}},
                "choices": {}, "needs": {},
                "rounds": {"r1": {"status": "released", "covered_by": covered_by, "owner": "res",
                                  "closed_at": closed_at, "closed_sequence": 90, "started_sequence": 80}},
                "explorer": None, "generation": 1,
            },
            "life": {"runs": {} },
        }

    def test_covered_measures_show_active_delay_and_explorer_tokens(self):
        state = self.covered_state(at=1000.0)
        state["life"]["runs"] = {
            "e1": {"status": "completed", "explore_generation": 1, "usage": {"total_tokens": 1000}},
            "e2": {"status": "completed", "explore_generation": 1, "usage": {"total_tokens": 500}},
            "w1": {"status": "completed", "usage": {"total_tokens": 99999}},
        }
        measures = covered_measures(state, 1000.0)
        self.assertEqual((1, 1, 1, 1500), (measures["active"], measures["releases"],
                                            measures["launches"], measures["tokens"]))
        self.assertEqual(measures["remaining_seconds"], 1700)
        self.assertIn("Covered hold 1,700 seconds", report({
            "observed_at": 1, "last_event_at": 1, "sequence": 1, "ready": 0, "expired": 0,
            "shelved": 0, "open_choices": 0, "active_projects": 0, "free_bytes": LOW_DISK_BYTES + 7_000_000_000,
            "warning_floor_bytes": LOW_DISK_BYTES, "session_median": 1, "install_queued": 0,
            "waiting_reviews": 0, "expired_reviews": 0,
            "covered_active": 1, "covered_remaining": 1700, "covered_releases": 1,
            "explorer_launches": 1, "explorer_tokens": 1500,
        }, "Mailbox.")[0][3])

    def test_covered_measures_no_hold_after_expiry(self):
        state = self.covered_state(at=5000.0)
        measures = covered_measures(state, 5000.0)
        self.assertEqual((0, 0), (measures["active"], measures["remaining_seconds"]))
        self.assertEqual((1, 1), (measures["releases"], measures["launches"]))

    def test_covered_measures_unknown_without_shelf(self):
        measures = covered_measures({"life": {"runs": {}}}, 1000.0)
        self.assertEqual((None, None, None), (measures["active"], measures["launches"], measures["tokens"]))

    def test_incident_replay_names_the_fault_without_inventing_readings(self):
        replay = subprocess.run([sys.executable, "scripts/morning_round.py", "replay"],
                                cwd=SOURCE, capture_output=True, text=True, timeout=5)
        self.assertEqual(replay.returncode, 1, replay.stderr)
        record, mailbox, disk, work = replay.stdout.splitlines()
        self.assertIn("Historical replay for 2026-11-29", record)
        self.assertIn("Observation time unknown", record)
        self.assertIn("time and reply size unknown", mailbox)
        self.assertIn("Disk needs attention. The disk filled. Free bytes unknown.", disk)
        self.assertIn("Expired claims unknown", work)


class MorningRoundMailboxTests(MailboxCase):
    def test_script_makes_one_read_through_a_fixed_client(self):
        self.arrive()
        before = self.record.read_state()
        before_replies = set(self.responses.glob("*.json"))
        process = subprocess.Popen(
            [sys.executable, str(SOURCE / "scripts/morning_round.py"), "check", "--as", self.resident],
            cwd=self.workspace, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.addCleanup(lambda: process.kill() if process.poll() is None else None)
        deadline = time.monotonic() + 8
        with patch("house.morning_round.shutil.disk_usage") as usage:
            usage.return_value.free = LOW_DISK_BYTES + 2**30
            while process.poll() is None and time.monotonic() < deadline:
                service(self.record, self.private, self.run)
                time.sleep(0.02)
        output, errors = process.communicate(timeout=2)
        self.assertEqual(process.returncode, 1, errors)  # The disposable house has no shelf.
        replies = set(self.responses.glob("*.json")) - before_replies
        self.assertEqual(len(replies), 1)
        reply = replies.pop()
        receipt = json.loads((self.private / self.run / "mailbox" / reply.name).read_bytes())
        self.assertEqual(["status", "--morning-round", "--as", self.resident],
                         receipt["request"]["argv"])
        response = json.loads(reply.read_bytes())["result"]
        size = len((json.dumps(response, indent=2) + "\n").encode())
        record, mailbox, disk, work = output.splitlines()
        self.assertIn(f'Last event {before["sequence"]}', record)
        self.assertRegex(mailbox, rf"Mailbox took \d+\.\d\d s on one probe\. The client printed {size} reply bytes\.")
        self.assertIn("16.0 GiB free", disk)
        self.assertIn("would last less than a week", disk)
        self.assertIn("Ready tasks 0. Expired claims 0.", work)
        self.assertEqual(self.record.read_state(), before)
