#!/usr/bin/env python3
"""Inventory missing mailboxes in an approved standalone closed-run export."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house import mailbox_archive
from scripts import bounded_journal_study as study


def directory_present(path: Path, kind: str) -> bool:
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return False
    if not stat.S_ISDIR(mode):
        raise ValueError(f"copied {kind} is not a regular directory")
    return True


def inventory(source: Path) -> tuple[dict, dict]:
    source = study.external(source)
    manifest = study.read_manifest(source)
    _, digest = mailbox_archive.file_fingerprint(source / "manifest.json")
    study.utc(manifest["sampled_at"])
    copied_mailbox_paths = empty_raw_without_archive = 0
    gaps = {"missing_run_directories": [], "missing_mailboxes": []}
    for run in sorted(manifest["runs"]):
        path = source / run
        if not directory_present(path, "run"):
            gaps["missing_run_directories"].append(run)
            continue
        raw = path / "mailbox"
        has_raw = directory_present(raw, "mailbox")
        has_archive = directory_present(mailbox_archive.archive_dir_for(path), "archive")
        if has_raw or has_archive:
            copied_mailbox_paths += 1
            if has_raw and not has_archive:
                with os.scandir(raw) as entries:
                    empty_raw_without_archive += next(entries, None) is None
        else:
            gaps["missing_mailboxes"].append(run)

    report = {
        "manifest_sha256": digest,
        "declared_journal_head": manifest.get("journal_head"),
        "sampled_at": manifest["sampled_at"],
        "scope": manifest["scope"],
        "declared_runs": len(manifest["runs"]),
        "copied_mailbox_paths": copied_mailbox_paths,
        "empty_raw_without_archive": empty_raw_without_archive,
        **{kind: len(runs) for kind, runs in gaps.items()},
    }
    return report, gaps


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, required=True, help="approved copy outside source and live stores")
    parser.add_argument("--details", action="store_true", help="include the run IDs for both kinds of gap")
    args = parser.parse_args()
    try:
        report, gaps = inventory(args.runs)
    except (OSError, ValueError, OverflowError) as error:
        print(f"mailbox gap inventory: {error}", file=sys.stderr)
        return 2
    if args.details:
        report["run_ids"] = gaps
    print(json.dumps(report, sort_keys=True))
    return int(any(gaps.values()))


if __name__ == "__main__":
    raise SystemExit(main())
