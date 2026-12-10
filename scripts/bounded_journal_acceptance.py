#!/usr/bin/env python3
"""Run bounded journal acceptance on a complete, approved study copy."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.governance import canonical
from scripts import bounded_journal_mailbox_gaps as mailbox_gaps
from scripts import bounded_journal_study as study
from scripts import study_copy_input_receipt as input_copy


def preflight(source: Path, expected_path: Path) -> dict:
    inventory, _ = mailbox_gaps.inventory(source / "runs")
    missing_runs = inventory["missing_run_directories"]
    missing_mailboxes = inventory["missing_mailboxes"]
    if missing_runs or missing_mailboxes:
        raise ValueError(f"{missing_runs} missing run directories and {missing_mailboxes} missing mailboxes")
    if inventory["scope"] != "complete":
        raise ValueError("acceptance requires a complete closed-run inventory")

    expected = json.loads(expected_path.read_bytes())
    actual = input_copy.input_receipt(source)
    if canonical(actual) != canonical(expected):
        raise ValueError("study input receipt differs from the expected receipt")
    if inventory["manifest_sha256"] != actual["runs"]["manifest_sha256"]:
        raise ValueError("run manifest changed during preflight")
    return actual


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="stable standalone copy outside source and live stores")
    parser.add_argument("--expect", required=True, type=Path, help="trusted receipt for the approved export")
    parser.add_argument("--since", required=True, help="earlier UTC date from the approved observation window")
    args = parser.parse_args()

    try:
        source = study.external(args.source)
        receipt = preflight(source, args.expect)
    except subprocess.CalledProcessError:
        parser.exit(2, "journal acceptance preflight: could not read the journal bundle header\n")
    except (OSError, ValueError, OverflowError) as error:
        parser.exit(2, f"journal acceptance preflight: {error}\n")

    trial = subprocess.run([
        sys.executable, str(Path(study.__file__).resolve()),
        "--journal", str(source / "journal.bundle"), "--anchor", receipt["foundation"],
        "--head", receipt["journal_head"], "--runs", str(source / "runs"), "--since", args.since,
        "--expect-runs-tree", receipt["runs"]["tree_sha256"],
        "--expect-bundle-sha256", receipt["journal_bundle"]["sha256"],
    ], stdout=subprocess.PIPE, text=True)
    sys.stdout.write(trial.stdout)
    if trial.returncode:
        return 1
    try:
        report = json.loads(trial.stdout)
        checks = report["checks"]
        if any(checks[name] != "pass" for name in ("replay", "coverage", "size")):
            parser.exit(1, "journal acceptance: the study did not pass every check\n")
        if report["journal"]["source"]["bundle_sha256"] != receipt["journal_bundle"]["sha256"]:
            parser.exit(1, "journal acceptance: the replayed bundle differs from the expected receipt\n")
        if report["closed_runs"]["source"]["tree_sha256"] != receipt["runs"]["tree_sha256"]:
            parser.exit(1, "journal acceptance: the studied closed-run tree differs from the expected receipt\n")
    except (ValueError, KeyError, TypeError):
        parser.exit(1, "journal acceptance: invalid study report\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
