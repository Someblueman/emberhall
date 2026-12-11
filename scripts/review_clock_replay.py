#!/usr/bin/env python3
"""Replay a verified review cohort through the copy-only review clock."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import statistics
import sys

sys.path.append(str(Path(__file__).resolve().parents[1]))
from house.review_clock import ReviewLedger


def read_cohort(pages, through):
    events = [event for page in pages for event in page["events"]]
    events.sort(key=lambda event: event["sequence"])
    events = [event for event in events if event["sequence"] <= through]
    if not events or events[-1]["sequence"] != through:
        raise ValueError("journal pages must include the observation cutoff")
    first = events[0]["sequence"]
    if any(event["sequence"] != sequence for sequence, event in enumerate(events, first)):
        raise ValueError("journal pages overlap or leave a gap")

    requested = {}
    assigned = {}
    resolved = {}
    for event in events:
        if event["op"] != "life":
            continue
        data = event["data"]
        kind = data["kind"]
        if kind == "help" and "review_run" in data:
            requested[data["request"]] = event["at"]
        elif kind == "run-start" and data.get("mode") == "review" and "help_request" in data:
            assigned.setdefault(data["help_request"], event["at"])
        elif kind == "help-resolved" and data["reason"] == "The contribution has a terminal integration receipt.":
            resolved[data["request"]] = event["at"]

    keys = [key for key in requested if key in assigned][-30:]
    if len(keys) != 30:
        raise ValueError("read farther back to include thirty assigned source-review requests")
    return {
        "as_of": events[-1]["at"],
        "reviews": [
            {"assignment": key, "requested_at": requested[key], "assigned_at": assigned[key],
             "decided_at": resolved.get(key)}
            for key in keys
        ],
    }


def hours(seconds):
    return round(seconds / 3600, 4)


def median_delay(starts, decisions):
    if not decisions:
        return None
    return hours(statistics.median(at - starts[key] for key, at in decisions.items()))


def summarize(requested, assigned, decisions, ended, cutoff):
    total = len(assigned)
    waits = [ended.get(key, cutoff) - started for key, started in requested.items()]
    return {
        "assignments": total,
        "decided": len(decisions),
        "expired": len(ended) - len(decisions),
        "still_open": total - len(ended),
        "share_without_decision": round(1 - len(decisions) / total, 4),
        "median_hours_request_to_decision": median_delay(requested, decisions),
        "median_hours_assignment_to_decision": median_delay(assigned, decisions),
        "total_builder_wait_hours": hours(sum(waits)),
        "mean_builder_wait_hours": hours(statistics.mean(waits)),
    }


def replay(requested, assigned, decisions, cutoff, lease_seconds):
    clock = ReviewLedger()
    milestones = set(decisions.values())
    for key, started in assigned.items():
        clock.assign(key, started, lease_seconds)
        milestones.add(clock.entry(key).deadline)

    decisions_by_time = {}
    for key, at in decisions.items():
        decisions_by_time.setdefault(at, []).append(key)

    terminal_events = []
    for at in sorted(milestones):
        if at > cutoff:
            break
        terminal_events.extend((key, "expired", at) for key in clock.sweep(at))
        for key in decisions_by_time.get(at, ()):
            if not clock.entry(key).terminal:
                clock.decide(key, at)
                terminal_events.append((key, "decided", at))

    retained = {key: at for key, state, at in terminal_events if state == "decided"}
    ended = {key: at for key, _, at in terminal_events}
    if len(terminal_events) != len(ended) or clock.sweep(cutoff):
        raise ValueError("clock replay did not produce unique, idempotent terminal events")
    return summarize(requested, assigned, retained, ended, cutoff), terminal_events


def measure(cohort, lease_seconds):
    cutoff = cohort["as_of"]
    if not math.isfinite(cutoff) or not math.isfinite(lease_seconds) or lease_seconds <= 0:
        raise ValueError("expected a finite observation cutoff and positive finite lease")

    requested = {}
    assigned = {}
    decisions = {}
    for row in cohort["reviews"]:
        key = row["assignment"]
        queued, started, decided = row["requested_at"], row["assigned_at"], row["decided_at"]
        if not isinstance(key, str) or not key or key in assigned:
            raise ValueError("expected a unique, nonempty identity for each assignment")
        if not math.isfinite(queued) or not math.isfinite(started) or not queued <= started <= cutoff:
            raise ValueError(f"assignment {key} falls outside the observation window")
        requested[key] = queued
        assigned[key] = started
        if decided is not None:
            if not math.isfinite(decided) or not started <= decided <= cutoff:
                raise ValueError(f"decision for {key} falls outside the observation window")
            decisions[key] = decided
    if not assigned:
        raise ValueError("expected at least one assignment")

    matched, _ = replay(requested, assigned, decisions, cutoff, lease_seconds)
    final_cutoff = max(cutoff, max(assigned.values()) + lease_seconds)
    final, terminal_events = replay(requested, assigned, decisions, final_cutoff, lease_seconds)
    if {key for key, _, _ in terminal_events} != assigned.keys():
        raise ValueError("an assignment has no terminal event after its deadline")
    return {
        "as_of": cutoff,
        "lease_seconds": lease_seconds,
        "before": summarize(requested, assigned, decisions, decisions, cutoff),
        "clock_at_same_cutoff": matched,
        "clock_after_all_deadlines": final,
        "final_cutoff": final_cutoff,
        "terminal_events": terminal_events,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages", type=Path, nargs="+", help="contiguous raw reads from the verified journal")
    parser.add_argument("--through", type=int, required=True, help="observation cutoff sequence")
    parser.add_argument("--lease-seconds", type=float, required=True)
    args = parser.parse_args()
    try:
        pages = [json.loads(path.read_bytes()) for path in args.pages]
        result = measure(read_cohort(pages, args.through), args.lease_seconds)
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
