#!/usr/bin/env python3
"""Describe Explorer usage in post-release cohorts, without causal inference.

Overlapping release windows can count the same run more than once. The
comparison is descriptive and cannot establish project savings or a milestone.
Use --repo for a verified journal or --state for a private state export.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from house.covered_research import DELAY_SECONDS  # noqa: E402
from house.record import Record  # noqa: E402

USAGE_KEYS = ("input_tokens", "output_tokens", "cached_input_tokens", "total_tokens")


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _released_windows(state, at):
    shelf = state.get("shelf") if isinstance(state, dict) else None
    if not isinstance(shelf, dict):
        return []
    rows = []
    for round_id, expedition in shelf.get("rounds", {}).items():
        if not isinstance(expedition, dict) or expedition.get("status") != "released":
            continue
        closed_at = expedition.get("closed_at")
        if not _number(closed_at):
            continue
        covered_by = expedition.get("covered_by")
        covered = isinstance(covered_by, str) and bool(covered_by)
        rows.append(
            {
                "round": round_id,
                "covered_by": covered_by if covered else None,
                "kind": "covered" if covered else "ordinary",
                "closed_at": float(closed_at),
                "closed_sequence": expedition.get("closed_sequence"),
            }
        )
    rows.sort(key=lambda row: (row["closed_at"], row["closed_sequence"] if isinstance(row["closed_sequence"], int) else 0, row["round"]))
    for row in rows:
        row["window_end"] = row["closed_at"] + DELAY_SECONDS
        row["observed"] = row["window_end"] <= at
    return rows


def _explorer_runs(state):
    life = state.get("life") if isinstance(state, dict) else None
    runs = life.get("runs", {}) if isinstance(life, dict) else {}
    rows = []
    for run_id, run in runs.items():
        if not isinstance(run, dict) or "explore_generation" not in run:
            continue
        started_at = run.get("started_at")
        if not _number(started_at):
            continue
        rows.append({"run": run_id, "started_at": float(started_at), "usage": run.get("usage")})
    rows.sort(key=lambda row: (row["started_at"], row["run"]))
    return rows


def _window_tokens(runs):
    total = {key: 0 for key in USAGE_KEYS}
    missing = 0
    reported_counts = {key: 0 for key in USAGE_KEYS}
    for run in runs:
        usage = run["usage"]
        usage = usage if isinstance(usage, dict) else {}
        valid = {key: _number(usage.get(key)) and usage[key] >= 0 for key in USAGE_KEYS}
        if not valid["input_tokens"] or not valid["output_tokens"]:
            missing += 1
        for key in USAGE_KEYS:
            if valid[key]:
                total[key] += usage[key]
                reported_counts[key] += 1
    return total, missing, reported_counts


def measure(state, at=None):
    """Compare matched post-release windows from verified journal state."""
    if not isinstance(state, dict):
        raise ValueError("state must be an object")
    if at is None:
        at = state.get("at")
    if not _number(at):
        raise ValueError("state needs a numeric at")
    at = float(at)
    windows = _released_windows(state, at)
    runs = _explorer_runs(state)
    for window in windows:
        window["overlapping_rounds"] = [
            other["round"] for other in windows
            if other is not window
            and window["closed_at"] < other["window_end"]
            and other["closed_at"] < window["window_end"]
        ]
    observed = [w for w in windows if w["observed"]]
    censored = [w for w in windows if not w["observed"]]

    def summarise(selected):
        launches = 0
        tokens = {key: 0 for key in USAGE_KEYS}
        missing = 0
        reported_counts = {key: 0 for key in USAGE_KEYS}
        per_window = []
        for window in selected:
            in_window = [
                run
                for run in runs
                if window["closed_at"] < run["started_at"] <= window["window_end"]
            ]
            launches += len(in_window)
            window_tokens, window_missing, window_counts = _window_tokens(in_window)
            missing += window_missing
            for key in USAGE_KEYS:
                tokens[key] += window_tokens[key]
                reported_counts[key] += window_counts[key]
            per_window.append(
                {
                    "round": window["round"],
                    "kind": window["kind"],
                    "covered_by": window["covered_by"],
                    "closed_at": window["closed_at"],
                    "window_end": window["window_end"],
                    "overlapping_rounds": window["overlapping_rounds"],
                    "repeat_launches": len(in_window),
                    "reported_tokens": window_tokens,
                    "reported_field_runs": window_counts,
                    "missing_usage_runs": window_missing,
                }
            )
        count = len(selected)
        return {
            "windows": count,
            "repeat_launches": launches,
            "mean_repeat_launches": (launches / count) if count else None,
            "reported_tokens": tokens,
            "reported_field_runs": reported_counts,
            "mean_reported_input_output_tokens": ((tokens["input_tokens"] + tokens["output_tokens"]) / count) if count else None,
            "missing_usage_runs": missing,
            "per_window": per_window,
        }

    covered = summarise([w for w in observed if w["kind"] == "covered"])
    ordinary = summarise([w for w in observed if w["kind"] == "ordinary"])

    comparable_windows = bool(ordinary["windows"] and covered["windows"])
    fewer_launches = (
        covered["mean_repeat_launches"] < ordinary["mean_repeat_launches"]
        if comparable_windows else None
    )
    ordinary_tokens = ordinary["reported_tokens"]["input_tokens"] + ordinary["reported_tokens"]["output_tokens"]
    covered_tokens = covered["reported_tokens"]["input_tokens"] + covered["reported_tokens"]["output_tokens"]
    saving = None
    if not comparable_windows:
        reason = "need an observed window for each comparison group"
    elif ordinary["missing_usage_runs"] or covered["missing_usage_runs"]:
        reason = "incomplete Explorer token usage in one or both groups"
    elif not ordinary_tokens:
        reason = "ordinary windows have zero reported Explorer tokens"
    else:
        reason = None
        # Compare mean tokens with each group's window count kept in the ratio.
        ordinary_weighted = ordinary_tokens * covered["windows"]
        covered_weighted = covered_tokens * ordinary["windows"]
        saving = (ordinary_weighted - covered_weighted) / ordinary_weighted

    return {
        "project": "house-choice-20261213-covered-research-or-leaf-row",
        "interpretation": "descriptive release cohorts; not a project milestone or attributable savings",
        "window_seconds": DELAY_SECONDS,
        "overlapping_windows": any(w["overlapping_rounds"] for w in windows),
        "at": at,
        "windows_observed": len(observed),
        "windows_censored": len(censored),
        "censored_rounds": [w["round"] for w in censored],
        "covered": covered,
        "ordinary": ordinary,
        "comparison": {
            "status": "indeterminate" if reason else "descriptive",
            "reason": reason,
            "relative_input_output_difference": saving,
            "fewer_repeat_launches": fewer_launches,
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--repo", type=Path, help="checkout with a verified journal")
    source.add_argument("--state", type=Path, help="private JSON export of verified journal state")
    args = parser.parse_args(argv)
    state = Record(args.repo).read_state() if args.repo else json.loads(args.state.read_text())
    print(json.dumps(measure(state), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
