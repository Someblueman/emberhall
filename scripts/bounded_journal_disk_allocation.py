#!/usr/bin/env python3
"""Run the bounded journal copy study and measure allocated space in both layouts."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from house.mailbox_archive import ARCHIVE_DIR_NAME
from scripts import bounded_journal_study as study


def layout_allocation(layout: Path, expected: dict) -> dict:
    sizes = {region: {"logical_bytes": 0, "allocated_file_bytes": 0, "files": 0}
             for region in ("hot", "cold")}
    for path in study.files(layout):
        parts = path.relative_to(layout).parts
        archived_run_file = (parts[0] == "runs" and len(parts) >= 4
                             and parts[2] == ARCHIVE_DIR_NAME)
        cold = parts[0] == "sealed" or parts[:2] == ("runs", "copies") or archived_run_file
        stats = path.stat()
        region = sizes["cold" if cold else "hot"]
        region["logical_bytes"] += stats.st_size
        region["allocated_file_bytes"] += stats.st_blocks * 512
        region["files"] += 1

    sizes["total"] = {key: sizes["hot"][key] + sizes["cold"][key] for key in sizes["hot"]}
    for region, totals in sizes.items():
        if totals["logical_bytes"] != expected[region]:
            raise ValueError(f"{layout.name} {region} logical bytes differ from the study totals")
    sizes["allocated_hot_bytes_over_cap"] = max(0, sizes["hot"]["allocated_file_bytes"] - study.HOT_CAP)
    return sizes


def add_allocation(scratch: Path, report: dict) -> None:
    """Measure the two retained layouts while the study files still exist."""
    start = time.perf_counter()
    layouts = {label: layout_allocation(scratch / label, report[label]["included_bytes"])
               for label in ("stock", "candidate")}
    report["disk_allocation"] = {**layouts, "scan_seconds": round(time.perf_counter() - start, 6)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", action="store_true", help="use the built-in disposable fixture")
    parser.add_argument("--journal", type=Path, help="approved full journal bundle")
    parser.add_argument("--anchor", help="independently recorded foundation SHA-1")
    parser.add_argument("--head", help="independently recorded journal head SHA-1")
    parser.add_argument("--runs", type=Path, help="approved standalone closed-run copy")
    parser.add_argument("--since", help="start of the growth observation in ISO-8601 with timezone")
    args = parser.parse_args()

    copy_args = (args.journal, args.anchor, args.head, args.runs, args.since)
    if (args.fixture and any(copy_args)) or (not args.fixture and not all(copy_args)):
        parser.error("choose --fixture or supply --journal, --anchor, --head, --runs and --since")
    if not args.fixture and not all(re.fullmatch(r"[0-9a-f]{40}", oid) for oid in (args.anchor, args.head)):
        parser.error("--anchor and --head must be full lowercase SHA-1 identifiers")

    report = None
    try:
        bundle = study.external(args.journal) if args.journal is not None else None
        runs = study.external(args.runs) if args.runs is not None else None
        since = study.utc(args.since) if args.since is not None else None
        scratch_parent = study.external(Path(tempfile.gettempdir()).resolve())
        with tempfile.TemporaryDirectory(prefix="journal-allocation-", dir=scratch_parent) as directory:
            scratch = Path(directory)
            report = study.run_study(scratch, bundle=bundle, anchor=args.anchor, head=args.head,
                                     runs=runs, observed_at=None, since=since, fixture_input=args.fixture)
            add_allocation(scratch, report)
    except (OSError, ValueError, OverflowError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        if report is None:
            replay = "fail" if isinstance(error, study.ReplayFailure) else "unverified"
            report = {"checks": {"coverage": "fail", "replay": replay, "size": "unverified"},
                      "limits": study.LIMITS}
        study.print_report({**report, "error": str(error)})
        return 1

    study.print_report(report)
    return int("fail" in report["checks"].values())


if __name__ == "__main__":
    sys.exit(main())
