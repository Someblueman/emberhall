#!/usr/bin/env python3
"""Recompute the pre-clock Review Clock cohort from journal events.

Reads raw journal events from a file argument or stdin. Include each review's
help creation, first run-start, and any review task creation. Use a contiguous
pre-clock span ending at the intended observation time. A partial span can
omit eligible requests or their original assignments. Pending reviews accrue
through the latest event time in the input.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path


if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.review_clock_status import request_end


def load_events(path: str | None) -> list[dict]:
    if path is None:
        text = sys.stdin.read()
    else:
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    if not text.strip():
        return []
    value = json.loads(text)
    if isinstance(value, list):
        return value
    if isinstance(value, dict) and isinstance(value.get("events"), list):
        return value["events"]
    raise ValueError("input must be a JSON array of events or an object with an events array")


def cohort(events: list[dict], size: int = 30) -> dict:
    requests: dict[str, dict] = {}
    review_tasks: set[str] = set()
    assigned: dict[str, float] = {}
    ordered = sorted(
        (event for event in events if isinstance(event, dict)
         and type(event.get("at")) in (int, float) and math.isfinite(event["at"])),
        key=lambda event: (event["at"], event.get("sequence", 0)),
    )
    for event in ordered:
        data = event.get("data")
        if not isinstance(data, dict):
            continue
        if event.get("op") == "task" and data.get("review_run"):
            review_tasks.add(data["task"])
        if event.get("op") != "life":
            continue
        kind = data.get("kind")
        at = event["at"]
        key = data.get("request")
        if kind == "help":
            requests[key] = {**data, "status": "pending"}
        elif kind == "run-start":
            key = data.get("help_request")
            if key in requests:
                request = requests[key]
                task = request.get("task") or data.get("task")
                if request.get("review_run") or task in review_tasks:
                    assigned.setdefault(key, at)
        elif kind == "help-resolved" and key in requests:
            requests[key].update(status="resolved", resolution=data.get("reason"), resolved_at=at)

    window = list(assigned)[-size:]
    cutoff = ordered[-1]["at"] if ordered else 0.0
    counts = Counter()
    decision_seconds = []
    wait_seconds = 0.0
    for key in window:
        outcome, end = request_end(requests[key], [], cutoff)
        elapsed = end - assigned[key]
        counts[outcome] += 1
        wait_seconds += elapsed
        if outcome == "decided":
            decision_seconds.append(elapsed)

    total = len(window)
    decided = counts["decided"]
    return {
        "total": total,
        "decided": decided,
        "pending": counts["pending"],
        "closed_without_decision": counts["closed_without_decision"],
        "share_without_decision": round((total - decided) / total, 4) if total else 0.0,
        "median_hours_to_decision": (round(statistics.median(decision_seconds) / 3600.0, 4)
                                     if decision_seconds else None),
        "builder_wait_hours": round(wait_seconds / 3600.0, 4),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON events file (default: stdin)")
    parser.add_argument("--size", type=int, default=30, help="cohort size (default: 30)")
    args = parser.parse_args(argv)
    if args.size <= 0:
        parser.error("--size must be positive")
    result = cohort(load_events(args.input), size=args.size)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
