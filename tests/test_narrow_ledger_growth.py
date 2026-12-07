"""Exercise the long-run seal growth measurement on disposable journals."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts import narrow_ledger_growth as growth

ROOT = Path(__file__).resolve().parents[1]


class NarrowLedgerGrowthTests(unittest.TestCase):
    def test_many_seals_keep_hot_within_budget_and_match_stock(self):
        with tempfile.TemporaryDirectory() as scratch:
            report = growth.run_trial(Path(scratch), budget=growth.DEFAULT_HOT_BUDGET,
                                      rounds=6, events_per_round=2, payload_bytes=800)
        self.assertEqual(report["rounds"], 6)
        records = report["round_records"]
        self.assertEqual(len(records), 6)
        for reading in records:
            self.assertLessEqual(reading["peak_hot_bytes"], growth.DEFAULT_HOT_BUDGET)
            self.assertLessEqual(reading["hot_after_seal_bytes"], growth.DEFAULT_HOT_BUDGET)
            self.assertEqual(reading["tail_events"], 2)
            self.assertGreater(reading["sealed_replay_seconds"], 0)
        # Checkpoint bytes grow with state but stay a small part of the budget.
        checkpoints = [reading["checkpoint_bytes"] for reading in records]
        self.assertEqual(checkpoints, sorted(checkpoints))
        self.assertLess(max(checkpoints), growth.DEFAULT_HOT_BUDGET // 4)
        cold = [reading["cold_bytes"] for reading in records]
        self.assertEqual(cold, sorted(cold))
        # Foundational arrival plus every appended say, recovered from cold only.
        self.assertEqual(report["cold_only_comparison"]["events"], 2 + 6 * 2)

    def test_budget_gate_refuses_mid_round(self):
        with tempfile.TemporaryDirectory() as scratch:
            with self.assertRaisesRegex(ValueError, "above the .*budget"):
                growth.run_trial(Path(scratch), budget=5000, rounds=2,
                                 events_per_round=4, payload_bytes=2000)
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/narrow_ledger_growth.py"),
             "--rounds", "2", "--hot-budget", "5000"],
            capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("budget", proc.stderr.lower())
        self.assertEqual(proc.stdout, "")

    def test_argument_bounds_are_refused(self):
        for argv in (["--hot-budget", "0"], ["--rounds", "0"],
                     ["--events-per-round", "0"], ["--payload-bytes", "0"]):
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts/narrow_ledger_growth.py"), *argv],
                capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0, argv)


if __name__ == "__main__":
    unittest.main()
