"""Covered-research verdict guards: refill safety and comparable exposure."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from house.covered_research_measure import exposure_comparable, measure, verdict

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "covered_research_measure.py"


def window(start, end, *, repeats, tokens, exposure, episodes=(), missing=0):
    return {
        "start_at": start,
        "end_at": end,
        "repeat_launches": repeats,
        "reported_tokens": tokens,
        "missing_usage": missing,
        "active_project_seconds": exposure,
        "bench_episodes": list(episodes),
    }


def episode(start, end, refilled):
    return {"start_at": start, "end_at": end, "refilled": refilled}


class CoveredResearchMeasureTests(unittest.TestCase):
    def test_passes_only_with_safe_refill_and_comparable_exposure(self):
        before = window(0, 10000, repeats=4, tokens=1000, exposure=8000)
        after = window(10000, 20000, repeats=2, tokens=700, exposure=8200,
                       episodes=[episode(11000, 15000, True)])
        result = verdict(before, after)
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(result["bench_safety"], "safe")
        self.assertTrue(result["comparable_exposure"])

    def test_open_episode_is_preserved_and_blocks_pass(self):
        before = window(0, 10000, repeats=4, tokens=1000, exposure=8000)
        after = window(10000, 20000, repeats=2, tokens=600, exposure=8000,
                       episodes=[episode(12000, None, True)])
        result = verdict(before, after)
        self.assertEqual(result["verdict"], "unknown")
        self.assertEqual(result["bench_safety"], "unknown")
        self.assertEqual(len(result["after"]["bench_episodes"]), 1)
        self.assertTrue(result["after"]["bench_episodes"][0]["censored"])
        self.assertEqual(result["after"]["bench_episodes"][0]["observed_seconds"], 8000.0)

    def test_ten_thousand_second_open_episode_stays_censored(self):
        before = window(0, 20000, repeats=4, tokens=1000, exposure=15000)
        after = window(20000, 40000, repeats=2, tokens=500, exposure=16000,
                       episodes=[episode(30000, None, False)])
        result = measure(before, after)
        self.assertEqual(result["verdict"], "unknown")
        kept = result["after"]["bench_episodes"][0]
        self.assertIsNone(kept["end_at"])
        self.assertTrue(kept["censored"])
        self.assertEqual(kept["observed_seconds"], 10000.0)
        self.assertFalse(kept["refilled"])

    def test_unrefilled_closed_episode_blocks_pass(self):
        before = window(0, 10000, repeats=4, tokens=1000, exposure=8000)
        after = window(10000, 20000, repeats=2, tokens=600, exposure=8000,
                       episodes=[episode(11000, 15000, False)])
        result = verdict(before, after)
        self.assertEqual(result["verdict"], "unknown")
        self.assertEqual(result["bench_safety"], "unknown")

    def test_absent_after_window_episode_blocks_pass(self):
        before = window(0, 10000, repeats=4, tokens=1000, exposure=8000)
        after = window(10000, 20000, repeats=2, tokens=600, exposure=8000)
        result = verdict(before, after)
        self.assertEqual(result["verdict"], "unknown")
        self.assertEqual(result["bench_safety"], "unknown")

    def test_missing_usage_in_either_window_blocks_pass(self):
        for missing_before, missing_after in ((1, 0), (0, 1)):
            with self.subTest(missing_before=missing_before, missing_after=missing_after):
                before = window(0, 10000, repeats=4, tokens=1000, exposure=8000,
                                missing=missing_before)
                after = window(10000, 20000, repeats=2, tokens=600, exposure=8000,
                               episodes=[episode(11000, 15000, True)], missing=missing_after)
                result = verdict(before, after)
                self.assertEqual(result["verdict"], "unknown")
                self.assertIn("token usage is incomplete", result["reason"])

    def test_unequal_windows_are_incomparable_not_a_pass(self):
        before = window(0, 10000, repeats=4, tokens=1000, exposure=8000)
        after = window(10000, 20000, repeats=2, tokens=500, exposure=3000,
                       episodes=[episode(11000, 15000, True)])
        result = verdict(before, after)
        self.assertEqual(result["verdict"], "incomparable")
        self.assertFalse(result["comparable_exposure"])
        self.assertEqual(result["exposure_ratio"], round(8000 / 3000, 4))

    def test_zero_exposure_is_incomparable(self):
        before = window(0, 10000, repeats=4, tokens=1000, exposure=0)
        after = window(10000, 20000, repeats=2, tokens=500, exposure=0,
                       episodes=[episode(11000, 15000, True)])
        self.assertFalse(exposure_comparable(0, 0))
        self.assertEqual(verdict(before, after)["verdict"], "incomparable")

    def test_safe_comparable_without_savings_fails(self):
        before = window(0, 10000, repeats=4, tokens=1000, exposure=8000)
        after = window(10000, 20000, repeats=2, tokens=900, exposure=8000,
                       episodes=[episode(11000, 15000, True)])
        result = verdict(before, after)
        self.assertEqual(result["verdict"], "fail")

    def test_cli_reports_verdict_and_preserves_censored(self):
        before = window(0, 10000, repeats=4, tokens=1000, exposure=8000)
        after = window(10000, 20000, repeats=2, tokens=500, exposure=8000,
                       episodes=[episode(12000, None, True)])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "windows.json"
            path.write_text(json.dumps({"before": before, "after": after}), encoding="utf-8")
            process = subprocess.run([sys.executable, str(SCRIPT), str(path)],
                                     check=True, capture_output=True, text=True, timeout=10)
        report = json.loads(process.stdout)
        self.assertEqual(report["verdict"], "unknown")
        self.assertTrue(report["after"]["bench_episodes"][0]["censored"])

    def test_episode_before_window_blocks_pass(self):
        before = window(0, 10000, repeats=4, tokens=1000, exposure=8000)
        after = window(10000, 20000, repeats=2, tokens=600, exposure=8000,
                       episodes=[episode(2000, 5000, True)])
        result = verdict(before, after)
        self.assertEqual(result["verdict"], "unknown")
        self.assertTrue(result["after"]["bench_episodes"][0]["censored"])
        self.assertEqual(result["after"]["bench_episodes"][0]["observed_seconds"], 0.0)

    def test_episode_after_window_blocks_pass(self):
        before = window(0, 10000, repeats=4, tokens=1000, exposure=8000)
        after = window(10000, 20000, repeats=2, tokens=600, exposure=8000,
                       episodes=[episode(21000, 25000, True)])
        result = verdict(before, after)
        self.assertEqual(result["verdict"], "unknown")
        self.assertTrue(result["after"]["bench_episodes"][0]["censored"])

    def test_episode_starting_before_window_blocks_pass(self):
        before = window(0, 10000, repeats=4, tokens=1000, exposure=8000)
        after = window(10000, 20000, repeats=2, tokens=600, exposure=8000,
                       episodes=[episode(5000, 15000, True)])
        result = verdict(before, after)
        self.assertEqual(result["verdict"], "unknown")
        kept = result["after"]["bench_episodes"][0]
        self.assertTrue(kept["censored"])
        self.assertEqual(kept["observed_seconds"], 5000.0)

    def test_episode_ending_after_window_blocks_pass(self):
        before = window(0, 10000, repeats=4, tokens=1000, exposure=8000)
        after = window(10000, 20000, repeats=2, tokens=600, exposure=8000,
                       episodes=[episode(11000, 25000, True)])
        result = verdict(before, after)
        self.assertEqual(result["verdict"], "unknown")
        kept = result["after"]["bench_episodes"][0]
        self.assertTrue(kept["censored"])
        self.assertEqual(kept["observed_seconds"], 9000.0)

    def test_omitted_missing_usage_blocks_pass(self):
        before = window(0, 10000, repeats=4, tokens=1000, exposure=8000)
        del before["missing_usage"]
        after = window(10000, 20000, repeats=2, tokens=600, exposure=8000,
                       episodes=[episode(11000, 15000, True)])
        result = verdict(before, after)
        self.assertEqual(result["verdict"], "unknown")
        self.assertIsNone(result["before"]["missing_usage"])

    def test_out_of_window_episode_alongside_inside_blocks_pass(self):
        before = window(0, 10000, repeats=4, tokens=1000, exposure=8000)
        after = window(10000, 20000, repeats=2, tokens=600, exposure=8000,
                       episodes=[episode(11000, 13000, True), episode(21000, 25000, True)])
        result = verdict(before, after)
        self.assertEqual(result["verdict"], "unknown")


if __name__ == "__main__":
    unittest.main()
