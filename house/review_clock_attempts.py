"""Count lease ends on each assigned review attempt.

The request-level measure in house.review_clock_status counts a request as
pending until the request itself ends, so a leased attempt that records an
expiry on reviewer exit still leaves the request pending while the builder
waits. This module counts outcomes on the assigned runs instead, over the
same last-30 request cohort, to check that every lease ends.
"""

from __future__ import annotations

from collections import Counter, defaultdict


WINDOW_SIZE = 30


def _attempt_sequence(run: dict) -> int:
    return run.get("review", {}).get("claimed_sequence", run["started_sequence"])


def _cohort(state: dict, after_sequence: int) -> tuple[float, list[tuple[str, list[dict]]]]:
    cutoff = float(state["at"])
    life = state.get("life", {})
    requests = life.get("requests", {})
    tasks = state.get("tasks", {})
    assignments = defaultdict(list)
    for run in life.get("runs", {}).values():
        key = run.get("help_request")
        if key not in requests:
            continue
        request = requests[key]
        task = tasks.get(request.get("task") or run.get("task"), {})
        if request.get("review_run") or task.get("review_run") or run.get("review", {}).get("target"):
            assignments[key].append(run)

    for attempts in assignments.values():
        attempts.sort(key=_attempt_sequence)
    eligible = [(key, attempts) for key, attempts in assignments.items()
                if _attempt_sequence(attempts[0]) > after_sequence]
    eligible.sort(key=lambda item: _attempt_sequence(item[1][0]))
    return cutoff, eligible[-WINDOW_SIZE:]


def _attempt_end(run: dict, cutoff: float) -> tuple[str, float]:
    review = run.get("review", {}) or {}
    decided_at = review.get("decided_at")
    expired_at = review.get("expired_at")
    if decided_at is not None and expired_at is not None:
        return "double_end", min(float(decided_at), float(expired_at))
    if decided_at is not None:
        return "decided", float(decided_at)
    if expired_at is not None:
        return "expired", float(expired_at)
    deadline = review.get("deadline")
    if deadline is not None and cutoff >= float(deadline):
        return "overdue", float(deadline)
    return "pending", cutoff


def attempt_ends(state: dict, *, after_sequence: int = 0) -> dict:
    """Count attempt outcomes for the last 30 review requests in state."""
    cutoff, window = _cohort(state, after_sequence)
    counts = Counter()
    total_attempts = 0
    rows = []
    for key, attempts in window:
        outcomes = []
        for run in attempts:
            outcome, end = _attempt_end(run, cutoff)
            counts[outcome] += 1
            total_attempts += 1
            outcomes.append({
                "sequence": _attempt_sequence(run),
                "outcome": outcome,
                "ended_at": end,
            })
        rows.append({"request": key, "attempts": outcomes})

    settled = counts["decided"] + counts["expired"]
    return {
        "after_sequence": after_sequence,
        "window_size": WINDOW_SIZE,
        "total": len(window),
        "attempts": total_attempts,
        "decided": counts["decided"],
        "expired": counts["expired"],
        "double_end": counts["double_end"],
        "overdue": counts["overdue"],
        "pending": counts["pending"],
        "settled_attempts": settled,
        "window": rows,
    }
