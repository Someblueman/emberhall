import tempfile
import unittest
from pathlib import Path

from house.record import ANCHOR, REF, Record
from scripts.recovery_point_restore import init_record, restore_point
from scripts.recovery_points import digest


EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"
ANCHOR_ID = "74339de5dda84c799fe43650ba273a84de31ba8a"
LATEST = EVIDENCE / "house-checkpoint-6992-afternoon20261115.bundle"


class SelectedRestoreTest(unittest.TestCase):
    def test_real_middle_checkpoint_restores_with_exact_state_and_events(self):
        complete, = EVIDENCE.glob("house-checkpoint-3720-*.bundle")
        before = digest(LATEST)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            expected = init_record(root / "complete")
            receipt = expected.restore(str(complete), ANCHOR_ID)
            destination = root / "selected"
            self.assertEqual(restore_point(LATEST, ANCHOR_ID, receipt["head"], destination),
                             receipt)
            restored = Record(destination)
            self.assertEqual(restored.ref(ANCHOR), ANCHOR_ID)
            self.assertEqual(restored.read(), expected.read())
        self.assertEqual(digest(LATEST), before)

    def test_unknown_head_does_not_publish_refs(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "selected"
            with self.assertRaisesRegex(ValueError, "first-parent"):
                restore_point(LATEST, ANCHOR_ID, "0" * 40, destination)
            restored = Record(destination)
            self.assertIsNone(restored.ref(REF))
            self.assertIsNone(restored.ref(ANCHOR))
            self.assertEqual(restored.git("for-each-ref", "refs/house-import"), b"")

    def test_corrupt_pack_does_not_publish_refs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            damaged = root / "damaged.bundle"
            with LATEST.open("rb") as stream:
                damaged.write_bytes(stream.read(4096))
            destination = root / "selected"
            with self.assertRaises(ValueError):
                restore_point(damaged, ANCHOR_ID, "18d901382c5f200739d3fa0e93fea9e6a6eed5d8",
                              destination)
            restored = Record(destination)
            self.assertIsNone(restored.ref(REF))
            self.assertIsNone(restored.ref(ANCHOR))

    def test_existing_destination_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory)
            marker = destination / "keep"
            marker.write_text("keep")
            with self.assertRaises(FileExistsError):
                restore_point(LATEST, ANCHOR_ID, "0" * 40, destination)
            self.assertEqual(marker.read_text(), "keep")
