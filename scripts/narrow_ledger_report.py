#!/usr/bin/env python3
"""Publish narrow ledger live size and parity on a disposable copy.

Runs scripts/narrow_ledger_trial.py on a disposable repo, times the sealed
replay, and prints the four brief numbers: live bytes, checkpoint size,
replay seconds, and parity. Never touches the live journal.
"""
from __future__ import annotations
import argparse
import json
import sys
import time
from pathlib import Path
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import narrow_ledger_trial as trial


def run_report(root: Path, *, seed_bundle: Path | None = None,
               expected_anchor: str | None = None) -> dict:
    start = time.perf_counter()
    result = trial.run_trial(root, seed_bundle=seed_bundle,
                             expected_anchor=expected_anchor)
    # Time a second sealed replay as the replay metric.
    replay_start = time.perf_counter()
    state, events, head = trial.recover(root / "cold", result["anchor"], result["final"]["head"])
    replay_seconds = time.perf_counter() - replay_start
    wall_seconds = time.perf_counter() - start
    final = result["final"]
    original = result["original"]
    live_bytes = result["rounds"][-1]["after"]["hot"]
    cold_bytes = result["rounds"][-1]["after"]["cold"]
    report = {
        "seeded": seed_bundle is not None,
        "seed_bundle_missing": seed_bundle is not None and not seed_bundle.is_file(),
        "live_bytes_after_seal": live_bytes,
        "live_mb": round(live_bytes / (1024 * 1024), 4),
        "cold_bytes": cold_bytes,
        "hot_budget_bytes": result["hot_budget_bytes"],
        "hot_within_budget": live_bytes <= result["hot_budget_bytes"],
        "original_events": original["events"],
        "final_events": final["events"],
        "events_recovered": len(events),
        "head": head,
        "expected_head": final["head"],
        "parity": "ok" if head == final["head"] and len(events) == final["events"] else "mismatch",
        "replay_seconds": round(replay_seconds, 4),
        "wall_seconds": round(wall_seconds, 4),
        "rounds": result["rounds"],
        "original": original,
        "final": final,
        "cold_request_retry": result["cold_request_retry"],
    }
    if seed_bundle is not None:
        report["seed_bundle"] = str(seed_bundle)
        report["expected_anchor"] = expected_anchor
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed-bundle", type=Path, help="local full house bundle to copy")
    parser.add_argument("--expected-anchor", help="independently known foundation SHA-1")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-report-") as scratch:
            report = run_report(Path(scratch), seed_bundle=args.seed_bundle,
                                expected_anchor=args.expected_anchor)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"narrow ledger report: {exc}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
