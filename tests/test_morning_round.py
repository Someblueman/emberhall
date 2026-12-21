"""Bounded Morning Round snapshots, one-probe reporting, and incident replay."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from house.__main__ import run
from house.home import LOW_DISK_BYTES
from house.mailbox import parse, service
from house.morning_round import MAX_REPLY_BYTES, checkpoint_measures, covered_measures, disk_line, health_snapshot, overdue_reviews, report, review_clock_measures, review_wait, session_cost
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
        self.assertIn("Install queue 1. Reviews waiting 2, oldest 80 seconds, overdue 0.", lines[3])

    def test_review_expiries_count_assignments_when_requests_return_to_the_queue(self):
        state = snapshot_fixture()
        state["life"] = {
            "runs": {
                "stopped": {"status": "completed", "ended_sequence": 40,
                            "review": {"expired_at": 170, "expiry_reason": "reviewer stopped"}},
                "late": {"status": "active",
                         "review": {"expired_at": 180, "expiry_reason": "deadline reached"}},
                "superseded": {"status": "active",
                               "review": {"expired_at": 190, "expiry_reason": "another assignment decided"}},
                "decided": {"status": "active", "review": {"decided_at": 190, "outcome": "approved"}},
                "pending": {"status": "active", "review": {"deadline": 240}},
                "legacy": {"status": "completed", "ended_sequence": 41},
            },
            "requests": {
                "requeued": {"status": "pending", "review_run": "a", "at": 150,
                             "review_assignment": "stopped"},
                "expired": {"status": "expired", "review_run": "b", "at": 160,
                            "review_assignment": "late"},
                "resolved": {"status": "resolved", "review_run": "c", "at": 165,
                             "review_assignment": "superseded"},
            },
        }
        with patch("house.morning_round.time.time", return_value=200):
            snapshot = health_snapshot(state, "a" * 40, "resident", Path("."))

        self.assertEqual(3, snapshot["expired_reviews"])
        self.assertEqual((1, 50), (snapshot["waiting_reviews"], snapshot["oldest_review_wait"]))
        self.assertLessEqual(len((json.dumps(snapshot, indent=2) + "\n").encode()), MAX_REPLY_BYTES)
        lines, _ = report(snapshot, "One probe.")
        self.assertIn("Expired review assignments 3.", lines[3])

    def test_pulse_shares_finish_window_for_input_and_total_usage(self):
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
        self.assertEqual((130, 19), (result["median_session_tokens"], result["runs_sampled"]))
        self.assertEqual((None, 0, 20), tuple(without_inputs[field] for field in
                         ("session_median", "session_runs", "session_finished")))
        for snapshot, median, reported in ((result, "12.5", 2), (without_inputs, "unknown", 0)):
            with self.subTest(reported=reported):
                lines, attention = report(snapshot, "One probe.")
                self.assertFalse(attention)
                self.assertIn(f"Recent session median input {median} tokens "
                              f"({reported} of 20 finished sessions reporting).", lines[3])
                self.assertIn("Median total 130 tokens over 19 of 20 reporting sessions.", lines[3])
                self.assertIn("Finish sequences 4–23.", lines[3])
                legacy = {**snapshot, "median_session_tokens": 125, "runs_sampled": 20}
                del legacy["session_bounds"]
                legacy_lines, _ = report(legacy, "One probe.")
                self.assertIn("Median total 125 tokens over 20 reporting sessions.", legacy_lines[3])
                self.assertIn("Ready tasks 1.", lines[3])
                self.assertIn("Install queue 1. Reviews waiting 1, oldest 200 seconds, overdue 0.", lines[3])
                self.assertLessEqual(len((json.dumps(snapshot, indent=2) + "\n").encode()), MAX_REPLY_BYTES)

    def test_overdue_reviews_visible_without_session_usage(self):
        from house.morning_round import REVIEW_OVERDUE_SECONDS

        state = snapshot_fixture()
        del state["tasks"]["expired"]
        observed = 200_000
        # No completed run reports usage, so the session median is unavailable.
        state["life"] = {
            "runs": {"quiet": {"status": "completed", "ended_sequence": 5, "usage": {}}},
            "requests": {
                "old": {"status": "pending", "review_run": "run-old",
                        "at": observed - REVIEW_OVERDUE_SECONDS - 10},
                "fresh": {"status": "pending", "review_run": "run-fresh",
                          "at": observed - 100},
            },
        }
        state["maintenance"] = {}
        with patch("house.morning_round.time.time", return_value=observed), \
                patch("house.morning_round.shutil.disk_usage") as usage:
            usage.return_value.free = LOW_DISK_BYTES + 7_000_000_000
            result = health_snapshot(state, "a" * 40, "resident", Path("."))
        self.assertIsNone(result["session_median"])
        self.assertEqual((2, REVIEW_OVERDUE_SECONDS + 10, 1),
                         (result["waiting_reviews"], result["oldest_review_wait"],
                          result["overdue_reviews"]))
        self.assertEqual((2, REVIEW_OVERDUE_SECONDS + 10), review_wait(state, observed))
        self.assertEqual(1, overdue_reviews(state, observed))
        self.assertLessEqual(len((json.dumps(result, indent=2) + "\n").encode()), MAX_REPLY_BYTES)
        lines, attention = report(result, "One probe.")
        self.assertTrue(attention)
        self.assertIn("Recent session median input unknown", lines[3])
        self.assertIn(f"Reviews waiting 2, oldest {REVIEW_OVERDUE_SECONDS + 10:,} seconds, overdue 1", lines[3])

    def test_overdue_day_boundary(self):
        from house.morning_round import REVIEW_OVERDUE_SECONDS

        state = snapshot_fixture()
        del state["tasks"]["expired"]
        observed = 200_000
        state["life"] = {"runs": {"quiet": {"status": "completed", "ended_sequence": 1, "usage": {}}},
                         "requests": {}}
        state["maintenance"] = {}
        # Exactly at the threshold is not overdue; one second past it is.
        state["life"]["requests"]["edge"] = {"status": "pending", "review_run": "run-edge",
                                             "at": observed - REVIEW_OVERDUE_SECONDS}
        with patch("house.morning_round.time.time", return_value=observed), \
                patch("house.morning_round.shutil.disk_usage") as usage:
            usage.return_value.free = LOW_DISK_BYTES + 7_000_000_000
            edge_snapshot = health_snapshot(state, "a" * 40, "resident", Path("."))
        self.assertEqual((1, REVIEW_OVERDUE_SECONDS, 0),
                         (edge_snapshot["waiting_reviews"], edge_snapshot["oldest_review_wait"],
                          edge_snapshot["overdue_reviews"]))
        self.assertIn("overdue 0", report(edge_snapshot, "One probe.")[0][3])
        state["life"]["requests"]["edge"]["at"] = observed - REVIEW_OVERDUE_SECONDS - 1
        with patch("house.morning_round.time.time", return_value=observed), \
                patch("house.morning_round.shutil.disk_usage") as usage:
            usage.return_value.free = LOW_DISK_BYTES + 7_000_000_000
            over_snapshot = health_snapshot(state, "a" * 40, "resident", Path("."))
        self.assertEqual((1, REVIEW_OVERDUE_SECONDS + 1, 1),
                         (over_snapshot["waiting_reviews"], over_snapshot["oldest_review_wait"],
                          over_snapshot["overdue_reviews"]))
        lines, attention = report(over_snapshot, "One probe.")
        self.assertTrue(attention)
        self.assertIn("overdue 1", lines[3])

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

    def _metadata_bytes(self, *, events, head, anchor, last_at, house_id="h1",
                        name="House", key, restored=True, bundle_sha=None, receipt=None,
                        legacy=False):
        first = datetime.fromtimestamp(last_at - 100, timezone.utc).isoformat()
        last = datetime.fromtimestamp(last_at, timezone.utc).isoformat()
        if legacy:
            document = {
                "house_id": house_id, "events": events,
                "head": head, "anchor": anchor,
                "bundle": f"evidence/house-checkpoint-{events}-{key}.bundle",
                "bundle_sha256": bundle_sha or "b" * 64,
                "first_event_utc": first, "last_event_utc": last,
                "restored_exact_state_and_events": restored,
                "restore_receipt": receipt or {"head": head, "anchor": anchor, "events": events},
            }
        else:
            document = {
                "house_id": house_id, "name": name, "events": events,
                "head": head, "anchor": anchor,
                "bundle": f".git/house-home/checkpoints/{key}/checkpoint.bundle",
                "bundle_sha256": bundle_sha or "b" * 64, "bundle_bytes": 10,
                "first_event_utc": first, "last_event_utc": last,
                "restored_exact_state_and_events": restored,
                "restore_receipt": receipt or {"head": head, "anchor": anchor, "events": events},
            }
        return (json.dumps(document, sort_keys=True, indent=2) + "\n").encode()

    def _checkpoint_checkout(self, tmp, at, files, pins):
        evidence = tmp / "evidence"
        evidence.mkdir()
        for filename, body in files.items():
            (evidence / Path(filename).name).write_bytes(body)
        return {
            "sequence": 200, "at": at, "house_id": "h1", "name": "House",
            "tasks": {
                "ckpt": {"status": "done",
                         "artifacts": {name: {"sha256": pins[name]} for name in pins}},
            },
        }

    def test_checkpoint_picks_longest_verified_prefix_not_latest_finish(self):
        key_new, key_old = "1" * 64, "2" * 64
        head_new, head_old = "a" * 40, "b" * 40
        anchor = "c" * 40
        body_new = self._metadata_bytes(events=90, head=head_new, anchor=anchor, last_at=1000.0, key=key_new)
        body_old = self._metadata_bytes(events=60, head=head_old, anchor=anchor, last_at=900.0, key=key_old)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            files = {
                "evidence/house-checkpoint-90-" + key_new + ".json": body_new,
                "evidence/house-checkpoint-60-" + key_old + ".json": body_old,
            }
            state = self._checkpoint_checkout(tmp, 1100.0, files, {})
            # Two finishes: the newer prefix finished first, the older later.
            # Finish order must not win; prefix length must.
            tasks = {}
            for task_id, name, body, finished_at in (
                    ("ckpt-new", "evidence/house-checkpoint-90-" + key_new + ".json", body_new, 150),
                    ("ckpt-old", "evidence/house-checkpoint-60-" + key_old + ".json", body_old, 180)):
                tasks[task_id] = {"status": "done", "finished_at": finished_at,
                                  "artifacts": {name: {"sha256": hashlib.sha256(body).hexdigest()}}}
            state["tasks"] = tasks
            measures = checkpoint_measures(state, tmp)
        self.assertEqual((90, 100), (measures["last_checkpoint_events"], measures["last_checkpoint_age"]))
        lines, _ = report({
            "observed_at": 1, "last_event_at": 1, "sequence": 200, "ready": 0, "expired": 0,
            "shelved": 0, "open_choices": 0, "active_projects": 0,
            "free_bytes": LOW_DISK_BYTES + 7_000_000_000,
            "last_checkpoint_events": 90, "last_checkpoint_age": 100,
        }, "Mailbox.")
        self.assertIn("Last verified checkpoint 90 events, 100 seconds old.", lines[3])

    def test_checkpoint_accepts_legacy_public_bundle_export(self):
        anchor = "e" * 40
        body = self._metadata_bytes(events=42, head="0" * 40, anchor=anchor, last_at=3000.0,
                                    key="afternoon20261115", legacy=True)
        name = "evidence/house-checkpoint-42-afternoon20261115.json"
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            state = self._checkpoint_checkout(tmp, 3100.0, {name: body},
                                              {name: hashlib.sha256(body).hexdigest()})
            measures = checkpoint_measures(state, tmp)
        self.assertEqual((42, 100), (measures["last_checkpoint_events"], measures["last_checkpoint_age"]))

    def test_checkpoint_pointer_file_verified_when_pinned(self):
        key = "5" * 64
        anchor = "a" * 40
        body = self._metadata_bytes(events=131, head="5" * 40, anchor=anchor, last_at=2000.0, key=key)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            state = self._checkpoint_checkout(tmp, 2100.0, {"evidence/checkpoint.json": body},
                                              {"evidence/checkpoint.json": hashlib.sha256(body).hexdigest()})
            measures = checkpoint_measures(state, tmp)
        self.assertEqual((131, 100), (measures["last_checkpoint_events"], measures["last_checkpoint_age"]))

    def test_checkpoint_rejects_fabricated_unpinned_or_mismatched_metadata(self):
        key = "6" * 64
        anchor = "b" * 40
        good = self._metadata_bytes(events=80, head="6" * 40, anchor=anchor, last_at=1000.0, key=key)
        cases = []
        # Not pinned in the journal: correct-looking file, no pin.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            state = self._checkpoint_checkout(tmp, 1100.0,
                                              {"evidence/house-checkpoint-80-" + key + ".json": good}, {})
            cases.append(checkpoint_measures(state, tmp))
        # Pinned sha does not match file bytes (edited OR fabricated content).
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            fake = self._metadata_bytes(events=9999, head="7" * 40, anchor=anchor, last_at=1000.0, key="7" * 64)
            state = self._checkpoint_checkout(tmp, 1100.0,
                                              {"evidence/house-checkpoint-9999-" + "7" * 64 + ".json": fake},
                                              {"evidence/house-checkpoint-9999-" + "7" * 64 + ".json": hashlib.sha256(good).hexdigest()})
            cases.append(checkpoint_measures(state, tmp))
        # Filename claims 9999 events but content says 80 (self-asserting filename).
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            state = self._checkpoint_checkout(tmp, 1100.0,
                                              {"evidence/house-checkpoint-9999-" + key + ".json": good},
                                              {"evidence/house-checkpoint-9999-" + key + ".json": hashlib.sha256(good).hexdigest()})
            cases.append(checkpoint_measures(state, tmp))
        # Other house's identity.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            foreign = self._metadata_bytes(events=80, head="8" * 40, anchor=anchor, last_at=1000.0, key="8" * 64,
                                           house_id="other", name="Other")
            name = "evidence/house-checkpoint-80-" + "8" * 64 + ".json"
            state = self._checkpoint_checkout(tmp, 1100.0, {name: foreign}, {name: hashlib.sha256(foreign).hexdigest()})
            cases.append(checkpoint_measures(state, tmp))
        # Prefix beyond this journal, and a future export timestamp.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            future = self._metadata_bytes(events=5000, head="9" * 40, anchor=anchor, last_at=99_999.0, key="9" * 64)
            name = "evidence/house-checkpoint-5000-" + "9" * 64 + ".json"
            state = self._checkpoint_checkout(tmp, 1100.0, {name: future}, {name: hashlib.sha256(future).hexdigest()})
            cases.append(checkpoint_measures(state, tmp))
        for measures in cases:
            self.assertEqual((None, None), (measures["last_checkpoint_events"], measures["last_checkpoint_age"]))

    def test_checkpoint_unknown_on_malformed_receipts_without_crashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "evidence").mkdir()
            variants = [
                {"sequence": 200, "at": 1100.0, "house_id": "h1", "name": "House",
                 "tasks": {"t": {"status": "done", "artifacts": ["not", "a", "dict"]}}},
                {"sequence": 200, "at": 1100.0, "house_id": "h1", "name": "House",
                 "tasks": {"t": {"status": "done", "artifacts": {"evidence/checkpoint.json": "not-a-dict"}}}},
                {"sequence": 200, "at": 1100.0, "house_id": "h1", "name": "House",
                 "tasks": {"t": {"status": "done", "artifacts": {"evidence/checkpoint.json": {"sha256": 42}}}}},
                {"sequence": 200, "at": 1100.0, "house_id": "h1", "name": "House",
                 "tasks": {"t": "not-a-task-dict"}},
                {"sequence": 200, "at": 1100.0, "house_id": "h1", "name": "House", "tasks": {"t": {"status": "open"}}},
                {"at": 1100.0, "tasks": {}},
                {"sequence": "200", "at": 1100.0, "house_id": "h1", "name": "House", "tasks": {}},
            ]
            for state in variants:
                with self.subTest(state=str(state)[:60]):
                    measures = checkpoint_measures(state, tmp)
                    self.assertEqual((None, None), (measures["last_checkpoint_events"], measures["last_checkpoint_age"]))
            # Non-object JSON content pinned by a finish must not crash either.
            body = b"[1, 2, 3]"
            (tmp / "evidence" / "checkpoint.json").write_bytes(body)
            state = {"sequence": 200, "at": 1100.0, "house_id": "h1", "name": "House",
                     "tasks": {"t": {"status": "done",
                                     "artifacts": {"evidence/checkpoint.json": {"sha256": hashlib.sha256(body).hexdigest()}}}}}
            measures = checkpoint_measures(state, tmp)
            self.assertEqual((None, None), (measures["last_checkpoint_events"], measures["last_checkpoint_age"]))
        lines, attention = report({
            "observed_at": 1, "last_event_at": 1, "sequence": 1, "ready": 0, "expired": 0,
            "shelved": 0, "open_choices": 0, "active_projects": 0,
            "free_bytes": LOW_DISK_BYTES + 7_000_000_000,
            "warning_floor_bytes": LOW_DISK_BYTES,
            "last_checkpoint_events": None, "last_checkpoint_age": None,
        }, "Mailbox.")
        self.assertFalse(attention)
        self.assertIn("Last verified checkpoint unknown.", lines[3])

    def test_disk_pace_warning_surfaces_in_health_snapshot_within_reply_limit(self):
        from house.disk_pace import history_path, record_sample

        state = snapshot_fixture()
        del state["tasks"]["expired"]
        del state["tasks"]["active"]
        state["life"] = {"requests": {}}
        base = 1_797_000_000.0
        with tempfile.TemporaryDirectory() as tmp:
            volume = Path(tmp)
            with patch("house.morning_round.time.time", return_value=base), \
                    patch("house.morning_round.shutil.disk_usage") as usage:
                usage.return_value.free = LOW_DISK_BYTES + 16 * 1_000_000_000
                before = health_snapshot(state, "a" * 40, "resident", volume)
            self.assertEqual(before["disk_pace"], "u:none")
            lines_before, attn_before = report(before, "One probe.")
            self.assertFalse(attn_before)
            self.assertIn("Recent pace unknown (no history).", lines_before[2])

            path = history_path(volume)
            for h in range(0, 74, 2):
                free_h = int(40 * 2**30 - h * (3_000_000_000 / 24.0))
                record_sample(path, at=base + h * 3600, free_bytes=free_h)
            latest_t = base + 72 * 3600
            latest_free = int(40 * 2**30 - 72 * (3_000_000_000 / 24.0))
            with patch("house.morning_round.time.time", return_value=latest_t), \
                    patch("house.morning_round.shutil.disk_usage") as usage:
                usage.return_value.free = latest_free
                after = health_snapshot(state, "a" * 40, "resident", volume)
            self.assertTrue(after["disk_pace"].startswith("w"), after["disk_pace"])
            self.assertLessEqual(len((json.dumps(after, indent=2, sort_keys=True) + "\n").encode()), MAX_REPLY_BYTES)
            lines_after, attn_after = report(after, "One probe.")
            self.assertTrue(attn_after)
            self.assertIn("conditional on recent pace", lines_after[2])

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
        self.assertRegex(mailbox, rf"Mailbox took \d+\.\d\d s on one probe\. The client printed {size:,} reply bytes\.")
        self.assertIn("16.0 GiB free", disk)
        self.assertIn("would last less than a week", disk)
        self.assertIn("Ready tasks 0. Expired claims 0.", work)
        self.assertEqual(self.record.read_state(), before)
