"""Cross-tick cache for committed review probes.

Project: house-choice-20261214-leaf-row-or-cached-review-probes
(Cached Review Probes and Pending Queue Hygiene).

Repeated evidence probes of the same committed diff (``base`` plus
``commit``) repeat one ``git diff`` subprocess per coordinator tick for
every pending review. A successful probe is remembered here for a short
time so repeated probes of the same diff cost one subprocess; a new
commit re-probes, and the cache is capped with a short expiry so a
changed tree can never launch from stirred evidence. Failures are never
cached: an unavailable diff still reports unavailable and the next
probe retries live. A remembered success is only reused while the
workspace's object store is unchanged, so a missing object can never
hit a cached success.
"""
from __future__ import annotations

import collections
import os
import threading
import time
from pathlib import Path

MAX_ENTRIES = 128
TTL_SECONDS = 60.0


def workspace_fingerprint(workspace: Path) -> tuple | None:
    """Fingerprint the workspace's git object store, or ``None`` when unknown.

    The fingerprint lists every object file under ``objects/`` with its
    size and modification time. Deleting or adding any object changes
    it, so a missing object can never be reported available from cache.
    """
    workspace = Path(workspace)
    objects_dir = workspace / "objects"
    if not objects_dir.is_dir():
        objects_dir = workspace / ".git" / "objects"
    if not objects_dir.is_dir():
        return None
    entries = []
    for root, _dirs, files in os.walk(objects_dir):
        for name in files:
            path = os.path.join(root, name)
            try:
                stat = os.stat(path)
            except OSError:
                continue
            entries.append((os.path.relpath(path, objects_dir), stat.st_size, stat.st_mtime_ns))
    return tuple(sorted(entries))


class ProbeCache:
    """Bounded, expiring cache of successful committed-diff probes.

    Keys are ``(base, commit)`` pairs, since a commit hash names its
    tree: the same key always names the same diff. Only successes are
    stored, each with the workspace fingerprint observed after the
    probe. Only successes are stored; :meth:`fail` only drops a stale
    entry so a later probe retries instead of reporting a remembered
    success.
    """

    def __init__(
        self,
        *,
        max_entries: int = MAX_ENTRIES,
        ttl_seconds: float = TTL_SECONDS,
        clock=time.monotonic,
    ) -> None:
        self._max_entries = max(1, max_entries)
        self._ttl_seconds = max(0.0, ttl_seconds)
        self._clock = clock
        self._entries: collections.OrderedDict[tuple[str, str], tuple[float, tuple | None]] = (
            collections.OrderedDict()
        )
        self._lock = threading.Lock()

    def _expired(self, stored_at: float, now: float) -> bool:
        return now - stored_at >= self._ttl_seconds

    def lookup(
        self, key: tuple[str, str], fingerprint: tuple | None = None
    ) -> bool:
        """Return whether a fresh successful probe is remembered for ``key``.

        ``fingerprint`` is the workspace object-store fingerprint the
        caller observed now; a stored success lacking a matching
        fingerprint does not hit, so changed evidence re-probes live.
        """
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return False
            stored_at, stored_fingerprint = entry
            if self._expired(stored_at, self._clock()):
                del self._entries[key]
                return False
            if stored_fingerprint != fingerprint:
                return False
            self._entries.move_to_end(key)
            return True

    def store(self, key: tuple[str, str], fingerprint: tuple | None = None) -> None:
        """Remember a successful probe of ``key`` now."""
        now = self._clock()
        with self._lock:
            self._entries[key] = (now, fingerprint)
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def fail(self, key: tuple[str, str]) -> None:
        """Drop any remembered success for ``key``; never caches the failure."""
        with self._lock:
            self._entries.pop(key, None)

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)


#: Process-wide cache used by ``house.integrate.probe_inspection_diff``.
PROBE_CACHE = ProbeCache()
