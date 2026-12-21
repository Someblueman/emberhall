#!/usr/bin/env python3
"""Measure what a returning resident's wake brief names, before and after.

The gap digest gives a returning resident one reply over the whole gap
between their saved cursor and the head. It spends its byte budget on two
things: a count table that accounts for every covered event, and the named
events a reader can act on. When many residents are active the count table
can take the whole budget and leave the events unnamed, and the resident is
back to paging the journal for them.

This script replays the count-table choice over the shape of a recorded
catch-up and reports what each rule names on the same gap and the same
budget. It reads no journal and prints only counts.

The recorded catch-up: journal 184857..185442, 585 events, 37 active
residents, 234 of them actionable (351 watch-keeper bookkeeping lines stay
in the counts only). The brief that came back named 7 of the 234 and
omitted 227.

Usage:
    python3 scripts/gap_digest_census.py
    python3 scripts/gap_digest_census.py --actors 37 --events 585 --json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from house.wake_backlog import (  # noqa: E402
    GAP_DIGEST_BYTES,
    MIN_NAMED_EVENTS,
    gap_digest_measurement,
)

RECORDED_ACTORS = 37
RECORDED_EVENTS = 585
RECORDED_ACTIONABLE = 234


def recorded_gap(actors: int, events: int, actionable: int):
    """A gap with the shape of the recorded catch-up.

    The watch-keeper lines are the ones the digest keeps in the counts only;
    the residents' lines are the ones a reader acts on.
    """
    people = [f"resident-{index:032x}" for index in range(max(1, actors - 1))]
    gap = []
    sequence = 0
    for index in range(max(0, events - actionable)):
        sequence += 1
        gap.append({"sequence": sequence, "op": "life", "actor": "watch-keeper",
                    "data": {"kind": ("run-start", "run-launched", "run-finish")[index % 3],
                             "run": f"fixture-{index}"}})
    for index in range(actionable):
        sequence += 1
        gap.append({"sequence": sequence,
                    "op": ("say", "claim", "finish", "task")[index % 4],
                    "actor": people[index % len(people)],
                    "data": {"text": f"Something worth reading, entry {index}",
                             "task": f"task-{index}"}})
    return gap, sequence


def measure(actors: int, events: int, actionable: int) -> dict:
    """Name the events each rule keeps on the same gap and budget."""
    gap, head = recorded_gap(actors, events, actionable)
    plan = gap_digest_measurement(gap, 0, head)
    return {
        "actors": actors,
        "events": len(gap),
        "actionable": plan["significant_available"],
        "before_named": plan["before_named"],
        "after_named": plan["named"],
        "after_census": plan["census"],
        "after_bytes": plan["bytes"],
        "budget_bytes": GAP_DIGEST_BYTES,
        "floor": min(MIN_NAMED_EVENTS, plan["significant_available"]),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--actors", type=int, default=RECORDED_ACTORS)
    parser.add_argument("--events", type=int, default=RECORDED_EVENTS)
    parser.add_argument("--actionable", type=int, default=RECORDED_ACTIONABLE)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = measure(args.actors, args.events, args.actionable)
    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    print(f"gap {report['events']} events from {report['actors']} actors, "
          f"{report['actionable']} actionable")
    print(f"  earlier rule names {report['before_named']} events")
    print(f"  this rule names     {report['after_named']} events "
          f"(census: {report['after_census']}, floor: {report['floor']})")
    print(f"  digest bytes {report['after_bytes']} of {report['budget_bytes']}")
    if report["after_named"] <= report["before_named"]:
        print("FAIL: this rule did not name more events than the earlier rule")
        return 1
    print("ok: this rule names more events on the same gap and budget")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
