import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from house import home, source_delivery
from house.review_probe_cache import ProbeCache


class PendingContributionDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.private = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(home, "_TERMINAL_RECEIPTS", ProbeCache()))

    def contribution(self, run, commit="original"):
        room = self.private / run
        room.mkdir(exist_ok=True)
        (room / "contribution.json").write_text(json.dumps({
            "status": "pending-review", "commit": commit, "paths": ["house/home.py"],
        }))
        return room

    def terminal(self, run, commit="original"):
        room = self.contribution(run, commit)
        receipt = room / "integration.json"
        receipt.write_text(json.dumps({"run": run, "contribution": commit, "status": "integrated"}))
        return receipt

    def discover(self, **options):
        return [item["run"] for item in home.pending_contributions(self.private, **options)]

    def test_warm_scan_only_reads_terminal_metadata_and_honors_request_filter(self):
        self.terminal("closed")
        self.contribution("waiting")
        self.contribution("other")
        self.assertEqual(self.discover(), ["other", "waiting"])
        requests = {
            "a": {"status": "pending", "review_run": "closed"},
            "b": {"status": "assigned", "review_run": "waiting"},
            "c": {"status": "resolved", "review_run": "other"},
        }
        observed = []
        read_text = Path.read_text

        def read(path, *args, **kwargs):
            observed.append(path.relative_to(self.private))
            return read_text(path, *args, **kwargs)

        with patch.object(Path, "read_text", read):
            self.assertEqual(self.discover(requests=requests), ["waiting"])
        self.assertEqual(observed, [Path("waiting/contribution.json")])

    def test_reopens_on_missing_malformed_or_mismatched_terminal_evidence(self):
        missing = self.terminal("missing")
        malformed = self.terminal("malformed")
        changed = self.terminal("changed")
        self.assertEqual(self.discover(), [])
        missing.unlink()
        malformed.write_text("{")
        self.contribution("changed", commit="replacement")
        self.assertEqual(self.discover(skip_unreadable=True), ["changed", "malformed", "missing"])
        self.assertIsNone(source_delivery.review_result(self.private, changed.parent.name))

    def test_receipt_modified_during_validation_is_rechecked_on_the_next_scan(self):
        receipt = self.terminal("racing")
        review_result = source_delivery.review_result

        def replace_after_read(private, run):
            result = review_result(private, run)
            receipt.unlink()
            return result

        with patch.object(source_delivery, "review_result", replace_after_read):
            self.assertEqual(self.discover(), [])
        self.assertEqual(len(home._TERMINAL_RECEIPTS), 0)
        self.assertEqual(self.discover(), ["racing"])

    def test_changed_malformed_contribution_preserves_strict_and_recovery_paths(self):
        receipt = self.terminal("changed")
        self.assertEqual(self.discover(), [])
        (receipt.parent / "contribution.json").write_text("{")
        with self.assertRaises(json.JSONDecodeError):
            self.discover()
        self.assertEqual(self.discover(skip_unreadable=True), [])
