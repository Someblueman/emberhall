import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from scripts.recovery_points import compare, verify_prefixes


ROOT = Path(__file__).resolve().parents[1]
ANCHOR = "74339de5dda84c799fe43650ba273a84de31ba8a"


class RecoveryPointsTest(unittest.TestCase):
    def test_historical_points_share_the_latest_history(self):
        bundles = sorted((ROOT / "evidence").glob("house-checkpoint-*.bundle"))
        with tempfile.TemporaryDirectory() as directory:
            report = compare(bundles, ANCHOR, Path(directory))
        points = report["points"]
        self.assertEqual([point["events"] for point in points], [875, 2858, 3720, 3972, 6992])
        self.assertEqual(report["manifest"]["fallback"], points[0]["head"])
        self.assertEqual(report["manifest"]["latest"], points[-1]["head"])
        self.assertLess(report["latest_and_fallback_bytes"], 0.7 * report["complete_bundle_bytes"])

    def test_wrong_anchor_refuses_a_complete_copy(self):
        bundles = sorted((ROOT / "evidence").glob("house-checkpoint-*.bundle"))[:3]
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "bundle trust anchor mismatch"):
                compare(bundles, "0" * 40, Path(directory))

    def test_non_prefix_head_is_refused(self):
        latest = Mock()
        latest.git.return_value = b"newest\nshared\n"
        with self.assertRaisesRegex(ValueError, "first-parent history"):
            verify_prefixes(latest, [{"head": "shared"}, {"head": "fork"}])
