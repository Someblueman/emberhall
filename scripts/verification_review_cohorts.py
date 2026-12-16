"""Compare deliberately repeated and receipt-assisted publication reviews."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
from statistics import median

from house.integrate import FULL_REPEAT_NOTE
from scripts.verification_receipt_pair import (
    DIGEST,
    compare as compare_receipt,
    matches,
    measured_seconds,
    passing_result,
    review_cost_for,
)
from scripts.verification_review_compare import cohort
from scripts.verification_review_cost import TOKEN_FIELDS, summarize


CANDIDATE = re.compile(r"integration-[0-9a-f]{32}")
NOTICE_PREFIX = "house-integration-v1 "


def evidence_result(value):
    """Read an original worker reply or a worker notice from a verified journal read."""
    if not isinstance(value, dict):
        raise ValueError("test evidence must be a JSON object")
    event = value.get("event", value)
    if event is value and "op" not in value:
        candidate = value.get("candidate")
        if not matches(CANDIDATE, candidate):
            raise ValueError("original worker results must identify their test checkout")
        checkout = hashlib.sha256(candidate.encode("ascii")).hexdigest()
        if value.get("verification_test_checkout", checkout) != checkout:
            raise ValueError("worker checkout evidence does not match its test checkout")
        record = dict(value, verification_test_checkout=checkout)
        del record["candidate"]
        record.pop("review_install", None)  # Publication queues installation after recording test evidence.
        return record
    data = event.get("data") if isinstance(event, dict) else None
    if not isinstance(data, dict):
        raise ValueError("journal event lacks worker checkout evidence")
    text = data.get("text")
    checkout = data.get("verification_test_checkout")
    if (event.get("op") != "say" or not isinstance(text, str) or not text.startswith(NOTICE_PREFIX)
            or not matches(DIGEST, checkout)):
        raise ValueError("journal event lacks worker checkout evidence")
    result = json.loads(text.removeprefix(NOTICE_PREFIX))
    if (not isinstance(result, dict) or not isinstance(result.get("actor"), str)
            or result["actor"] != event.get("actor") or "candidate" in result):
        raise ValueError("invalid integration worker notice")
    return dict(result, verification_test_checkout=checkout)


def publication_kind(full, publication):
    first, first_tree = passing_result(full, "initial full", ("reviewed",))
    final, final_tree = passing_result(publication, "publication", ("integrated",))
    if first.get("mode") != "full":
        raise ValueError("the initial review must record a full execution")
    if full["verification_test_checkout"] == publication["verification_test_checkout"]:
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
    missing_admissions = []
    seen = {}
    for pair in pairs:
        full = evidence_result(pair["full"])
        publication = evidence_result(pair["publication"])
        kind = publication_kind(full, publication)
        initial = review_cost_for(full, by_run)["review_run"]
        final = review_cost_for(publication, by_run)["review_run"]
        if initial is None or final is None:
            excluded["missing_test_assignment"] += 1
            continue
        evidence = (full, publication)
        if final in seen:
            if seen[final] != evidence:
                raise ValueError("conflicting publication evidence for one review run")
            continue
        seen[final] = evidence
        if kind == "full_repeat" and publication["verification"].get("note") != FULL_REPEAT_NOTE:
            excluded["full_repeat_not_requested"] += 1
            continue
        if publication.get("review_assignment", final) != final:
            excluded["test_and_decision_assignments_differ"] += 1
            continue
        row = by_run.get(final)
        if row is None:
            excluded["missing_review_admission"] += 1
            missing_admissions.append(final)
            continue
        if row["finish"] is None or row["decision"] is None:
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
    return {"groups": comparisons, "excluded": dict(excluded),
            "missing_review_admissions": sorted(missing_admissions)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pairs", type=Path,
                        help="JSON array of full/publication pairs from worker replies or verified journal events")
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
