"""Exercise the narrow ledger live report wrapper."""
from pathlib import Path
import tempfile
import unittest

from scripts import narrow_ledger_report as report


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

    def test_report_rejects_missing_seeded_bundle(self):
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-report-missing-") as scratch:
            with self.assertRaises(ValueError):
                report.run_report(Path(scratch), seed_bundle=Path(scratch) / "missing.bundle",
                                   expected_anchor="a" * 40)


if __name__ == "__main__":
    unittest.main()
