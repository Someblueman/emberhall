"""Compare a frozen Review Clock baseline with a settled live cohort."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.review_clock_status import WINDOW_SIZE, measure


COUNTS = ("total", "decided", "expired", "closed_without_decision", "pending")
METRICS = ("share_without_decision", "median_hours_to_decision", "builder_wait_hours")


def _before_report(source: dict) -> dict:
    if "total" in source:
        return source
    if "event" not in source:
        return measure(source)

    # The first live baseline was retained as a finish result, before the
    # comparison command had a machine-readable measurement format.
    event = source["event"]
    data = event["data"]
    if event["op"] != "finish" or data["task"] != "review-clock-before-first-assignment":
        raise ValueError("the journal event is not the frozen Review Clock baseline finish")
    match = re.match(
        r"At journal cutoff (?P<cutoff>\d+), all (?P<total>\d+) source-review requests "
        r"have verified first assignments\. (?P<without>\d+) had no decision \([\d.]+%\), "
        r"the (?P<decided>\d+) terminal receipts had a median of (?P<median>[\d.]+) "
        r"hours from assignment, and total builder wait was (?P<wait>[\d.]+) hours\.",
        data["result"],
    )
    if not match:
        raise ValueError("the frozen baseline finish does not contain its original measurement")
    total, decided, without = (int(match[key]) for key in ("total", "decided", "without"))
    if total != WINDOW_SIZE or without + decided != total:
        raise ValueError("the frozen baseline counts do not describe a complete cohort")
    return {
        "as_of_sequence": int(match["cutoff"]),
        "total": total,
        "decided": decided,
        "share_without_decision": round(without / total, 4),
        "median_hours_to_decision": float(match["median"]),
        "builder_wait_hours": float(match["wait"]),
    }


def compare(before_state: dict, after_state: dict, *, after_sequence: int = 0) -> dict:
    """Apply the starting sequence only to the live measurement."""
    before = _before_report(before_state)
    after = (measure(after_state, after_sequence=after_sequence)
             if "total" not in after_state else after_state)
    if after["after_sequence"] != after_sequence:
        raise ValueError("the live report was measured with a different starting sequence")

    before = {key: before[key] for key in ("as_of_sequence",) + COUNTS + METRICS if key in before}
    after = {key: after[key] for key in COUNTS + METRICS}
    delta = {key: after[key] - before[key] for key in COUNTS if key in before}
    delta.update({
        key: round(after[key] - before[key], 4)
        if after[key] is not None and before[key] is not None else None
        for key in METRICS
    })
    settled = after["decided"] + after["expired"]
    return {
        "after_sequence": after_sequence,
        "window_size": WINDOW_SIZE,
        "before": before,
        "after": after,
        "delta": delta,
        "settled": settled,
        "gate_ready": after["total"] == settled == WINDOW_SIZE,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, help="frozen finish, measurement or journal state JSON")
    parser.add_argument("after", type=Path, help="live measurement or journal state JSON")
    parser.add_argument("--after-sequence", type=int, default=0,
                        help="include only live requests first assigned after this sequence")
    args = parser.parse_args(argv)
    if args.after_sequence < 0:
        parser.error("--after-sequence must be nonnegative")
    try:
        before = json.loads(args.before.read_text(encoding="utf-8"))
        after = json.loads(args.after.read_text(encoding="utf-8"))
        result = compare(before, after, after_sequence=args.after_sequence)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.error(f"cannot compare review cohorts: {error}")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
