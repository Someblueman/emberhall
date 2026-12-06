"""Copy-trial TDD tests for packed foundation upkeep, expired jobs, and retired runtimes."""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from house import home, housekeeping, providers
from house.record import ANCHOR, REF, Record
from tests.support import HouseCase

NOW = 2_000_000.0


def _git(root: Path, *args: str, data: str | None = None) -> str:
    return subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@local",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        input=data,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()


def _hex(ch: str, length: int = 40) -> str:
    return ch * length


class PackedFoundationGitTests(HouseCase):
    """Non-pruning geometric repack + MIDX + commit-graph on disposable journal+source copies."""

    def setUp(self):
        super().setUp()
        self.private = self.record.common / "house-home"
        self.private.mkdir(parents=True, exist_ok=True)
        # Seed several journal events and multiple distinct packs on main.
        for i in range(6):
            self.record.append("say", "alice", {"text": f"journal note {i}"}, f"req-note-{i}")
            (self.repo / f"file-{i}.txt").write_text(f"payload {i}\n" * (80 * (i + 1)))
            _git(self.repo, "add", f"file-{i}.txt")
            _git(self.repo, "commit", "-qm", f"source commit {i}")
            # Pack each increment separately without -a to simulate multi-pack growth.
            _git(self.repo, "repack", "-d")
        # Create one unreachable packed blob and one unreachable loose blob.
        self.unreachable_packed = _git(self.repo, "hash-object", "-w", "--stdin", data="unreachable-packed\n")
        _git(self.repo, "repack", "-d")
        self.unreachable_loose = _git(self.repo, "hash-object", "-w", "--stdin", data="unreachable-loose\n")

    def test_incremental_pack_upkeep_reduces_packs_writes_midx_and_commit_graph_without_pruning(self):
        ledger_before = self.record.ref(REF)
        foundation_before = self.record.ref(ANCHOR)
        state_before, events_before, head_before = self.record.read()
        packs_dir = self.record.common / "objects" / "pack"
        before_packs = sorted(p.name for p in packs_dir.glob("*.pack"))
        self.assertGreaterEqual(len(before_packs), 6)

        dry = housekeeping.incremental_pack_upkeep(self.record, self.private, apply=False)
        self.assertFalse(dry["applied"])
        self.assertEqual(dry["before"]["pack_count"], len(before_packs))
        self.assertEqual(dry["after"], dry["before"])
        self.assertFalse(dry["before"]["has_midx"])
        self.assertFalse(dry["before"]["has_commit_graph"])
        self.assertEqual(sorted(p.name for p in packs_dir.glob("*.pack")), before_packs)

        applied = housekeeping.incremental_pack_upkeep(self.record, self.private, apply=True)
        self.assertTrue(applied["applied"])
        self.assertLess(applied["after"]["pack_count"], applied["before"]["pack_count"])
        self.assertTrue(applied["after"]["has_midx"])
        self.assertTrue(applied["after"]["has_commit_graph"])
        self.assertIn("wrote multi-pack-index", applied["steps"])
        self.assertIn("updated commit-graph", applied["steps"])

        # Verify MIDX, commit-graph, and full object integrity.
        _git(self.repo, "multi-pack-index", "verify")
        _git(self.repo, "commit-graph", "verify")
        _git(self.repo, "fsck", "--full")

        # Non-pruning: unreachable packed and loose objects survive intact.
        self.assertEqual(_git(self.repo, "cat-file", "-t", self.unreachable_packed), "blob")
        self.assertEqual(_git(self.repo, "cat-file", "-t", self.unreachable_loose), "blob")

        # Journal authority refs and full replay are unchanged.
        self.assertEqual(self.record.ref(REF), ledger_before)
        self.assertEqual(self.record.ref(ANCHOR), foundation_before)
        state_after, events_after, head_after = self.record.read()
        self.assertEqual(head_after, head_before)
        self.assertEqual(len(events_after), len(events_before))
        self.assertEqual(state_after, state_before)

    def test_incremental_pack_upkeep_skips_when_integration_lock_is_held(self):
        packs_dir = self.record.common / "objects" / "pack"
        before_packs = sorted(p.name for p in packs_dir.glob("*.pack"))
        with (self.private / "integration.lock").open("a+b") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            result = housekeeping.incremental_pack_upkeep(self.record, self.private, apply=True)
        self.assertFalse(result["applied"])
        self.assertIn("skipped", result)
        self.assertEqual(sorted(p.name for p in packs_dir.glob("*.pack")), before_packs)
        self.assertFalse((packs_dir / "multi-pack-index").exists())

    def test_full_upkeep_keeps_midx_and_commit_graph_valid_after_pruning_former_pages(self):
        blob = _git(self.repo, "hash-object", "-w", "--stdin", data="former-pages\n")
        tree = _git(self.repo, "mktree", data=f"100644 blob {blob}\tpage\n")
        former = _git(self.repo, "commit-tree", tree, "-m", "former")
        live = _git(self.repo, "commit-tree", tree, "-m", "live")
        for ref in housekeeping.PAGES_REFS:
            _git(self.repo, "update-ref", "--create-reflog", ref, former)
            _git(self.repo, "update-ref", ref, live)

        steps: list[str] = []
        with (self.private / "integration.lock").open("a+b") as lock:
            housekeeping._light_upkeep(self.record, lock.fileno(), steps)
            self.assertTrue((self.record.common / "objects" / "pack" / "multi-pack-index").is_file())
            self.assertTrue((self.record.common / "objects" / "info" / "commit-graph").is_file())
            housekeeping._full_upkeep(self.record, (lock.fileno(),), steps)

        self.assertTrue((self.record.common / "objects" / "pack" / "multi-pack-index").is_file())
        self.assertTrue((self.record.common / "objects" / "info" / "commit-graph").is_file())
        _git(self.repo, "multi-pack-index", "verify")
        _git(self.repo, "commit-graph", "verify")
        _git(self.repo, "fsck", "--full")
        with self.assertRaises(subprocess.CalledProcessError):
            _git(self.repo, "cat-file", "-t", former)
        self.assertEqual(_git(self.repo, "cat-file", "-t", live), "commit")

    def test_cli_dry_run_and_pack_mode_on_disposable_copy(self):
        proc = subprocess.run(
            [sys.executable, "-m", "house.housekeeping", "--repo", str(self.repo)],
            capture_output=True,
            text=True,
            check=True,
        )
        summary = json.loads(proc.stdout)
        self.assertFalse(summary["applied"])
        self.assertIn("jobs", summary)
        self.assertIn("runtimes", summary)
        self.assertIn("packs", summary)
        self.assertGreaterEqual(summary["packs"]["pack_count"], 6)
        self.assertFalse(summary["packs"]["has_midx"])

        pack_dry = subprocess.run(
            [sys.executable, "-m", "house.housekeeping", "--repo", str(self.repo), "--pack"],
            capture_output=True,
            text=True,
            check=True,
        )
        dry_data = json.loads(pack_dry.stdout)
        self.assertFalse(dry_data["applied"])
        self.assertFalse(dry_data["after"]["has_midx"])

        pack_apply = subprocess.run(
            [sys.executable, "-m", "house.housekeeping", "--repo", str(self.repo), "--pack", "--apply"],
            capture_output=True,
            text=True,
            check=True,
        )
        applied_data = json.loads(pack_apply.stdout)
        self.assertTrue(applied_data["applied"])
        self.assertTrue(applied_data["after"]["has_midx"])
        self.assertTrue(applied_data["after"]["has_commit_graph"])
        self.assertLess(applied_data["after"]["pack_count"], applied_data["before"]["pack_count"])


class JobsAndRuntimeRetentionTests(unittest.TestCase):
    """Dry-run and applied pruning for expired done jobs/ and retired runtime-*.pyz archives."""

    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="packed-retention-"))
        self.addCleanup(lambda: self.base.exists() and housekeeping._remove(self.base))
        self.root = self.base / "house"
        self.root.mkdir()
        _git(self.root, "init", "-q", "-b", "main")
        (self.root / "a.txt").write_text("a\n")
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", "base")
        self.head = _git(self.root, "rev-parse", "HEAD")
        self.private = self.root / ".git" / "house-home"
        (self.private / "jobs").mkdir(parents=True)
        self.runs: dict[str, dict] = {}
        self.migrations: dict[str, dict] = {}
        self.renovations: dict[str, dict] = {}
        self.rules: dict[str, dict] = {}
        self.review_install: dict | None = None
        self.wake_source_head: str | None = None
        test = self

        class FakeRecord:
            root = test.root
            common = test.root / ".git"

            def read_state(self):
                maintenance = {"migrations": test.migrations, "renovations": test.renovations}
                if test.review_install is not None:
                    maintenance["review_install"] = test.review_install
                state = {
                    "life": {"runs": test.runs, "requests": {}},
                    "maintenance": maintenance,
                    "council": {"rules": test.rules},
                }
                if test.wake_source_head is not None:
                    state["wake_policy"] = {"source_head": test.wake_source_head}
                return state

        self.record = FakeRecord()
        patcher = patch.object(
            housekeeping,
            "workspace_path",
            side_effect=lambda record, run, state: self.root / ".house-residents" / run,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        disk = patch.object(housekeeping.shutil, "disk_usage", return_value=SimpleNamespace(free=0))
        disk.start()
        self.addCleanup(disk.stop)

    def _make_job(
        self,
        job_id: str,
        payload: dict | str,
        *,
        result: bool = True,
        mtime: float | None = None,
        with_lock: bool = False,
    ) -> Path:
        folder = self.private / "jobs" / job_id
        folder.mkdir(parents=True, exist_ok=True)
        meta = folder / "job.json"
        if isinstance(payload, str):
            meta.write_text(payload)
        else:
            meta.write_text(json.dumps(payload))
        if mtime is not None:
            os.utime(meta, (mtime, mtime))
        if result:
            (folder / "result.json").write_text('{"ok": true}\n')
        if with_lock:
            (folder / "job.lock").touch()
        return folder

    def _make_runtime(self, head: str, *, age: float = housekeeping.GRACE_SECONDS + 120, size: int = 2048) -> Path:
        path = self.private / f"runtime-{head}.pyz"
        path.write_bytes(b"R" * size)
        ts = NOW - age
        os.utime(path, (ts, ts))
        return path

    def test_tidy_jobs_dry_run_and_apply_preserve_active_locked_recent_boundary_held_and_reader_locks(self):
        old_ts = NOW - housekeeping.RECORD_SECONDS - 10
        boundary_ts = NOW - housekeeping.RECORD_SECONDS
        recent_ts = NOW - 60
        self.runs["done-run"] = {"status": "completed", "ended_at": old_ts}
        self.runs["active-run"] = {"status": "active", "started_at": old_ts}
        self.runs["held-run"] = {"status": "completed", "ended_at": old_ts}

        # Reader lock files live directly under private/jobs and must never be touched.
        reader_lock = self.private / "jobs" / "reader.lock"
        reader_lock.write_text("")
        reader1_lock = self.private / "jobs" / "reader-1.lock"
        reader1_lock.write_text("")

        expired_done = self._make_job(
            _hex("1", 64),
            {"id": _hex("1", 64), "run": "done-run", "status": "done", "finished_at": old_ts},
        )
        expired_mtime = self._make_job(
            _hex("2", 64),
            {"id": _hex("2", 64), "run": "done-run", "status": "done"},
            mtime=old_ts,
        )
        boundary_done = self._make_job(
            _hex("3", 64),
            {"id": _hex("3", 64), "run": "done-run", "status": "done", "finished_at": boundary_ts},
        )
        recent_done = self._make_job(
            _hex("4", 64),
            {"id": _hex("4", 64), "run": "done-run", "status": "done", "finished_at": recent_ts},
        )
        queued_old = self._make_job(
            _hex("5", 64),
            {"id": _hex("5", 64), "run": "done-run", "status": "queued", "created_at": old_ts},
            result=False,
        )
        running_old = self._make_job(
            _hex("6", 64),
            {"id": _hex("6", 64), "run": "done-run", "status": "running", "started_at": old_ts},
            result=False,
        )
        active_run_done = self._make_job(
            _hex("7", 64),
            {"id": _hex("7", 64), "run": "active-run", "status": "done", "finished_at": old_ts},
        )
        missing_result = self._make_job(
            _hex("8", 64),
            {"id": _hex("8", 64), "run": "done-run", "status": "done", "finished_at": old_ts},
            result=False,
        )
        locked_done = self._make_job(
            _hex("9", 64),
            {"id": _hex("9", 64), "run": "done-run", "status": "done", "finished_at": old_ts},
            with_lock=True,
        )
        malformed = self._make_job(_hex("a", 64), "{broken-json", mtime=old_ts)
        held_done = self._make_job(
            _hex("b", 64),
            {"id": _hex("b", 64), "run": "held-run", "status": "done", "finished_at": old_ts},
        )
        outside = self.base / "external-job"
        outside.mkdir()
        (outside / "job.json").write_text(json.dumps({"run": "done-run", "status": "done", "finished_at": old_ts}))
        (outside / "result.json").write_text('{"ok": true}\n')
        symlink_job = self.private / "jobs" / _hex("c", 64)
        symlink_job.symlink_to(outside)

        expected_bytes = housekeeping._size(expired_done) + housekeeping._size(expired_mtime)

        with (locked_done / "job.lock").open("rb") as lock, patch.object(
            housekeeping, "_failed_hold", return_value={"held-run"}
        ):
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            dry = housekeeping.sweep(self.record, self.private, now=NOW, apply=False)
            self.assertEqual(dry["jobs"], {"jobs": 2, "bytes": expected_bytes})
            self.assertTrue(expired_done.exists())
            self.assertTrue(expired_mtime.exists())

            applied = housekeeping.sweep(self.record, self.private, now=NOW, apply=True)
            self.assertEqual(applied["jobs"], {"jobs": 2, "bytes": expected_bytes})

        self.assertFalse(expired_done.exists())
        self.assertFalse(expired_mtime.exists())
        for kept in (
            reader_lock,
            reader1_lock,
            boundary_done,
            recent_done,
            queued_old,
            running_old,
            active_run_done,
            missing_result,
            locked_done,
            malformed,
            held_done,
            symlink_job,
            outside,
        ):
            self.assertTrue(kept.exists() or kept.is_symlink(), f"must keep {kept.name}")

    def test_tidy_runtimes_dry_run_and_apply_protect_all_references_and_prune_retired(self):
        retired = self._make_runtime(_hex("0"), size=3000)
        recent = self._make_runtime(_hex("1"), age=60)
        boundary = self._make_runtime(_hex("2"), age=housekeeping.GRACE_SECONDS)
        active_json_rt = self._make_runtime(_hex("3"))
        coordinator_live_rt = self._make_runtime(_hex("4"))
        owner_install_rt = self._make_runtime(_hex("5"))
        latest_migration_rt = self._make_runtime(_hex("6"))
        pending_renovation_rt = self._make_runtime(_hex("7"))
        review_install_rt = self._make_runtime(_hex("8"))
        active_client_rt = self._make_runtime(_hex("9"))
        active_launch_rt = self._make_runtime(_hex("a"))
        open_job_rt = self._make_runtime(_hex("b"))
        retained_reader_rt = self._make_runtime(_hex("c"))
        wake_policy_rt = self._make_runtime(_hex("d"))

        outside_rt = self.base / "outside.pyz"
        outside_rt.write_bytes(b"external")
        symlink_rt = self.private / f"runtime-{_hex('e')}.pyz"
        symlink_rt.symlink_to(outside_rt)

        # Wire each distinct reference source.
        (self.private / "active-runtime.json").write_text(
            json.dumps({"entry": str(active_json_rt), "source_head": _hex("3")})
        )
        (self.private / "owner-install.json").write_text(
            json.dumps({"source_commit": _hex("5"), "scope": "upgrade-20261206-test"})
        )
        self.migrations["older"] = {"sequence": 10, "source_head": _hex("0")}
        self.migrations["latest"] = {"sequence": 20, "source_head": _hex("6")}
        self.rules["pending-reno"] = {
            "mode": "renovation",
            "status": "approved",
            "enacted_sequence": 25,
            "renovation": {"source_commit": _hex("7")},
        }
        self.review_install = {"request": "rev-1", "commit": _hex("8")}
        self.wake_source_head = _hex("d")

        # Active run pinning both launch.json and .house-client runtimes.
        active_run = "a" * 32
        self.runs[active_run] = {"status": "active", "source_head": self.head}
        (self.private / active_run).mkdir(parents=True)
        (self.private / active_run / "launch.json").write_text(
            json.dumps({"argv": [sys.executable, str(active_launch_rt)], "workspace": "residents/" + active_run})
        )
        room = self.root / ".house-residents" / active_run
        room.mkdir(parents=True)
        (room / ".house-client").write_text(f"sys.path.insert(0, {str(active_client_rt)!r})\n")

        # Queued open job referencing open_job_rt.
        self._make_job(
            _hex("f", 64),
            {"id": _hex("f", 64), "run": active_run, "status": "queued", "runtime": str(open_job_rt)},
            result=False,
        )

        # Live retained reader on record referencing retained_reader_rt.
        self.record._mailbox_readers = {"reader.lock": SimpleNamespace(runtime=str(retained_reader_rt))}

        dry = housekeeping.sweep(
            self.record,
            self.private,
            now=NOW,
            apply=False,
            active_runtime=coordinator_live_rt,
        )
        self.assertEqual(dry["runtimes"], {"archives": 1, "bytes": 3000})
        self.assertTrue(retired.exists())

        applied = housekeeping.sweep(
            self.record,
            self.private,
            now=NOW,
            apply=True,
            active_runtime=coordinator_live_rt,
        )
        self.assertEqual(applied["runtimes"], {"archives": 1, "bytes": 3000})
        self.assertFalse(retired.exists())
        for kept in (
            recent,
            boundary,
            active_json_rt,
            coordinator_live_rt,
            owner_install_rt,
            latest_migration_rt,
            pending_renovation_rt,
            review_install_rt,
            active_client_rt,
            active_launch_rt,
            open_job_rt,
            retained_reader_rt,
            wake_policy_rt,
            symlink_rt,
            outside_rt,
        ):
            self.assertTrue(kept.exists() or kept.is_symlink(), f"must keep {kept.name}")

    def test_tidy_runtimes_skips_when_runtime_lock_is_held(self):
        retired = self._make_runtime(_hex("0"), size=1024)
        with (self.private / "runtime.lock").open("a+b") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            report = housekeeping.sweep(self.record, self.private, now=NOW, apply=True)
        self.assertEqual(report["runtimes"], {"archives": 0, "bytes": 0})
        self.assertIn("runtime activation lock is held", report["kept"])
        self.assertTrue(retired.exists())

    def test_tidy_runtimes_fails_closed_on_corrupt_reference_metadata(self):
        retired = self._make_runtime(_hex("0"), size=1024)

        # 1. Corrupt active-runtime.json
        (self.private / "active-runtime.json").write_text("{corrupt")
        report1 = housekeeping.sweep(self.record, self.private, now=NOW, apply=True)
        self.assertEqual(report1["runtimes"]["archives"], 0)
        self.assertTrue(retired.exists())
        (self.private / "active-runtime.json").unlink()

        # 2. Corrupt owner-install.json
        (self.private / "owner-install.json").write_text("{corrupt")
        report2 = housekeeping.sweep(self.record, self.private, now=NOW, apply=True)
        self.assertEqual(report2["runtimes"]["archives"], 0)
        self.assertTrue(retired.exists())
        (self.private / "owner-install.json").unlink()

        # 3. Corrupt job.json
        bad_job = self._make_job(_hex("e", 64), "{corrupt", result=False)
        report3 = housekeeping.sweep(self.record, self.private, now=NOW, apply=True)
        self.assertEqual(report3["runtimes"]["archives"], 0)
        self.assertTrue(retired.exists())
        housekeeping._remove(bad_job)


class CoordinatorHousekeepingWiringTests(HouseCase):
    """Coordinator passes its live runtime archive into housekeeping.sweep."""

    def test_coordinator_tick_passes_live_runtime_to_housekeeping_sweep(self):
        runtime = self.record.common / "house-home" / f"runtime-{_hex('1')}.pyz"
        runtime.parent.mkdir(parents=True, exist_ok=True)
        runtime.write_bytes(b"runtime-bytes")
        coordinator = home.Coordinator(self.record, runtime, publish=False)
        self.addCleanup(coordinator.close)
        coordinator.next_poll = float("inf")
        coordinator.next_housekeeping = 0.0

        with patch.object(coordinator, "reap", return_value=[]), \
             patch.object(coordinator, "resolve_completed_help"), \
             patch.object(coordinator, "renovate", return_value=False), \
             patch("house.housekeeping.sweep", return_value={"rooms": [], "checkouts": []}) as sweep_mock:
            coordinator.tick(start=False, poll=True)

        sweep_mock.assert_called_once()
        _, kwargs = sweep_mock.call_args
        self.assertEqual(kwargs.get("active_runtime"), coordinator.runtime)


if __name__ == "__main__":
    unittest.main()
