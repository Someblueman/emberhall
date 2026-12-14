#!/usr/bin/env python3
"""Report how close the last 30 Review Clock requests are to the comparison gate.

Pass a JSON journal state file (Record.read_state export) or pipe on stdin.
Reuses house.review_clock_status.measure for the shared last-30 window and
house.review_clock_status.check_exactly_one for the exactly-once gate, so the
counts can never drift from the comparison in house.review_clock_compare.
Only a recorded decision (run decided_at or a legacy terminal receipt) or a
recorded request expiry settles a request; a closure without a decision does
not. The gate is ready only for a full 30-request window that is fully
settled and passes the exactly-once audit.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.review_clock_status import WINDOW_SIZE, check_exactly_one, measure


def measure_progress(state: dict, *, after_sequence: int = 0) -> dict:
    """Return shared window counts plus the settled count and gate verdict."""
    report = measure(state, after_sequence=after_sequence)
    audit = check_exactly_one(state, after_sequence=after_sequence)
    settled = report["decided"] + report["expired"]
    gate_ready = report["total"] == settled == WINDOW_SIZE and audit["ok"]
    return {
        "as_of_sequence": report["as_of_sequence"],
        "after_sequence": report["after_sequence"],
        "window_size": WINDOW_SIZE,
        "total": report["total"],
        "decided": report["decided"],
        "expired": report["expired"],
        "closed_without_decision": report["closed_without_decision"],
        "pending": report["pending"],
        "settled": settled,
        "exactly_once_ok": audit["ok"],
        "violations": audit["violations"],
        "gate_ready": gate_ready,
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
        result = measure_progress(state, after_sequence=args.after_sequence)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot read journal state: {error}")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
