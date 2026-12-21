"""Measure distinct source-review requests and their assignments on one journal state."""

from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict


WINDOW_SIZE = 30
LEGACY_RECEIPT = "The contribution has a terminal integration receipt."
LEGACY_HANDOFF = "Assigned resident completed its native stretch and recorded a sleep handoff."


def request_end(request: dict, attempts: list[dict], cutoff: float) -> tuple[str, float]:
    decisions = [run["review"]["decided_at"] for run in attempts
                 if "decided_at" in run.get("review", {})]
    if decisions:
        return "decided", min(decisions)
    if request["status"] == "expired":
        return "expired", request["expired_at"]
    if request["status"] == "resolved":
        reason = request.get("resolution")
        # The old supervisor required a terminal receipt for a direct source
        # review before resolving it via either of these two paths.
        if "review_run" in request and reason in (LEGACY_RECEIPT, LEGACY_HANDOFF):
            return "decided", request["resolved_at"]
        return "closed_without_decision", request["resolved_at"]
    # A reviewer who stopped may have a recorded expiry while the same request
    # returns to the queue. The builder still waits for that request.
    return "pending", cutoff


def assignment_outcome(attempt: dict, cutoff: float) -> str:
    review = attempt.get("review")
    if review is None:
        return "untracked"
    decided = "decided_at" in review
    expired = "expired_at" in review
    if (decided and expired) or decided != ("outcome" in review):
        return "invalid"
    if decided:
        return "decided"
    if expired:
        return "expired"
    deadline = review.get("deadline")
    if deadline is None:
        return "invalid"
    return "overdue" if deadline <= cutoff else "within_deadline"


def _check_bounds(after_sequence: int, until_sequence: int | None) -> None:
    if type(after_sequence) is not int or after_sequence < 0:
        raise ValueError("after_sequence must be a nonnegative integer")
    if until_sequence is not None and (type(until_sequence) is not int or until_sequence < 0):
        raise ValueError("until_sequence must be None or a nonnegative integer")


def _attempt_sequence(run: dict) -> int:
    return run.get("review", {}).get("claimed_sequence", run["started_sequence"])


def _cohort(state: dict, after_sequence: int, until_sequence: int | None = None):
    """Shared last-30 window selection for measure and check_exactly_one."""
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
    _check_bounds(after_sequence, until_sequence)
    eligible = [(key, attempts) for key, attempts in assignments.items()
                if _attempt_sequence(attempts[0]) > after_sequence
                and (until_sequence is None or _attempt_sequence(attempts[0]) <= until_sequence)]
    eligible.sort(key=lambda item: _attempt_sequence(item[1][0]))
    return requests, eligible[-WINDOW_SIZE:]


def measure(state: dict, *, after_sequence: int = 0, until_sequence: int | None = None) -> dict:
    cutoff = state["at"]
    sequence = state["sequence"]
    if type(cutoff) not in (int, float) or not math.isfinite(cutoff):
        raise ValueError("journal state needs a finite last event time ('at')")
    if type(sequence) is not int or sequence < 1:
        raise ValueError("journal state needs a positive event sequence")

    requests, window_pairs = _cohort(state, after_sequence, until_sequence)

    window = []
    counts = Counter()
    assignment_counts = Counter()
    pending_counts = Counter()
    decision_seconds = []
    wait_seconds = 0.0
    for key, attempts in window_pairs:
        assigned_at = attempts[0].get("review", {}).get("claimed_at", attempts[0]["started_at"])
        outcome, end = request_end(requests[key], attempts, cutoff)
        elapsed = end - assigned_at
        wait_seconds += elapsed
        counts[outcome] += 1
        attempt_outcomes = [assignment_outcome(attempt, cutoff) for attempt in attempts]
        assignment_counts.update(attempt_outcomes)
        if outcome == "pending":
            pending_counts[attempt_outcomes[-1]] += 1
        if outcome == "decided":
            decision_seconds.append(elapsed)
        window.append({
            "request": key,
            "assignment_sequences": [_attempt_sequence(run) for run in attempts],
            "first_assigned_at": assigned_at,
            "outcome": outcome,
            "wait_through_at": end,
        })

    total = len(window)
    decided = counts["decided"]
    return {
        "as_of_sequence": sequence,
        "as_of_at": cutoff,
        "after_sequence": after_sequence,
        "until_sequence": until_sequence,
        "window_size": WINDOW_SIZE,
        "window": window,
        "total": total,
        "decided": decided,
        "expired": counts["expired"],
        "closed_without_decision": counts["closed_without_decision"],
        "pending": counts["pending"],
        "assignment_outcomes": dict(assignment_counts),
        "pending_by_latest_assignment": dict(pending_counts),
        "share_without_decision": round((total - decided) / total, 4) if total else 0.0,
        "median_hours_to_decision": (round(statistics.median(decision_seconds) / 3600, 4)
                                     if decision_seconds else None),
        "builder_wait_hours": round(wait_seconds / 3600, 4),
    }


def _ends(request: dict, attempts: list[dict]) -> list[tuple[str, float]]:
    """Distinct terminal ends for one request: run decisions plus a terminal
    request state. A run decision paired with the request's own resolution is
    one end, so a resolved request carrying decisions adds no second end."""
    # Separate assignments can share a journal timestamp.
    decisions = sorted(run["review"]["decided_at"] for run in attempts
                       if "decided_at" in run.get("review", {}))
    ends = [("decided", at) for at in decisions]
    if request["status"] == "expired":
        ends.append(("expired", request["expired_at"]))
    elif request["status"] == "resolved" and not decisions:
        outcome, end = request_end(request, attempts, 0.0)
        ends.append((outcome, end))
    return ends


def check_exactly_one(state: dict, *, after_sequence: int = 0, until_sequence: int | None = None) -> dict:
    """Flag any request in the last-30 window that does not end exactly once.

    Pending requests with no ends are reported, not flagged, unless a known
    deadline has passed. Uses the same cohort selection as measure.
    """
    cutoff = state["at"]
    sequence = state["sequence"]
    if type(cutoff) not in (int, float) or not math.isfinite(cutoff):
        raise ValueError("journal state needs a finite last event time ('at')")
    if type(sequence) is not int or sequence < 1:
        raise ValueError("journal state needs a positive event sequence")

    requests, window_pairs = _cohort(state, after_sequence, until_sequence)

    violations = []
    settled_once = 0
    pending = 0
    for key, attempts in window_pairs:
        request = requests[key]
        ends = _ends(request, attempts)
        if len(ends) == 1:
            settled_once += 1
            continue
        if len(ends) == 0:
            pending += 1
            if "review_deadline" in request:
                has_deadline, deadline = True, request["review_deadline"]
            else:
                deadlines = [run["review"]["deadline"] for run in attempts
                             if "deadline" in run.get("review", {})]
                has_deadline = bool(deadlines)
                deadline = max(deadlines) if deadlines else None
            if has_deadline and deadline < cutoff:
                violations.append({
                    "request": key,
                    "kind": "overdue_unsettled",
                    "detail": f"deadline {deadline} past; no end at {cutoff}",
                })
            continue
        decided_at = [at for kind, at in ends if kind == "decided"]
        expired_at = [at for kind, at in ends if kind == "expired"]
        if expired_at and decided_at and max(decided_at) > min(expired_at):
            kind = "decision_after_expiry"
        elif len(decided_at) > 1:
            kind = "double_decision"
        else:
            kind = "double_end"
        violations.append({
            "request": key,
            "kind": kind,
            "detail": f"{len(ends)} ends: {[(k, t) for k, t in ends]}",
        })

    return {
        "as_of_sequence": sequence,
        "as_of_at": cutoff,
        "after_sequence": after_sequence,
        "until_sequence": until_sequence,
        "window_size": WINDOW_SIZE,
        "total": len(window_pairs),
        "settled_once": settled_once,
        "pending": pending,
        "ok": not violations,
        "violations": violations,
    }

