"""Exercise sealing with larger payloads and the budget gate."""
from pathlib import Path
import tempfile
import unittest

from scripts import narrow_ledger_large_payloads as large
from scripts import narrow_ledger_trial as archive


class NarrowLedgerLargePayloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.root = Path(scratch.name)
        cls.result = large.run_trial(cls.root, large.DEFAULT_HOT_BUDGET)

    def test_large_payloads_stay_bounded_with_parity_each_round(self):
        self.assertGreaterEqual(self.result["payload_bytes"], 14 * 1024)
        self.assertLessEqual(self.result["rounds"][0]["peak_hot_bytes"], self.result["hot_budget_bytes"])
        cold = self.root / "cold"
        self.assertGreater(archive.store_bytes(cold), self.result["hot_budget_bytes"])
        state, events, head = archive.recover(cold, self.result["anchor"], self.result["cold_head"])
        self.assertEqual(head, self.result["cold_head"])
        self.assertEqual(state["sequence"], self.result["cold_only_comparison"]["events"])

    def test_budget_gate_refuses_and_exits_nonzero(self):
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-gate-") as folder:
            with self.assertRaisesRegex(ValueError, "above the .*budget"):
                large.run_trial(Path(folder), 1024)


if __name__ == "__main__":
    unittest.main()
