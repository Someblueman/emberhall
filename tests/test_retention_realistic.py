"""Realistic multi-run measurement for bounded retention (disposable copies).

Three closed runs at the observed 3.5 MB median status size, plus mutation
and error receipts, synthetic opencode.db sets and clean stdout. Verifies
the milestone's measured byte claims and all parities.
"""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from house import housekeeping, mailbox, work_metrics
from tests.test_bounded_retention import _envelope, _key, NOW, OLD

RUNS = ["a" * 32, "b" * 32, "c" * 32]
BODY = 3_500_000


class RealisticRetentionTests(unittest.TestCase):
    def setUp(self):
        self.private = Path(tempfile.mkdtemp(prefix="retention-realistic-"))
        self.addCleanup(shutil.rmtree, self.private, ignore_errors=True)
        self.state = {"life": {"runs": {}}}
        self.before_hashes = {}
        for run in RUNS:
            folder = self.private / run
            (folder / "mailbox").mkdir(parents=True)
            self.state["life"]["runs"][run] = {"status": "completed", "outcome": "success", "ended_at": OLD}
            big = {"blob": "s" * BODY}
            for key, argv, result in (
                    (_key(1), ["status"], big),
                    (_key(2), ["digest"], big),
                    (_key(3), ["say"], {"sequence": 1})):
                (folder / "mailbox" / (key + ".json")).write_text(
                    json.dumps(_envelope(key, argv, result), sort_keys=True))
            (folder / "mailbox" / (_key(4) + ".json")).write_text(json.dumps(
                _envelope(_key(4), ["status"], ok=False, queued=2.0, ready=6.0), sort_keys=True))
            for name in ("opencode.db", "opencode.db-wal", "opencode.db-shm"):
                (folder / name).write_bytes(b"d" * 900_000)
            (folder / "stdout.jsonl").write_bytes(b'{"type":"step"}\n' * 50_000)
            for path in sorted(folder.rglob("*")):
                if path.is_file():
                    self.before_hashes[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()

    def _folder_bytes(self, run):
        folder = self.private / run
        return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())

    def test_measured_reduction_and_parities(self):
        before_bytes = {run: self._folder_bytes(run) for run in RUNS}
        waits_before = {run: work_metrics.waiting(self.private, run, 0.0, NOW) for run in RUNS}
        report = housekeeping.retention_report(self.state, self.private, now=NOW)
        self.assertEqual(len(report["runs"]), 3)
        housekeeping.apply_retention(self.state, self.private, now=NOW, held=set())
        after_bytes = {run: self._folder_bytes(run) for run in RUNS}
        # >90% total reduction across the read-heavy copies.
        self.assertLess(sum(after_bytes.values()) * 10, sum(before_bytes.values()))
        for run in RUNS:
            self.assertEqual(waits_before[run],
                             work_metrics.waiting(self.private, run, 0.0, NOW))
            folder = self.private / run
            # Mutation + error bytes identical to before.
            for key in (_key(3), _key(4)):
                after = hashlib.sha256(
                    (folder / "mailbox" / (key + ".json")).read_bytes()).hexdigest()
                self.assertEqual(after, self.before_hashes[str(folder / "mailbox" / (key + ".json"))])
            # Closed clean copies fully reclaimed; stdout gone.
            for name in ("opencode.db", "opencode.db-wal", "opencode.db-shm", "stdout.jsonl"):
                self.assertFalse((folder / name).exists(), name)
            # Lookups still work for kept and stubbed receipts.
            self.assertIn("result", mailbox.lookup_receipt(self.private, run, _key(3))["response"])
            self.assertTrue(mailbox.lookup_receipt(self.private, run, _key(1))["response"]["omitted_read_body"])
        # Report the measured numbers for the evidence note.
        print(f"REALISTIC before={sum(before_bytes.values())} after={sum(after_bytes.values())} "
              f"ratio={sum(after_bytes.values())/sum(before_bytes.values()):.4f}")


if __name__ == "__main__":
    unittest.main()
