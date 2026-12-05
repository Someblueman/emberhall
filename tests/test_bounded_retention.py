"""Bounded retention on disposable run copies: thin read-only bodies only.

Copy-trial slice of keep-only-what-the-house-reads. All fixtures live in
temp dirs; no live private folder or mailbox is ever touched. Mutations,
errors and pending envelopes stay byte for byte; waiting() and
lookup_receipt() keep working after thinning.
"""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from house import housekeeping, mailbox, work_metrics
from house.life import CONTROLLER
from house.maintenance import FAILED_ATTEMPTS
from tests.support import HouseCase

NOW = 20_000_000.0
OLD = NOW - housekeeping.RECORD_SECONDS - 3600


def _key(n: int) -> str:
    return format(n, "064x")


def _fingerprint(argv) -> str:
    return hashlib.sha256(json.dumps(argv, separators=(",", ":")).encode()).hexdigest()


def _envelope(key: str, argv, result=None, *, ok=True, queued=1.0, ready=5.0,
              pending=False) -> dict:
    item = {"sha256": _fingerprint(argv),
            "request": {"version": 1, "id": key, "argv": argv},
            "first_seen": queued, "queued_at": queued}
    if not pending:
        response = {"id": key, "sha256": item["sha256"], "ok": ok}
        if ok:
            response["result"] = result
        else:
            response["error"] = "ValueError: boom"
        item["response"] = response
        item["response_ready_at"] = ready
    return item


def _write(folder: Path, key: str, item) -> Path:
    path = folder / "mailbox" / (key + ".json")
    if isinstance(item, (bytes, bytearray)):
        path.write_bytes(item)
    else:
        path.write_text(json.dumps(item, sort_keys=True))
    return path


def _snapshot(folder: Path) -> dict:
    return {str(p.relative_to(folder)): p.read_bytes()
            for p in sorted(folder.rglob("*")) if p.is_file() and not p.is_symlink()}


class BoundedRetentionTests(unittest.TestCase):
    def setUp(self):
        self.private = Path(tempfile.mkdtemp(prefix="bounded-retention-"))
        self.addCleanup(shutil.rmtree, self.private, ignore_errors=True)
        self.state = {"life": {"runs": {}}}
        self.held = set()

    def _run(self, run: str, *, status="completed", ended=OLD):
        folder = self.private / run
        (folder / "mailbox").mkdir(parents=True)
        self.state["life"]["runs"][run] = {
            "status": status, "outcome": "success", "ended_at": ended,
        }
        return folder

    def _seed_completed(self, run: str) -> dict:
        """One read-heavy run with every envelope kind + spent copies."""
        folder = self._run(run)
        big = {"blob": "x" * 600_000}
        keys = {}
        _write(folder, _key(1), _envelope(_key(1), ["status"], big))
        _write(folder, _key(2), _envelope(_key(2), ["read", "--limit", "5"], big))
        _write(folder, _key(3), _envelope(_key(3), ["say", "--as", "r", "hi"],
                                          {"sequence": 1, "replayed": False}))
        _write(folder, _key(4), _envelope(_key(4), ["status"], ok=False, queued=2.0, ready=6.0))
        _write(folder, _key(5), _envelope(_key(5), ["status"], pending=True))
        for name in ("opencode.db", "opencode.db-wal", "opencode.db-shm"):
            (folder / name).write_bytes(b"y" * 50_000)
        (folder / "stdout.jsonl").write_bytes(b'{"type":"step"}\n' * 5000)
        return {"keys": [_key(i) for i in (1, 2, 3, 4, 5)]}

    def test_classify_only_thins_successful_read_only(self):
        big = {"blob": "x" * 1000}
        self.assertEqual(housekeeping.classify_envelope(
            _envelope(_key(1), ["status"], big))[0], "strip")
        self.assertEqual(housekeeping.classify_envelope(
            _envelope(_key(2), ["say"], {"a": 1}))[0], "keep")
        self.assertEqual(housekeeping.classify_envelope(
            _envelope(_key(3), ["status"], ok=False))[0], "keep")
        self.assertEqual(housekeeping.classify_envelope(
            _envelope(_key(4), ["status"], pending=True))[0], "keep")
        self.assertEqual(housekeeping.classify_envelope({"nope": 1})[0], "keep")

    def test_dry_report_changes_nothing(self):
        run = "a" * 32
        self._seed_completed(run)
        before = _snapshot(self.private / run)
        report = housekeeping.retention_report(self.state, self.private, now=NOW)
        self.assertEqual(before, _snapshot(self.private / run))
        self.assertFalse(report["applied"])
        self.assertIn(run, report["runs"])
        entry = report["runs"][run]
        self.assertEqual(len(entry["envelopes"]), 5)
        strips = [e for e in entry["envelopes"] if e["action"] == "strip"]
        self.assertEqual(len(strips), 2)
        self.assertGreater(report["reclaimable_bytes"], 0)

    def test_apply_preserves_mutations_errors_waiting_and_lookups(self):
        run = "a" * 32
        self._seed_completed(run)
        folder = self.private / run
        before = {k: _snapshot(folder) for k in [run]}
        waits_before = work_metrics.waiting(self.private, run, 0.0, NOW)
        private_receipt = folder / "mailbox" / (_key(1) + ".json")
        private_receipt.chmod(0o600)
        live_before = {k: mailbox.lookup_receipt(self.private, run, k) for k in
                       [_key(1), _key(3), _key(4)]}
        report = housekeeping.apply_retention(self.state, self.private, now=NOW,
                                              held=self.held)
        self.assertTrue(report["applied"])
        self.assertEqual(private_receipt.stat().st_mode & 0o777, 0o600)
        waits_after = work_metrics.waiting(self.private, run, 0.0, NOW)
        self.assertEqual(waits_before, waits_after)
        # Mutation and error envelopes are byte-identical.
        self.assertEqual((folder / "mailbox" / (_key(3) + ".json")).read_bytes(),
                         before[run][f"mailbox/{_key(3)}.json"])
        self.assertEqual((folder / "mailbox" / (_key(4) + ".json")).read_bytes(),
                         before[run][f"mailbox/{_key(4)}.json"])
        # All lookups still work; stripped ones are stubs with hashes.
        for k in (_key(1), _key(2)):
            stub = mailbox.lookup_receipt(self.private, run, k)
            self.assertTrue(stub["response"]["omitted_read_body"])
            self.assertIn("result_sha256", stub["response"])
            self.assertIn("result_bytes", stub["response"])
        self.assertEqual(mailbox.lookup_receipt(self.private, run, _key(3)),
                         live_before[_key(3)])
        # Byte reduction on the read-heavy pair exceeds 90%.
        before_bytes = sum(len(before[run][f"mailbox/{k}.json"]) for k in (_key(1), _key(2)))
        after_bytes = sum(len((folder / "mailbox" / (k + ".json")).read_bytes()) for k in (_key(1), _key(2)))
        self.assertLess(after_bytes * 10, before_bytes)
        # Closed clean copies are reclaimed.
        self.assertFalse((folder / "opencode.db").exists())
        self.assertFalse((folder / "stdout.jsonl").exists())
        # Journal-free check: no files beyond mailbox + run folder were created.
        self.assertFalse((self.private / "journal").exists())

    def test_failed_active_recent_and_held_runs_untouched(self):
        proof = next(iter(FAILED_ATTEMPTS.values())).run
        self._seed_completed("b" * 32)
        self.state["life"]["runs"]["b" * 32]["outcome"] = "failed"
        active_folder = self._run("c" * 32, status="active", ended=NOW)
        _write(active_folder, _key(1), _envelope(_key(1), ["status"], {"blob": "z" * 600_000}))
        recent_folder = self._run("d" * 32, ended=NOW - 3600)
        _write(recent_folder, _key(1), _envelope(_key(1), ["status"], {"blob": "z" * 600_000}))
        held_folder = self._run(proof, ended=OLD)
        _write(held_folder, _key(1), _envelope(_key(1), ["status"], {"blob": "z" * 600_000}))
        before = {p: _snapshot(p) for p in
                  (self.private / ("b" * 32), active_folder, recent_folder, held_folder)}
        housekeeping.apply_retention(self.state, self.private, now=NOW)
        for folder, snap in before.items():
            self.assertEqual(snap, _snapshot(folder))

    def test_pending_and_unreadable_kept(self):
        run = "e" * 32
        folder = self._run(run)
        _write(folder, _key(5), _envelope(_key(5), ["status"], pending=True))
        (folder / "mailbox" / (_key(6) + ".json")).write_bytes(b"not json {")
        before = _snapshot(folder)
        report = housekeeping.retention_report(self.state, self.private, now=NOW)
        self.assertEqual(before, _snapshot(folder))
        actions = {e["key"]: e["action"] for e in report["runs"][run]["envelopes"]}
        self.assertEqual(actions[_key(5)], "keep")
        self.assertEqual(actions[_key(6)], "keep")


class ReplayedRetentionTests(HouseCase):
    def test_budget_and_apply_protect_real_non_success_outcomes(self):
        self.record.append("arrive", CONTROLLER, {"name": "Clock"})
        private = self.record.common / "house-home"
        successful = "1" * 32
        pinned = next(iter(FAILED_ATTEMPTS.values())).run
        outcomes = {successful: "success", "2" * 32: "failed",
                    "3" * 32: "interrupted", "4" * 32: "quota", pinned: "success"}
        for run, outcome in outcomes.items():
            self.record.append("life", CONTROLLER, {
                "kind": "run-start", "run": run, "resident": "resident-" + run,
                "agent": "codex", "model": "gpt-6.1-sol", "source_head": "a" * 40,
                "workspace": "residents/" + run, "policy_revision": "baseline", "mode": "work",
            })
            self.record.append("life", CONTROLLER, {
                "kind": "run-finish", "run": run, "outcome": outcome,
                "exit_code": {"success": 0, "failed": 1, "interrupted": None, "quota": 1}[outcome],
                "usage": {}, "elapsed_seconds": 5,
            })
            folder = private / run
            (folder / "mailbox").mkdir(parents=True)
            _write(folder, _key(1), _envelope(_key(1), ["status"], {"blob": "x" * 600_000}))
            _write(folder, _key(2), _envelope(_key(2), ["wait"], {"sequence": 1}))
            _write(folder, _key(3), _envelope(_key(3), ["say"], {"sequence": 2}))
            _write(folder, _key(4), _envelope(_key(4), ["status"], ok=False))
            (folder / "stdout.jsonl").write_bytes(b'{"type":"step"}\n')
            (folder / "opencode.db").write_bytes(b"database fixture")

        journal = self.record.read()
        state = journal[0]
        runs = state["life"]["runs"]
        self.assertEqual({run: (item["status"], item["outcome"]) for run, item in runs.items()},
                         {run: ("completed", outcome) for run, outcome in outcomes.items()})
        now = max(item["ended_at"] for item in runs.values()) + housekeeping.RECORD_SECONDS + 1
        before = {run: _snapshot(private / run) for run in outcomes}
        waiting = work_metrics.waiting(private, successful, 0, now)
        preserved_keys = (_key(3), _key(4))
        receipts = {key: mailbox.lookup_receipt(private, successful, key) for key in preserved_keys}

        stdout = io.StringIO()
        with patch("sys.argv", ["housekeeping", "--repo", str(self.repo), "--budget"]), \
                patch.object(housekeeping.time, "time", return_value=now), redirect_stdout(stdout):
            self.assertEqual(housekeeping.main(), 0)
        budget = json.loads(stdout.getvalue())
        self.assertFalse(budget["applied"])
        self.assertEqual(budget["runs"], 1)
        self.assertEqual(budget["held_runs"], [pinned])
        self.assertEqual(before, {run: _snapshot(private / run) for run in outcomes})

        applied = housekeeping.apply_retention(state, private, now=now)
        self.assertEqual(set(applied["runs"]), {successful})
        self.assertEqual(applied["held_runs"], [pinned])
        for run in outcomes.keys() - {successful}:
            self.assertEqual(before[run], _snapshot(private / run), run)
        after = _snapshot(private / successful)
        total = sum(map(len, before[successful].values()))
        self.assertEqual(budget["total_bytes"], total)
        self.assertEqual(budget["reclaimable_bytes"], total - sum(map(len, after.values())))
        self.assertGreater(budget["reclaimable_bytes"], 500_000)
        self.assertEqual(waiting, work_metrics.waiting(private, successful, 0, now))
        for key, receipt in receipts.items():
            self.assertEqual(mailbox.lookup_receipt(private, successful, key), receipt)
            self.assertEqual(after[f"mailbox/{key}.json"], before[successful][f"mailbox/{key}.json"])
        stub = mailbox.lookup_receipt(private, successful, _key(1))["response"]
        self.assertTrue(stub["omitted_read_body"])
        self.assertRegex(stub["result_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(self.record.read(), journal)


if __name__ == "__main__":
    unittest.main()
