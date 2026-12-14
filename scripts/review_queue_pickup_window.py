"""Export archived pickup observations for a verified journal finish window.

Run on the trusted host that owns the journal and closed-run mailbox archives.
The caller still needs to bind the observations to the installed runtime and
collect phase and safety evidence for the review queue comparison.
"""

import argparse
import json
from pathlib import Path
import subprocess

from house.life import CONTROLLER
from house.record import Record
from scripts.review_queue_archived_pickup import pickup_row
from scripts.review_queue_live_comparison import ASSIGNMENT, WAIT, journal_runs, require, sequence_window
from scripts.review_queue_run_depth import MAX_RUNS, run_start_depths


def _window_events(record, commits, finished, last):
    if not finished:
        return
    start = min(item["started_sequence"] for item in finished.values()) - 1
    for seq, (_, event) in enumerate(record._read_verified_commit_stream(commits, start, last), start + 1):
        if event["actor"] != CONTROLLER:
            continue
        data = event["data"]
        if (event["op"] == "life" and data.get("kind") == "run-finish" and data["run"] in finished
                or event["op"] == "say" and data.get("text", "").startswith((ASSIGNMENT, WAIT))):
            yield {**event, "sequence": seq}


def export_pickup_window(record, private, window):
    """Return manifest pickup rows and separate coverage for the selected arm."""
    first, last = window
    require(type(first) is int and type(last) is int and 1 <= first <= last,
            "expected inclusive journal sequence bounds")
    state, commits, _ = record._verified_state()
    require(last <= len(commits), "verified journal does not cover the requested window")
    runs = (state.get("life") or {}).get("runs", {})
    finished = {run: item for run, item in runs.items()
                if first <= item.get("ended_sequence", 0) <= last}
    require(len(finished) <= MAX_RUNS, f"at most {MAX_RUNS} finished runs are supported per window")

    events = _window_events(record, commits, finished, last)
    samples, summary = journal_runs([{"events": list(events)}], window)
    pickup, missing = {}, {}
    if samples:
        depth = run_start_depths(record, samples)
        require(commits[depth["verified_through"] - 1] == depth["verified_head"],
                "journal changed while recovering run-start depth")
        for run in sorted(samples):
            item = finished[run]
            start = item["started_at"]
            # Use the same run clock interval as the controller's journal wait report.
            try:
                row = pickup_row(private, run, started_at=start, ended_at=start + item["elapsed_seconds"],
                                 waiting_reviews=depth["depths"][run])
            except (OSError, ValueError):
                missing[run] = "unusable archive or receipt clocks"
                continue
            if row is None:
                missing[run] = "no archived first-service observations"
            else:
                pickup[run] = row

    return {
        "window": list(window),
        "verified_through": last,
        "verified_head": commits[last - 1],
        "journal": summary,
        "pickup": pickup,
        "missing_pickup": missing,
        "pickup_complete": bool(samples) and not missing and not summary["unknown_lane_runs"]
        and len(samples) == summary["non_review_runs"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="trusted source checkout with its attached journal")
    parser.add_argument("--private-dir", required=True, type=Path, help="trusted closed-run archive parent")
    parser.add_argument("window", help="inclusive journal finish window, FIRST:LAST")
    args = parser.parse_args(argv)
    try:
        window = sequence_window(args.window)
        result = export_pickup_window(Record(args.repo, checkpoint_dir=None), args.private_dir, window)
    except ValueError as error:
        parser.exit(2, f"review queue pickup window: {error}\n")
    except (OSError, subprocess.CalledProcessError):
        parser.exit(2, "review queue pickup window: unable to read the trusted journal\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
