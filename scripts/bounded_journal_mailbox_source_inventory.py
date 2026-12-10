#!/usr/bin/env python3
"""Compare mailbox directory presence before and after a closed-run export."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house import mailbox_archive
from scripts import bounded_journal_mailbox_gaps as gaps, bounded_journal_study as study


SCHEMA = "bounded-journal-mailbox-source-inventory-v1"
GAP_KINDS = ("missing_run_directories", "missing_mailboxes")


def scan(runs: Path) -> tuple[dict, dict, set[str]]:
    runs = study.external(runs)
    path = runs / "manifest.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("closed-run copies require a regular manifest.json")
    _, before = mailbox_archive.file_fingerprint(path)
    manifest = study.read_manifest(runs)
    report, missing = gaps.inventory(runs)
    _, after = mailbox_archive.file_fingerprint(path)
    if before != report["manifest_sha256"] or before != after:
        raise ValueError("closed-run manifest changed during inventory")
    if report["declared_journal_head"] is None:
        raise ValueError("closed-run inventory requires a declared journal head")
    return report, missing, set(manifest["runs"])


def binding(report: dict) -> dict:
    return {key: report[key] for key in ("manifest_sha256", "declared_journal_head", "declared_runs")}


def capture(runs: Path) -> dict:
    report, missing, _ = scan(runs)
    return {"schema": SCHEMA, **binding(report), "run_ids": missing}


def verify_source(path: Path, expected_sha256: str, report: dict, runs: set[str]) -> dict:
    path = study.external(path)
    if not path.is_file():
        raise ValueError("source inventory must be a regular file")
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise ValueError("source inventory does not match the trusted SHA-256")
    source = json.loads(payload)
    if not isinstance(source, dict) or source.get("schema") != SCHEMA:
        raise ValueError("invalid source inventory format")
    if any(source.get(key) != value for key, value in binding(report).items()):
        raise ValueError("source inventory belongs to a different closed-run manifest or cut")
    missing = source.get("run_ids")
    if not isinstance(missing, dict) or set(missing) != set(GAP_KINDS):
        raise ValueError("invalid source inventory gap lists")
    seen = set()
    for entries in missing.values():
        if not isinstance(entries, list):
            raise ValueError("invalid source inventory gap list")
        for run in entries:
            if not isinstance(run, str) or run not in runs or run in seen:
                raise ValueError("source inventory gaps must name distinct declared runs")
            seen.add(run)
    return {kind: set(missing[kind]) for kind in GAP_KINDS}


def compare(runs: Path, source: Path, expected_sha256: str, *, details: bool = False) -> dict:
    report, missing, declared_runs = scan(runs)
    original = verify_source(source, expected_sha256, report, declared_runs)
    absent_runs = set(missing["missing_run_directories"])
    absent_mailboxes = set(missing["missing_mailboxes"])
    source_absent_runs = original["missing_run_directories"]
    source_absent_mailboxes = original["missing_mailboxes"]
    by_origin = {
        "run_missing_from_export": absent_runs - source_absent_runs,
        "mailbox_missing_from_export": absent_mailboxes - source_absent_runs - source_absent_mailboxes,
        "mailbox_missing_at_source": absent_mailboxes & source_absent_mailboxes,
        "source_run_missing": (absent_runs | absent_mailboxes) & source_absent_runs,
    }
    result = {
        **report,
        "source_inventory_sha256": expected_sha256,
        "gaps_by_origin": {kind: len(entries) for kind, entries in by_origin.items()},
    }
    if details:
        result["run_ids_by_origin"] = {kind: sorted(entries) for kind, entries in by_origin.items()}
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    producer = commands.add_parser("capture", help="record presence on the approved producer copy")
    recipient = commands.add_parser("compare", help="classify gaps on the approved recipient copy")
    for command in (producer, recipient):
        command.add_argument("--runs", required=True, type=Path, help="standalone approved closed-run copy")
    recipient.add_argument("--source-inventory", required=True, type=Path)
    recipient.add_argument("--expect-source-sha256", required=True, help="producer SHA-256 from the trusted handoff")
    recipient.add_argument("--details", action="store_true", help="include closed-run IDs in the private report")
    args = parser.parse_args()
    try:
        if args.command == "capture":
            print(json.dumps(capture(args.runs), sort_keys=True))
            return 0
        if not re.fullmatch(r"[0-9a-f]{64}", args.expect_source_sha256):
            raise ValueError("expected source SHA-256 must contain 64 lowercase hexadecimal digits")
        report = compare(args.runs, args.source_inventory, args.expect_source_sha256, details=args.details)
    except (OSError, ValueError, OverflowError) as error:
        print(f"mailbox source inventory: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return int(any(report["gaps_by_origin"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
