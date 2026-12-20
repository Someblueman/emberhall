"""TDD tests for the incremental HMAC-sealed Hearth Lens index and event-free CLI paths."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import unittest
from unittest.mock import patch

from house import hearth_lens, lens_index, record_checkpoint
from house.__main__ import run
from house.mailbox import parse
from house.record import ANCHOR, REF, Record
from tests.support import HouseCase
from tests.test_lesson_artifacts import envelope


class LensIndexParityAndSealingTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.ckpt_dir = Path(tempfile.mkdtemp(prefix="emberhall-lens-idx-"))
        self.addCleanup(shutil.rmtree, self.ckpt_dir, ignore_errors=True)
        key = self.ckpt_dir / record_checkpoint.KEY_NAME
        key.write_bytes(b"k" * 32)
        key.chmod(0o600)

    def _seed_complex_history(self):
        """Build a real Git journal exercising reports, transitive links, and lease expiry."""
        self.record.append("arrive", "watch-keeper", {"name": "watch-keeper"})
        # Supervisor say report BEFORE task creation referencing a later linked run.
        report_data = {
            "kind": "result",
            "run": "reviewer",
            "review_run": "builder",
            "result": "z" * 210,
            "unlisted": "secret",
        }
        self.record.append("say", "watch-keeper", {
            "text": "house-home-result-v1 " + json.dumps(report_data),
        })
        self.record.append("say", "bob", {"text": "ordinary speech mentioning work builder"})
        self.record.append("task", "alice", {
            "task": "work", "title": "Work", "description": "Fixture",
        })
        self.record.append("life", "bob", {
            "kind": "help", "request": "build-request", "task": "work", "reason": "Build it",
        })
        self.record.append("life", "watch-keeper", {
            "kind": "run-start", "run": "builder", "resident": "resident-builder",
            "agent": "codex", "model": "gpt-6.1-sol", "source_head": "a" * 40,
            "workspace": "residents/builder", "policy_revision": "baseline", "mode": "work",
            "help_request": "build-request",
        })
        self.record.append("arrive", "resident-builder", {"name": "Builder"})
        # Claim -> renew -> expire -> reclaim; then release -> reclaim; then run-finish -> reclaim.
        self.record.append("claim", "resident-builder", {
            "task": "work", "expect": 0, "token": "tok-1", "seconds": 1,
        })
        self.record.append("renew", "resident-builder", {
            "task": "work", "token": "tok-1", "seconds": 1,
        })
        # Push a commit with a later clock by letting record advance naturally or sleeping isn't needed:
        # directly commit a verified event at +10s via Record.commit so expiry inference triggers.
        state, _, head = self.record.read()
        later = state["at"] + 10
        for op, actor, data in (
            ("claim", "bob", {"task": "work", "expect": 1, "token": "tok-2", "seconds": 60}),
            ("release", "bob", {"task": "work", "token": "tok-2", "note": "Handed back"}),
            ("claim", "resident-builder", {"task": "work", "expect": 2, "token": "tok-3", "seconds": 60}),
            ("life", "watch-keeper", {
                "kind": "run-finish", "run": "builder", "outcome": "success",
                "exit_code": 0, "usage": {}, "elapsed_seconds": 5,
            }),
            ("claim", "bob", {"task": "work", "expect": 3, "token": "tok-4", "seconds": 60}),
        ):
            later += 1
            event = {"id": f"ev-{later}", "op": op, "actor": actor, "at": later, "data": data}
            head = self.record.commit(event, head)
        self.record.git("update-ref", REF, head)

        self.enterContext(patch("house.source_delivery.enabled", return_value=True))
        self.record.append("life", "bob", {
            "kind": "help", "request": "review-request", "review_run": "builder",
            "reason": "Review builder",
        })
        self.record.append("life", "watch-keeper", {
            "kind": "run-start", "run": "reviewer", "resident": "resident-reviewer",
            "agent": "codex", "model": "gpt-6.1-sol", "source_head": "a" * 40,
            "workspace": "residents/reviewer", "policy_revision": "baseline", "mode": "review",
            "help_request": "review-request",
        })

    def _reference_trace(self, **kwargs):
        state, events, head = Record(self.repo, checkpoint_dir=None).read()
        return hearth_lens.build_trace(state, events, head, **kwargs)

    def test_differential_parity_across_selectors_pagination_and_tail_extension(self):
        self._seed_complex_history()
        indexed = Record(self.repo, checkpoint_dir=self.ckpt_dir)

        queries = [
            {"task": "work", "limit": 40},
            {"task": "work", "limit": 2},
            {"task": "work", "limit": 3, "before": 12},
            {"task": "missing-task", "limit": 10},
            {"resident": "resident-builder", "limit": 40},
            {"resident": "resident-builder", "limit": 2, "before": 15},
            {"resident": "bob", "limit": 5},
            {"resident": "unknown-resident", "limit": 10},
        ]
        for query in queries:
            with self.subTest(phase="initial", query=query):
                self.assertEqual(indexed.read_lens_trace(**query), self._reference_trace(**query))

        # Index file must be sealed on disk with 0600 permissions and no leftover temp files.
        idx_path = self.ckpt_dir / lens_index.INDEX_NAME
        self.assertTrue(idx_path.is_file())
        self.assertEqual(stat.S_IMODE(idx_path.stat().st_mode), 0o600)
        self.assertEqual([p.name for p in self.ckpt_dir.iterdir() if p.name.startswith(".lens-idx-")], [])

        # Append new events after saving the index (including a finish and a new task) and
        # verify a COLD Record instance loads the sealed index and extends only the tail.
        self.record.append("say", "alice", {"text": "Unrelated chatter"})
        self.record.append("finish", "bob", {
            "task": "work",
            "token": "tok-4",
            "result": "Done",
            "artifacts": {"done.txt": envelope(b"done\n")},
        })
        self.record.append("task", "alice", {
            "task": "second", "title": "Second task", "description": "Tail task",
        })

        cold = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        # Seed state checkpoint too so cold start is fully checkpoint-backed.
        Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state()
        cold = Record(self.repo, checkpoint_dir=self.ckpt_dir)

        streamed_starts = []
        original_stream = Record._read_verified_commit_stream

        def spy_stream(rec, commits, start, stop=None):
            streamed_starts.append((start, len(commits) if stop is None else stop))
            yield from original_stream(rec, commits, start, stop)

        with patch.object(Record, "_read_verified_commit_stream", spy_stream), \
             patch.object(Record, "read", side_effect=AssertionError("Record.read must not be called")):
            got_work = cold.read_lens_trace(task="work", limit=40)
            got_second = cold.read_lens_trace(task="second", limit=40)
            got_builder = cold.read_lens_trace(resident="resident-builder", limit=40)

        self.assertEqual(got_work, self._reference_trace(task="work", limit=40))
        self.assertEqual(got_second, self._reference_trace(task="second", limit=40))
        self.assertEqual(got_builder, self._reference_trace(resident="resident-builder", limit=40))
        # Only the 3 new tail commits were streamed; commit 0 was NOT re-streamed.
        self.assertTrue(streamed_starts)
        self.assertGreater(streamed_starts[0][0], 0)
        self.assertEqual(streamed_starts[0][1] - streamed_starts[0][0], 3)

    def test_tampered_corrupt_mismatched_and_insecure_index_falls_back_cleanly(self):
        self._seed_complex_history()
        rec = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        expected = self._reference_trace(task="work", limit=40)
        self.assertEqual(rec.read_lens_trace(task="work", limit=40), expected)
        idx_path = self.ckpt_dir / lens_index.INDEX_NAME
        original_bytes = idx_path.read_bytes()

        # 1. Tampered payload byte -> HMAC fails -> load_index returns None -> clean fallback.
        tampered = bytearray(original_bytes)
        tampered[-1] ^= 0xFF
        idx_path.write_bytes(bytes(tampered))
        _, anchor, commits = rec._load_chain()
        self.assertIsNone(lens_index.load_index(self.ckpt_dir, anchor, commits))
        self.assertEqual(Record(self.repo, checkpoint_dir=self.ckpt_dir).read_lens_trace(task="work", limit=40),
                         expected)

        # 2. Wrong source_sha256 -> rejected.
        self.assertIsNone(lens_index.load_index(self.ckpt_dir, anchor, commits, source_sha256="0" * 64))

        # 3. Group/world readable permissions -> rejected.
        idx_path.chmod(0o644)
        self.assertIsNone(lens_index.load_index(self.ckpt_dir, anchor, commits))
        idx_path.chmod(0o600)

        # 4. Symlinked index file -> rejected.
        real_copy = self.ckpt_dir / "elsewhere.idx"
        real_copy.write_bytes(original_bytes)
        real_copy.chmod(0o600)
        idx_path.unlink()
        idx_path.symlink_to(real_copy)
        self.assertIsNone(lens_index.load_index(self.ckpt_dir, anchor, commits))
        idx_path.unlink()
        idx_path.write_bytes(original_bytes)
        idx_path.chmod(0o600)

        # 5. Missing key -> rejected, falls back without error.
        key_path = self.ckpt_dir / record_checkpoint.KEY_NAME
        key_bytes = key_path.read_bytes()
        key_path.unlink()
        self.assertIsNone(lens_index.load_index(self.ckpt_dir, anchor, commits))
        self.assertEqual(Record(self.repo, checkpoint_dir=self.ckpt_dir).read_lens_trace(task="work", limit=40),
                         expected)
        key_path.write_bytes(key_bytes)
        key_path.chmod(0o600)

        # 6. Rewritten journal branch (same length, different commit OID at tip) -> rejected.
        _, _, old_commits = rec._load_chain()
        parent = old_commits[-2]
        alt_event = {"id": "rewritten-tip", "op": "say", "actor": "alice",
                     "at": rec.read_state()["at"] + 1.0,
                     "data": {"text": "Competing branch tip"}}
        alt_head = self.record.commit(alt_event, parent)
        self.record.git("update-ref", REF, alt_head)
        rewritten = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        _, new_anchor, new_commits = rewritten._load_chain()
        self.assertIsNone(lens_index.load_index(self.ckpt_dir, new_anchor, new_commits))
        self.assertEqual(rewritten.read_lens_trace(resident="alice", limit=5),
                         self._reference_trace(resident="alice", limit=5))

    def test_lease_expiry_inference_survives_sealed_index_boundary(self):
        """A claim sealed inside the index must still trigger expiry inference on a tail reclaim."""
        self.record.append("task", "alice", {
            "task": "boundary-work", "title": "Boundary work", "description": "Check lease carryover",
        })
        self.record.append("claim", "alice", {
            "task": "boundary-work", "expect": 0, "token": "tok-a", "seconds": 2,
        })
        # Seal the index while the claim is active.
        primer = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        primer.read_state()
        self.assertEqual(primer.read_lens_trace(task="boundary-work", limit=10),
                         self._reference_trace(task="boundary-work", limit=10))
        self.assertTrue((self.ckpt_dir / lens_index.INDEX_NAME).is_file())

        # Advance the journal past the lease deadline with a reclaim by bob.
        state, _, head = self.record.read()
        later = state["at"] + 10.0
        reclaim = {"id": "boundary-reclaim", "op": "claim", "actor": "bob", "at": later,
                   "data": {"task": "boundary-work", "expect": 1, "token": "tok-b", "seconds": 60}}
        head = self.record.commit(reclaim, head)
        self.record.git("update-ref", REF, head)

        cold = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        with patch.object(Record, "read", side_effect=AssertionError("full read")):
            got = cold.read_lens_trace(task="boundary-work", limit=10)
        expected = self._reference_trace(task="boundary-work", limit=10)
        self.assertEqual(got, expected)
        self.assertIn("inference", got["events"][-1])
        self.assertEqual(got["events"][-1]["inference"]["kind"], "expired lease before reclaim")

    def test_cli_lens_and_receipt_avoid_full_record_read(self):
        self._seed_complex_history()
        req = self.record.append("say", "alice", {"text": "Receipt check"}, request="cli-receipt-1")
        # Prime state checkpoint + lens index.
        primer = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        primer.read_state()
        primer.read_lens_trace(task="work", limit=5)

        cold = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        with patch.object(Record, "read", side_effect=AssertionError("full Record.read called")):
            lens_args = parse(["lens", "--task", "work", "--limit", "5"], self.repo, self.repo, "alice")
            lens_out = run(lens_args, record=cold)
            receipt_args = parse(["receipt", "cli-receipt-1"], self.repo, self.repo, "alice")
            receipt_out = run(receipt_args, record=cold)
            with self.assertRaises(KeyError):
                missing_args = parse(["receipt", "no-such-receipt"], self.repo, self.repo, "alice")
                run(missing_args, record=cold)

        self.assertEqual(lens_out, self._reference_trace(task="work", limit=5))
        self.assertEqual(receipt_out["sequence"], req["sequence"])
        self.assertEqual(receipt_out["event"]["data"]["text"], "Receipt check")

    def test_legacy_verified_read_subclass_still_works(self):
        self._seed_complex_history()

        class LegacyRecord(Record):
            def _verified_read(self, *, extension_only: bool = False):
                return super()._verified_read(extension_only=extension_only)

        legacy = LegacyRecord(self.repo, checkpoint_dir=self.ckpt_dir)
        self.assertEqual(legacy.read_lens_trace(task="work", limit=10),
                         self._reference_trace(task="work", limit=10))

    def test_hearth_lens_main_cli_and_expiry_isolation(self):
        self._seed_complex_history()
        rec = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        first = rec.read_lens_trace(task="work", limit=40)
        expired_rows = [row for row in first["events"] if "inference" in row]
        self.assertTrue(expired_rows)
        expired_rows[0]["inference"]["kind"] = "mutated-by-caller"
        second = rec.read_lens_trace(task="work", limit=40)
        self.assertEqual(second, self._reference_trace(task="work", limit=40))

        # Auto-discovered .git/house-home key lets standalone hearth_lens.main seal and reuse the index.
        home_dir = rec.common / "house-home"
        home_dir.mkdir(mode=0o700, exist_ok=True)
        key = home_dir / record_checkpoint.KEY_NAME
        key.write_bytes(b"m" * 32)
        key.chmod(0o600)
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = hearth_lens.main(["--repo", str(self.repo), "--task", "work", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buf.getvalue()), self._reference_trace(task="work", limit=40))
        self.assertTrue((home_dir / lens_index.INDEX_NAME).is_file())


if __name__ == "__main__":
    unittest.main()
