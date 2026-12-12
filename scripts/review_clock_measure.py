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
import sys
from pathlib import Path


if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.review_clock_status import measure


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
