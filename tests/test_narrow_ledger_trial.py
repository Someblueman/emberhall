"""Exercise the bounded writer and the cold-only recovery failure paths."""

from pathlib import Path
import shutil
import tempfile
import unittest

from house.record import REF
from scripts import narrow_ledger_trial as trial


class NarrowLedgerTrialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.root = Path(scratch.name)
        cls.result = trial.run_trial(cls.root)

    def test_later_writes_fit_budget_and_recover_in_order(self):
        budget = self.result["hot_budget_bytes"]
        original = self.result["original"]
        final = self.result["final"]
        rounds = self.result["rounds"]
        self.assertEqual(original["events"], 1)
        self.assertEqual(len(rounds), 3)
        previous = original["after"]
        for reading in rounds:
            self.assertEqual(reading["before"], previous)
            self.assertGreater(reading["before_seal"]["hot"], previous["hot"])
            self.assertLessEqual(reading["peak_hot_after_write"], budget)
            self.assertEqual(reading["after"]["hot"], original["after"]["hot"])
            self.assertGreater(reading["after"]["cold"], previous["cold"])
            previous = reading["after"]
        self.assertGreater(previous["cold"] - original["after"]["cold"], budget)
        hot = self.root / "hot.git"
        self.assertEqual(trial.store_bytes(hot), previous["hot"])
        objects = hot / "objects"
        hot_files = {p.relative_to(objects).as_posix() for p in objects.rglob("*") if p.is_file()}
        self.assertEqual(hot_files, {"info/alternates"})

        state, events, head = trial.recover(
            self.root / "cold", self.result["anchor"], final["head"])
        self.assertEqual(head, final["head"])
        self.assertEqual(state["sequence"], final["events"])
        self.assertEqual([event["op"] for event in events], ["found", "arrive"] + ["say"] * 36)
        retry = self.result["cold_request_retry"]
        self.assertTrue(retry["replayed"])
        self.assertEqual(events[retry["sequence"] - 1]["id"], retry["request"])
        self.assertEqual(sum(event["id"] == retry["request"] for event in events), 1)

    def test_recovery_rejects_a_missing_or_damaged_segment(self):
        for fault in ("missing segment", "missing index", "damaged pack"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as scratch:
                cold = Path(scratch) / "cold"
                shutil.copytree(self.root / "cold", cold)
                pack = min((cold / "pack").glob("*.pack"))
                if fault == "damaged pack":
                    data = bytearray(pack.read_bytes())
                    data[-1] ^= 1
                    pack.unlink()
                    pack.write_bytes(data)
                else:
                    pack.with_suffix(".idx").unlink()
                    if fault == "missing segment":
                        pack.unlink()
                with self.assertRaises(ValueError):
                    trial.recover(cold, self.result["anchor"], self.result["final"]["head"])

    def test_recovery_checks_the_independent_foundation(self):
        with self.assertRaisesRegex(ValueError, "foundation anchor mismatch"):
            trial.recover(self.root / "cold", "f" * 40, self.result["final"]["head"])

    def test_seeded_trial_preserves_the_original_cut_and_supplied_bundle(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            seed = trial.new_record(root / "seed.git")
            founded = seed.found("Seed journal", "Rules for a separate fixture.")
            seed.append("arrive", "seed-resident", {"name": "Ponder"}, "seed-arrive")
            seed.append("say", "seed-resident", {"text": "An event before the trial."}, "seed-note")
            bundle = root / "seed.bundle"
            seed.bundle(str(bundle))
            before = bundle.read_bytes()
            workspace = root / "trial"
            workspace.mkdir()

            with self.assertRaisesRegex(ValueError, "trust anchor mismatch"):
                trial.run_trial(workspace, seed_bundle=bundle, expected_anchor="f" * 40)
            accepted = root / "accepted"
            accepted.mkdir()
            result = trial.run_trial(
                accepted, seed_bundle=bundle, expected_anchor=founded["anchor"])
            self.assertEqual(result["original"]["head"], seed.ref(REF))
            self.assertEqual(result["original"]["events"], 3)
            self.assertEqual(result["final"]["events"], 40)
            self.assertEqual(bundle.read_bytes(), before)
