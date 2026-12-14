"""Exercise the study hold with disposable stores and approved receipts."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import bounded_journal_study as study
from scripts import study_copy_hold as hold
from scripts.study_copy_input_receipt import input_receipt


class StudyCopyHoldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        root = Path(scratch.name)
        with patch.object(study, "TAIL", 2):
            bundle, _, _, runs, _, _ = study.fixture(root / "fixture")
        cls.export = root / "export"
        cls.export.mkdir()
        bundle.rename(cls.export / "journal.bundle")
        runs.rename(cls.export / "runs")
        cls.expected = input_receipt(cls.export)

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name)
        self.source = root / "source"
        shutil.copytree(self.export, self.source)
        self.store = root / "store"
        self.store.mkdir(mode=0o700)
        self.held = self.store / "inputs"

    def stage(self, *, max_bytes=1024 * 1024, free_floor=0):
        return hold.stage(self.source, self.store, self.expected,
                          max_bytes=max_bytes, free_floor=free_floor)

    def test_one_copy_survives_loss_of_source_and_concurrent_retry(self):
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(lambda _: self.stage(), range(2)))
        self.assertEqual(sorted(result["reused"] for result in results), [False, True])
        self.assertEqual(list(self.store.iterdir()), [self.held])
        self.assertEqual(results[0]["logical_bytes"], self.expected["logical_bytes"])
        self.assertGreater(results[0]["allocated_bytes"], 0)
        bundle = self.held / "journal.bundle"
        self.assertEqual(stat.S_IMODE(bundle.stat().st_mode), 0o400)
        shutil.rmtree(self.source)
        self.assertTrue(self.stage()["reused"])
        self.assertEqual(input_receipt(self.held), self.expected)

    def test_low_disk_and_allowance_refuse_before_copy(self):
        with patch.object(hold, "copy_inputs") as copy:
            with self.assertRaisesRegex(ValueError, "storage allowance"):
                self.stage(max_bytes=self.expected["logical_bytes"] - 1)
            with patch.object(hold.shutil, "disk_usage", return_value=SimpleNamespace(free=2048)):
                with self.assertRaisesRegex(ValueError, "insufficient space"):
                    self.stage(free_floor=2048)
        copy.assert_not_called()
        self.assertEqual(list(self.store.iterdir()), [])

    def test_change_or_link_cannot_publish_and_retry_can_recover(self):
        bundle = self.source / "journal.bundle"
        original = bundle.read_bytes()
        bundle.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        with self.assertRaisesRegex(ValueError, "differ from the approved receipt"):
            self.stage()
        self.assertEqual(list(self.store.iterdir()), [])
        bundle.unlink()
        bundle.symlink_to(self.export / "journal.bundle")
        with self.assertRaises(OSError):
            self.stage()
        self.assertEqual(list(self.store.iterdir()), [])
        bundle.unlink()
        bundle.write_bytes(original)
        pending = self.store / ".incoming"
        pending.mkdir()
        (pending / "partial").write_bytes(b"abandoned")
        self.assertFalse(self.stage()["reused"])
        self.assertEqual(list(self.store.iterdir()), [self.held])

    def test_falling_below_floor_discards_the_unpublished_copy(self):
        readings = [SimpleNamespace(free=2 * 1024 * 1024), SimpleNamespace(free=1023)]
        with patch.object(hold.shutil, "disk_usage", side_effect=readings):
            with self.assertRaisesRegex(ValueError, "fell below the floor"):
                self.stage(free_floor=1024)
        self.assertEqual(list(self.store.iterdir()), [])

    def test_changed_hold_is_never_replaced(self):
        self.stage()
        path = self.held / "runs" / format(4, "032x") / "stdout.jsonl"
        path.chmod(0o600)
        path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "differ from the approved receipt"):
            self.stage()
        self.assertEqual(path.read_bytes(), b"changed")
