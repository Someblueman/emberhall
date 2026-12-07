"""Exercise the narrow ledger live report wrapper."""
from pathlib import Path
import tempfile
import unittest

from scripts import narrow_ledger_report as report

ROOT = Path(__file__).resolve().parents[1]
SEED_BUNDLE = ROOT / "evidence/house-checkpoint-6992-afternoon20261115.bundle"
SEEDED_ANCHOR = "74339de5dda84c799fe43650ba273a84de31ba8a"


class NarrowLedgerReportTests(unittest.TestCase):
    def test_report_parity_and_budget(self):
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-report-test-") as scratch:
            result = report.run_report(Path(scratch))
        self.assertTrue(result["hot_within_budget"])
        self.assertEqual(result["parity"], "ok")
        self.assertEqual(result["events_recovered"], result["final_events"])
        self.assertEqual(result["head"], result["expected_head"])
        self.assertLess(result["replay_seconds"], 60)
        self.assertEqual(result["live_bytes_after_seal"], result["rounds"][-1]["after"]["hot"])
        self.assertLess(result["live_bytes_after_seal"], result["hot_budget_bytes"])
        self.assertFalse(result["seeded"])

    @unittest.skipUnless(SEED_BUNDLE.is_file(), "retained seed bundle absent")
    def test_seeded_report_matches_stock_on_real_history(self):
        # Slow: restores the retained 6,992-event bundle on a disposable copy.
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-report-seeded-") as scratch:
            result = report.run_report(Path(scratch), seed_bundle=SEED_BUNDLE,
                                       expected_anchor=SEEDED_ANCHOR)
        self.assertTrue(result["seeded"])
        self.assertEqual(result["original_events"], 6992)
        self.assertGreater(result["final_events"], result["original_events"])
        self.assertEqual(result["parity"], "ok")
        self.assertEqual(result["events_recovered"], result["final_events"])
        self.assertEqual(result["head"], result["expected_head"])
        self.assertTrue(result["hot_within_budget"])
        self.assertLess(result["live_bytes_after_seal"], result["hot_budget_bytes"])
        self.assertLess(result["replay_seconds"], 300)

    def test_report_rejects_missing_seeded_bundle(self):
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-report-missing-") as scratch:
            with self.assertRaises(ValueError):
                report.run_report(Path(scratch), seed_bundle=Path(scratch) / "missing.bundle",
                                   expected_anchor="a" * 40)


if __name__ == "__main__":
    unittest.main()
