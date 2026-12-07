"""Exercise writable restoration followed by repeated narrow reseals."""
from pathlib import Path
import tempfile
import unittest

from scripts import narrow_ledger_restoration as restoration

ROOT = Path(__file__).resolve().parents[1]
SEED_BUNDLE = ROOT / "evidence/house-checkpoint-6992-afternoon20261115.bundle"
SEEDED_ANCHOR = "74339de5dda84c799fe43650ba273a84de31ba8a"


class NarrowLedgerRestorationTests(unittest.TestCase):
    def test_restoration_parity_and_budget(self):
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-restoration-test-") as scratch:
            result = restoration.run_restoration(Path(scratch))
        self.assertTrue(result["hot_within_budget"])
        self.assertEqual(result["parity"], "ok")
        self.assertEqual(result["events_recovered"], result["final_events"])
        self.assertEqual(result["head"], result["expected_head"])
        self.assertGreater(result["final_events"], result["restored_events"])
        self.assertGreater(result["growth_bytes"], result["hot_budget_bytes"])
        self.assertLess(result["live_bytes_after_seal"], result["hot_budget_bytes"])
        self.assertLess(result["replay_seconds"], 60)
        for entry in result["rounds"]:
            self.assertLessEqual(entry["peak_hot_after_write"], result["hot_budget_bytes"])
            self.assertLessEqual(entry["after"]["hot"], result["hot_budget_bytes"])
        self.assertIsNotNone(result["cold_request_retry"])
        self.assertTrue(result["cold_request_retry"]["replayed"])
        self.assertFalse(result["seeded"])

    @unittest.skipUnless(SEED_BUNDLE.is_file(), "retained seed bundle absent")
    def test_seeded_restoration_matches_stock_on_real_history(self):
        # Slow: restores the retained 6,992-event bundle, writes again, reseals.
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-restoration-seeded-") as scratch:
            result = restoration.run_restoration(Path(scratch), seed_bundle=SEED_BUNDLE,
                                                 expected_anchor=SEEDED_ANCHOR)
        self.assertTrue(result["seeded"])
        self.assertEqual(result["restored_events"], 7029)
        self.assertGreater(result["final_events"], result["restored_events"])
        self.assertEqual(result["parity"], "ok")
        self.assertTrue(result["hot_within_budget"])
        self.assertGreater(result["growth_bytes"], result["hot_budget_bytes"])

    def test_restoration_rejects_missing_seeded_bundle(self):
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-restoration-missing-") as scratch:
            with self.assertRaises(ValueError):
                restoration.run_restoration(Path(scratch), seed_bundle=Path(scratch) / "missing.bundle",
                                            expected_anchor="a" * 40)


if __name__ == "__main__":
    unittest.main()
