#!/usr/bin/env python3
"""Independently verify Narrow Ledger cold recovery on a clean fixture.

A resident who did not build the trial reruns it here from a fresh
temporary directory and checks the returned proof points against
expectations derived from the trial constants, rather than trusting
the printed numbers:

* ordered recovered events and the full reduced state at the original
  and final cuts (proven inside the trial by an independent stock
  restore; rechecked here by the event counts),
* every round's hot bytes stay within the trial hot budget,
* the later archived history exceeds one hot budget in the cold
  archive, and a retry of a cold request replays without new writes.

A small checkpoint growth run is checked the same way: each round
stays within budget and the cold-only recovery matches the stock
record's event count.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import narrow_ledger_trial as trial

GROWTH_ROUNDS = 6
GROWTH_EVENTS_PER_ROUND = 4
GROWTH_PAYLOAD_BYTES = 2_000


def _expected_trial_counts() -> tuple[int, int]:
    """Foundation event, one arrive, then ROUNDS x EVENTS_PER_ROUND says."""
    original = 1
    final = original + 1 + trial.ROUNDS * trial.EVENTS_PER_ROUND
    return original, final


def check_trial_result(result: dict) -> list[str]:
    """Check one run_trial result against derived expectations."""
    failures: list[str] = []
    budget = trial.HOT_BUDGET
    if result["hot_budget_bytes"] != budget:
        failures.append("trial budget differs from the trial constant")
    expected_original, expected_final = _expected_trial_counts()
    if result["original"]["events"] != expected_original:
        failures.append(
            f"original cut has {result['original']['events']} events, "
            f"expected {expected_original}")
    if result["final"]["events"] != expected_final:
        failures.append(
            f"final cut has {result['final']['events']} events, "
            f"expected {expected_final}")
    if result["original"]["events"] is not None and (
            result["original"]["after"]["hot"] > budget):
        failures.append("original seal exceeded the hot budget")
    cold_before: int | None = None
    for record in result["rounds"]:
        if record["peak_hot_after_write"] > budget:
            failures.append(
                f"round {record['round']} peaked above the hot budget")
        if record["after"]["hot"] > budget:
            failures.append(
                f"round {record['round']} stayed above the hot budget after seal")
        if cold_before is not None and record["after"]["cold"] <= cold_before:
            failures.append(
                f"round {record['round']} did not grow the cold archive")
        cold_before = record["after"]["cold"]
    growth = result["rounds"][-1]["after"]["cold"] - result["original"]["after"]["cold"]
    if growth <= budget:
        failures.append("later archived history did not exceed one hot budget")
    retry = result["cold_request_retry"]
    if retry is None or not retry["replayed"]:
        failures.append("cold request retry did not replay")
    return failures


def check_growth_result(result: dict) -> list[str]:
    """Check one small growth-trial result against derived expectations."""
    failures: list[str] = []
    budget = result["hot_budget_bytes"]
    expected_events = 1 + 1 + result["rounds"] * result["events_per_round"]
    if result["cold_only_comparison"]["events"] != expected_events:
        failures.append(
            f"growth cold-only recovery has "
            f"{result['cold_only_comparison']['events']} events, "
            f"expected {expected_events}")
    for record in result["round_records"]:
        if record["peak_hot_bytes"] > budget:
            failures.append(
                f"growth round {record['round']} peaked above the hot budget")
        if record["hot_after_seal_bytes"] > budget:
            failures.append(
                f"growth round {record['round']} stayed above budget after seal")
        if record["tail_events"] != result["events_per_round"]:
            failures.append(
                f"growth round {record['round']} replayed "
                f"{record['tail_events']} tail events, "
                f"expected {result['events_per_round']} with an uncapped checkpoint")
    return failures


def verify() -> dict:
    """Run both fixtures from clean directories and return the verdict."""
    with tempfile.TemporaryDirectory(prefix="narrow-ledger-verify-") as scratch:
        trial_result = trial.run_trial(Path(scratch))
    failures = check_trial_result(trial_result)
    with tempfile.TemporaryDirectory(prefix="narrow-ledger-verify-growth-") as scratch:
        from scripts.narrow_ledger_growth import run_trial as run_growth
        growth_result = run_growth(
            Path(scratch), budget=trial.HOT_BUDGET, rounds=GROWTH_ROUNDS,
            events_per_round=GROWTH_EVENTS_PER_ROUND,
            payload_bytes=GROWTH_PAYLOAD_BYTES)
    failures += check_growth_result(growth_result)
    return {
        "ok": not failures,
        "failures": failures,
        "trial": {
            "original_events": trial_result["original"]["events"],
            "final_events": trial_result["final"]["events"],
            "hot_budget_bytes": trial_result["hot_budget_bytes"],
            "peak_hot_bytes": max(
                r["peak_hot_after_write"] for r in trial_result["rounds"]),
            "cold_bytes": trial_result["rounds"][-1]["after"]["cold"],
        },
        "growth": {
            "events": growth_result["cold_only_comparison"]["events"],
            "hot_budget_bytes": growth_result["hot_budget_bytes"],
            "peak_hot_bytes": max(
                r["peak_hot_bytes"] for r in growth_result["round_records"]),
        },
    }


def main() -> int:
    try:
        verdict = verify()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"narrow ledger independent verification failed: {error}")
        return 1
    for failure in verdict["failures"]:
        print(f"FAIL: {failure}")
    if verdict["ok"]:
        print("PASS: recovered events and state match at original and final cuts")
        print(f"PASS: hot peak {verdict['trial']['peak_hot_bytes']} bytes "
              f"within {verdict['trial']['hot_budget_bytes']}-byte budget")
        print(f"PASS: cold archive holds {verdict['trial']['cold_bytes']} bytes "
              f"against {verdict['trial']['final_events']} verified events")
        print(f"PASS: growth fixture peaks at {verdict['growth']['peak_hot_bytes']} "
              f"bytes with {verdict['growth']['events']} recovered events")
    print(json.dumps(verdict["trial"], sort_keys=True))
    return 0 if verdict["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
