"""Exercise the long-run seal growth measurement on disposable journals."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from house import record_checkpoint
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

    def test_checkpoint_cap_counts_rejected_candidate_then_freezes(self):
        params = dict(budget=growth.DEFAULT_HOT_BUDGET, rounds=5,
                      events_per_round=2, payload_bytes=800)
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            # Both fixtures must serialize timestamps to the same sizes.
            with patch("house.record.time.time", return_value=1_700_000_000.0):
                uncapped = growth.run_trial(Path(first), **params)
                cap = uncapped["round_records"][1]["checkpoint_bytes"]
                capped = growth.run_trial(Path(second), checkpoint_cap=cap, **params)
            key_size = (Path(second) / "hot/checkpoint" / record_checkpoint.KEY_NAME).stat().st_size

        self.assertEqual(capped["checkpoint_frozen_after_round"], 3)
        self.assertEqual(capped["checkpoint_peak_bytes"], cap)
        records = capped["round_records"]
        self.assertFalse(records[1]["checkpoint_frozen"])
        self.assertEqual(records[1]["checkpoint_bytes"], cap)
        self.assertEqual(records[1]["checkpoint_candidate_hot_bytes"],
                         records[1]["hot_after_seal_bytes"] + records[0]["checkpoint_bytes"] + key_size)

        rejected = records[2]
        self.assertTrue(rejected["checkpoint_frozen"])
        self.assertGreater(rejected["checkpoint_candidate_bytes"], cap)
        self.assertEqual(rejected["checkpoint_candidate_hot_bytes"],
                         rejected["hot_after_seal_bytes"] + rejected["checkpoint_candidate_bytes"] + key_size)
        self.assertGreaterEqual(rejected["peak_hot_bytes"], rejected["checkpoint_candidate_hot_bytes"])
        self.assertEqual([row["checkpoint_bytes"] for row in records[2:]], [cap] * 3)
        self.assertEqual([row["tail_events"] for row in records], [2, 2, 2, 4, 6])
        self.assertTrue(all(row["checkpoint_candidate_bytes"] is None for row in records[3:]))
        self.assertEqual(capped["cold_only_comparison"]["events"], 12)

    def test_cap_below_initial_checkpoint_leaves_no_installed_candidate(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            with self.assertRaisesRegex(ValueError, "initial checkpoint requires .* above the 1-byte checkpoint cap"):
                growth.run_trial(root, budget=growth.DEFAULT_HOT_BUDGET, rounds=1,
                                 events_per_round=1, payload_bytes=100, checkpoint_cap=1)
            self.assertEqual({p.name for p in (root / "hot/checkpoint").iterdir()},
                             {record_checkpoint.KEY_NAME})

    def test_argument_bounds_are_refused(self):
        for argv in (["--hot-budget", "0"], ["--rounds", "0"],
                     ["--events-per-round", "0"], ["--payload-bytes", "0"],
                     ["--checkpoint-bytes", "0"]):
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts/narrow_ledger_growth.py"), *argv],
                capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0, argv)


if __name__ == "__main__":
    unittest.main()
