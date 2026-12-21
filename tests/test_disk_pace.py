"""TDD tests for bounded disk-pace history, Morning Round advisory, and staged trials."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from house.disk_pace import (
    HISTORY_FILENAME,
    MAX_GAP_SECONDS,
    MAX_HISTORY_BYTES,
    MAX_RETENTION_SECONDS,
    MAX_SAMPLES,
    MAX_STALE_SECONDS,
    MIN_RECORD_INTERVAL_SECONDS,
    MIN_SPAN_SECONDS,
    evaluate_pace,
    history_path,
    load_samples,
    pace_snapshot,
    parse_pace_token,
    record_sample,
)
from house.home import Coordinator, LOW_DISK_BYTES
from house.morning_round import MAX_REPLY_BYTES, disk_line, health_snapshot, report
from house.record import Record
from tests.support import SOURCE


HOUR = 3600
DAY = 86_400
GB = 1_000_000_000
GIB = 2**30


def _live_scale_snapshot(disk_pace: str) -> dict:
    """Realistic live-scale Morning Round snapshot matching sequence 185,790+."""
    return {
        "active_projects": 3,
        "covered_active": 0,
        "covered_releases": 50,
        "covered_remaining": 0,
        "disk_pace": disk_pace,
        "expired": 0,
        "expired_reviews": 604,
        "explorer_launches": 533,
        "explorer_tokens": 26_847_689,
        "free_bytes": 34_295_373_824,
        "install_queued": 0,
        "last_checkpoint_age": 144_617,
        "last_checkpoint_events": 184_293,
        "last_event_at": 1_797_875_348.0057988,
        "median_session_tokens": 298_902,
        "observed_at": 1_797_875_395.146518,
        "oldest_review_wait": 94,
        "open_choices": 0,
        "overdue_reviews": 0,
        "ready": 0,
        "review_clock_builder_wait_hours": 12.3137,
        "review_clock_decided": 23,
        "review_clock_median_hours": 0.2391,
        "review_clock_pending": 1,
        "review_clock_share": 0.2333,
        "review_clock_total": 30,
        "runs_sampled": 5,
        "sequence": 185_790,
        "session_bounds": [185_495, 185_780],
        "session_finished": 20,
        "session_median": 462_395.5,
        "session_runs": 20,
        "shelved": 15,
        "waiting_reviews": 1,
        "warning_floor_bytes": LOW_DISK_BYTES,
    }


class DiskPaceStorageTests(unittest.TestCase):
    def test_record_sample_creates_private_atomic_bounded_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = history_path(Path(tmp))
            self.assertEqual(path, Path(tmp) / "house-home" / HISTORY_FILENAME)
            base = 1_797_000_000.0
            self.assertTrue(record_sample(path, at=base, free_bytes=30 * GIB))
            self.assertTrue(path.exists())
            mode = stat.S_IMODE(path.stat().st_mode)
            self.assertEqual(mode, 0o600)
            self.assertEqual(list(path.parent.glob("*.tmp*")), [])

            # High-frequency tick with small change is throttled.
            self.assertFalse(record_sample(path, at=base + 120, free_bytes=30 * GIB - 10_000_000))
            samples, err = load_samples(path)
            self.assertIsNone(err)
            self.assertEqual(len(samples), 1)

            # Significant drop (>= 256 MiB after >= 60s) is recorded immediately.
            self.assertTrue(record_sample(path, at=base + 180, free_bytes=30 * GIB - 300 * 2**20))
            samples, err = load_samples(path)
            self.assertIsNone(err)
            self.assertEqual(len(samples), 2)

            # Normal interval recording works and prunes retention / MAX_SAMPLES.
            t = base + MIN_RECORD_INTERVAL_SECONDS
            for i in range(MAX_SAMPLES + 40):
                record_sample(path, at=t + i * MIN_RECORD_INTERVAL_SECONDS, free_bytes=30 * GIB - i * 1000)
            samples, err = load_samples(path)
            self.assertIsNone(err)
            self.assertLessEqual(len(samples), MAX_SAMPLES)
            self.assertLessEqual(samples[-1][0] - samples[0][0], MAX_RETENTION_SECONDS)
            self.assertLessEqual(path.stat().st_size, MAX_HISTORY_BYTES)

    def test_backward_clock_resets_history_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = history_path(Path(tmp))
            record_sample(path, at=1_797_000_000.0, free_bytes=30 * GIB)
            record_sample(path, at=1_797_003_600.0, free_bytes=29 * GIB)
            # Clock jumps backward.
            self.assertTrue(record_sample(path, at=1_796_999_000.0, free_bytes=28 * GIB))
            samples, err = load_samples(path)
            self.assertIsNone(err)
            self.assertEqual(samples, [(1_796_999_000.0, 28 * GIB)])

    def test_load_samples_reports_explicit_unknown_reasons_on_missing_or_corrupt(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = history_path(Path(tmp))
            self.assertEqual(load_samples(path), ([], "none"))

            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{broken", encoding="utf-8")
            self.assertEqual(load_samples(path), ([], "reset"))

            # Non-monotonic timestamps are rejected as reset.
            path.write_text(json.dumps({"version": 1, "samples": [[200, 30 * GIB], [100, 29 * GIB]]}),
                            encoding="utf-8")
            self.assertEqual(load_samples(path), ([], "reset"))

            # Oversized history file is rejected cleanly without full parse.
            path.write_bytes(b" " * (MAX_HISTORY_BYTES + 1))
            self.assertEqual(load_samples(path), ([], "reset"))


class DiskPaceEvaluatorTests(unittest.TestCase):
    def test_unknown_states_never_emit_numeric_estimate(self):
        base = 1_797_000_000.0
        # Missing history -> u:none
        res = evaluate_pace([], observed_at=base, free_bytes=30 * GIB, floor_bytes=LOW_DISK_BYTES)
        self.assertEqual((res["status"], res["reason"], res["token"], res["hours_to_floor"]),
                         ("unknown", "none", "u:none", None))

        # Short history (< 48h) -> u:short
        short = [(base + h * HOUR, 35 * GIB - h * 150_000_000) for h in range(0, 44, 2)]
        res = evaluate_pace(short, observed_at=base + 42 * HOUR, free_bytes=short[-1][1], floor_bytes=LOW_DISK_BYTES)
        self.assertEqual((res["status"], res["reason"], res["token"], res["hours_to_floor"]),
                         ("unknown", "short", "u:short", None))

        # Stale history (> 12h old) -> u:stale
        full = [(base + h * HOUR, 35 * GIB - h * 125_000_000) for h in range(0, 60, 2)]
        stale_at = full[-1][0] + MAX_STALE_SECONDS + 60
        res = evaluate_pace(full, observed_at=stale_at, free_bytes=full[-1][1], floor_bytes=LOW_DISK_BYTES)
        self.assertEqual((res["status"], res["reason"], res["token"], res["hours_to_floor"]),
                         ("unknown", "stale", "u:stale", None))

        # Gap (> 12h) inside recent 48h window -> u:gap
        gapped = ([(base + h * HOUR, 35 * GIB) for h in range(0, 48, 2)]
                  + [(base + h * HOUR, 35 * GIB - (h - 64) * 125_000_000) for h in range(64, 90, 2)])
        res = evaluate_pace(gapped, observed_at=gapped[-1][0], free_bytes=gapped[-1][1], floor_bytes=LOW_DISK_BYTES)
        self.assertEqual((res["status"], res["reason"], res["token"], res["hours_to_floor"]),
                         ("unknown", "gap", "u:gap", None))

        # Future clock / reset -> u:reset
        res = evaluate_pace(full, observed_at=full[-1][0] - 600, free_bytes=full[-1][1], floor_bytes=LOW_DISK_BYTES)
        self.assertEqual((res["status"], res["reason"], res["token"], res["hours_to_floor"]),
                         ("unknown", "reset", "u:reset", None))

    def test_sustained_fast_drop_warns_above_fixed_margin_and_cleanup_clears_immediately(self):
        base = 1_797_000_000.0
        # 3 GB/day steady drop from 40 GiB over 72h -> free ~31.6 GiB (well above 21.52 GiB fixed band!)
        samples = [(base + h * HOUR, int(40 * GIB - h * (3.0 * GB / 24.0))) for h in range(0, 74, 2)]
        now, free = samples[-1]
        self.assertGreater(free - LOW_DISK_BYTES, 7 * GB)
        res = evaluate_pace(samples, observed_at=now, free_bytes=free, floor_bytes=LOW_DISK_BYTES)
        self.assertEqual(res["status"], "warn")
        self.assertIsNotNone(res["hours_to_floor"])
        self.assertLessEqual(res["hours_to_floor"], 168)
        self.assertEqual(res["span_hours"], 72)
        self.assertTrue(res["token"].startswith("w"))
        parsed = parse_pace_token(res["token"])
        self.assertEqual(parsed["status"], "warn")
        self.assertEqual(parsed["hours_to_floor"], res["hours_to_floor"])
        self.assertEqual(parsed["span_hours"], 72)

        # Cleanup reclaims 10 GB -> warning clears immediately on the next reading!
        cleaned_at = now + 2 * HOUR
        cleaned_free = free + 10 * GB
        samples.append((cleaned_at, cleaned_free))
        after_cleanup = evaluate_pace(samples, observed_at=cleaned_at, free_bytes=cleaned_free,
                                      floor_bytes=LOW_DISK_BYTES)
        self.assertEqual(after_cleanup["status"], "ok")
        self.assertIsNone(after_cleanup["hours_to_floor"])

    def test_stable_tight_headroom_and_24h_housekeeping_burst_do_not_warn(self):
        base = 1_797_000_000.0
        # Stable tight at 19.5 GiB (inside 7 GB fixed margin)
        tight = [(base + h * HOUR, int(19.5 * GIB + (0.2 * GB if h % 24 < 12 else -0.2 * GB)))
                 for h in range(0, 96, 2)]
        res = evaluate_pace(tight, observed_at=tight[-1][0], free_bytes=tight[-1][1], floor_bytes=LOW_DISK_BYTES)
        self.assertEqual(res["status"], "ok")

        # 48h flat at 24 GiB then 24h housekeeping burst (-2.8 GB)
        burst = [(base + h * HOUR, 24 * GIB) for h in range(0, 48, 2)]
        burst += [(base + h * HOUR, int(24 * GIB - (h - 48) * (2.8 * GB / 24.0))) for h in range(48, 74, 2)]
        res = evaluate_pace(burst, observed_at=burst[-1][0], free_bytes=burst[-1][1], floor_bytes=LOW_DISK_BYTES)
        self.assertEqual(res["status"], "ok")


class MorningRoundDiskPaceIntegrationTests(unittest.TestCase):
    def test_live_scale_snapshot_and_report_fit_within_1024_bytes(self):
        for token in ("w168h/168h", "w72h/48h", "ok/168h", "u:none", "u:short", "u:gap", "u:stale", "u:reset"):
            with self.subTest(token=token):
                snap = _live_scale_snapshot(token)
                raw = (json.dumps(snap, indent=2, sort_keys=True) + "\n").encode("utf-8")
                self.assertLessEqual(len(raw), MAX_REPLY_BYTES, f"{token}: {len(raw)} bytes > {MAX_REPLY_BYTES}")
                lines, attention = report(snap, "Mailbox took 0.12 s on one probe.")
                rendered = ("\n".join(lines) + "\n").encode("utf-8")
                self.assertLessEqual(len(rendered), MAX_REPLY_BYTES)
                self.assertEqual(attention, token.startswith("w"))

    def test_disk_line_retains_fixed_caution_and_displays_conditional_and_unknown_states(self):
        # Conditional warning above 7 GB band sets attention=True.
        line, attn = disk_line({
            "free_bytes": 32 * GIB,
            "warning_floor_bytes": LOW_DISK_BYTES,
            "disk_pace": "w96h/72h",
        })
        self.assertTrue(attn)
        self.assertIn("Disk needs attention", line)
        self.assertIn("72h", line)
        self.assertIn("96h", line)
        self.assertIn("conditional", line.lower())

        # Tight headroom inside 7 GB band with steady pace keeps fixed low-headroom caution beside pace.
        line, attn = disk_line({
            "free_bytes": LOW_DISK_BYTES + 3 * GB,
            "warning_floor_bytes": LOW_DISK_BYTES,
            "disk_pace": "ok/72h",
        })
        self.assertTrue(attn)
        self.assertIn("would last less than a week", line)
        self.assertIn("72h", line)

        # Healthy headroom with unknown pace reports unknown without raising disk attention.
        for token, phrase in (
            ("u:none", "no history"),
            ("u:short", "short history"),
            ("u:gap", "sampling gap"),
            ("u:stale", "stale history"),
            ("u:reset", "history reset"),
        ):
            with self.subTest(token=token):
                line, attn = disk_line({
                    "free_bytes": LOW_DISK_BYTES + 15 * GB,
                    "warning_floor_bytes": LOW_DISK_BYTES,
                    "disk_pace": token,
                })
                self.assertFalse(attn)
                self.assertIn("unknown", line.lower())
                self.assertIn(phrase, line.lower())

    def test_coordinator_disk_low_records_without_extra_disk_usage_or_journal_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True)
            record = Record(repo)
            record.found("TestHouse", "Initial rules")
            record.append("arrive", "resident-1", {"name": "Curlew"})
            runtime = Path(tmp) / "runtime.py"
            runtime.write_text("# test runtime\n", encoding="utf-8")
            coord = Coordinator(record, runtime)
            self.addCleanup(coord.close)
            seq_before = record.read_state()["sequence"]

            base = 1_797_000_000.0
            with patch("house.providers.housekeeping_changed", return_value=True):
                with patch("house.home.shutil.disk_usage") as usage, \
                        patch("house.home.time.time", side_effect=[base, base + 2 * HOUR, base + 4 * HOUR]):
                    usage.return_value.free = 30 * GIB
                    self.assertFalse(coord.disk_low())
                    usage.return_value.free = 29 * GIB
                    self.assertFalse(coord.disk_low())
                    usage.return_value.free = LOW_DISK_BYTES
                    self.assertFalse(coord.disk_low())

                self.assertEqual(usage.call_count, 3)
                self.assertEqual(record.read_state()["sequence"], seq_before)
                samples, err = load_samples(history_path(record.common))
                self.assertIsNone(err)
                self.assertEqual(len(samples), 3)

                # Hard-floor decision still works even if disk-pace.json cannot be written.
                pace_file = history_path(record.common)
                pace_file.unlink()
                pace_file.mkdir()  # directory blocks atomic file replace
                with patch("house.home.shutil.disk_usage") as usage, \
                        patch("house.home.time.time", return_value=base + 6 * HOUR):
                    usage.return_value.free = LOW_DISK_BYTES - 1
                    self.assertTrue(coord.disk_low())


class DiskPaceReplayAndStagedTrialTests(unittest.TestCase):
    def test_one_command_held_out_replay_and_disposable_staged_trial_pass(self):
        replay = subprocess.run(
            [sys.executable, str(SOURCE / "scripts/disk_pace_replay.py"), "--replay", "--json"],
            cwd=SOURCE, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(replay.returncode, 0, replay.stderr + replay.stdout)
        data = json.loads(replay.stdout)
        self.assertTrue(data["acceptance"]["passed"], data["acceptance"])
        by_name = {row["name"]: row for row in data["traces"]}
        self.assertGreaterEqual(by_name["sustained_fast_drop"]["extra_lead_hours_vs_fixed"], 24.0)
        self.assertEqual(by_name["sustained_fast_drop"]["pace"]["missed_crossings"], 0)
        self.assertEqual(by_name["sustained_slow_drop"]["pace"]["missed_crossings"], 0)
        self.assertEqual(by_name["noisy_drift"]["pace"]["missed_crossings"], 0)
        self.assertEqual(by_name["stable_tight_headroom"]["pace"]["false_forecast_days"], 0)
        self.assertGreater(by_name["stable_tight_headroom"]["fixed"]["false_forecast_days"], 0)
        self.assertEqual(by_name["housekeeping_bursts"]["pace"]["false_forecast_days"], 0)
        self.assertGreater(by_name["housekeeping_bursts"]["simple_rate"]["false_forecast_days"], 0)
        self.assertEqual(by_name["housekeeping_burst_tight_cleanup"]["pace"]["false_forecast_days"], 0)
        self.assertGreater(by_name["restart_gap_then_drop"]["pace"]["unknown_days"], 0.0)
        self.assertEqual(by_name["restart_gap_then_drop"]["pace"]["estimates_during_gap"], 0)

        staged = subprocess.run(
            [sys.executable, str(SOURCE / "scripts/disk_pace_replay.py"), "--staged-trial", "--json"],
            cwd=SOURCE, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(staged.returncode, 0, staged.stderr + staged.stdout)
        trial = json.loads(staged.stdout)
        self.assertTrue(trial["passed"], trial)
        self.assertEqual(trial["extra_disk_usage_calls"], 0)
        self.assertEqual(trial["extra_journal_events"], 0)
        self.assertTrue(trial["hard_floor_parity"])
        self.assertLessEqual(trial["max_reply_bytes"], MAX_REPLY_BYTES)
        self.assertLessEqual(trial["max_report_bytes"], MAX_REPLY_BYTES)


if __name__ == "__main__":
    unittest.main()
