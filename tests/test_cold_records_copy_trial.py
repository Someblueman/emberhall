"""Copy-trial at volume: pack, archive-only readback, both interruptions, corrupt.

Trialled on copies only; uses the real packer and real readers
(``house.work_metrics`` accounting, ``scripts.cold_records`` receipt
lookup) against disposable fixtures. Asserts byte-exact equivalence
between live values and archive-only values, and that both
locator-publication interruption points leave a complete recoverable
copy. One corrupted byte fails loudly, never as a zero.
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from house import mailbox_archive, work_metrics
from scripts import cold_records


def build_volume_fixture(root: Path, n_receipts: int) -> dict:
    """N valid envelope receipts + fixture files, deterministic bytes."""
    files: dict = {}
    for i in range(n_receipts):
        rid = format(i + 1, "064x")
        env = {"queued_at": float(i), "response_ready_at": float(i + (i % 7) + 1),
               "request": {"argv": ["read"]}, "response": {"ok": True}}
        rel = f"mailbox/{rid}.json"
        raw = json.dumps(env, sort_keys=True).encode()
        files[rel] = raw
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw)
    p = root / "logs/stdout.log"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"house-assignment-v1 {}\n" + b"line\n" * 16)
    files["logs/stdout.log"] = p.read_bytes()
    return files


class ColdRecordsCopyTrialTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cold-copy-trial-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.src = Path(self.tmp) / "trial-run"
        self.dest = Path(self.tmp) / "dest"

    def _live(self):
        return work_metrics.waiting(self.src.parent, self.src.name, 0.0, 1e9)

    def test_archive_only_readback_matches_live_at_volume(self):
        # Milestone: envelopes packed behind the hash manifest read back
        # byte-exactly by the real accounting and receipt lookups.
        for n in (64, 256):
            shutil.rmtree(self.src, ignore_errors=True)
            shutil.rmtree(self.dest, ignore_errors=True)
            files = build_volume_fixture(self.src, n)
            live = self._live()
            cold_records.pack_closed_run(self.src, self.dest)
            aside = Path(self.tmp) / f"aside-{n}"
            shutil.move(str(self.src), str(aside))
            with self.subTest(volume=n):
                self.assertEqual(
                    cold_records.waiting_from_archive(
                        self.dest, "trial-run", 0.0, 1e9), live)
                first_id = format(1, "064x")
                self.assertEqual(cold_records.lookup_receipt(
                    self.dest, first_id),
                    json.loads(files[f"mailbox/{first_id}.json"]))
                self.assertTrue(mailbox_archive.verify_archive_matches_source(
                    aside, self.dest))
                for rel, raw in files.items():
                    self.assertEqual(cold_records._read_entry(self.dest, rel), raw)

    def test_both_interruption_points_leave_complete_copy(self):
        files = build_volume_fixture(self.src, 32)
        live = self._live()
        with self.subTest(point="before_locator"):
            with self.assertRaises(cold_records.SimulatedCrash):
                cold_records.pack_closed_run(
                    self.src, self.dest, _crash_at="before_locator")
            self.assertFalse((self.dest / cold_records.LOCATOR_NAME).exists())
            got = cold_records.recover(self.dest)
            self.assertTrue(got["recovered"])
            self.assertEqual(cold_records.waiting_from_archive(
                self.dest, "trial-run", 0.0, 1e9), live)
            for rel, original in files.items():
                self.assertEqual(cold_records._read_entry(self.dest, rel), original)
            shutil.rmtree(self.dest, ignore_errors=True)
        with self.subTest(point="after_locator"):
            with self.assertRaises(cold_records.SimulatedCrash):
                cold_records.pack_closed_run(
                    self.src, self.dest, _crash_at="after_locator")
            self.assertTrue((self.dest / cold_records.LOCATOR_NAME).is_file())
            got = cold_records.recover(self.dest)
            self.assertFalse(got["recovered"])
            for rel, original in files.items():
                self.assertEqual((self.src / rel).read_bytes(), original)
            self.assertEqual(cold_records.waiting_from_archive(
                self.dest, "trial-run", 0.0, 1e9), live)

    def test_single_flipped_byte_fails_loudly(self):
        build_volume_fixture(self.src, 8)
        cold_records.pack_closed_run(self.src, self.dest)
        archive = self.dest / cold_records.ARCHIVE_NAME
        raw = bytearray(archive.read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        archive.write_bytes(raw)
        with self.assertRaises(cold_records.ArchiveCorruptionError):
            cold_records.waiting_from_archive(self.dest, "trial-run", 0.0, 1e9)


if __name__ == "__main__":
    unittest.main()
