#!/usr/bin/env python3
"""Flag pending source reviews as integrable, dead, or unknown without house I/O.

Usage:
    .house-client status --help-inbox --as ID > inbox.json
    python3 scripts/review_inbox_scan.py inbox.json --house-home /path/to/.git/house-home

Reads a saved status --help-inbox page and the coordinator's per-run
preservation store. A run is integrable when contribution.json is present,
dead when it is missing after a failed preservation (or when only an archive
remains, which the trusted integrate step cannot consume), and unknown when
the store has no record. Stale rows older than 72 hours are flagged because
the review queue closes contributions that old without a decision.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

STALE_SECONDS = 72 * 3600


def _load_page(path: str) -> dict:
    text = sys.stdin.read() if path == "-" else Path(path).read_text()
    return json.loads(text)


def classify(house_home: Path, review_run: str) -> tuple[str, str]:
    run_dir = house_home / review_run
    if not run_dir.is_dir():
        return "unknown", "no preservation record"
    if (run_dir / "contribution.json").is_file():
        return "integrable", "contribution.json present"
    if (run_dir / "preservation-error.json").is_file():
        return "dead", "preservation failed"
    if (run_dir / "archive" / "archive.zip").is_file():
        return "dead", "archive only, no contribution.json"
    if (run_dir / "preservation.json").is_file():
        return "dead", "no contribution.json"
    return "unknown", "record without usable files"


def scan(page: dict, house_home: Path) -> tuple[list[str], dict[str, int]]:
    lines: list[str] = []
    counts = {"integrable": 0, "dead": 0, "unknown": 0}
    for item in page.get("items", []):
        review_run = str(item.get("review_run") or "")
        if not review_run:
            lines.append(f"skip {item.get('id')} no review_run")
            continue
        status, reason = classify(house_home, review_run)
        counts[status] += 1
        wait = item.get("wait_seconds")
        stale = ""
        if isinstance(wait, (int, float)) and wait > STALE_SECONDS:
            stale = " STALE>72h"
        lines.append(
            f"{status} {review_run} {item.get('status', '?')} "
            f"wait={wait}s{stale} {reason}"
        )
    lines.append(
        f"summary integrable={counts['integrable']} dead={counts['dead']} "
        f"unknown={counts['unknown']}"
    )
    return lines, counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page", help="saved help-inbox JSON, or - for stdin")
    parser.add_argument(
        "--house-home",
        default=".git/house-home",
        help="coordinator preservation store directory",
    )
    args = parser.parse_args(argv)
    lines, _ = scan(_load_page(args.page), Path(args.house_home))
    for line in lines:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
