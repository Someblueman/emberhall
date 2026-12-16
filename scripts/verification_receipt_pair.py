#!/usr/bin/env python3
"""Compare the test work in a matching pair of trusted integration results."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re


OBJECT_ID = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")


def matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def is_command(value):
    return (isinstance(value, list) and bool(value) and isinstance(value[0], str)
            and bool(value[0]) and all(isinstance(arg, str) for arg in value))


def verification_value(proof, field, legacy_record, legacy_field):
    """Read the worker field or its equivalent in an earlier comparison input."""
    if field not in proof:
        return legacy_record.get(legacy_field)
    value = proof[field]
    if legacy_field in legacy_record and legacy_record[legacy_field] != value:
        raise ValueError(f"conflicting {field} and {legacy_field} values")
    return value


def passing_result(result, label, statuses):
    if (not isinstance(result, dict) or result.get("status") not in statuses
            or type(result.get("test_exit")) is not int or result["test_exit"] != 0):
        raise ValueError(f"{label} must be a passing integration result")
    for field in ("run", "test_scope"):
        if not isinstance(result.get(field), str) or not result[field].strip():
            raise ValueError(f"{label} has no {field}")
    for field in ("base", "contribution"):
        if not matches(OBJECT_ID, result.get(field)):
            raise ValueError(f"{label} has no valid {field}")
    commands = result.get("test_commands")
    if not isinstance(commands, list) or not commands or not all(map(is_command, commands)):
        raise ValueError(f"{label} has no valid ordered test commands")
    verification = result.get("verification")
    if not isinstance(verification, dict):
        raise ValueError(f"{label} has no verification record")
    tree = verification_value(verification, "candidate_tree", result, "candidate_tree")
    if not matches(OBJECT_ID, tree):
        raise ValueError(f"{label} has no valid candidate_tree")
    for field in ("digest", "output_sha256"):
        if not matches(DIGEST, verification.get(field)):
            raise ValueError(f"{label} has no valid verification {field}")
    return verification, tree


def measured_seconds(value, field):
    if value is None:
        return None
    if type(value) not in (int, float) or value < 0 or not math.isfinite(value):
        raise ValueError(f"invalid {field}")
    return value


def review_cost_for(result, by_run):
    assignment = result["verification"].get("review_assignment")
    if assignment is None:
        return {"review_run": None, "status": "no-test-assignment"}
    if not isinstance(assignment, str) or not assignment.strip():
        raise ValueError("invalid test review assignment")
    row = by_run.get(assignment)
    status = "outside-cost-windows"
    if row is not None:
        if row["decision"] is not None and row.get("contribution") != result["run"]:
            raise ValueError("test review assignment decided a different contribution")
        status = "unfinished" if row["finish"] is None else "matched"
    return {"review_run": assignment, "status": status}


def attribute_review_cost(full, reuse, reports):
    by_run = {}
    for report in reports:
        if report.get("includes_contribution") is not True:
            raise ValueError("review costs require exports with --include-contribution")
        for row in report["runs"]:
            run = row.get("review_run")
            if not isinstance(run, str) or not run.strip():
                raise ValueError("review cost row lacks a review run ID; re-export the window")
            if by_run.setdefault(run, row) != row:
                raise ValueError("conflicting cost rows for one review run")
    full_cost = review_cost_for(full, by_run)
    reuse_cost = review_cost_for(reuse, by_run)
    full_run, reuse_run = full_cost["review_run"], reuse_cost["review_run"]
    matched = dict.fromkeys(cost["review_run"] for cost in (full_cost, reuse_cost)
                            if cost["status"] == "matched")
    return {
        "full": full_cost,
        "reuse": reuse_cost,
        "shared_review_run": full_run == reuse_run if full_run and reuse_run else None,
        "runs": [by_run[run] for run in matched],
    }


def compare(full, reuse, *, review_costs=None):
    full_proof, full_tree = passing_result(full, "full", ("reviewed",))
    reuse_proof, reuse_tree = passing_result(reuse, "reuse", ("reviewed", "integrated"))
    if full_proof.get("mode") not in (None, "full", "full-check"):
        raise ValueError("the first result must seal a full execution")
    if reuse_proof.get("mode") != "reuse":
        raise ValueError("the second result must record a successful spot check")
    for field in ("run", "base", "contribution", "test_scope", "test_commands"):
        if full[field] != reuse[field]:
            raise ValueError(f"integration results differ in {field}")
    if full_tree != reuse_tree:
        raise ValueError("integration results differ in candidate_tree")
    for field in ("digest", "output_sha256"):
        if full_proof[field] != reuse_proof[field]:
            raise ValueError(f"integration results differ in verification {field}")

    spot_command = verification_value(reuse_proof, "spot_check", reuse_proof, "spot_command")
    if not is_command(spot_command):
        raise ValueError("reuse has no recorded spot-check command")
    commands = full["test_commands"]
    full_seconds = measured_seconds(
        verification_value(full_proof, "full_seconds", full, "full_test_seconds"), "full_seconds")
    spot_seconds = measured_seconds(reuse_proof.get("spot_seconds"), "spot_seconds")
    seconds_saved = None
    if full_seconds is not None and spot_seconds is not None:
        seconds_saved = round(full_seconds - spot_seconds, 6)
    comparison = {
        "run": full["run"],
        "base": full["base"],
        "contribution": full["contribution"],
        "candidate_tree": full_tree,
        "receipt_digest": full_proof["digest"],
        "test_scope": full["test_scope"],
        "full_test_commands": commands,
        "spot_command": spot_command,
        "command_executions": {"full": len(commands), "reuse": 1, "saved": len(commands) - 1},
        "full_plan_executions": {"full": 1, "reuse": int(commands == [spot_command])},
        "test_seconds": {"full": full_seconds, "reuse": spot_seconds, "saved": seconds_saved},
    }
    if review_costs is not None:
        comparison["whole_review_cost"] = attribute_review_cost(full, reuse, review_costs)
    return comparison


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("full", type=Path, help="trusted result that sealed the full run")
    parser.add_argument("reuse", type=Path, help="trusted result that reused that receipt")
    parser.add_argument("--review-costs", action="append", type=Path,
                        help="trusted review cost export with --include-contribution (repeatable)")
    args = parser.parse_args()
    try:
        full = json.loads(args.full.read_text(encoding="utf-8"))
        reuse = json.loads(args.reuse.read_text(encoding="utf-8"))
        costs = None
        if args.review_costs:
            costs = [json.loads(path.read_text(encoding="utf-8")) for path in args.review_costs]
        print(json.dumps(compare(full, reuse, review_costs=costs), allow_nan=False))
    except (OSError, ValueError, OverflowError, KeyError, TypeError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
