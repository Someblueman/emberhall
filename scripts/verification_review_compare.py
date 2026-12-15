#!/usr/bin/env python3
"""Compare detailed verification_review_cost exports by route, decision and optionally contribution."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

if __package__:
    from .verification_review_cost import TOKEN_FIELDS, summarize
else:
    from verification_review_cost import TOKEN_FIELDS, summarize


def cohort(report, *, by_contribution=False):
    if by_contribution and report.get("includes_contribution") is not True:
        raise ValueError("comparison by contribution requires exports with --include-contribution")
    low, high = report["after_exclusive"], report["through_inclusive"]
    groups = defaultdict(list)
    starts = set()
    excluded = 0
    for row in report["runs"]:
        start = row["start"]
        if not low < start <= high or start in starts:
            raise ValueError("invalid or duplicate admission sequence")
        starts.add(start)
        for key in ("finish", "decision"):
            sequence = row[key]
            if sequence is not None and not start < sequence <= high:
                raise ValueError(f"{key} outside the admission's observation window")
        if row["finish"] is None or row["decision"] is None:
            excluded += 1
            continue
        if not row["decision_outcome"]:
            raise ValueError("missing recorded decision outcome")
        contribution = None
        if by_contribution:
            contribution = row.get("contribution")
            if not isinstance(contribution, str) or not contribution.strip():
                raise ValueError("missing contribution in recorded decision")
        groups[row["route"], row["decision_outcome"], contribution].append(row)
    if len(starts) != report["all"]["admitted"]:
        raise ValueError("detailed admissions do not match the export count")
    return groups, excluded


def compare(before, after, install, *, by_contribution=False):
    if not (0 <= before["after_exclusive"] < before["through_inclusive"]
            < install <= after["after_exclusive"] < after["through_inclusive"]):
        raise ValueError("observation windows must straddle installation without overlap")
    baseline, before_excluded = cohort(before, by_contribution=by_contribution)
    installed, after_excluded = cohort(after, by_contribution=by_contribution)
    groups = []
    for key in sorted(baseline.keys() | installed.keys()):
        route, outcome, contribution = key
        left, right = summarize(baseline[key]), summarize(installed[key])
        deltas = {}
        if left["finished"] and right["finished"]:
            deltas["elapsed_minutes"] = round(
                right["median_elapsed_minutes"] - left["median_elapsed_minutes"], 3
            )
            for field in TOKEN_FIELDS:
                old, new = left["tokens"][field], right["tokens"][field]
                if not old["missing"] and not new["missing"]:
                    deltas[field] = new["median"] - old["median"]
        group = {
            "route": route, "decision_outcome": outcome,
            "before": left, "after": right, "median_deltas": deltas,
        }
        if by_contribution:
            group["contribution"] = contribution
            group["decision_sequences"] = {
                "before": [row["decision"] for row in baseline[key]],
                "after": [row["decision"] for row in installed[key]],
            }
        groups.append(group)
    scope = "Whole-run cost by route and outcome. Receipt use and test time require separate evidence."
    if by_contribution:
        scope = ("Whole-run cost by route, outcome and stopped contribution. "
                 "Exact candidate source, commands, receipt reuse and test time require separate evidence.")
    return {
        "install_sequence": install,
        "before_bounds": [before["after_exclusive"], before["through_inclusive"]],
        "after_bounds": [after["after_exclusive"], after["through_inclusive"]],
        "excluded_unfinished_or_undecided": {"before": before_excluded, "after": after_excluded},
        "scope": scope,
        "groups": groups,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--install-sequence", type=int, required=True)
    parser.add_argument("--by-contribution", action="store_true",
                        help="also match by stopped contribution and show the decision sequences")
    args = parser.parse_args()
    try:
        before = json.loads(args.before.read_text(encoding="utf-8"))
        after = json.loads(args.after.read_text(encoding="utf-8"))
        result = compare(before, after, args.install_sequence, by_contribution=args.by_contribution)
        print(json.dumps(result, allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
