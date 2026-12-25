"""Bounded directory discovery for pending source contributions.

Checks active reviews, recorded deadlines and known candidate paths fresh on
every tick, while discovering unknown contribution folders on startup, after
preservation or recovery hints, and on directory changes. A periodic backstop catches changes inside
existing folders during regular ticks. Hints only schedule work; they never supply cached candidate
records or bypass fresh admission, expiration or closure checks.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import time

from .review_probe_cache import ProbeCache
from .watch_recovery import file_identity

AUDIT_SECONDS = 15.0
BACKSTOP_SECONDS = 120.0
PROGRESS_STRIDE = 256


def _safe_run_name(run: object) -> bool:
    return isinstance(run, str) and bool(run) and "/" not in run and "\\" not in run and run not in {".", ".."}


def _file_identity_or_none(path: Path) -> tuple | None:
    try:
        return file_identity(path.stat())
    except OSError:
        return None


def _terminal_receipt_stamp(contribution: Path) -> tuple | None:
    contrib_stamp = _file_identity_or_none(contribution)
    if contrib_stamp is None:
        return None
    receipt_stamp = _file_identity_or_none(contribution.with_name("integration.json"))
    if receipt_stamp is None:
        return None
    return (receipt_stamp, contrib_stamp)


def active_review_runs(state: dict | None) -> set[str]:
    """Return all run IDs referenced by open review requests or active reviewers."""
    if not isinstance(state, dict):
        return set()
    from .source_delivery import active_reviewers
    runs: set[str] = set()
    life = state.get("life")
    if isinstance(life, dict):
        requests = life.get("requests")
        if isinstance(requests, dict):
            for request in requests.values():
                if (isinstance(request, dict)
                        and request.get("status") in {"pending", "assigned"}
                        and _safe_run_name(request.get("review_run"))):
                    runs.add(request["review_run"])
        if isinstance(life.get("runs"), dict):
            for target in active_reviewers(state):
                if _safe_run_name(target):
                    runs.add(target)
    return runs


def request_review_runs(requests: dict) -> list[str]:
    """Return sorted run IDs currently under review in requests."""
    runs = {
        request["review_run"]
        for request in requests.values()
        if (isinstance(request, dict)
            and request.get("status") in {"pending", "assigned"}
            and _safe_run_name(request.get("review_run")))
    }
    return sorted(runs)


def inspect_contribution(
    private: Path,
    run: str,
    path: Path,
    *,
    skip_unreadable: bool = False,
    terminal_cache: ProbeCache | None = None,
    non_pending_cache: ProbeCache | None = None,
) -> tuple[dict | None, bool]:
    """Inspect one run's contribution.json fresh (reusing stat-validated skip caches).

    Returns (candidate_or_none, keep_known).
    """
    from .source_delivery import review_result

    contrib_stamp = _file_identity_or_none(path)
    if contrib_stamp is None:
        return None, False

    key = (str(private), run)
    receipt_stamp = _file_identity_or_none(path.with_name("integration.json"))
    stamp = (receipt_stamp, contrib_stamp) if receipt_stamp is not None else None
    if stamp is not None and terminal_cache is not None and terminal_cache.lookup(key, stamp):
        return None, False
    if stamp is None and non_pending_cache is not None and non_pending_cache.lookup(key, contrib_stamp):
        return None, False

    try:
        item = json.loads(path.read_text())
        if review_result(private, run):
            # Cache only a terminal result whose receipts stayed unchanged
            # through validation. Admission and closure still read fresh.
            if (stamp is not None and terminal_cache is not None
                    and stamp == _terminal_receipt_stamp(path)):
                terminal_cache.store(key, stamp)
            return None, False
        if item.get("status") != "pending-review":
            if (stamp is None and non_pending_cache is not None
                    and contrib_stamp == _file_identity_or_none(path)):
                non_pending_cache.store(key, contrib_stamp)
            return None, False
        commit, paths = item["commit"], item["paths"]
        if skip_unreadable and (not isinstance(paths, list) or not all(isinstance(p, str) for p in paths)):
            return None, True
        candidate = {"run": run, "commit": commit, "paths": paths}
        recovered_at = item.get("recovered_at")
        if type(recovered_at) in (int, float) and 0 < recovered_at < float("inf"):
            candidate["recovered_at"] = recovered_at
        return candidate, True
    except (OSError, ValueError, AttributeError, KeyError):
        if not skip_unreadable:
            raise
        return None, path.exists()


def pending_for_runs(
    private: Path,
    runs,
    *,
    skip_unreadable: bool = False,
    terminal_cache: ProbeCache | None = None,
    non_pending_cache: ProbeCache | None = None,
) -> tuple[list[dict], set[str]]:
    """Inspect an explicit sorted set of run names directly without scanning private/."""
    result: list[dict] = []
    known: set[str] = set()
    for run in sorted(set(runs)):
        if not _safe_run_name(run):
            continue
        candidate, keep = inspect_contribution(
            private, run, private / run / "contribution.json",
            skip_unreadable=skip_unreadable,
            terminal_cache=terminal_cache,
            non_pending_cache=non_pending_cache,
        )
        if keep:
            known.add(run)
        if candidate is not None:
            result.append(candidate)
    return result, known


def scan_all_runs(
    private: Path,
    *,
    skip_unreadable: bool = False,
    terminal_cache: ProbeCache | None = None,
    non_pending_cache: ProbeCache | None = None,
    on_progress=None,
) -> tuple[list[dict], set[str]]:
    """Full directory scan over private/ for all run contribution.json files."""
    if not private.is_dir():
        return [], set()
    with os.scandir(private) as iterator:
        entries = sorted(
            (entry for entry in iterator if entry.is_dir(follow_symlinks=True)),
            key=lambda entry: entry.name,
        )
    result: list[dict] = []
    known: set[str] = set()
    for index, entry in enumerate(entries):
        if on_progress is not None and index and index % PROGRESS_STRIDE == 0:
            on_progress()
        run = entry.name
        candidate, keep = inspect_contribution(
            private, run, Path(entry.path) / "contribution.json",
            skip_unreadable=skip_unreadable,
            terminal_cache=terminal_cache,
            non_pending_cache=non_pending_cache,
        )
        if keep:
            known.add(run)
        if candidate is not None:
            result.append(candidate)
    return result, known


class ReviewDiscovery:
    """Bounded scheduler separating known-path checks from full directory audits."""

    def __init__(self, private: Path, *, audit_seconds: float = AUDIT_SECONDS,
                 backstop_seconds: float = BACKSTOP_SECONDS) -> None:
        if not 0 < audit_seconds <= backstop_seconds < float("inf"):
            raise ValueError("require 0 < audit_seconds <= backstop_seconds < infinity")
        self.private = private
        self.audit_seconds = float(audit_seconds)
        self.backstop_seconds = float(backstop_seconds)
        self._last_directory_check: float | None = None
        self._directory_stamp: tuple | None = None
        self._known_runs: set[str] = set()
        self._hinted_runs: set[str] = set()
        self._full_scan_due: bool = True
        self._last_full_scan: float | None = None
        # Every hit is validated against live contribution.json stat identity,
        # so bounded LRU eviction needs no synchronized 300s expiry cliff.
        self._non_pending_cache = ProbeCache(max_entries=16384, ttl_seconds=float("inf"))
        self.last_scan_kind: str | None = None
        self.full_scans: int = 0
        self.known_scans: int = 0

    @property
    def full_scan_due(self) -> bool:
        return self._full_scan_due

    def hint_run(self, run: str) -> None:
        """Schedule a fresh disk check of run on the next tick."""
        if _safe_run_name(run):
            self._hinted_runs.add(run)
            self._known_runs.add(run)

    def hint_full_scan(self) -> None:
        """Schedule a full directory audit on the next tick."""
        self._full_scan_due = True

    def discover(
        self,
        *,
        state: dict | None = None,
        skip_unreadable: bool = False,
        now: float | None = None,
        force_full: bool = False,
        terminal_cache: ProbeCache | None = None,
        on_progress=None,
    ) -> list[dict]:
        clock = time.monotonic() if now is None else now
        do_full = (
            force_full
            or self._full_scan_due
            or self._last_full_scan is None
            or (clock - self._last_full_scan) >= self.backstop_seconds
        )
        stamp = None
        if do_full or self._last_directory_check is None or (
            clock - self._last_directory_check >= self.audit_seconds
        ):
            # Capture before scanning so an entry added during enumeration
            # remains visible as a change on the next directory check.
            stamp = _file_identity_or_none(self.private)
            do_full = do_full or stamp is None or stamp != self._directory_stamp
            if not do_full:
                self._last_directory_check = clock
        if do_full:
            candidates, known = scan_all_runs(
                self.private,
                skip_unreadable=skip_unreadable,
                terminal_cache=terminal_cache,
                non_pending_cache=self._non_pending_cache,
                on_progress=on_progress,
            )
            self._known_runs = known
            self._hinted_runs.clear()
            self._last_full_scan = time.monotonic() if now is None else now
            self._directory_stamp = stamp
            self._last_directory_check = clock
            self._full_scan_due = False
            self.last_scan_kind = "full"
            self.full_scans += 1
            return candidates

        active_runs = active_review_runs(state)
        target_runs = self._known_runs | self._hinted_runs | active_runs
        candidates, kept = pending_for_runs(
            self.private,
            target_runs,
            skip_unreadable=skip_unreadable,
            terminal_cache=terminal_cache,
            non_pending_cache=self._non_pending_cache,
        )
        self._known_runs = kept
        self._hinted_runs.difference_update(target_runs)
        self.last_scan_kind = "known"
        self.known_scans += 1
        return candidates
