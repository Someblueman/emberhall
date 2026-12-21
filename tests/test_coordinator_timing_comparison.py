"""Tests for resident-readable coordinator timing window comparison."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from house import coordinator_timing
from house.life import CONTROLLER


def make_timing_event(
    sequence: int,
    *,
    window_start: float = 1_797_760_000.0,
    duration: float = 3600.0,
    ticks: int = 800,
    tick_total: float = 2700.0,
    sr_total: float = 960.0,
    sr_p50: float = 1.15,
    sr_p95: float = 1.80,
    sr_max: float = 3.50,
    sr_failed: int = 0,
    waiting_reviews: dict | None = None,
    include_waiting: bool = True,
    review_admissions: int = 0,
    runtime_sha256: str | None = "a" * 64,
    dropped_spans: int = 0,
    faulted_traces: int = 0,
    actor: str = CONTROLLER,
    include_source_review: bool = True,
    discovery_total: float | None = None,
) -> dict:
    payload = {
        "window_start": window_start,
        "window_end": window_start + duration,
        "ticks": ticks,
        "tick_elapsed": {
            "count": ticks,
            "failed": 0,
            "total_seconds": tick_total,
            "max_seconds": 12.0,
            "p50_seconds": round(tick_total / ticks, 6),
            "p95_seconds": round((tick_total / ticks) * 2.0, 6),
        },
        "dropped_spans": dropped_spans,
        "faulted_traces": faulted_traces,
        "review_admissions": review_admissions,
        "phases": {},
    }
    if include_waiting:
        payload["waiting_reviews"] = (
            {"max": 3, "last": 3} if waiting_reviews is None else waiting_reviews
        )
    if runtime_sha256 is not None:
        payload["runtime_sha256"] = runtime_sha256
    if include_source_review:
        payload["phases"]["source_review"] = {
            "count": ticks,
            "failed": sr_failed,
            "total_seconds": sr_total,
            "max_seconds": sr_max,
            "p50_seconds": sr_p50,
            "p95_seconds": sr_p95,
        }
    if discovery_total is not None:
        payload["phases"]["source_review.discovery"] = {
            "count": ticks,
            "failed": 0,
            "total_seconds": discovery_total,
            "max_seconds": round(discovery_total / ticks * 3, 6),
            "p50_seconds": round(discovery_total / ticks, 6),
            "p95_seconds": round(discovery_total / ticks * 2, 6),
        }
    return {
        "sequence": sequence,
        "at": window_start + duration + 1.0,
        "actor": actor,
        "op": "say",
        "id": f"home-coordinator-timing-{sequence}",
        "data": {
            "text": coordinator_timing.PREFIX + json.dumps(payload, separators=(",", ":")),
        },
    }


def make_help_event(sequence: int, at: float, review_run: str, *, actor: str = CONTROLLER) -> dict:
    return {
        "sequence": sequence,
        "at": at,
        "actor": actor,
        "op": "life",
        "id": f"source-review-{review_run}",
        "data": {
            "kind": "help",
            "request": f"source-review-{review_run}",
            "review_run": review_run,
            "reason": "Review stopped contribution",
        },
    }


class CoordinatorTimingComparisonTests(unittest.TestCase):
    def setUp(self):
        from scripts import coordinator_timing_comparison as cmp_mod

        self.cmp = cmp_mod
        self.before_sha = "1" * 64
        self.after_sha = "2" * 64

    def test_extract_filters_non_controller_and_tracks_coverage_exclusions(self):
        events = [
            make_timing_event(100, runtime_sha256=self.before_sha),
            make_timing_event(101, runtime_sha256=self.before_sha, actor="resident-spoof"),
            make_timing_event(102, runtime_sha256=None),
            make_timing_event(103, runtime_sha256=self.before_sha, include_waiting=False),
            make_timing_event(104, runtime_sha256=self.before_sha, include_source_review=False),
            make_timing_event(105, runtime_sha256=self.before_sha, dropped_spans=2),
            make_timing_event(106, runtime_sha256=self.before_sha, faulted_traces=1),
            make_timing_event(107, runtime_sha256=self.before_sha, sr_failed=1),
            make_timing_event(108, runtime_sha256=self.before_sha, duration=300.0),
            {
                "sequence": 109,
                "at": 1_797_770_000.0,
                "actor": CONTROLLER,
                "op": "say",
                "id": "home-coordinator-timing-bad",
                "data": {"text": coordinator_timing.PREFIX + "{not-json"},
            },
        ]
        extracted = self.cmp.extract_windows(events)
        self.assertEqual([w["sequence"] for w in extracted["eligible"]], [100])
        cov = extracted["coverage"]
        self.assertEqual(cov["ignored_non_controller"], 1)
        self.assertEqual(cov["total_windows"], 9)
        self.assertEqual(cov["eligible_windows"], 1)
        self.assertEqual(cov["excluded_windows"], 8)
        self.assertEqual(
            cov["excluded_by_reason"],
            {
                "missing_runtime_sha256": 1,
                "missing_waiting_reviews": 1,
                "missing_source_review": 1,
                "dropped_spans": 1,
                "faulted_traces": 1,
                "source_review_failed": 1,
                "short_window": 1,
                "malformed_payload": 1,
            },
        )
        self.assertEqual(cov["runtimes_seen"][self.before_sha]["eligible_windows"], 1)

    def test_duplicate_sequence_with_conflicting_payload_is_rejected(self):
        first = make_timing_event(200, runtime_sha256=self.before_sha, sr_total=900.0)
        duplicate = make_timing_event(200, runtime_sha256=self.before_sha, sr_total=900.0)
        conflict = make_timing_event(200, runtime_sha256=self.before_sha, sr_total=500.0)
        self.assertEqual(len(self.cmp.deduplicate_events([first, duplicate])), 1)
        with self.assertRaisesRegex(ValueError, "conflicting event for sequence 200"):
            self.cmp.deduplicate_events([first, conflict])

    def test_matched_comparison_passes_when_every_shared_stratum_reduces_source_review(self):
        before = [
            make_timing_event(10, window_start=1000.0, ticks=800, sr_total=960.0, sr_p50=1.20,
                              sr_p95=1.80, waiting_reviews={"max": 3, "last": 3},
                              review_admissions=0, runtime_sha256=self.before_sha,
                              discovery_total=720.0),
            make_timing_event(11, window_start=4600.0, ticks=800, sr_total=920.0, sr_p50=1.15,
                              sr_p95=1.70, waiting_reviews={"max": 3, "last": 3},
                              review_admissions=0, runtime_sha256=self.before_sha,
                              discovery_total=680.0),
        ]
        after = [
            make_timing_event(20, window_start=8200.0, ticks=800, sr_total=400.0, sr_p50=0.45,
                              sr_p95=0.90, waiting_reviews={"max": 3, "last": 3},
                              review_admissions=0, runtime_sha256=self.after_sha,
                              discovery_total=80.0),
            make_timing_event(21, window_start=11800.0, ticks=800, sr_total=440.0, sr_p50=0.50,
                              sr_p95=0.95, waiting_reviews={"max": 3, "last": 3},
                              review_admissions=0, runtime_sha256=self.after_sha,
                              discovery_total=88.0),
        ]
        report = self.cmp.compare_events(before, after, min_matched_windows=2,
                                         min_phase_reduction_pct=20.0)
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["before"]["runtime_sha256"], self.before_sha)
        self.assertEqual(report["after"]["runtime_sha256"], self.after_sha)
        self.assertEqual(len(report["matched_strata"]), 1)
        stratum = report["matched_strata"][0]
        self.assertEqual(stratum["stratum"]["waiting_depth"], "max=3,last=3")
        self.assertEqual(stratum["stratum"]["admission_rate"], "0/h")
        self.assertAlmostEqual(stratum["source_review_reduction_pct"], 55.319149, places=3)
        self.assertAlmostEqual(stratum["discovery_reduction_pct"], 88.0, places=3)
        self.assertGreaterEqual(report["worst_stratum_reduction_pct"], 55.0)

    def test_no_pooled_simpsons_paradox_pass_when_one_stratum_fails(self):
        # Stratum A (depth 3, 0/h): big reduction (60%), 3 windows each.
        # Stratum B (depth 1, 0/h): no improvement (5% reduction), 1 window each.
        # Overall must FAIL because worst shared stratum is below 20%.
        before = [
            make_timing_event(10, window_start=1000.0, sr_total=1000.0, waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.before_sha),
            make_timing_event(11, window_start=4600.0, sr_total=1000.0, waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.before_sha),
            make_timing_event(12, window_start=8200.0, sr_total=1000.0, waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.before_sha),
            make_timing_event(13, window_start=11800.0, sr_total=200.0, waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.before_sha),
        ]
        after = [
            make_timing_event(20, window_start=15400.0, sr_total=400.0, waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.after_sha),
            make_timing_event(21, window_start=19000.0, sr_total=400.0, waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.after_sha),
            make_timing_event(22, window_start=22600.0, sr_total=400.0, waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.after_sha),
            make_timing_event(23, window_start=26200.0, sr_total=190.0, waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.after_sha),
        ]
        report = self.cmp.compare_events(before, after, min_matched_windows=2,
                                         min_phase_reduction_pct=20.0)
        self.assertEqual(report["status"], "fail")
        self.assertAlmostEqual(report["worst_stratum_reduction_pct"], 5.0, places=3)

    def test_mixed_defined_and_undefined_zero_baseline_fails(self):
        # Rejected contribution 9e67e9e1 (seq 186051): 960 -> 300s reads
        # 68.75% but 0 -> 960s is undefined and was dropped, giving a false
        # pass. The undefined regression must fail the all-strata gate.
        before = [
            make_timing_event(10, window_start=1000.0, sr_total=960.0,
                              waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.before_sha),
            make_timing_event(11, window_start=4600.0, sr_total=960.0,
                              waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.before_sha),
            make_timing_event(12, window_start=8200.0, sr_total=0.0, sr_p50=0.0,
                              sr_p95=0.0, sr_max=0.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.before_sha),
            make_timing_event(13, window_start=11800.0, sr_total=0.0, sr_p50=0.0,
                              sr_p95=0.0, sr_max=0.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.before_sha),
        ]
        after = [
            make_timing_event(20, window_start=15400.0, sr_total=300.0,
                              waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.after_sha),
            make_timing_event(21, window_start=19000.0, sr_total=300.0,
                              waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.after_sha),
            make_timing_event(22, window_start=22600.0, sr_total=960.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.after_sha),
            make_timing_event(23, window_start=26200.0, sr_total=960.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.after_sha),
        ]
        report = self.cmp.compare_events(before, after, min_matched_windows=2,
                                         min_phase_reduction_pct=20.0)
        self.assertEqual(report["status"], "fail")
        self.assertAlmostEqual(report["worst_stratum_reduction_pct"], 68.75, places=3)
        self.assertEqual(len(report["matched_strata"]), 2)
        by_key = {item["key"]: item for item in report["matched_strata"]}
        self.assertIsNone(by_key["depth:max=1,last=1|adm:0/h"]
                          ["source_review_reduction_pct"])
        self.assertAlmostEqual(
            by_key["depth:max=3,last=3|adm:0/h"]["source_review_reduction_pct"],
            68.75, places=3)
        self.assertEqual(len(report["undefined_reduction_strata"]), 1)
        undefined = report["undefined_reduction_strata"][0]
        self.assertEqual(undefined["key"], "depth:max=1,last=1|adm:0/h")
        self.assertEqual(undefined["before_mean_seconds_per_tick"], 0.0)
        self.assertGreater(undefined["after_mean_seconds_per_tick"], 0.0)
        # Text rendering must name the undefined stratum instead of crashing.
        formatted = self.cmp._format_compare(report)
        self.assertIn("depth:max=1,last=1|adm:0/h", formatted)
        self.assertIn("(undefined)", formatted)

    def test_zero_baseline_with_positive_after_alone_fails(self):
        before = [
            make_timing_event(10, window_start=1000.0, sr_total=0.0, sr_p50=0.0,
                              sr_p95=0.0, sr_max=0.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.before_sha),
            make_timing_event(11, window_start=4600.0, sr_total=0.0, sr_p50=0.0,
                              sr_p95=0.0, sr_max=0.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.before_sha),
        ]
        after = [
            make_timing_event(20, window_start=8200.0, sr_total=960.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.after_sha),
            make_timing_event(21, window_start=11800.0, sr_total=960.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.after_sha),
        ]
        report = self.cmp.compare_events(before, after, min_matched_windows=2,
                                         min_phase_reduction_pct=20.0)
        self.assertEqual(report["status"], "fail")
        self.assertIsNone(report["worst_stratum_reduction_pct"])
        self.assertEqual(len(report["undefined_reduction_strata"]), 1)

    def test_all_defined_improving_strata_still_pass(self):
        # Guard against overcorrection: two defined strata that both improve
        # must still pass with no undefined entries.
        before = [
            make_timing_event(10, window_start=1000.0, sr_total=960.0,
                              waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.before_sha),
            make_timing_event(11, window_start=4600.0, sr_total=960.0,
                              waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.before_sha),
            make_timing_event(12, window_start=8200.0, sr_total=800.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.before_sha),
            make_timing_event(13, window_start=11800.0, sr_total=800.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.before_sha),
        ]
        after = [
            make_timing_event(20, window_start=15400.0, sr_total=300.0,
                              waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.after_sha),
            make_timing_event(21, window_start=19000.0, sr_total=300.0,
                              waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.after_sha),
            make_timing_event(22, window_start=22600.0, sr_total=400.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.after_sha),
            make_timing_event(23, window_start=26200.0, sr_total=400.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.after_sha),
        ]
        report = self.cmp.compare_events(before, after, min_matched_windows=2,
                                         min_phase_reduction_pct=20.0)
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["undefined_reduction_strata"], [])
        self.assertAlmostEqual(report["worst_stratum_reduction_pct"], 50.0, places=3)

    def test_zero_to_zero_stratum_does_not_turn_defined_pass_into_fail(self):
        # A 0 -> 0 stratum has no source_review time on either side; it is not
        # a regression, so a defined improving stratum can still pass while
        # the 0 -> 0 stratum is reported as undefined.
        before = [
            make_timing_event(10, window_start=1000.0, sr_total=960.0,
                              waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.before_sha),
            make_timing_event(11, window_start=4600.0, sr_total=960.0,
                              waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.before_sha),
            make_timing_event(12, window_start=8200.0, sr_total=0.0, sr_p50=0.0,
                              sr_p95=0.0, sr_max=0.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.before_sha),
            make_timing_event(13, window_start=11800.0, sr_total=0.0, sr_p50=0.0,
                              sr_p95=0.0, sr_max=0.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.before_sha),
        ]
        after = [
            make_timing_event(20, window_start=15400.0, sr_total=300.0,
                              waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.after_sha),
            make_timing_event(21, window_start=19000.0, sr_total=300.0,
                              waiting_reviews={"max": 3, "last": 3},
                              runtime_sha256=self.after_sha),
            make_timing_event(22, window_start=22600.0, sr_total=0.0, sr_p50=0.0,
                              sr_p95=0.0, sr_max=0.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.after_sha),
            make_timing_event(23, window_start=26200.0, sr_total=0.0, sr_p50=0.0,
                              sr_p95=0.0, sr_max=0.0,
                              waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.after_sha),
        ]
        report = self.cmp.compare_events(before, after, min_matched_windows=2,
                                         min_phase_reduction_pct=20.0)
        self.assertEqual(report["status"], "pass")
        self.assertEqual(len(report["undefined_reduction_strata"]), 1)
        self.assertEqual(
            report["undefined_reduction_strata"][0]["after_mean_seconds_per_tick"],
            0.0)

    def test_reports_unmatched_when_waiting_depth_or_admission_rate_cannot_be_matched(self):
        before = [
            make_timing_event(10, window_start=1000.0, waiting_reviews={"max": 3, "last": 3},
                              review_admissions=0, runtime_sha256=self.before_sha),
            make_timing_event(11, window_start=4600.0, waiting_reviews={"max": 3, "last": 3},
                              review_admissions=0, runtime_sha256=self.before_sha),
        ]
        # Different waiting depth
        after_diff_depth = [
            make_timing_event(20, window_start=8200.0, waiting_reviews={"max": 0, "last": 0},
                              review_admissions=0, runtime_sha256=self.after_sha),
            make_timing_event(21, window_start=11800.0, waiting_reviews={"max": 0, "last": 0},
                              review_admissions=0, runtime_sha256=self.after_sha),
        ]
        depth_report = self.cmp.compare_events(before, after_diff_depth, min_matched_windows=2)
        self.assertEqual(depth_report["status"], "unmatched")
        self.assertIn("no_overlapping_strata", depth_report["unmatched_reasons"])
        self.assertEqual(len(depth_report["unmatched_before_strata"]), 1)
        self.assertEqual(len(depth_report["unmatched_after_strata"]), 1)

        # Same waiting depth, but zero admissions vs active admissions must not match!
        after_active_admissions = [
            make_timing_event(22, window_start=8200.0, waiting_reviews={"max": 3, "last": 3},
                              review_admissions=2, runtime_sha256=self.after_sha),
            make_timing_event(23, window_start=11800.0, waiting_reviews={"max": 3, "last": 3},
                              review_admissions=2, runtime_sha256=self.after_sha),
        ]
        rate_report = self.cmp.compare_events(before, after_active_admissions, min_matched_windows=2)
        self.assertEqual(rate_report["status"], "unmatched")
        self.assertIn("no_overlapping_strata", rate_report["unmatched_reasons"])

    def test_refuses_same_runtime_or_mixed_runtimes_or_insufficient_matched_windows(self):
        before = [
            make_timing_event(10, window_start=1000.0, runtime_sha256=self.before_sha),
            make_timing_event(11, window_start=4600.0, runtime_sha256=self.before_sha),
        ]
        same = [
            make_timing_event(20, window_start=8200.0, sr_total=300.0, runtime_sha256=self.before_sha),
            make_timing_event(21, window_start=11800.0, sr_total=300.0, runtime_sha256=self.before_sha),
        ]
        same_report = self.cmp.compare_events(before, same, min_matched_windows=2)
        self.assertEqual(same_report["status"], "unmatched")
        self.assertIn("same_runtime_sha256", same_report["unmatched_reasons"])

        mixed = [
            make_timing_event(20, window_start=8200.0, sr_total=300.0, runtime_sha256=self.after_sha),
            make_timing_event(21, window_start=11800.0, sr_total=300.0, runtime_sha256="3" * 64),
        ]
        mixed_report = self.cmp.compare_events(before, mixed, min_matched_windows=2)
        self.assertEqual(mixed_report["status"], "unmatched")
        self.assertIn("mixed_after_runtime", mixed_report["unmatched_reasons"])

        one_window = [make_timing_event(20, window_start=8200.0, sr_total=300.0, runtime_sha256=self.after_sha)]
        short_report = self.cmp.compare_events(before, one_window, min_matched_windows=2)
        self.assertEqual(short_report["status"], "unmatched")
        self.assertIn("insufficient_matched_windows", short_report["unmatched_reasons"])

    def test_contiguous_journal_events_stratify_by_review_arrival_rate(self):
        # Before has 0 review arrivals in the contiguous window; after has 3 arrivals.
        before = [
            {"sequence": 10, "at": 900.0, "actor": CONTROLLER, "op": "say", "id": "b-start", "data": {"text": "start"}},
            make_timing_event(11, window_start=1000.0, duration=3600.0, review_admissions=0,
                              runtime_sha256=self.before_sha),
            {"sequence": 12, "at": 4700.0, "actor": CONTROLLER, "op": "say", "id": "b-end", "data": {"text": "end"}},
        ]
        after = [
            {"sequence": 20, "at": 8100.0, "actor": CONTROLLER, "op": "say", "id": "a-start", "data": {"text": "start"}},
            make_help_event(21, 9000.0, "run-1"),
            make_help_event(22, 9500.0, "run-2"),
            make_help_event(23, 10000.0, "run-3"),
            make_timing_event(24, window_start=8200.0, duration=3600.0, review_admissions=0,
                              sr_total=300.0, runtime_sha256=self.after_sha),
            {"sequence": 25, "at": 11900.0, "actor": CONTROLLER, "op": "say", "id": "a-end", "data": {"text": "end"}},
        ]
        report = self.cmp.compare_events(before, after, min_matched_windows=1)
        self.assertEqual(report["status"], "unmatched")
        self.assertIn("no_overlapping_strata", report["unmatched_reasons"])
        self.assertEqual(report["arrival_rate_mode"], "journal_help_events")

    def test_cli_baseline_and_compare_accept_house_read_pages_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            before_file = Path(tmp) / "before.json"
            after_file = Path(tmp) / "after.json"
            before_file.write_text(json.dumps({
                "events": [
                    make_timing_event(10, window_start=1000.0, sr_total=1000.0, runtime_sha256=self.before_sha),
                    make_timing_event(11, window_start=4600.0, sr_total=960.0, runtime_sha256=self.before_sha),
                ],
            }))
            after_file.write_text(json.dumps({
                "events": [
                    make_timing_event(20, window_start=8200.0, sr_total=400.0, runtime_sha256=self.after_sha),
                    make_timing_event(21, window_start=11800.0, sr_total=420.0, runtime_sha256=self.after_sha),
                ],
            }))
            script = Path(__file__).resolve().parents[1] / "scripts" / "coordinator_timing_comparison.py"

            base = subprocess.run(
                [sys.executable, str(script), "baseline", str(before_file), "--json"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(base.returncode, 0, base.stderr)
            base_json = json.loads(base.stdout)
            self.assertEqual(base_json["coverage"]["eligible_windows"], 2)

            passed = subprocess.run(
                [sys.executable, str(script), "compare", "--before", str(before_file),
                 "--after", str(after_file), "--json"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(passed.returncode, 0, passed.stderr)
            self.assertEqual(json.loads(passed.stdout)["status"], "pass")

            unmatched = subprocess.run(
                [sys.executable, str(script), "compare", "--before", str(before_file),
                 "--after", str(before_file), "--json"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(unmatched.returncode, 2, unmatched.stderr)
            self.assertEqual(json.loads(unmatched.stdout)["status"], "unmatched")

            # Single-stream JSONL with --before-runtime/--after-runtime and fail exit code 1.
            stream = Path(tmp) / "stream.jsonl"
            slow_after = [
                make_timing_event(30, window_start=15400.0, sr_total=950.0, runtime_sha256=self.after_sha),
                make_timing_event(31, window_start=19000.0, sr_total=940.0, runtime_sha256=self.after_sha),
            ]
            stream.write_text(
                "\n".join(json.dumps(e) for e in [
                    make_timing_event(10, window_start=1000.0, sr_total=1000.0, runtime_sha256=self.before_sha),
                    make_timing_event(11, window_start=4600.0, sr_total=960.0, runtime_sha256=self.before_sha),
                    *slow_after,
                ]) + "\n"
            )
            failed = subprocess.run(
                [sys.executable, str(script), "compare", str(stream),
                 "--before-runtime", self.before_sha, "--after-runtime", self.after_sha, "--json"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(failed.returncode, 1, failed.stderr)
            failed_json = json.loads(failed.stdout)
            self.assertEqual(failed_json["status"], "fail")
            cov = failed_json["before"]["coverage"]
            self.assertEqual(
                cov["eligible_windows"] + cov["excluded_windows"] + cov["filtered_other_runtime"],
                cov["total_windows"],
            )

            # Single-stream --split-sequence with human-readable output.
            split_run = subprocess.run(
                [sys.executable, str(script), "compare", str(stream), "--split-sequence", "20"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(split_run.returncode, 1, split_run.stderr)
            self.assertIn("Coordinator timing comparison: FAIL", split_run.stdout)

    def test_depth_band_isolates_zero_depth_and_overlapping_sequences_are_refused(self):
        before = [
            make_timing_event(10, window_start=1000.0, waiting_reviews={"max": 0, "last": 0},
                              runtime_sha256=self.before_sha),
            make_timing_event(11, window_start=4600.0, waiting_reviews={"max": 1, "last": 1},
                              runtime_sha256=self.before_sha),
        ]
        after = [
            make_timing_event(20, window_start=8200.0, waiting_reviews={"max": 2, "last": 2},
                              sr_total=400.0, runtime_sha256=self.after_sha),
        ]
        report = self.cmp.compare_events(
            before, after, min_matched_windows=1, depth_band=2,
        )
        # Depth 1 and depth 2 fall in band 1-2; depth 0 stays isolated and unmatched!
        self.assertEqual(report["status"], "pass")
        self.assertEqual(len(report["matched_strata"]), 1)
        self.assertEqual(report["matched_strata"][0]["stratum"]["waiting_depth"], "max=1-2,last=1-2")
        self.assertEqual(report["unmatched_before_strata"][0]["stratum"]["waiting_depth"], "max=0,last=0")

        # Overlapping sequence IDs across cohorts must be refused even with different runtimes.
        overlap_after = [
            make_timing_event(11, window_start=4600.0, waiting_reviews={"max": 1, "last": 1},
                              sr_total=300.0, runtime_sha256=self.after_sha),
        ]
        overlap_report = self.cmp.compare_events(before, overlap_after, min_matched_windows=1)
        self.assertEqual(overlap_report["status"], "unmatched")
        self.assertIn("overlapping_sequences", overlap_report["unmatched_reasons"])

    def test_slim_read_page_gives_clear_recovery_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            slim_file = Path(tmp) / "slim.json"
            slim_file.write_text(json.dumps({
                "cursor": {"through": 185031},
                "lines": ["185002 | say | watch-keeper | house-coordinator-timing-v1"],
            }))
            with self.assertRaisesRegex(ValueError, "read --full SEQ"):
                self.cmp.load_events([slim_file])


if __name__ == "__main__":
    unittest.main()
