"""Focused tests for the matched-window covered-work measurement harness.

Project: house-choice-20261213-covered-research-or-leaf-row
(Wait Briefly When Research Finds the Work Already Covered).
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.record import Record  # noqa: E402
from scripts.covered_research_measurement import DELAY_SECONDS, measure  # noqa: E402

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "covered_research_measurement.py"


def explorer_run(run_id, started_at, usage=None, *, explore_generation=1):
    record = {
        "run": run_id,
        "resident": "alice",
        "agent": "codex",
        "model": "gpt-6.1-sol",
        "status": "completed",
        "started_at": float(started_at),
        "explore_generation": explore_generation,
    }
    if usage is not None:
        record["usage"] = dict(usage)
    return record


def state_with(releases, runs, at):
    rounds = {}
    for round_id, closed_at, covered_by in releases:
        record = {
            "owner": "alice",
            "status": "released",
            "closed_at": float(closed_at),
            "closed_sequence": 1,
        }
        if covered_by is not None:
            record["covered_by"] = covered_by
        rounds[round_id] = record
    return {
        "at": float(at),
        "shelf": {"rounds": rounds},
        "life": {"runs": {record["run"]: record for record in runs}},
    }


USAGE = {
    "input_tokens": 1000,
    "output_tokens": 200,
    "cached_input_tokens": 500,
    "total_tokens": 1700,
}


class MeasurementHarnessTests(unittest.TestCase):
    def test_covered_window_defers_while_ordinary_window_repeats(self):
        # Ordinary release at 10000 repeats once in its 30-minute window;
        # covered release at 20000 defers with no repeat.
        state = state_with(
            [
                ("r-ord-base", 10_000.0, None),
                ("r-cov", 20_000.0, "house-proj-1"),
            ],
            [
                explorer_run("exp-repeat", 10_000.0 + 468, USAGE),
            ],
            at=20_000.0 + DELAY_SECONDS + 1,
        )
        summary = measure(state)
        self.assertEqual(2, summary["windows_observed"])
        self.assertEqual(0, summary["windows_censored"])
        self.assertEqual(1, summary["ordinary"]["windows"])
        self.assertEqual(1, summary["ordinary"]["repeat_launches"])
        self.assertEqual(1700, summary["ordinary"]["reported_tokens"]["total_tokens"])
        self.assertEqual(0, summary["covered"]["repeat_launches"])
        self.assertEqual(0, summary["covered"]["reported_tokens"]["total_tokens"])
        self.assertEqual(1.0, summary["comparison"]["relative_input_output_difference"])
        self.assertTrue(summary["comparison"]["fewer_repeat_launches"])
        self.assertNotIn("meets_25_percent_saving", summary["comparison"])
        self.assertEqual("descriptive", summary["comparison"]["status"])
        covered_window = summary["covered"]["per_window"][0]
        self.assertEqual("r-cov", covered_window["round"])
        self.assertEqual("house-proj-1", covered_window["covered_by"])

    def test_missing_usage_and_partial_usage_are_counted(self):
        state = state_with(
            [("r-cov", 20_000.0, "house-proj-1")],
            [
                explorer_run("exp-active", 20_500.0),  # no usage recorded
                explorer_run("exp-partial", 20_600.0, {"input_tokens": 5}),
            ],
            at=20_000.0 + DELAY_SECONDS + 1,
        )
        summary = measure(state)
        self.assertEqual(2, summary["covered"]["repeat_launches"])
        self.assertEqual(2, summary["covered"]["missing_usage_runs"])
        self.assertEqual(0, summary["covered"]["reported_tokens"]["total_tokens"])
        self.assertIsNone(summary["comparison"]["relative_input_output_difference"])
        self.assertNotIn("meets_25_percent_saving", summary["comparison"])

    def test_incomplete_usage_in_either_observed_group_makes_savings_indeterminate(self):
        releases = [
            ("r-ordinary", 10_000.0, None),
            ("r-covered", 20_000.0, "house-proj-1"),
        ]
        small_usage = dict(input_tokens=20, output_tokens=5, cached_input_tokens=0, total_tokens=25)
        for group in ("ordinary", "covered"):
            for usage in (None, {"input_tokens": 20}):
                with self.subTest(group=group, usage=usage):
                    runs = [
                        explorer_run("ordinary-complete", 10_200.0, USAGE),
                        explorer_run("ordinary-repeat", 10_400.0, usage if group == "ordinary" else USAGE),
                        explorer_run("covered-repeat", 20_200.0, usage if group == "covered" else small_usage),
                    ]
                    summary = measure(state_with(releases, runs, at=22_000.0))
                    comparison = summary["comparison"]
                    self.assertEqual(1, summary[group]["missing_usage_runs"])
                    self.assertTrue(comparison["fewer_repeat_launches"])
                    self.assertEqual("indeterminate", comparison["status"])
                    self.assertIn("incomplete Explorer token usage", comparison["reason"])
                    self.assertIsNone(comparison["relative_input_output_difference"])
                    self.assertNotIn("meets_25_percent_saving", comparison)

    def test_partial_optional_usage_preserves_totals_and_compares_input_output(self):
        state = state_with(
            [("ordinary", 10_000, None), ("covered", 20_000, "project")],
            [explorer_run("a", 10_100, {"input_tokens": 1000, "output_tokens": 200, "total_tokens": 1200}),
             explorer_run("b", 20_100, {"input_tokens": 100, "output_tokens": 20})],
            at=22_000,
        )
        summary = measure(state)
        self.assertEqual(1200, summary["ordinary"]["reported_tokens"]["total_tokens"])
        self.assertEqual(0, summary["ordinary"]["reported_field_runs"]["cached_input_tokens"])
        self.assertEqual(1, summary["ordinary"]["reported_field_runs"]["total_tokens"])
        self.assertEqual(0, summary["ordinary"]["missing_usage_runs"])
        self.assertEqual(0, summary["covered"]["missing_usage_runs"])
        self.assertEqual("descriptive", summary["comparison"]["status"])
        self.assertAlmostEqual(0.9, summary["comparison"]["relative_input_output_difference"])

    def test_overlapping_cohorts_never_claim_a_project_target(self):
        state = state_with(
            [("ordinary", 10_000, None), ("covered", 10_100, "project")],
            [explorer_run("repeat", 10_050, {"input_tokens": 100, "output_tokens": 20})],
            at=12_000,
        )
        summary = measure(state)
        self.assertTrue(summary["overlapping_windows"])
        self.assertEqual(["ordinary"], summary["covered"]["per_window"][0]["overlapping_rounds"])
        self.assertNotIn("meets_25_percent_saving", summary["comparison"])
        self.assertIn("not a project milestone", summary["interpretation"])

    def test_unobserved_window_is_censored_and_excluded_from_means(self):
        state = state_with(
            [("r-cov", 20_000.0, "house-proj-1")],
            [explorer_run("exp-early", 20_100.0, USAGE)],
            at=20_000.0 + 600.0,  # window still open
        )
        summary = measure(state)
        self.assertEqual(0, summary["windows_observed"])
        self.assertEqual(["r-cov"], summary["censored_rounds"])
        self.assertEqual(0, summary["covered"]["windows"])
        self.assertIsNone(summary["covered"]["mean_repeat_launches"])

    def test_no_releases_reports_empty_matched_windows(self):
        state = state_with([], [], at=30_000.0)
        summary = measure(state)
        self.assertEqual(0, summary["windows_observed"])
        self.assertEqual(0, summary["covered"]["windows"])
        self.assertEqual(0, summary["ordinary"]["windows"])
        self.assertIsNone(summary["comparison"]["relative_input_output_difference"])
        self.assertNotIn("meets_25_percent_saving", summary["comparison"])

    def test_window_boundaries_and_non_explorer_runs_are_excluded(self):
        state = state_with(
            [("r-ord", 10_000.0, None)],
            [
                explorer_run("exp-at-release", 10_000.0, USAGE),  # boundary: excluded
                explorer_run("exp-at-end", 10_000.0 + DELAY_SECONDS, USAGE),  # boundary: included
                {"run": "builder", "resident": "bob", "status": "completed",
                 "started_at": 10_100.0, "usage": USAGE},  # no explore_generation
            ],
            at=10_000.0 + DELAY_SECONDS + 1,
        )
        summary = measure(state)
        self.assertEqual(1, summary["ordinary"]["repeat_launches"])
        self.assertEqual(1, summary["ordinary"]["per_window"][0]["repeat_launches"])

    def test_real_covered_round_shape_from_journal_state_counts(self):
        import copy

        from tests.test_covered_research import build_state, start_and_release

        state = build_state()
        start_and_release(state, round_id="r-cov", covered_by="house-proj-1")
        # State at is the release time; advance past the window and add a
        # synthetic Explorer run record after the release.
        at = state["at"] + DELAY_SECONDS + 1
        state["life"]["runs"]["exp-after"] = explorer_run("exp-after", state["at"] + 100, USAGE)
        snapshot = copy.deepcopy(state)
        snapshot["at"] = at
        summary = measure(snapshot)
        self.assertEqual(1, summary["covered"]["windows"])
        self.assertEqual("house-proj-1", summary["covered"]["per_window"][0]["covered_by"])
        self.assertEqual(1, summary["covered"]["repeat_launches"])
        self.assertEqual(1700, summary["covered"]["reported_tokens"]["total_tokens"])

    def test_cli_prints_one_json_summary_from_state_file(self):
        state = state_with(
            [("r-ord", 10_000.0, None), ("r-cov", 20_000.0, "house-proj-1")],
            [explorer_run("exp-repeat", 10_468.0, USAGE)],
            at=20_000.0 + DELAY_SECONDS + 1,
        )
        with tempfile.TemporaryDirectory() as scratch:
            state_file = Path(scratch) / "state.json"
            state_file.write_text(json.dumps(state))
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--state", str(state_file)],
                capture_output=True,
                text=True,
                timeout=30,
            )
        self.assertEqual(0, result.returncode, result.stderr)
        summary = json.loads(result.stdout)
        self.assertEqual(1, summary["covered"]["windows"])
        self.assertNotIn("meets_25_percent_saving", summary["comparison"])

    def test_cli_reads_real_record_and_accepts_a_private_state_export(self):
        with tempfile.TemporaryDirectory() as scratch:
            repo = Path(scratch)
            subprocess.run(["git", "init", "--quiet", str(repo)], capture_output=True, check=True)
            record = Record(repo)
            record.found("Measurement fixture", "Read-only measurement fixture charter")
            state = record.read_state()
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--repo", str(repo)],
                capture_output=True,
                text=True,
                timeout=30,
                check=True,
            )
            self.assertEqual(measure(state), json.loads(result.stdout))
            self.assertFalse(list(repo.glob("*.json")))
            export = repo / "private-state.json"
            with export.open("x") as snapshot:
                json.dump(state, snapshot)
            from_export = subprocess.run(
                [sys.executable, str(SCRIPT), "--state", str(export)],
                capture_output=True,
                text=True,
                timeout=30,
                check=True,
            )
            self.assertEqual(json.loads(result.stdout), json.loads(from_export.stdout))


if __name__ == "__main__":
    unittest.main()
