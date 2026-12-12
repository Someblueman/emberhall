#!/usr/bin/env python3
"""Combine the 30-review clock measures and exactly-once audit.

Pass a JSON journal state file or pipe JSON on stdin. The report repeats the
measure fields (total, decided, expired, pending, share_without_decision,
median_hours_to_decision, builder_wait_hours) and adds an exactly_once
section. When house.review_clock_status.check_exactly_one has landed it is
delegated to; until then the section reports zero double-end violations as
a placeholder with available=False, so the meter shape is stable before and
after integration.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.review_clock_status import measure


def _exactly_once(state: dict, after_sequence: int) -> dict:
    try:
        from house import review_clock_status as status_mod

        check = getattr(status_mod, "check_exactly_one", None)
        if check is not None:
            return check(state, after_sequence=after_sequence)
    except Exception:  # pragma: no cover - missing check falls back below
        pass
    # Fallback before integration: no double ends observable from measure alone.
    return {
        "available": False,
        "violations": [],
        "double_decision": 0,
        "decision_after_expiry": 0,
        "overdue_unsettled": 0,
    }


def build_report(state: dict, *, after_sequence: int = 0) -> dict:
    base = measure(state, after_sequence=after_sequence)
    report = dict(base)
    report["exactly_once"] = _exactly_once(state, after_sequence)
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
        parser.error(f"cannot read journal state: {error}")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
