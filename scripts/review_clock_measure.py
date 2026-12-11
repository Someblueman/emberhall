#!/usr/bin/env python3
"""Measure the last 30 assigned source-review requests from a journal state export.

Pass a JSON file containing Record.read_state() from a disposable copy, or pipe
the JSON on stdin. The snapshot's last event time is the measurement cutoff.
Requests enter the window at their first assignment; reassignments of the same
request keep that starting point. Reviews assigned without a request aren't part
of this request cohort. Builder wait runs through decision, expiry, closure,
or the snapshot time for requests still open.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path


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


def measure(state: dict, *, after_sequence: int = 0) -> dict:
    cutoff = state["at"]
    sequence = state["sequence"]
    if type(cutoff) not in (int, float) or not math.isfinite(cutoff):
        raise ValueError("journal state needs a finite last event time ('at')")
    if type(sequence) is not int or sequence < 1:
        raise ValueError("journal state needs a positive event sequence")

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
        attempts.sort(key=lambda run: run["started_sequence"])
    eligible = [(key, attempts) for key, attempts in assignments.items()
                if attempts[0]["started_sequence"] > after_sequence]
    eligible.sort(key=lambda item: item[1][0]["started_sequence"])

    window = []
    counts = Counter()
    decision_seconds = []
    wait_seconds = 0.0
    for key, attempts in eligible[-WINDOW_SIZE:]:
        assigned_at = attempts[0]["started_at"]
        outcome, end = request_end(requests[key], attempts, cutoff)
        elapsed = end - assigned_at
        wait_seconds += elapsed
        counts[outcome] += 1
        if outcome == "decided":
            decision_seconds.append(elapsed)
        window.append({
            "request": key,
            "assignment_sequences": [run["started_sequence"] for run in attempts],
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
        "window_size": WINDOW_SIZE,
        "window": window,
        "total": total,
        "decided": decided,
        "expired": counts["expired"],
        "closed_without_decision": counts["closed_without_decision"],
        "pending": counts["pending"],
        "share_without_decision": round((total - decided) / total, 4) if total else 0.0,
        "median_hours_to_decision": (round(statistics.median(decision_seconds) / 3600, 4)
                                     if decision_seconds else None),
        "builder_wait_hours": round(wait_seconds / 3600, 4),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?", help="JSON journal state file (default: stdin)")
    parser.add_argument("--after-sequence", type=int, default=0,
                        help="only include requests first assigned after this journal sequence")
    args = parser.parse_args(argv)
    if args.after_sequence < 0:
        parser.error("--after-sequence must be nonnegative")
    try:
        if args.input is None:
            state = json.load(sys.stdin)
        else:
            with args.input.open(encoding="utf-8") as handle:
                state = json.load(handle)
        result = measure(state, after_sequence=args.after_sequence)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot read journal state: {error}")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
