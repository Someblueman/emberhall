"""Exercise the resource readings through the Pulse command entry point."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from house.home import LOW_DISK_BYTES
from house.pulse import main, recent_session_inputs, resource_readings


def finished(sequence, input_tokens):
    return {"status": "completed", "ended_sequence": sequence, "usage": {"input_tokens": input_tokens}}


class PulseTests(unittest.TestCase):
    def setUp(self):
        self.state = {
            "sequence": 78,
            "at": 99,
            "residents": {"fern": {}},
            "tasks": {},
            "life": {"runs": {
                "newest": finished(77, 73),
                "older": finished(73, 25),
                "live": {"status": "active"},
            }},
        }

    def command_output(self, disk, *, disk_error=None):
        record = Mock(common=Path("disposable/git-common"))
        record.ref.return_value = "a" * 40
        record.read_state.return_value = self.state
        output = StringIO()
        with (redirect_stdout(output), patch("house.pulse.Record", return_value=record),
              patch("house.morning_round.time.time", return_value=100),
              patch("house.morning_round.shutil.disk_usage", return_value=Mock(free=disk),
                    side_effect=disk_error) as usage):
            self.assertEqual(main(["--as", "fern"]), 0)
        usage.assert_called_once_with(record.common)
        record.read_state.assert_called_once_with()
        record.read.assert_not_called()
        return output.getvalue()

    def test_command_reads_the_coordinator_volume_and_reports_repeatable_fixed_input(self):
        body = self.command_output(40_000_000_000)
        self.assertEqual(body, self.command_output(40_000_000_000))
        report = json.loads(body)
        self.assertEqual((78, 100), (report["journal_sequence"], report["observed_at"]))
        self.assertEqual(40_000_000_000, report["disk"]["free_bytes"])
        self.assertEqual(LOW_DISK_BYTES, report["disk"]["warning_floor_bytes"])
        self.assertIsNone(report["disk"]["journal_growth_30d_bytes"])
        self.assertEqual(49, report["recent_session_inputs"]["median_input_tokens"])

    def test_window_is_based_on_finish_order_and_keeps_unreported_sessions_in_coverage(self):
        runs = {f"run-{n}": finished(n, n) for n in reversed(range(1, 23))}
        runs["run-22"]["usage"] = {"output_tokens": 400}
        runs["run-21"]["usage"] = {"input_tokens": 0, "cached_input_tokens": 999, "total_tokens": 0}
        runs["active"] = {"status": "active"}
        report = recent_session_inputs({"life": {"runs": runs}})
        self.assertEqual(20, report["finished_sessions"])
        self.assertEqual(19, report["reported_sessions"])
        self.assertEqual((3, 22), (report["first_finish_sequence"], report["last_finish_sequence"]))
        self.assertEqual(11, report["median_input_tokens"])
        self.assertEqual((0, 1), (report["median_total_tokens"], report["total_reported_sessions"]))

    def test_disk_error_and_missing_usage_stay_unknown(self):
        self.state["life"]["runs"]["newest"]["usage"] = {}
        self.state["life"]["runs"]["older"]["usage"] = {"total_tokens": 123}
        report = json.loads(self.command_output(None, disk_error=OSError("unavailable")))
        self.assertIsNone(report["disk"]["free_bytes"])
        inputs = report["recent_session_inputs"]
        self.assertIsNone(inputs["median_input_tokens"])
        self.assertEqual((2, 0), (inputs["finished_sessions"], inputs["reported_sessions"]))

    def test_house_before_any_sessions_has_no_median_or_finish_range(self):
        report = recent_session_inputs({})
        for field in ("median_input_tokens", "median_total_tokens", "first_finish_sequence", "last_finish_sequence"):
            self.assertIsNone(report[field])
        self.assertEqual(0, report["finished_sessions"])

    def test_queued_work_and_waiting_reviews_match_verified_state(self):
        self.state["tasks"] = {
            "ready-one": {"status": "open", "ready": True, "until": 0},
            "claimed-one": {"status": "claimed", "ready": True, "until": 10**9},
            "unqueued-one": {"status": "open", "ready": False, "until": 0},
        }
        self.state["life"]["requests"] = {
            "review-old": {"status": "pending", "review_run": "r1", "at": 40},
            "review-new": {"status": "assigned", "review_run": "r2", "at": 90},
            "not-review": {"status": "pending", "at": 10},
            "done-review": {"status": "done", "review_run": "r3", "at": 5},
        }
        self.state["maintenance"] = {"review_install": {"commit": "abc"}}
        report = json.loads(self.command_output(40_000_000_000))
        self.assertEqual(1, report["queued_work"]["ready_tasks"])
        self.assertEqual(1, report["queued_work"]["install_queued"])
        self.assertEqual(2, report["waiting_reviews"]["waiting"])
        self.assertEqual(60, report["waiting_reviews"]["oldest_wait_seconds"])
        self.assertIn("verified", report["queued_work"]["source"])
        self.assertIn("verified", report["waiting_reviews"]["source"])

    def test_missing_queue_fields_stay_unknown(self):
        report = resource_readings({}, {"observed_at": 1, "sequence": 2,
                                        "free_bytes": None, "warning_floor_bytes": None})
        self.assertIsNone(report["queued_work"]["ready_tasks"])
        self.assertIsNone(report["queued_work"]["install_queued"])
        self.assertIsNone(report["waiting_reviews"]["waiting"])
        self.assertIsNone(report["waiting_reviews"]["oldest_wait_seconds"])
