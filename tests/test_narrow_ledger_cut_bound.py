"""Check that repeated cuts keep the live writer small and the history exact."""
from pathlib import Path
import tempfile
import unittest

from scripts.narrow_ledger_cut_bound import run_bound


class CutBoundTests(unittest.TestCase):
    def test_repeated_advances_stay_under_budget_without_losing_events(self):
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-bound-test-") as folder:
            report = run_bound(Path(folder), 64 * 1024, payload_bytes=6000,
                               rounds=3, events_per_round=4)
        self.assertEqual(len(report["rounds"]), 3)
        totals = [row["total_events"] for row in report["rounds"]]
        self.assertEqual(totals, sorted(totals))
        self.assertGreater(totals[-1], totals[0])
        for row in report["rounds"]:
            self.assertLessEqual(row["hot_before_advance_bytes"], report["hot_budget_bytes"])
            self.assertLessEqual(row["fresh_writer_bytes"], report["hot_budget_bytes"])
        cold = [row["sealed_cold_bytes"] for row in report["rounds"]]
        self.assertEqual(cold, sorted(cold))
        self.assertGreater(cold[-1], report["hot_budget_bytes"])

    def test_budget_refusal_is_loud(self):
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-bound-tight-") as folder:
            with self.assertRaisesRegex(ValueError, "above the .*byte budget"):
                run_bound(Path(folder), 1024, payload_bytes=6000, rounds=1,
                          events_per_round=4)


if __name__ == "__main__":
    unittest.main()
