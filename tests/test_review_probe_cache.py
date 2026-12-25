"""Cross-tick committed review probe cache: calls, expiry, and exact failures."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from house import home_work, integrate, source_delivery, watch_recovery
from house.record import Record
from house.review_probe_cache import PROBE_CACHE, ProbeCache


def _git(*args: str, cwd: Path) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True, timeout=30,
    ).stdout.strip()


def _make_repo(path: Path) -> tuple[str, str]:
    path.mkdir(parents=True, exist_ok=True)
    _git("init", "-q", "-b", "main", cwd=path)
    _git("config", "user.name", "Test Resident", cwd=path)
    _git("config", "user.email", "resident@example.test", cwd=path)
    _git("config", "commit.gpgsign", "false", cwd=path)
    (path / "file.txt").write_text("one\n")
    _git("add", "file.txt", cwd=path)
    _git("commit", "-q", "-m", "base", cwd=path)
    base = _git("rev-parse", "HEAD", cwd=path)
    (path / "file.txt").write_text("two\n")
    _git("add", "file.txt", cwd=path)
    _git("commit", "-q", "-m", "change", cwd=path)
    head = _git("rev-parse", "HEAD", cwd=path)
    return base, head


class FakeClock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


KEY_A = ("base-a", "commit-a")
KEY_B = ("base-a", "commit-b")


class ProbeCacheTests(unittest.TestCase):
    def test_success_is_remembered_until_expiry(self):
        clock = FakeClock()
        cache = ProbeCache(ttl_seconds=60.0, clock=clock)
        self.assertFalse(cache.lookup(KEY_A))
        cache.store(KEY_A)
        self.assertTrue(cache.lookup(KEY_A))
        clock.advance(59.9)
        self.assertTrue(cache.lookup(KEY_A))
        clock.advance(0.1)
        self.assertFalse(cache.lookup(KEY_A))

    def test_new_commit_reprobes(self):
        cache = ProbeCache(clock=FakeClock())
        cache.store(KEY_A)
        self.assertFalse(cache.lookup(KEY_B))
        cache.store(KEY_B)
        self.assertTrue(cache.lookup(KEY_A))
        self.assertTrue(cache.lookup(KEY_B))

    def test_bounded_eviction_drops_oldest_hit(self):
        clock = FakeClock()
        cache = ProbeCache(max_entries=2, ttl_seconds=60.0, clock=clock)
        cache.store(("b", "c1"))
        cache.store(("b", "c2"))
        self.assertTrue(cache.lookup(("b", "c1")))
        cache.store(("b", "c3"))
        self.assertFalse(cache.lookup(("b", "c2")))
        self.assertTrue(cache.lookup(("b", "c1")))
        self.assertTrue(cache.lookup(("b", "c3")))

    def test_failure_never_cached_as_success(self):
        cache = ProbeCache(clock=FakeClock())
        cache.fail(KEY_A)
        self.assertFalse(cache.lookup(KEY_A))
        cache.store(KEY_A)
        cache.fail(KEY_A)
        self.assertFalse(cache.lookup(KEY_A))

    def test_changed_evidence_never_hits(self):
        cache = ProbeCache(clock=FakeClock())
        cache.store(KEY_A, ("before",))
        self.assertTrue(cache.lookup(KEY_A, ("before",)))
        self.assertFalse(cache.lookup(KEY_A, ("after",)))


class ProbeInspectionDiffTests(unittest.TestCase):
    def _run(self, report, workspace="/workspace"):
        with patch("house.integrate.subprocess.run") as run:
            integrate.probe_inspection_diff(workspace, report)
            return run

    def test_repeated_same_diff_costs_one_subprocess(self):
        report = {"base": "base-a", "commit": "commit-a"}
        PROBE_CACHE.fail(("base-a", "commit-a"))
        first = self._run(report)
        self.assertEqual(first.call_count, 1)
        second = self._run(report)
        self.assertEqual(second.call_count, 0)

    def test_new_commit_reprobes(self):
        PROBE_CACHE.fail(("base-a", "commit-b"))
        probes = self._run({"base": "base-a", "commit": "commit-b"})
        self.assertEqual(probes.call_count, 1)

    def test_deleted_object_forces_live_probe(self):
        import tempfile

        key = ("base-a", "commit-blob")
        PROBE_CACHE.fail(key)
        with tempfile.TemporaryDirectory() as root:
            objects = Path(root) / "objects" / "ab"
            objects.mkdir(parents=True)
            blob = objects / "cdef"
            blob.write_bytes(b"object")
            report = {"base": "base-a", "commit": "commit-blob"}
            first = self._run(report, root)
            self.assertEqual(first.call_count, 1)
            second = self._run(report, root)
            self.assertEqual(second.call_count, 0)
            blob.unlink()
            third = self._run(report, root)
            self.assertEqual(third.call_count, 1)

    def test_unavailable_diff_still_raises(self):
        report = {"base": "base-a", "commit": "commit-missing"}
        PROBE_CACHE.fail(("base-a", "commit-missing"))
        with patch("house.integrate.subprocess.run",
                   side_effect=subprocess.TimeoutExpired("git diff", 2)):
            with self.assertRaises(subprocess.TimeoutExpired):
                integrate.probe_inspection_diff("/workspace", report)
        with patch("house.integrate.subprocess.run") as run:
            integrate.probe_inspection_diff("/workspace", report)
            self.assertEqual(run.call_count, 1)


class RetainedSourceCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="retained-cache-")
        root = Path(self._tmp.name) / "repo"
        self.base, _ = _make_repo(root)
        self.record = Record(root)
        self.record.found("Test house", "Initial rules")
        self.common = self.record.common
        room = Path(self._tmp.name) / "room"
        _git("clone", "-q", "--shared", str(root), str(room), cwd=Path(self._tmp.name))
        _git("config", "user.name", "Test Resident", cwd=room)
        _git("config", "user.email", "resident@example.test", cwd=room)
        _git("config", "commit.gpgsign", "false", cwd=room)
        _git("checkout", "-q", self.base, cwd=room)
        (room / "unique.txt").write_text("retained change\n")
        _git("add", "unique.txt", cwd=room)
        _git("commit", "-q", "-m", "retained", cwd=room)
        self.head = _git("rev-parse", "HEAD", cwd=room)
        self.run_id = "run-retained-1"
        self.folder = self.common / "house-home" / self.run_id
        self.folder.mkdir(parents=True, exist_ok=True)
        self.destination = self.folder / "contribution.json"
        home_work.retain_source(room, self.base, self.head, self.destination)
        self.destination.write_text(json.dumps({
            "base": self.base,
            "commit": self.head,
            "retained_source": home_work.RETAINED_SOURCE,
        }))
        self.target = self.folder / f"source-{self.head}.git"
        self.key = (str(self.target), f"{self.base}..{self.head}")
        shutil.rmtree(room)

    def tearDown(self) -> None:
        from house import review_probe_cache
        cache = getattr(review_probe_cache, "SOURCE_CACHE", None)
        if cache is not None:
            cache.fail(self.key)
        self._tmp.cleanup()

    def _verify(self, *, fresh: bool = False):
        return home_work.verify_retained_source(
            self.target, self.common, self.base, self.head, fresh=fresh,
        )

    def _shared_commit_object(self) -> Path:
        return self.common / "objects" / self.base[:2] / self.base[2:]

    def _delete_retained_objects(self) -> None:
        removed = False
        for path in (self.target / "objects").rglob("*"):
            if path.is_file() and path.parent.name != "info":
                path.unlink()
                removed = True
        self.assertTrue(removed, "expected at least one retained object or pack file")

    def test_warm_retained_verification_uses_zero_git_subprocesses(self):
        from house.review_probe_cache import SOURCE_CACHE, retained_source_fingerprint

        SOURCE_CACHE.fail(self.key)
        self.assertEqual(self._verify(fresh=False), self.target)
        self.assertTrue(SOURCE_CACHE.lookup(
            self.key, retained_source_fingerprint(self.target, self.common),
        ))
        with patch("house.home_work.git", side_effect=AssertionError("unexpected git")), \
                patch("house.home_work.subprocess.run", side_effect=AssertionError("unexpected subprocess")), \
                patch("house.review_probe_cache.subprocess.run", side_effect=AssertionError("unexpected config subprocess")):
            self.assertEqual(self._verify(fresh=False), self.target)
        with patch("house.home_work.git", wraps=home_work.git) as git_probe:
            self.assertEqual(self._verify(fresh=True), self.target)
            self.assertGreaterEqual(git_probe.call_count, 2)
        with patch("house.home_work.git", wraps=home_work.git) as default_probe:
            # Default fresh=True always verifies live.
            self.assertEqual(
                home_work.verify_retained_source(self.target, self.common, self.base, self.head),
                self.target,
            )
            self.assertGreaterEqual(default_probe.call_count, 2)

    def test_missing_shared_object_invalidates_warm_cache(self):
        self._verify(fresh=False)
        self._shared_commit_object().unlink()
        for fresh in (False, True):
            with self.subTest(fresh=fresh), self.assertRaises((subprocess.CalledProcessError, ValueError)):
                self._verify(fresh=fresh)

    def test_missing_retained_object_invalidates_warm_cache(self):
        self._verify(fresh=False)
        self._delete_retained_objects()
        for fresh in (False, True):
            with self.subTest(fresh=fresh), self.assertRaises((subprocess.CalledProcessError, ValueError)):
                self._verify(fresh=fresh)

    def test_altered_alternates_invalidates_warm_cache(self):
        self._verify(fresh=False)
        (self.target / "objects" / "info" / "alternates").write_text("/nonexistent/objects\n")
        for fresh in (False, True):
            with self.subTest(fresh=fresh), self.assertRaisesRegex(
                    ValueError, "retained source object dependency changed"):
                self._verify(fresh=fresh)

    def test_symlinked_objects_dir_rejects_cached_and_fresh_checks(self):
        self._verify(fresh=False)
        objects = self.target / "objects"
        moved = self.target / "moved-objects"
        objects.rename(moved)
        objects.symlink_to(moved, target_is_directory=True)
        for fresh in (False, True):
            with self.subTest(fresh=fresh), self.assertRaisesRegex(
                    ValueError, "retained source object dependency changed"):
                self._verify(fresh=fresh)

    def test_symlinked_objects_info_dir_rejects_cached_and_fresh_checks(self):
        self._verify(fresh=False)
        info = self.target / "objects" / "info"
        moved = self.target / "moved-info"
        info.rename(moved)
        info.symlink_to(moved, target_is_directory=True)
        for fresh in (False, True):
            with self.subTest(fresh=fresh), self.assertRaisesRegex(
                    ValueError, "retained source object dependency changed"):
                self._verify(fresh=fresh)

    def test_changed_config_bare_false_rejects_cached_and_fresh_checks(self):
        self._verify(fresh=False)
        _git("config", "core.bare", "false", cwd=self.target)
        for fresh in (False, True):
            with self.subTest(fresh=fresh), self.assertRaisesRegex(
                    ValueError, "retained source object dependency changed"):
                self._verify(fresh=fresh)

    def test_changed_included_config_rejects_cached_and_fresh_checks(self):
        from house.review_probe_cache import SOURCE_CACHE, retained_source_fingerprint

        included = self.target / "included.conf"
        included.write_text("[core]\n    bare = true\n")
        _git("config", "include.path", included.name, cwd=self.target)
        self._verify(fresh=False)
        self.assertTrue(SOURCE_CACHE.lookup(
            self.key, retained_source_fingerprint(self.target, self.common),
        ))
        included.write_text("[core]\n    bare = false\n")
        for fresh in (False, True):
            with self.subTest(fresh=fresh), self.assertRaisesRegex(
                    ValueError, "retained source object dependency changed"):
                self._verify(fresh=fresh)

    def test_shallow_metadata_bypasses_cache_and_matches_fresh(self):
        from house.review_probe_cache import retained_source_fingerprint

        self._verify(fresh=False)
        (self.target / "shallow").write_text("not-a-valid-commit\n")
        self.assertIsNone(retained_source_fingerprint(self.target, self.common))
        for fresh in (False, True):
            with self.subTest(fresh=fresh), self.assertRaises(subprocess.CalledProcessError) as ctx:
                self._verify(fresh=fresh)
            self.assertEqual(ctx.exception.returncode, 128)

    def test_grafts_and_commondir_bypass_cache(self):
        from house.review_probe_cache import retained_source_fingerprint

        self._verify(fresh=False)
        grafts = self.target / "info" / "grafts"
        grafts.parent.mkdir(parents=True, exist_ok=True)
        grafts.write_text("not-a-graft\n")
        self.assertIsNone(retained_source_fingerprint(self.target, self.common))
        grafts.unlink()
        self.assertIsNotNone(retained_source_fingerprint(self.target, self.common))
        (self.target / "commondir").write_text(".\n")
        self.assertIsNone(retained_source_fingerprint(self.target, self.common))

    def test_deleted_refs_dir_invalidates_warm_cache(self):
        from house.review_probe_cache import retained_source_fingerprint

        self._verify(fresh=False)
        shutil.rmtree(self.target / "refs")
        self.assertIsNone(retained_source_fingerprint(self.target, self.common))
        for fresh in (False, True):
            with self.subTest(fresh=fresh), self.assertRaises((subprocess.CalledProcessError, ValueError)):
                self._verify(fresh=fresh)

    def test_changed_head_invalidates_warm_cache(self):
        self._verify(fresh=False)
        (self.target / "HEAD").write_text(self.base + "\n")
        for fresh in (False, True):
            with self.subTest(fresh=fresh), self.assertRaisesRegex(
                    ValueError, "retained contribution identity changed"):
                self._verify(fresh=fresh)

    def test_failure_never_cached_as_success(self):
        from house.review_probe_cache import SOURCE_CACHE

        self._shared_commit_object().unlink()
        with self.assertRaises((subprocess.CalledProcessError, ValueError)):
            self._verify(fresh=False)
        self.assertFalse(SOURCE_CACHE.lookup(self.key))

    def test_symlinked_global_gitconfig_fast_path_and_invalidation(self):
        fake_home = Path(self._tmp.name) / "fake-home"
        fake_home.mkdir()
        real_cfg = fake_home / "dotfiles-gitconfig"
        real_cfg.write_text("[user]\n    name = Dotfile User\n")
        (fake_home / ".gitconfig").symlink_to(real_cfg)
        with patch.dict(os.environ, {"HOME": str(fake_home)}):
            self._verify(fresh=False)
            with patch("house.home_work.git", side_effect=AssertionError("unexpected git")), \
                    patch("house.home_work.subprocess.run", side_effect=AssertionError("unexpected rev-list")), \
                    patch("house.review_probe_cache.subprocess.run", side_effect=AssertionError("unexpected config")):
                self.assertEqual(self._verify(fresh=False), self.target)
            # Editing the symlink target invalidates cache immediately.
            real_cfg.write_text("[core]\n    bare = false\n")
            _git("config", "--unset", "core.bare", cwd=self.target)
            for fresh in (False, True):
                with self.subTest(fresh=fresh), self.assertRaisesRegex(
                        ValueError, "retained source object dependency changed"):
                    self._verify(fresh=fresh)

    def test_env_override_bypasses_cache(self):
        from house.review_probe_cache import retained_source_fingerprint

        self._verify(fresh=False)
        with patch.dict(os.environ, {"GIT_SHALLOW_FILE": "/tmp/fake-shallow"}):
            self.assertIsNone(retained_source_fingerprint(self.target, self.common))
        with patch.dict(os.environ, {"GIT_OBJECT_DIRECTORY": str(self.common / "objects")}):
            self.assertIsNone(retained_source_fingerprint(self.target, self.common))

    def test_review_evidence_wait_caches_on_ticks_and_verifies_fresh_at_admission(self):
        from house.review_probe_cache import SOURCE_CACHE

        SOURCE_CACHE.fail(self.key)
        PROBE_CACHE.fail((self.base, self.head))
        state = {
            "life": {"runs": {self.run_id: {"status": "completed", "source_head": self.base}}},
            "maintenance": {},
            "residents": {},
        }
        self.assertIsNone(source_delivery.review_evidence_wait(self.record, state, self.run_id, fresh=False))
        # Second tick call reuses both SOURCE_CACHE and PROBE_CACHE with zero Git subprocesses.
        with patch("house.home_work.git", side_effect=AssertionError("unexpected git")), \
                patch("house.home_work.subprocess.run", side_effect=AssertionError("unexpected rev-list")), \
                patch("house.integrate.subprocess.run", side_effect=AssertionError("unexpected diff")), \
                patch("house.review_probe_cache.subprocess.run", side_effect=AssertionError("unexpected config")):
            self.assertIsNone(source_delivery.review_evidence_wait(self.record, state, self.run_id, fresh=False))
        # Admission call (fresh=True) bypasses both caches.
        with patch("house.home_work.git", wraps=home_work.git) as git_probe, \
                patch("house.integrate.subprocess.run", wraps=subprocess.run) as diff_probe:
            self.assertIsNone(source_delivery.review_evidence_wait(self.record, state, self.run_id, fresh=True))
            self.assertGreaterEqual(git_probe.call_count, 2)
            self.assertGreaterEqual(diff_probe.call_count, 1)


class LiveWorkspaceCacheTests(unittest.TestCase):
    def test_moved_head_never_hits(self):
        self._check_moved_head()

    def test_packed_head_move_never_hits(self):
        self._check_moved_head(packed=True)

    def test_shared_worktree_head_move_never_hits(self):
        self._check_moved_head(linked=True)

    def test_packed_shared_worktree_head_move_never_hits(self):
        self._check_moved_head(packed=True, linked=True)

    def _check_moved_head(self, *, packed: bool = False, linked: bool = False):
        with tempfile.TemporaryDirectory(prefix="live-workspace-") as tmp:
            root = Path(tmp) / "repo"
            _make_repo(root)
            record = Record(root)
            record.found("Test house", "Initial rules")
            common = record.common
            workspace = common / "house-home" / "residents" / "run-a"
            workspace.parent.mkdir(parents=True)
            if linked:
                base, head = _make_repo(Path(tmp) / "shared")
                _git("worktree", "add", "-qb", "review", str(workspace), cwd=Path(tmp) / "shared")
            else:
                base, head = _make_repo(workspace)
            if packed:
                _git("pack-refs", "--all", cwd=workspace)
            folder = common / "house-home" / "run-a"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "contribution.json").write_text(json.dumps({
                "base": base, "commit": head, "retained_source": home_work.RETAINED_SOURCE,
            }))
            state = {
                "life": {"runs": {"run-a": {"status": "completed", "source_head": base}}},
                "maintenance": {},
                "residents": {},
            }
            found, report = integrate.contribution_source(record, "run-a", state, fresh=False)
            self.assertEqual(found, workspace)
            self.assertEqual(report["commit"], head)
            with patch.object(integrate, "git", wraps=integrate.git) as probe:
                integrate.contribution_source(record, "run-a", state, fresh=False)
                probe.assert_called_once_with(workspace, "rev-parse", "HEAD")
            (workspace / "file.txt").write_text("three\n")
            _git("config", "commit.gpgsign", "false", cwd=workspace)
            _git("add", "file.txt", cwd=workspace)
            _git("commit", "-q", "-m", "next", cwd=workspace)
            if packed:
                _git("pack-refs", "--all", cwd=workspace)
            with self.assertRaisesRegex(ValueError, "contribution identity changed"):
                integrate.contribution_source(record, "run-a", state, fresh=False)


class LooseRefFastPathTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="loose-ref-")
        self.root = Path(self._tmp.name) / "repo"
        self.base, self.head = _make_repo(self.root)
        self.record = Record(self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_source_head_loose_ref_fast_path_avoids_git_subprocess(self):
        with patch.object(self.record, "git", side_effect=AssertionError("unexpected git")):
            self.assertEqual(watch_recovery.source_head(self.record), self.head)
        # Advancing main is observed immediately with zero subprocesses.
        (self.root / "file.txt").write_text("three\n")
        _git("add", "file.txt", cwd=self.root)
        _git("commit", "-q", "-m", "advance", cwd=self.root)
        new_head = _git("rev-parse", "HEAD", cwd=self.root)
        with patch.object(self.record, "git", side_effect=AssertionError("unexpected git")):
            self.assertEqual(watch_recovery.source_head(self.record), new_head)

    def test_source_head_detached_head_fast_path(self):
        _git("checkout", "-q", "--detach", self.base, cwd=self.root)
        with patch.object(self.record, "git", side_effect=AssertionError("unexpected git")):
            self.assertEqual(watch_recovery.source_head(self.record), self.base)

    def test_source_head_packed_ref_falls_back_to_git(self):
        _git("pack-refs", "--all", cwd=self.root)
        self.assertFalse((self.root / ".git" / "refs" / "heads" / "main").exists())
        with patch.object(self.record, "git", wraps=self.record.git) as git_probe:
            self.assertEqual(watch_recovery.source_head(self.record), self.head)
            self.assertEqual(git_probe.call_count, 1)

    def test_source_head_symlinked_ref_or_dir_falls_back_to_git(self):
        ref = self.root / ".git" / "refs" / "heads" / "main"
        relocated = Path(self._tmp.name) / "moved-main"
        ref.rename(relocated)
        ref.symlink_to(relocated)
        self.assertIsNone(watch_recovery.head_revision(self.root, self.record.common))
        with patch.object(self.record, "git", wraps=self.record.git) as git_probe:
            self.assertEqual(watch_recovery.source_head(self.record), self.head)
            self.assertEqual(git_probe.call_count, 1)
        # Restore file, symlink parent dir instead.
        ref.unlink()
        relocated.rename(ref)
        heads = self.root / ".git" / "refs" / "heads"
        moved_heads = Path(self._tmp.name) / "moved-heads"
        heads.rename(moved_heads)
        heads.symlink_to(moved_heads, target_is_directory=True)
        self.assertIsNone(watch_recovery.head_revision(self.root, self.record.common))

    def test_source_head_linked_worktree_uses_common_and_respects_reftable_and_env(self):
        wt = Path(self._tmp.name) / "wt"
        _git("worktree", "add", "-qb", "feature", str(wt), cwd=self.root)
        wt_record = Record(wt)
        with patch.object(wt_record, "git", side_effect=AssertionError("unexpected git")):
            self.assertEqual(watch_recovery.source_head(wt_record), self.head)
        with patch.dict(os.environ, {"GIT_DIR": str(self.root / ".git")}):
            self.assertIsNone(watch_recovery.head_revision(wt, wt_record.common))
        (self.root / ".git" / "reftable").mkdir()
        self.assertIsNone(watch_recovery.head_revision(self.root, self.record.common))

    def test_main_head_loose_ref_fast_path_and_fallbacks(self):
        with patch("house.source_delivery.git", side_effect=AssertionError("unexpected git")):
            self.assertEqual(source_delivery._main_head(self.record), self.head)
        _git("pack-refs", "--all", cwd=self.root)
        with patch("house.source_delivery.git", wraps=source_delivery.git) as git_probe:
            self.assertEqual(source_delivery._main_head(self.record), self.head)
            self.assertEqual(git_probe.call_count, 1)
        # Symlinked main ref falls back to Git.
        (self.root / ".git" / "refs" / "heads" / "main").write_text(self.head + "\n")
        ref = self.root / ".git" / "refs" / "heads" / "main"
        relocated = Path(self._tmp.name) / "sym-main"
        ref.rename(relocated)
        ref.symlink_to(relocated)
        with patch("house.source_delivery.git", wraps=source_delivery.git) as git_probe:
            self.assertEqual(source_delivery._main_head(self.record), self.head)
            self.assertEqual(git_probe.call_count, 1)


if __name__ == "__main__":
    unittest.main()
