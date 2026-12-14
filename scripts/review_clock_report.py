#!/usr/bin/env python3
"""Combine the 30-review clock measures, exactly-once audit and attempt ends.

Pass a JSON journal state file or pipe JSON on stdin. The report repeats the
measure fields (total, decided, expired, pending, share_without_decision,
median_hours_to_decision, builder_wait_hours) and adds exactly_once and
attempts sections. The attempts section counts lease ends on each assigned
run (decided, expired, overdue, pending, double_end) over the same cohort,
so a stopped or reassigned review shows its expired lease even while the
request-level measure still counts the request as pending. Older versions
without an audit function mark the section unavailable. If an audit runs
and fails, the report fails with it.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house import review_clock_attempts, review_clock_status


def _attempts(state: dict, after_sequence: int) -> dict:
    check = getattr(review_clock_attempts, "attempt_ends", None)
    if check is not None:
        return {"available": True, **check(state, after_sequence=after_sequence)}

    return {
        "available": False,
        "total": 0,
        "attempts": 0,
        "decided": 0,
        "expired": 0,
        "double_end": 0,
        "overdue": 0,
        "pending": 0,
        "settled_attempts": 0,
    }


def _exactly_once(state: dict, after_sequence: int) -> dict:
    check = getattr(review_clock_status, "check_exactly_one", None)
    if check is not None:
        return check(state, after_sequence=after_sequence)

    return {
        "available": False,
        "violations": [],
        "double_decision": 0,
        "decision_after_expiry": 0,
        "overdue_unsettled": 0,
    }


def build_report(state: dict, *, after_sequence: int = 0) -> dict:
    base = review_clock_status.measure(state, after_sequence=after_sequence)
    report = dict(base)
    report["exactly_once"] = _exactly_once(state, after_sequence)
    report["attempts"] = _attempts(state, after_sequence)
    return report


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
        result = build_report(state, after_sequence=args.after_sequence)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot build review report: {error}")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
