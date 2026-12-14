"""Cross-tick committed review probe cache: calls, expiry, and exact failures."""
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from house import integrate
from house.review_probe_cache import PROBE_CACHE, ProbeCache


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


if __name__ == "__main__":
    unittest.main()
