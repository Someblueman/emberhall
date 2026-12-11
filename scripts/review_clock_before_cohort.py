#!/usr/bin/env python3
"""Recompute the pre-clock Review Clock cohort from journal events.

Reads a JSON array of journal events (each with ``at``, ``op`` and ``data``)
from a file argument, or from stdin when no argument is given, and prints one
JSON object with the same measures ``house.review_clock.ReviewLedger.measure``
reports: the last N distinct review requests by first assignment, each counted
once, with any later ``help-resolved`` for the same request recording the
outcome. Pending reviews accrue through the latest event time in the input.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys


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
    assigned: dict[str, float] = {}
    resolved_at: dict[str, float] = {}
    request_to_run: dict[str, str] = {}
    horizon: float | None = None
    ordered = sorted(
        (raw for raw in events if isinstance(raw, dict) and isinstance(raw.get("at"), (int, float))),
        key=lambda raw: raw["at"],
    )
    for raw in ordered:
        if not isinstance(raw, dict):
            continue
        at = raw.get("at")
        if not isinstance(at, (int, float)):
            continue
        horizon = at if horizon is None else max(horizon, at)
        if raw.get("op") != "life":
            continue
        data = raw.get("data")
        if not isinstance(data, dict):
            continue
        kind = data.get("kind")
        request = data.get("request")
        if not isinstance(request, str) or not request:
            continue
        run = data.get("review_run")
        if not isinstance(run, str) or not run:
            run = request_to_run.get(request)
            if not isinstance(run, str) or not run:
                continue
        if kind == "help":
            request_to_run[request] = run
            if run not in assigned or at < assigned[run]:
                assigned[run] = at
        elif kind == "help-resolved":
            if run not in resolved_at or at < resolved_at[run]:
                resolved_at[run] = at
    runs = sorted(assigned, key=lambda run: assigned[run], reverse=True)[:size]
    total = len(runs)
    decided = [run for run in runs if run in resolved_at]
    pending = total - len(decided)
    share = round(pending / total, 4) if total else 0.0
    hours = sorted(
        (resolved_at[run] - assigned[run]) / 3600.0 for run in decided
    )
    median_hours = round(statistics.median(hours), 4) if hours else None
    now = horizon if horizon is not None else 0.0
    wait_seconds = 0.0
    for run in runs:
        end = resolved_at[run] if run in resolved_at else now
        wait_seconds += end - assigned[run]
    return {
        "total": total,
        "decided": len(decided),
        "pending": pending,
        "share_without_decision": share,
        "median_hours_to_decision": median_hours,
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
