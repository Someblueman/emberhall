#!/usr/bin/env python3
"""Repeat the bounded-journal study on an already approved recipient copy."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.governance import canonical
from scripts import bounded_journal_study as study
from scripts import study_copy_input_receipt as input_copy


INPUT_ERRORS = (OSError, ValueError, OverflowError, subprocess.CalledProcessError)


def check_receipt(source: Path, expected: dict) -> dict:
    receipt = input_copy.input_receipt(source)
    if canonical(receipt) != canonical(expected):
        raise ValueError("study input receipt differs from the expected receipt")
    return receipt


def replay(source: Path, receipt: dict, since: str) -> tuple[int, dict]:
    command = [
        sys.executable, str(Path(study.__file__).resolve()),
        "--journal", str(source / "journal.bundle"), "--anchor", receipt["foundation"],
        "--head", receipt["journal_head"], "--runs", str(source / "runs"), "--since", since,
        "--expect-runs-tree", receipt["runs"]["tree_sha256"],
        "--expect-bundle-sha256", receipt["journal_bundle"]["sha256"],
    ]
    print("Running the full study", file=sys.stderr, flush=True)
    started = perf_counter()
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as process:
        while True:
            try:
                output, _ = process.communicate(timeout=30)
                break
            except subprocess.TimeoutExpired:
                print(f"Study still running after {perf_counter() - started:.0f}s",
                      file=sys.stderr, flush=True)

    try:
        report = json.loads(output)
        checks = report["checks"]
        if any(checks[name] not in ("pass", "fail", "unverified")
               for name in ("replay", "coverage", "size")):
            raise ValueError("unknown check result")
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError(f"study exited {process.returncode} without a valid report") from error
    return process.returncode, report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="approved recipient scratch copy outside source and live stores")
    parser.add_argument("--expect", required=True, type=Path, help="trusted receipt supplied with the handoff")
    parser.add_argument("--since", required=True, help="earlier UTC date from the approved observation window")
    args = parser.parse_args(argv)

    print("Checking the held inputs before the study", file=sys.stderr, flush=True)
    started = perf_counter()
    try:
        source = study.external(args.source)
        expected = json.loads(args.expect.read_bytes())
        receipt = check_receipt(source, expected)
    except INPUT_ERRORS as error:
        parser.exit(1, f"study copy preflight: {error}\n")

    result = {
        "input_receipt": {"sha256": sha256(canonical(receipt)).hexdigest(),
                          "logical_bytes": receipt["logical_bytes"], "before": "match"},
        "seconds": {"preflight": round(perf_counter() - started, 3)},
    }
    started = perf_counter()
    study_exit = 1
    try:
        study_exit, result["study"] = replay(source, receipt, args.since)
    except INPUT_ERRORS as error:
        result["study_error"] = str(error)
    result["seconds"]["study"] = round(perf_counter() - started, 3)

    print("Checking the held inputs after the study", file=sys.stderr, flush=True)
    started = perf_counter()
    try:
        check_receipt(source, expected)
        result["input_receipt"]["after"] = "match"
    except INPUT_ERRORS as error:
        result["input_receipt"]["after"] = "failed"
        result["postflight_error"] = str(error)
    result["seconds"]["postflight"] = round(perf_counter() - started, 3)
    print(json.dumps(result, sort_keys=True))

    if study_exit or result["input_receipt"]["after"] != "match":
        return 1
    checks = result["study"]["checks"]
    if checks["replay"] != "pass" or "fail" in checks.values():
        return 1
    return 2 if "unverified" in checks.values() else 0


if __name__ == "__main__":
    sys.exit(main())
