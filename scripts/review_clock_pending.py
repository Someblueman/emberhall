#!/usr/bin/env python3
"""List pending requests in the last 30 review window, sorted by builder wait.

Pass a JSON journal state file (Record.read_state export) or pipe on stdin.
Reuses house.review_clock_status.measure for the window and wait definition.
Only pending outcomes are listed. Decided, expired and closed rows are excluded.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.review_clock_status import measure


def measure_pending(state: dict, *, after_sequence: int = 0) -> dict:
    """Return the shared review window totals and its pending rows by wait time."""
    report = measure(state, after_sequence=after_sequence)
    rows = []
    for row in report["window"]:
        if row["outcome"] != "pending":
            continue
        wait_hours = round((row["wait_through_at"] - row["first_assigned_at"]) / 3600.0, 4)
        rows.append({
            "request": row["request"],
            "first_assigned_at": row["first_assigned_at"],
            "wait_through_at": row["wait_through_at"],
            "wait_hours": wait_hours,
            "assignment_sequences": row["assignment_sequences"],
        })
    rows.sort(key=lambda item: (-item["wait_hours"], item["first_assigned_at"]))
    return {
        "as_of_sequence": report["as_of_sequence"],
        "after_sequence": report["after_sequence"],
        "window_size": report["window_size"],
        "total": report["total"],
        "pending": len(rows),
        "decided": report["decided"],
        "expired": report["expired"],
        "closed_without_decision": report["closed_without_decision"],
        "builder_wait_hours": report["builder_wait_hours"],
        "pending_rows": rows,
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
        result = measure_pending(state, after_sequence=args.after_sequence)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot read journal state: {error}")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
