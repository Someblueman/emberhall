"""Compare observed full-repeat and receipt-assisted publication reviews."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
from statistics import median

from scripts.verification_receipt_pair import (
    compare as compare_receipt,
    matches,
    measured_seconds,
    passing_result,
    review_cost_for,
)
from scripts.verification_review_compare import cohort
from scripts.verification_review_cost import TOKEN_FIELDS, summarize


CANDIDATE = re.compile(r"integration-[0-9a-f]{32}")


def publication_kind(full, publication):
    first, first_tree = passing_result(full, "initial full", ("reviewed",))
    final, final_tree = passing_result(publication, "publication", ("integrated",))
    if first.get("mode") != "full":
        raise ValueError("the initial review must record a full execution")
    if not all(matches(CANDIDATE, result.get("candidate")) for result in (full, publication)):
        raise ValueError("both original worker results must identify their test checkout")
    if full["candidate"] == publication["candidate"]:
        raise ValueError("the initial review and publication show the same test checkout")
    mode = final.get("mode")
    if mode == "reuse":
        pair = compare_receipt(full, publication)
        if pair["full_plan_executions"]["reuse"]:
            raise ValueError("the spot check repeated the full plan")
        return "receipt_reuse"
    if mode != "full":
        raise ValueError("publication must record a full execution or receipt reuse")
    for field in ("run", "base", "contribution", "test_scope", "test_commands"):
        if full[field] != publication[field]:
            raise ValueError(f"full executions differ in {field}")
    if first_tree != final_tree:
        raise ValueError("full executions differ in candidate_tree")
    return "full_repeat"


def cost_index(reports):
    by_run = {}
    for report in reports:
        cohort(report, by_contribution=True)
        for row in report["runs"]:
            run = row.get("review_run")
            if not isinstance(run, str) or not run.strip():
                raise ValueError("review cost row lacks a review run ID; re-export the window")
            if by_run.setdefault(run, row) != row:
                raise ValueError("conflicting cost rows for one review run")
    return by_run


def compare(pairs, reports):
    by_run = cost_index(reports)
    groups = defaultdict(lambda: defaultdict(list))
    excluded = Counter()
    seen = {}
    for pair in pairs:
        full, publication = pair["full"], pair["publication"]
        kind = publication_kind(full, publication)
        initial = review_cost_for(full, by_run)["review_run"]
        final = review_cost_for(publication, by_run)["review_run"]
        if initial is None or final is None:
            excluded["missing_test_assignment"] += 1
            continue
        if final in seen:
            if seen[final] != pair:
                raise ValueError("conflicting publication evidence for one review run")
            continue
        seen[final] = pair
        if publication.get("review_assignment", final) != final:
            excluded["test_and_decision_assignments_differ"] += 1
            continue
        row = by_run.get(final)
        if row is None or row["finish"] is None or row["decision"] is None:
            excluded["no_completed_decision"] += 1
            continue
        if row["decision_outcome"] != "approved":
            raise ValueError("integrated publication needs a recorded approval")
        if measured_seconds(row["elapsed_seconds"], "review elapsed_seconds") is None:
            excluded["no_elapsed_time"] += 1
            continue
        for field in TOKEN_FIELDS:
            if field in row["usage"] and (type(row["usage"][field]) is not int or row["usage"][field] < 0):
                raise ValueError(f"invalid reported {field}")
        commands = tuple(tuple(command) for command in publication["test_commands"])
        key = row["route"], row["decision_outcome"], publication["test_scope"], commands, initial == final
        groups[key][kind].append(row)

    comparisons = []
    for (route, outcome, scope, commands, initial_in_review), kinds in sorted(groups.items()):
        full_rows, reuse_rows = kinds["full_repeat"], kinds["receipt_reuse"]
        full_cost, reuse_cost = summarize(full_rows), summarize(reuse_rows)
        deltas = {}
        if full_rows and reuse_rows:
            deltas["elapsed_seconds"] = round(median(row["elapsed_seconds"] for row in reuse_rows)
                                              - median(row["elapsed_seconds"] for row in full_rows), 6)
            for field in TOKEN_FIELDS:
                before, after = full_cost["tokens"][field], reuse_cost["tokens"][field]
                if not before["missing"] and not after["missing"]:
                    deltas[field] = after["median"] - before["median"]
        comparisons.append({
            "route": route, "decision_outcome": outcome, "test_scope": scope,
            "test_commands": commands, "initial_full_in_publication_review": initial_in_review,
            "full_repeat": full_cost, "receipt_reuse": reuse_cost,
            "decision_sequences": {kind: sorted(row["decision"] for row in rows) for kind, rows in kinds.items()},
            "median_deltas_reuse_minus_full_repeat": deltas,
        })
    return {"groups": comparisons, "excluded": dict(excluded)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pairs", type=Path, help="JSON array of trusted worker result pairs (full, publication)")
    parser.add_argument("costs", type=Path, nargs="+", help="trusted review cost exports with --include-contribution")
    args = parser.parse_args()
    try:
        pairs = json.loads(args.pairs.read_text(encoding="utf-8"))
        reports = [json.loads(path.read_text(encoding="utf-8")) for path in args.costs]
        print(json.dumps(compare(pairs, reports), allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
