"""Tests for default house-home checkpoint auto-discovery and unconditional event-free append."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from house import record as record_module
from house import record_checkpoint
from house.record import ANCHOR, Record


def _init_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(path)], check=True)


def _setup_private_key(common: Path, *, mode: int = 0o700, key_bytes: bytes | None = None) -> Path:
    folder = common / "house-home"
    folder.mkdir(mode=0o700, exist_ok=True)
    os.chmod(folder, mode)
    key_path = folder / record_checkpoint.KEY_NAME
    key_path.write_bytes(os.urandom(32) if key_bytes is None else key_bytes)
    os.chmod(key_path, 0o600)
    return folder


class RecordCheckpointActivationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="emberhall-ckpt-act-"))
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        _init_repo(self.repo)
        self.record = Record(self.repo)
        self.record.found("Emberhall", "Stay true.")
        self.record.append("arrive", "alice", {"name": "Alice"})
        self.record.append("say", "alice", {"text": "First hello"})
        self.record.append("say", "alice", {"text": "Second hello"})
        self.record.append("say", "alice", {"text": "Third hello"})

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_default_record_auto_uses_existing_private_house_home_key(self) -> None:
        private = _setup_private_key(self.record.common)
        ckpt_path = private / record_checkpoint.CHECKPOINT_NAME

        cold_a = Record(self.repo)
        state_a = cold_a.read_state()
        self.assertTrue(ckpt_path.is_file())
        self.assertEqual(ckpt_path.stat().st_mode & 0o777, 0o600)

        self.record.append("say", "alice", {"text": "Tail event"})
        expected_state = Record(self.repo, checkpoint_dir=None).read()[0]

        cold_b = Record(self.repo)
        with patch("house.record.apply_event", wraps=record_module.apply_event) as applied:
            state_b = cold_b.read_state()
        self.assertEqual(applied.call_count, 1)
        self.assertEqual(state_b, expected_state)
        self.assertNotEqual(state_a["sequence"], state_b["sequence"])

    def test_default_record_does_not_create_house_home_when_absent_or_key_missing(self) -> None:
        private = self.record.common / "house-home"
        self.assertFalse(private.exists())

        cold = Record(self.repo)
        cold.read_state()
        cold.append("say", "alice", {"text": "No private dir"})
        self.assertFalse(private.exists())

        private.mkdir(mode=0o700)
        os.chmod(private, 0o700)
        Record(self.repo).read_state()
        self.assertFalse((private / record_checkpoint.CHECKPOINT_NAME).exists())
        self.assertFalse((private / record_checkpoint.KEY_NAME).exists())

    def test_default_record_activates_dynamically_after_key_is_created(self) -> None:
        warm = Record(self.repo)
        warm.read_state()
        self.assertFalse((self.record.common / "house-home").exists())

        private = _setup_private_key(self.record.common)
        writer = Record(self.repo, checkpoint_dir=None)
        writer.append("say", "alice", {"text": "Key now present"})
        warm.read_state()
        self.assertTrue((private / record_checkpoint.CHECKPOINT_NAME).is_file())

        cold = Record(self.repo)
        with patch("house.record.apply_event", wraps=record_module.apply_event) as applied:
            state = cold.read_state()
        self.assertEqual(applied.call_count, 0)
        self.assertEqual(state, Record(self.repo, checkpoint_dir=None).read()[0])

    def test_default_record_refuses_symlinked_or_insecure_house_home(self) -> None:
        expected = Record(self.repo, checkpoint_dir=None).read()[0]
        private = self.record.common / "house-home"

        # Existing symlink to a 0700 directory with a valid key.
        real_dir = self.tmp / "real-home"
        real_dir.mkdir(mode=0o700)
        os.chmod(real_dir, 0o700)
        key_path = real_dir / record_checkpoint.KEY_NAME
        key_path.write_bytes(os.urandom(32))
        os.chmod(key_path, 0o600)
        os.symlink(real_dir, private)
        try:
            self.assertEqual(Record(self.repo).read_state(), expected)
            self.assertFalse((real_dir / record_checkpoint.CHECKPOINT_NAME).exists())
        finally:
            private.unlink()

        # Dangling symlink must never create its target.
        missing_target = self.tmp / "never-created-home"
        os.symlink(missing_target, private)
        try:
            self.assertEqual(Record(self.repo).read_state(), expected)
            self.assertFalse(missing_target.exists())
        finally:
            private.unlink()

        # Loose directory permissions (0755) must be ignored.
        _setup_private_key(self.record.common, mode=0o755)
        self.assertEqual(Record(self.repo).read_state(), expected)
        self.assertFalse((private / record_checkpoint.CHECKPOINT_NAME).exists())

    def test_explicit_checkpoint_dir_none_disables_auto_discovery(self) -> None:
        private = _setup_private_key(self.record.common)
        ckpt_path = private / record_checkpoint.CHECKPOINT_NAME
        expected = Record(self.repo).read_state()
        self.assertTrue(ckpt_path.is_file())

        disabled = Record(self.repo, checkpoint_dir=None)
        with patch("house.record.apply_event", wraps=record_module.apply_event) as applied:
            state = disabled.read_state()
        self.assertEqual(applied.call_count, expected["sequence"])
        self.assertEqual(state, expected)

        ckpt_path.unlink()
        Record(self.repo, checkpoint_dir=None).read_state()
        self.assertFalse(ckpt_path.exists())

    def test_restore_disables_checkpoints_and_verifies_from_foundation(self) -> None:
        bundle_path = self.tmp / "house.bundle"
        bundle_info = self.record.bundle(str(bundle_path))

        dest = self.tmp / "restored"
        dest.mkdir()
        _init_repo(dest)
        dest_record = Record(dest)
        private = _setup_private_key(dest_record.common)

        with patch("house.record.apply_event", wraps=record_module.apply_event) as applied, \
                patch.object(record_checkpoint, "load_checkpoint",
                             wraps=record_checkpoint.load_checkpoint) as loaded, \
                patch.object(record_checkpoint, "save_checkpoint",
                             wraps=record_checkpoint.save_checkpoint) as saved:
            restored = dest_record.restore(str(bundle_path), bundle_info["anchor"])
        self.assertEqual(restored["events"], bundle_info["events"])
        self.assertEqual(applied.call_count, bundle_info["events"])
        self.assertEqual(loaded.call_count, 0)
        self.assertEqual(saved.call_count, 0)
        self.assertFalse((private / record_checkpoint.CHECKPOINT_NAME).exists())

    def test_append_is_event_free_without_checkpoint_dir_and_handles_retry_and_conflict(self) -> None:
        fresh = Record(self.repo, checkpoint_dir=None)
        with patch.object(fresh, "read", side_effect=AssertionError("full read")):
            first = fresh.append("say", "alice", {"text": "Event-free write"}, "req-ef-1")
            self.assertFalse(first["replayed"])

            retry = fresh.append("say", "alice", {"text": "Event-free write"}, "req-ef-1")
            self.assertTrue(retry["replayed"])
            self.assertEqual(retry["sequence"], first["sequence"])

            with self.assertRaisesRegex(ValueError, "request id reused with different content"):
                fresh.append("say", "alice", {"text": "Different text"}, "req-ef-1")

            seen = []

            def reject(state: dict) -> None:
                seen.append(state["sequence"])
                raise ValueError("blocked by check")

            with self.assertRaisesRegex(ValueError, "blocked by check"):
                fresh.append("say", "alice", {"text": "Never committed"}, "req-ef-2", check=reject)
            self.assertEqual(seen, [first["sequence"]])

        full_state, full_events, _ = Record(self.repo, checkpoint_dir=None).read()
        self.assertEqual(full_state["sequence"], first["sequence"])
        self.assertEqual(full_events[-1]["data"]["text"], "Event-free write")

    def test_cold_append_uses_auto_discovered_checkpoint_for_tail_replay(self) -> None:
        _setup_private_key(self.record.common)
        Record(self.repo).read_state()

        cold = Record(self.repo)
        with patch.object(cold, "read", side_effect=AssertionError("full read")), \
                patch("house.record.apply_event", wraps=record_module.apply_event) as applied:
            receipt = cold.append("say", "alice", {"text": "Cold fast append"}, "req-cold-append")
        self.assertFalse(receipt["replayed"])
        # Only the newly appended event was applied; zero historical replay.
        self.assertEqual(applied.call_count, 1)
        self.assertEqual(
            Record(self.repo, checkpoint_dir=None).read()[0]["sequence"],
            receipt["sequence"],
        )

    def test_legacy_subclass_overriding_verified_read_still_uses_hook_in_append(self) -> None:
        calls = []

        class LegacyRecord(Record):
            def _verified_read(self, *, extension_only: bool = False):
                calls.append(extension_only)
                return super()._verified_read(extension_only=extension_only)

        legacy = LegacyRecord(self.repo, checkpoint_dir=None)
        receipt = legacy.append("say", "alice", {"text": "Legacy write"}, "req-legacy")
        self.assertFalse(receipt["replayed"])
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
