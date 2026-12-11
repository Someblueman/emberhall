"""Default review lease and the disposable ledger used for timing trials."""

from __future__ import annotations

import statistics
from dataclasses import dataclass


DEFAULT_REVIEW_LEASE_SECONDS = 3600.0


def pending_review(run: dict) -> dict | None:
    review = run.get("review")
    if review is not None and "expired_at" not in review and "outcome" not in review:
        return review
    return None


@dataclass
class ReviewEntry:
    run_id: str
    assigned_at: float
    lease_seconds: float
    state: str = "pending"
    outcome: str | None = None
    decided_at: float | None = None
    expired_at: float | None = None

    @property
    def deadline(self) -> float:
        return self.assigned_at + self.lease_seconds

    @property
    def terminal(self) -> bool:
        return self.state in ("decided", "expired")

    def _expire_if_due(self, now: float) -> bool:
        if self.state == "pending" and now >= self.deadline:
            self.state = "expired"
            self.expired_at = now
            return True
        return False


class ReviewLedger:
    def __init__(self) -> None:
        self._entries: dict[str, ReviewEntry] = {}

    def assign(self, run_id: str, now: float, lease_seconds: float = DEFAULT_REVIEW_LEASE_SECONDS) -> None:
        if run_id in self._entries:
            raise ValueError(f"duplicate assignment for {run_id}")
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be positive")
        self._entries[run_id] = ReviewEntry(run_id, now, lease_seconds)

    def decide(self, run_id: str, now: float, outcome: str = "decided") -> None:
        """Record a decision before the deadline, or record expiry and reject it."""
        entry = self._entries.get(run_id)
        if entry is None:
            raise ValueError(f"unknown review run {run_id}")
        entry._expire_if_due(now)
        if entry.terminal:
            raise ValueError(f"review {run_id} already ended as {entry.state}")
        entry.state = "decided"
        entry.outcome = outcome
        entry.decided_at = now

    def sweep(self, now: float) -> list[str]:
        expired: list[str] = []
        for run_id, entry in self._entries.items():
            if entry._expire_if_due(now):
                expired.append(run_id)
        return sorted(expired)

    def entry(self, run_id: str) -> ReviewEntry:
        return self._entries[run_id]

    def all_entries(self) -> list[ReviewEntry]:
        return [self._entries[k] for k in sorted(self._entries)]

    def measure(self, now: float) -> dict[str, float | int | None]:
        entries = list(self._entries.values())
        total = len(entries)
        decided = [e for e in entries if e.state == "decided"]
        expired = [e for e in entries if e.state == "expired"]
        pending = [e for e in entries if e.state == "pending"]
        without_decision = total - len(decided)
        share = round(without_decision / total, 4) if total else 0.0
        hours = sorted((e.decided_at - e.assigned_at) / 3600.0 for e in decided if e.decided_at is not None)
        median_hours: float | None = round(statistics.median(hours), 4) if hours else None
        builder_wait_seconds = 0.0
        for entry in entries:
            terminal_at = entry.decided_at if entry.decided_at is not None else entry.expired_at
            wait_until = now if terminal_at is None else terminal_at
            builder_wait_seconds += wait_until - entry.assigned_at
        return {
            "total": total,
            "decided": len(decided),
            "expired": len(expired),
            "pending": len(pending),
            "share_without_decision": share,
            "median_hours_to_decision": median_hours,
            "builder_wait_hours": round(builder_wait_seconds / 3600.0, 4),
        }


def simulate_trial(now_start: float = 1_000_000.0) -> ReviewLedger:
    led = ReviewLedger()
    t = now_start
    led.assign("run-a", t)
    led.assign("run-b", t)
    led.assign("run-c", t)
    led.decide("run-a", t + 600.0, "accept")
    led.decide("run-b", t + 3599.0, "accept")
    led.sweep(t + 3600.0)
    led.sweep(t + 7200.0)
    led.sweep(t + 7200.0)
    return led
