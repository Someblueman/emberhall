#!/usr/bin/env python3
"""Find recorded mailbox activity for gaps in an approved closed-run copy."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house import mailbox_archive, work_metrics
from scripts import bounded_journal_mailbox_gaps as gaps, bounded_journal_study as study


def witness(bundle: Path, anchor: str, head: str, runs: Path, *, details: bool = False) -> dict:
    report, gap_ids = gaps.inventory(runs)
    if report["declared_journal_head"] != head:
        raise ValueError("closed-run manifest must name the independently recorded journal head")

    source = study.external(bundle)
    if not source.is_file():
        raise ValueError("journal bundle must be a regular file")
    scratch_dir = study.external(Path(tempfile.gettempdir()).resolve())
    with tempfile.TemporaryDirectory(prefix="mailbox-witness-", dir=scratch_dir) as directory:
        scratch = Path(directory)
        study.Scratch(scratch).reserve(3 * source.stat().st_size)
        staged = scratch / "input.bundle"
        shutil.copyfile(source, staged)
        _, digest = mailbox_archive.file_fingerprint(staged)
        record = study.narrow.new_record(scratch / "journal.git")
        if record.restore(str(staged), anchor)["head"] != head:
            raise ValueError("journal bundle does not match the independently recorded head")
        _, events, _ = record.read()

    if events[-1]["at"] > study.utc(report["sampled_at"]):
        raise ValueError("journal cut is later than the closed-run sample date")

    missing = {run: kind for kind, runs in gap_ids.items() for run in runs}
    observations = {f"home-{run}-mailbox-time": run for run in missing}
    waiting = {run: {} for run in missing}
    for event in events:
        run = observations.get(event["id"])
        if run is not None:
            work_metrics.public_observation(event, {run: waiting[run]})

    counts = Counter({"positive_observation": 0, "zero_observation": 0, "no_usable_observation": 0})
    rows = {}
    for run, kind in missing.items():
        observation = waiting[run].get("waiting")
        if observation is None:
            category = "no_usable_observation"
            requests = {}
        else:
            requests = {key: observation[key] for key in ("measured_requests", "unmeasured_requests")}
            category = "positive_observation" if sum(requests.values()) else "zero_observation"
        counts[category] += 1
        if details:
            rows[run] = {"gap": kind, "category": category, **requests}

    report.update(journal_bundle_sha256=digest, journal_events=len(events), gap_activity=dict(counts))
    if details:
        report["runs"] = rows
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal", type=Path, required=True, help="approved standalone journal bundle")
    parser.add_argument("--anchor", required=True, help="independently recorded foundation SHA-1")
    parser.add_argument("--head", required=True, help="independently recorded journal head SHA-1")
    parser.add_argument("--runs", type=Path, required=True, help="approved standalone closed-run copy")
    parser.add_argument("--details", action="store_true", help="include missing run IDs and their request counts")
    args = parser.parse_args()
    if not all(re.fullmatch(r"[0-9a-f]{40}", value) for value in (args.anchor, args.head)):
        parser.error("--anchor and --head require full lowercase SHA-1 object IDs")
    try:
        report = witness(args.journal, args.anchor, args.head, args.runs, details=args.details)
    except (OSError, ValueError, OverflowError, subprocess.CalledProcessError) as error:
        print(f"mailbox gap witness: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return int(bool(report["missing_run_directories"] or report["missing_mailboxes"]))


if __name__ == "__main__":
    raise SystemExit(main())
