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


def passing_result(result, label, statuses):
    if (not isinstance(result, dict) or result.get("status") not in statuses
            or type(result.get("test_exit")) is not int or result["test_exit"] != 0):
        raise ValueError(f"{label} must be a passing integration result")
    for field in ("run", "test_scope"):
        if not isinstance(result.get(field), str) or not result[field].strip():
            raise ValueError(f"{label} has no {field}")
    for field in ("base", "contribution", "candidate_tree"):
        if not matches(OBJECT_ID, result.get(field)):
            raise ValueError(f"{label} has no valid {field}")
    commands = result.get("test_commands")
    if not isinstance(commands, list) or not commands or not all(map(is_command, commands)):
        raise ValueError(f"{label} has no valid ordered test commands")
    verification = result.get("verification")
    if not isinstance(verification, dict):
        raise ValueError(f"{label} has no verification record")
    for field in ("digest", "output_sha256"):
        if not matches(DIGEST, verification.get(field)):
            raise ValueError(f"{label} has no valid verification {field}")
    return verification


def measured_seconds(record, field):
    value = record.get(field)
    if value is None:
        return None
    if type(value) not in (int, float) or value < 0 or not math.isfinite(value):
        raise ValueError(f"invalid {field}")
    return value


def compare(full, reuse):
    full_proof = passing_result(full, "full", ("reviewed",))
    reuse_proof = passing_result(reuse, "reuse", ("reviewed", "integrated"))
    if full_proof.get("mode") not in (None, "full", "full-check"):
        raise ValueError("the first result must seal a full execution")
    if reuse_proof.get("mode") != "reuse":
        raise ValueError("the second result must record a successful spot check")
    for field in ("run", "base", "contribution", "candidate_tree", "test_scope", "test_commands"):
        if full[field] != reuse[field]:
            raise ValueError(f"integration results differ in {field}")
    for field in ("digest", "output_sha256"):
        if full_proof[field] != reuse_proof[field]:
            raise ValueError(f"integration results differ in verification {field}")

    spot_command = reuse_proof.get("spot_command")
    if not is_command(spot_command):
        raise ValueError("reuse has no recorded spot-check command")
    commands = full["test_commands"]
    full_seconds = measured_seconds(full, "full_test_seconds")
    spot_seconds = measured_seconds(reuse_proof, "spot_seconds")
    seconds_saved = None
    if full_seconds is not None and spot_seconds is not None:
        seconds_saved = round(full_seconds - spot_seconds, 6)
    return {
        "run": full["run"],
        "base": full["base"],
        "contribution": full["contribution"],
        "candidate_tree": full["candidate_tree"],
        "receipt_digest": full_proof["digest"],
        "test_scope": full["test_scope"],
        "full_test_commands": commands,
        "spot_command": spot_command,
        "command_executions": {"full": len(commands), "reuse": 1, "saved": len(commands) - 1},
        "full_plan_executions": {"full": 1, "reuse": int(commands == [spot_command])},
        "test_seconds": {"full": full_seconds, "reuse": spot_seconds, "saved": seconds_saved},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("full", type=Path, help="trusted result that sealed the full run")
    parser.add_argument("reuse", type=Path, help="trusted result that reused that receipt")
    args = parser.parse_args()
    try:
        full = json.loads(args.full.read_text(encoding="utf-8"))
        reuse = json.loads(args.reuse.read_text(encoding="utf-8"))
        print(json.dumps(compare(full, reuse), allow_nan=False))
    except (OSError, ValueError, OverflowError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
