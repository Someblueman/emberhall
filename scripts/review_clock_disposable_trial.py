#!/usr/bin/env python3
"""Run the real review expiry sweep on a disposable copy of a state export."""

from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house import source_delivery
from house.model import apply_event
from house.review_clock_status import WINDOW_SIZE, check_exactly_one, measure


class DisposableRecord:
    """The sweeper can append reducer events to this copy, with no Git access."""

    def __init__(self, state: dict, now: float):
        self.state = deepcopy(state)
        self.now = now

    def read_state(self) -> dict:
        return self.state

    def append(self, op: str, actor: str, data: dict, request: str) -> dict:
        if request in self.state["receipts"]:
            return {"replayed": True}
        event = {"id": request, "op": op, "actor": actor, "data": data, "at": self.now}
        try:
            self.state = apply_event(self.state, event)
        except ValueError as error:
            # Abort the trial instead of reusing a projection after validation fails.
            raise RuntimeError(f"disposable event rejected: {error}") from error
        return {"replayed": False}


def describe(state: dict, observe_at: float, after_sequence: int) -> dict:
    observed = {**state, "at": observe_at}
    measured = measure(observed, after_sequence=after_sequence)
    measured.pop("window")
    audit = check_exactly_one(observed, after_sequence=after_sequence)
    counts = Counter(dict.fromkeys(
        ("overdue_unsettled", "decision_after_expiry", "double_decision", "double_end"), 0
    ))
    counts.update(item["kind"] for item in audit["violations"])
    return {
        "measures": measured,
        "settled_once": audit["settled_once"],
        "violation_counts": dict(counts),
    }


def trial(state: dict, *, sweep_at: float, observe_at: float, after_sequence: int = 0) -> dict:
    if not all(math.isfinite(at) for at in (state["at"], sweep_at, observe_at)):
        raise ValueError("journal, sweep, and observation times must be finite")
    if not state["at"] <= sweep_at <= observe_at:
        raise ValueError("times must be in order: journal snapshot, sweep, observation")
    if after_sequence < 0:
        raise ValueError("starting sequence must be nonnegative")

    before = describe(state, observe_at, after_sequence)
    record = DisposableRecord(state, sweep_at)
    # Replace only this module's clock, keeping all other clock users untouched.
    with TemporaryDirectory(prefix="review-clock-trial-") as directory:
        with patch.object(source_delivery, "time", SimpleNamespace(time=lambda: sweep_at)):
            recorded = source_delivery.sweep_expired_reviews(record, Path(directory))
            repeated = source_delivery.sweep_expired_reviews(record, Path(directory))
    after = describe(record.read_state(), observe_at, after_sequence)
    measures = after["measures"]
    passed = (
        measures["total"] == WINDOW_SIZE
        and after["settled_once"] == measures["decided"] + measures["expired"] == WINDOW_SIZE
        and not any(after["violation_counts"].values())
        and repeated == 0
    )
    return {
        "before": before,
        "after": after,
        "sweep_at": sweep_at,
        "observe_at": observe_at,
        "recorded_expiries": recorded,
        "repeat_recorded_expiries": repeated,
        "passed": passed,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="read-only Record.read_state() JSON export")
    parser.add_argument("--after-sequence", type=int, default=0)
    parser.add_argument("--sweep-at", type=float, required=True, help="simulated Unix time of the sweep")
    parser.add_argument("--observe-at", type=float, required=True, help="common Unix time for both measurements")
    args = parser.parse_args(argv)
    try:
        with args.input.open(encoding="utf-8") as handle:
            state = json.load(handle)
        result = trial(state, sweep_at=args.sweep_at, observe_at=args.observe_at,
                       after_sequence=args.after_sequence)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot run disposable trial: {error}")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
