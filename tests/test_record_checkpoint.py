"""Tests for HMAC-authenticated journal checkpoints and event-free state replay."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from house import record as record_module
from house import record_checkpoint
from house.record import ANCHOR, REF, Record
from tests.support import HouseCase
from tests.test_lesson_artifacts import envelope


def _build_house_pyz(target: Path, house_dir: Path) -> Path:
    """Pack Python modules using the same ZipInfo layout as watch_recovery."""
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(house_dir.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            rel = path.relative_to(house_dir).as_posix()
            archive.writestr(zipfile.ZipInfo(f"house/{rel}"), path.read_bytes())
    return target


class SealedJournalCheckpointTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.ckpt_dir = Path(tempfile.mkdtemp(prefix="emberhall-ckpt-"))
        self.addCleanup(shutil.rmtree, self.ckpt_dir, ignore_errors=True)
        fixture_key = self.ckpt_dir / record_checkpoint.KEY_NAME
        fixture_key.write_bytes(b"x" * 32)
        fixture_key.chmod(0o600)
        # Seed a varied disposable journal history.
        self.record.append("say", "alice", {"text": "First letter"}, request="req-say-1")
        self.record.append(
            "task",
            "alice",
            {"task": "t1", "title": "First task", "description": "Check parity"},
            request="req-task-1",
        )
        self.record.append(
            "learn",
            "alice",
            {
                "lesson": "l1",
                "key": "k1",
                "claim": "Checkpoint matches full replay",
                "evidence": "Disposable fixture",
                "artifacts": {"note.txt": envelope(b"artifact payload")},
            },
            request="req-learn-1",
        )
        self.record.append("sleep", "alice", {"through": 2, "note": "Handoff"}, request="req-sleep-1")

    def fresh_full(self):
        return Record(self.repo).read()

    def test_existing_key_and_checkpoint_permissions_and_clean_atomic_write(self):
        ckpt_rec = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        state = ckpt_rec.read_state()
        expected, _, _ = self.fresh_full()
        self.assertEqual(state, expected)

        key_path = self.ckpt_dir / record_checkpoint.KEY_NAME
        ckpt_path = self.ckpt_dir / record_checkpoint.CHECKPOINT_NAME
        self.assertTrue(key_path.is_file())
        self.assertTrue(ckpt_path.is_file())
        self.assertEqual(len(key_path.read_bytes()), 32)
        self.assertEqual(stat.S_IMODE(key_path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(ckpt_path.stat().st_mode), 0o600)
        temps = [p.name for p in self.ckpt_dir.iterdir() if p.name.startswith(".record-ckpt-")]
        self.assertEqual(temps, [])
        with patch.object(record_checkpoint, "save_checkpoint") as save:
            self.assertEqual(ckpt_rec.read_state(), expected)
        save.assert_not_called()

    def test_recent_checkpoint_skips_save_until_the_interval_elapses(self):
        first = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        first.read_state()
        ckpt_path = self.ckpt_dir / record_checkpoint.CHECKPOINT_NAME
        written = ckpt_path.lstat().st_mtime
        interval = record_module.CHECKPOINT_SAVE_SECONDS

        self.record.append("say", "alice", {"text": "Recent tail"})
        expected_state, _, _ = self.fresh_full()
        second = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        with (
            patch("house.record.time.time", return_value=written + interval - 1),
            patch.object(record_checkpoint, "save_checkpoint", wraps=record_checkpoint.save_checkpoint) as save,
            patch("house.record.apply_event", wraps=record_module.apply_event) as applied,
        ):
            self.assertEqual(second.read_state(), expected_state)
        save.assert_not_called()
        self.assertEqual(applied.call_count, 1)

        self.record.append("say", "alice", {"text": "Later tail"})
        expected_state, _, _ = self.fresh_full()
        with (
            patch("house.record.time.time", return_value=written + interval),
            patch.object(record_checkpoint, "save_checkpoint", wraps=record_checkpoint.save_checkpoint) as save,
        ):
            self.assertEqual(second.read_state(), expected_state)
        save.assert_called_once()

    def test_recent_checkpoint_off_this_history_does_not_defer_a_save(self):
        Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state()
        ckpt_path = self.ckpt_dir / record_checkpoint.CHECKPOINT_NAME
        written = ckpt_path.lstat().st_mtime
        header = record_checkpoint.read_checkpoint_header(ckpt_path)
        self.assertIsNotNone(header)
        self.record.append("say", "alice", {"text": "Tail"})
        expected_state, _, _ = self.fresh_full()
        foreign = dict(header, commit="f" * 40)
        with (
            patch("house.record.time.time", return_value=written + 1),
            patch.object(record_checkpoint, "read_checkpoint_header", return_value=foreign),
            patch.object(record_checkpoint, "save_checkpoint", wraps=record_checkpoint.save_checkpoint) as save,
        ):
            self.assertEqual(Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state(), expected_state)
        save.assert_called_once()

    def test_cold_start_loads_checkpoint_and_replays_only_tail_commits(self):
        # First cold run builds and seals the checkpoint.
        first = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        first.read_state()

        # Append 3 new events from a separate uncheckpointed Record.
        other = Record(self.repo)
        other.append("say", "alice", {"text": "Tail 1"}, request="req-tail-1")
        other.append("say", "alice", {"text": "Tail 2"}, request="req-tail-2")
        other.append("arrive", "carol", {"name": "Carol"}, request="req-tail-3")
        expected_state, _, _ = self.fresh_full()

        # Brand-new process/Record should load checkpoint and replay ONLY the 3 tail commits.
        second = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        with (
            patch.object(record_module, "CHECKPOINT_SAVE_SECONDS", 0),
            patch("house.record.apply_event", wraps=record_module.apply_event) as apply_mock,
        ):
            state = second.read_state()
        self.assertEqual(apply_mock.call_count, 3)
        self.assertEqual(state, expected_state)
        self.assertIsNone(second._replay["events"])

        # Third fresh Record should hit the updated checkpoint with 0 replay calls.
        third = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        with patch("house.record.apply_event", wraps=record_module.apply_event) as apply_mock:
            state_again = third.read_state()
        self.assertEqual(apply_mock.call_count, 0)
        self.assertEqual(state_again, expected_state)

    def test_tampered_checkpoint_bytes_trigger_full_replay_fallback(self):
        Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state()
        expected_state, expected_events, _ = self.fresh_full()
        ckpt_path = self.ckpt_dir / record_checkpoint.CHECKPOINT_NAME
        original = ckpt_path.read_bytes()

        cases = [
            ("payload_flip", original[:-1] + bytes([original[-1] ^ 0xFF])),
            ("header_flip", original[:16] + bytes([original[16] ^ 0x01]) + original[17:]),
            ("mac_flip", original[:40] + bytes([original[40] ^ 0x80]) + original[41:]),
            ("truncated", original[:24]),
            ("garbage", b"not-a-checkpoint"),
        ]
        for label, mutated in cases:
            with self.subTest(case=label):
                ckpt_path.write_bytes(mutated)
                os.chmod(ckpt_path, 0o600)
                fresh = Record(self.repo, checkpoint_dir=self.ckpt_dir)
                with patch("house.record.apply_event", wraps=record_module.apply_event) as apply_mock:
                    state = fresh.read_state()
                self.assertEqual(apply_mock.call_count, len(expected_events))
                self.assertEqual(state, expected_state)

    def test_key_missing_insecure_corrupt_or_symlink_falls_back_to_full_replay(self):
        Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state()
        expected_state, expected_events, _ = self.fresh_full()
        key_path = self.ckpt_dir / record_checkpoint.KEY_NAME
        ckpt_path = self.ckpt_dir / record_checkpoint.CHECKPOINT_NAME
        commits = (
            self.record.git("rev-list", "--reverse", "--first-parent", self.record.ref(REF))
            .decode()
            .splitlines()
        )

        # Insecure key permissions (0o644) must be refused on load.
        os.chmod(key_path, 0o644)
        self.assertIsNone(record_checkpoint.load_checkpoint(self.ckpt_dir, self.record.ref(ANCHOR), commits))
        fresh = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        with patch("house.record.apply_event", wraps=record_module.apply_event) as apply_mock:
            self.assertEqual(fresh.read_state(), expected_state)
        self.assertEqual(apply_mock.call_count, len(expected_events))
        self.assertEqual(stat.S_IMODE(key_path.stat().st_mode), 0o644)

        # A truncated key triggers full replay and is left in place.
        key_path.write_bytes(b"short")
        os.chmod(key_path, 0o600)
        fresh2 = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        with patch("house.record.apply_event", wraps=record_module.apply_event) as apply_mock:
            self.assertEqual(fresh2.read_state(), expected_state)
        self.assertEqual(apply_mock.call_count, len(expected_events))
        self.assertEqual(key_path.read_bytes(), b"short")
        key_path.write_bytes(b"x" * 32)

        # Symlink checkpoint is refused on load.
        decoy = self.ckpt_dir / "decoy.ckpt"
        shutil.copyfile(ckpt_path, decoy)
        os.chmod(decoy, 0o600)
        ckpt_path.unlink()
        ckpt_path.symlink_to(decoy)
        self.assertIsNone(record_checkpoint.load_checkpoint(self.ckpt_dir, self.record.ref(ANCHOR), commits))

        # Missing key returns None on load without mutating directory.
        ckpt_path.unlink()
        shutil.copyfile(decoy, ckpt_path)
        os.chmod(ckpt_path, 0o600)
        key_path.unlink()
        self.assertIsNone(record_checkpoint.load_checkpoint(self.ckpt_dir, self.record.ref(ANCHOR), commits))
        self.assertEqual(Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state(), expected_state)
        self.assertFalse(key_path.exists())

        # Symlink key is refused on load and save without touching target.
        decoy_key = self.ckpt_dir / "decoy.key"
        decoy_key.write_bytes(b"x" * 32)
        decoy_key.chmod(0o600)
        key_path.symlink_to(decoy_key)
        self.assertIsNone(record_checkpoint.load_checkpoint(self.ckpt_dir, self.record.ref(ANCHOR), commits))
        self.assertEqual(Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state(), expected_state)
        self.assertTrue(key_path.is_symlink())
        self.assertEqual(decoy_key.read_bytes(), b"x" * 32)

    def test_oversized_checkpoint_does_not_fail_verified_read(self):
        expected, _, _ = self.fresh_full()
        checkpoint = self.ckpt_dir / record_checkpoint.CHECKPOINT_NAME
        with patch.object(record_checkpoint, "MAX_CHECKPOINT_BYTES", 1):
            self.assertEqual(Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state(), expected)
        self.assertFalse(checkpoint.exists())

    def test_configured_checkpoint_directory_symlink_is_ignored(self):
        expected, _, _ = self.fresh_full()
        alias = self.ckpt_dir / "alias"
        alias.symlink_to(self.ckpt_dir, target_is_directory=True)
        before = set(self.ckpt_dir.iterdir())
        self.assertEqual(Record(self.repo, checkpoint_dir=alias).read_state(), expected)
        self.assertEqual(set(self.ckpt_dir.iterdir()), before)

    def test_dangling_checkpoint_dir_symlink_is_ignored_without_creating_target(self):
        expected, _, _ = self.fresh_full()
        missing_target = self.ckpt_dir / "never-create-me"
        dangling = self.ckpt_dir / "dangling-alias"
        dangling.symlink_to(missing_target, target_is_directory=True)
        self.assertEqual(Record(self.repo, checkpoint_dir=dangling).read_state(), expected)
        self.assertFalse(missing_target.exists())

    def test_changed_reducer_source_digest_invalidates_checkpoint(self):
        Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state()
        expected_state, expected_events, _ = self.fresh_full()
        ckpt_path = self.ckpt_dir / record_checkpoint.CHECKPOINT_NAME
        written = ckpt_path.lstat().st_mtime

        with (
            patch("house.record.time.time", return_value=written + 1),
            patch("house.record_checkpoint.reducer_source_sha256", return_value="b" * 64),
        ):
            fresh = Record(self.repo, checkpoint_dir=self.ckpt_dir)
            with patch("house.record.apply_event", wraps=record_module.apply_event) as apply_mock:
                state = fresh.read_state()
            self.assertEqual(apply_mock.call_count, len(expected_events))
            self.assertEqual(state, expected_state)

            # Subsequent fresh read with the same new digest hits the refreshed checkpoint.
            fresh2 = Record(self.repo, checkpoint_dir=self.ckpt_dir)
            with patch("house.record.apply_event", wraps=record_module.apply_event) as apply_mock2:
                self.assertEqual(fresh2.read_state(), expected_state)
            self.assertEqual(apply_mock2.call_count, 0)

    def test_reducer_source_sha256_detects_house_file_edit(self):
        tmp_house = Path(tempfile.mkdtemp(prefix="house-src-"))
        self.addCleanup(shutil.rmtree, tmp_house, ignore_errors=True)
        (tmp_house / "model.py").write_text("x = 1\n")
        (tmp_house / "record.py").write_text("y = 2\n")
        before = record_checkpoint.reducer_source_sha256(tmp_house)
        (tmp_house / "model.py").write_text("x = 2\n")
        after = record_checkpoint.reducer_source_sha256(tmp_house)
        self.assertNotEqual(before, after)

    def test_zip_runtime_cold_save_reload_and_digest_parity(self):
        house_dir = Path(record_checkpoint.__file__).resolve().parent
        expected_digest = record_checkpoint.reducer_source_sha256(house_dir)
        pyz_dir = Path(tempfile.mkdtemp(prefix="emberhall-pyz-"))
        self.addCleanup(shutil.rmtree, pyz_dir, ignore_errors=True)
        pyz_path = _build_house_pyz(pyz_dir / "runtime-test.pyz", house_dir)

        expected_state_initial, _, _ = self.fresh_full()

        # 1) Cold save from a zip-imported runtime in isolated mode (-I).
        cold_script = """
import json, sys
sys.path.insert(0, sys.argv[1])
import house
from house import record_checkpoint
from house.record import Record
digest = record_checkpoint.reducer_source_sha256()
rec = Record(sys.argv[2], checkpoint_dir=sys.argv[3])
state = rec.read_state()
print(json.dumps({
    "house_file": house.__file__,
    "digest": digest,
    "sequence": state["sequence"],
    "events_cached": rec._replay["events"] is not None,
    "state": state,
}))
"""
        proc1 = subprocess.run(
            [sys.executable, "-I", "-c", cold_script, str(pyz_path), str(self.repo), str(self.ckpt_dir)],
            capture_output=True,
            text=True,
            check=True,
        )
        res1 = json.loads(proc1.stdout)
        self.assertIn("runtime-test.pyz", res1["house_file"])
        self.assertEqual(res1["digest"], expected_digest)
        self.assertEqual(res1["state"], expected_state_initial)
        self.assertFalse(res1["events_cached"])
        self.assertTrue((self.ckpt_dir / record_checkpoint.CHECKPOINT_NAME).is_file())

        # 2) Append one tail event and verify a second zip-imported process reloads checkpoint
        #    and replays ONLY the 1 new tail commit.
        self.record.append("say", "alice", {"text": "Zipped tail event"}, request="req-zip-tail")
        expected_state_tail, _, _ = self.fresh_full()

        reload_script = """
import json, sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import house
from house import record as record_module
from house.record import Record
rec = Record(sys.argv[2], checkpoint_dir=sys.argv[3])
with (patch.object(record_module, "CHECKPOINT_SAVE_SECONDS", 0),
      patch("house.record.apply_event", wraps=record_module.apply_event) as apply_mock):
    state = rec.read_state()
print(json.dumps({
    "house_file": house.__file__,
    "apply_count": apply_mock.call_count,
    "events_cached": rec._replay["events"] is not None,
    "state": state,
}))
"""
        proc2 = subprocess.run(
            [sys.executable, "-I", "-c", reload_script, str(pyz_path), str(self.repo), str(self.ckpt_dir)],
            capture_output=True,
            text=True,
            check=True,
        )
        res2 = json.loads(proc2.stdout)
        self.assertIn("runtime-test.pyz", res2["house_file"])
        self.assertEqual(res2["apply_count"], 1)
        self.assertFalse(res2["events_cached"])
        self.assertEqual(res2["state"], expected_state_tail)

        # 3) A filesystem checkout Record loads the .pyz-saved checkpoint with 0 replay calls.
        fs_rec = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        with patch("house.record.apply_event", wraps=record_module.apply_event) as apply_mock:
            fs_state = fs_rec.read_state()
        self.assertEqual(apply_mock.call_count, 0)
        self.assertEqual(fs_state, expected_state_tail)

    def test_zip_runtime_modified_source_invalidates_checkpoint_and_falls_back(self):
        expected_state, expected_events, _ = self.fresh_full()

        pyz_dir = Path(tempfile.mkdtemp(prefix="emberhall-pyz-mod-"))
        self.addCleanup(shutil.rmtree, pyz_dir, ignore_errors=True)
        source_dir = Path(record_checkpoint.__file__).resolve().parent
        house_dir = shutil.copytree(
            source_dir, pyz_dir / "house", ignore=shutil.ignore_patterns("__pycache__"),
        )
        nested_package = house_dir / "reducer_fixture"
        nested_package.mkdir()
        (nested_package / "__init__.py").touch()
        nested_source = nested_package / "revision.py"
        nested_source.write_text("REVISION = 1\n", encoding="utf-8")
        original_digest = record_checkpoint.reducer_source_sha256(house_dir)
        original_archive = _build_house_pyz(pyz_dir / "runtime-original.pyz", house_dir)

        script = """
import json, sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
from house import record as record_module
from house import record_checkpoint
from house.record import Record
from house.reducer_fixture.revision import REVISION
rec = Record(sys.argv[2], checkpoint_dir=sys.argv[3])
with patch("house.record.apply_event", wraps=record_module.apply_event) as apply_mock:
    state = rec.read_state()
print(json.dumps({
    "digest": record_checkpoint.reducer_source_sha256(),
    "revision": REVISION,
    "apply_count": apply_mock.call_count,
    "state": state,
}))
"""
        def run_archive(archive):
            proc = subprocess.run(
                [sys.executable, "-I", "-c", script, str(archive), str(self.repo), str(self.ckpt_dir)],
                capture_output=True,
                text=True,
                check=True,
            )
            return json.loads(proc.stdout)

        original = run_archive(original_archive)
        self.assertEqual(original["revision"], 1)
        self.assertEqual(original["digest"], original_digest)
        self.assertEqual(run_archive(original_archive)["apply_count"], 0)

        nested_source.write_text("REVISION = 2\n", encoding="utf-8")
        edited_digest = record_checkpoint.reducer_source_sha256(house_dir)
        self.assertNotEqual(edited_digest, original_digest)
        edited_archive = _build_house_pyz(pyz_dir / "runtime-edited.pyz", house_dir)
        res = run_archive(edited_archive)
        self.assertEqual(res["revision"], 2)
        self.assertEqual(res["digest"], edited_digest)
        self.assertEqual(res["apply_count"], len(expected_events))
        self.assertEqual(res["state"], expected_state)

    def test_digest_failure_during_load_and_save_keeps_verified_read_usable(self):
        # Seed a valid checkpoint first so both load_checkpoint and save_checkpoint are exercised.
        Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state()
        expected_state, expected_events, _ = self.fresh_full()

        for exc in (
            ValueError("no reducer source files"),
            OSError("archive unreadable"),
            RuntimeError("broken loader"),
            zipfile.BadZipFile("corrupt archive"),
        ):
            with self.subTest(exc=type(exc).__name__):
                fresh = Record(self.repo, checkpoint_dir=self.ckpt_dir)
                with (
                    patch("house.record_checkpoint.reducer_source_sha256", side_effect=exc),
                    patch("house.record.apply_event", wraps=record_module.apply_event) as apply_mock,
                ):
                    state = fresh.read_state()
                self.assertEqual(apply_mock.call_count, len(expected_events))
                self.assertEqual(state, expected_state)

    def test_rewound_or_diverged_journal_falls_back_to_full_replay(self):
        # Every read saves here, so the checkpoint really sits on the abandoned branch.
        interval = patch.object(record_module, "CHECKPOINT_SAVE_SECONDS", 0)
        interval.start()
        self.addCleanup(interval.stop)
        before_state, before_events, before_head = self.fresh_full()
        self.record.append("say", "alice", {"text": "Later"}, request="req-later")
        Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state()

        # Rewind ledger to before_head (checkpoint is now ahead of journal).
        self.record.git("update-ref", REF, before_head)
        fresh = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        with patch("house.record.apply_event", wraps=record_module.apply_event) as apply_mock:
            state = fresh.read_state()
        self.assertEqual(apply_mock.call_count, len(before_events))
        self.assertEqual(state, before_state)

        # Diverge: write a different event at sequence len(before_events) + 1.
        self.record.append("say", "alice", {"text": "Branch A"}, request="req-branch-a")
        Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state()
        self.record.git("update-ref", REF, before_head)
        self.record.append("say", "alice", {"text": "Branch B"}, request="req-branch-b")
        branch_b_state, branch_b_events, _ = self.fresh_full()

        fresh_b = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        with patch("house.record.apply_event", wraps=record_module.apply_event) as apply_mock:
            state_b = fresh_b.read_state()
        self.assertEqual(apply_mock.call_count, len(branch_b_events))
        self.assertEqual(state_b, branch_b_state)

    def test_event_free_idempotent_append_retry_and_conflict_rejection(self):
        Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state()
        fresh = Record(self.repo, checkpoint_dir=self.ckpt_dir)

        with patch("house.record.apply_event", wraps=record_module.apply_event) as apply_mock:
            receipt = fresh.append("say", "alice", {"text": "First letter"}, request="req-say-1")
        self.assertEqual(apply_mock.call_count, 0)
        self.assertTrue(receipt["replayed"])
        self.assertIsNone(fresh._replay["events"])

        with self.assertRaisesRegex(ValueError, "request id reused with different content"):
            fresh.append("say", "alice", {"text": "Tampered retry"}, request="req-say-1")

        out = fresh.append("say", "alice", {"text": "Fresh write"}, request="req-fresh-write")
        self.assertFalse(out["replayed"])
        self.assertEqual(fresh.read_state(), self.fresh_full()[0])
        self.assertIsNone(fresh._replay["events"])

    def test_append_failure_does_not_mutate_cached_state(self):
        Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state()
        fresh = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        before = fresh.read_state()

        def mutate_then_fail(state):
            state["residents"].clear()
            raise ValueError("reject in check")

        with self.assertRaisesRegex(ValueError, "reject in check"):
            fresh.append("say", "alice", {"text": "Nope"}, check=mutate_then_fail)
        self.assertEqual(fresh.read_state(), before)

    def test_event_free_read_page_matches_full_replay_without_loading_all_events(self):
        Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state()
        ref = Record(self.repo)
        fresh = Record(self.repo, checkpoint_dir=self.ckpt_dir)

        for after, limit in [(None, 50), (0, 2), (2, 3), (4, 10), (7, 5)]:
            with self.subTest(after=after, limit=limit):
                self.assertEqual(
                    fresh.read_page("alice", after=after, limit=limit),
                    ref.read_page("alice", after=after, limit=limit),
                )
        self.assertIsNone(fresh._replay["events"])

        # Legacy full read() still succeeds afterward and matches cold full read.
        self.assertEqual(fresh.read(), self.fresh_full())
        self.assertIsNotNone(fresh._replay["events"])

    def test_lazy_event_prefix_matches_materialized_events_and_seed_progress(self):
        from house.project_work import _historical_progress

        state, events, _ = self.fresh_full()
        commits = (
            self.record.git("rev-list", "--reverse", "--first-parent", self.record.ref(REF))
            .decode()
            .splitlines()
        )
        prefix = record_module._LazyEventPrefix(self.record, commits)
        self.assertEqual(len(prefix), len(events))
        self.assertEqual(list(prefix), events)
        self.assertEqual(prefix[0], events[0])
        self.assertEqual(prefix[-1], events[-1])
        self.assertEqual(list(prefix[: len(events) - 1]), events[: len(events) - 1])
        self.assertEqual(
            _historical_progress(state, prefix[: state["sequence"]], {}),
            _historical_progress(state, events[: state["sequence"]], {}),
        )

    def test_invalid_tail_commit_after_checkpoint_is_still_refused(self):
        Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state()
        state, _, head = self.fresh_full()
        bad_event = {
            "id": "bad-tail-event",
            "op": "say",
            "actor": "ghost-resident",
            "at": state["at"],
            "data": {"text": "Should fail"},
        }
        bad_oid = self.record.commit(bad_event, head)
        self.record.git("update-ref", REF, bad_oid, head)

        fresh = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        with self.assertRaises(ValueError):
            fresh.read_state()
        self.assertIsNone(fresh._replay)

    def test_unwritable_checkpoint_dir_still_allows_verified_read(self):
        fresh = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        expected = self.fresh_full()[0]
        with patch("house.record_checkpoint.save_checkpoint", side_effect=PermissionError("read-only")):
            state = fresh.read_state()
        self.assertEqual(state, expected)

    def test_multi_batch_stream_and_extension_only_parity(self):
        expected_state, expected_events, expected_head = self.fresh_full()
        with patch.object(record_module, "VERIFY_BATCH", 2):
            rec = Record(self.repo, checkpoint_dir=self.ckpt_dir)
            self.assertEqual(rec.read_state(), expected_state)
            self.assertEqual(rec.read_page("alice", after=0, limit=50)[0]["latest"], len(expected_events))
            self.assertEqual(rec.read(), (expected_state, expected_events, expected_head))
            first_head = rec.git("rev-list", "--reverse", "--first-parent", expected_head).decode().splitlines()[0]
            rec.git("update-ref", REF, first_head)
            with self.assertRaisesRegex(ValueError, "journal no longer extends retained replay"):
                rec._verified_state(extension_only=True)

    def test_bundle_uses_event_free_state_and_preserves_legacy_read_hook(self):
        Record(self.repo, checkpoint_dir=self.ckpt_dir).read_state()
        fresh = Record(self.repo, checkpoint_dir=self.ckpt_dir)
        bundle_path = self.ckpt_dir / "out.bundle"
        info = fresh.bundle(str(bundle_path))
        self.assertTrue(bundle_path.is_file())
        self.assertEqual(info["events"], self.fresh_full()[0]["sequence"])
        self.assertIsNone(fresh._replay["events"])

        calls = []

        class LegacySubclass(Record):
            def _verified_read(self, *, extension_only: bool = False):
                calls.append(extension_only)
                return super()._verified_read(extension_only=extension_only)

        legacy = LegacySubclass(self.repo, checkpoint_dir=self.ckpt_dir)
        bundle_path2 = self.ckpt_dir / "out-legacy.bundle"
        legacy.bundle(str(bundle_path2))
        self.assertEqual(calls, [False])


if __name__ == "__main__":
    unittest.main()
