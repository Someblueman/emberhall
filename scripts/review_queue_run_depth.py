"""Recover run-start review depth from the trusted host's verified journal."""

import argparse
import json
import subprocess

from house.life import CONTROLLER, identifier
from house.model import apply_event, require
from house.morning_round import review_wait
from house.record import Record, _LazyEventPrefix


MAX_RUNS = 256


def run_start_depths(record: Record, run_ids) -> dict:
    """Return exact depths for the requested run IDs and the verified prefix.

    Choose the cohort by finish separately. Starts can predate that cohort's
    time window. Depth uses the state immediately before each run-start in
    journal order, including other events with the same wall clock time.
    """
    pending = set()
    for run in run_ids:
        identifier({"run": run}, "run")
        require(run not in pending, "repeated run ID")
        pending.add(run)
        require(len(pending) <= MAX_RUNS, f"at most {MAX_RUNS} run IDs are supported")
    require(bool(pending), "at least one run ID is required")

    _, _, commits = record._load_chain()
    state = None
    depths = {}
    for sequence, (commit, event) in enumerate(record._read_verified_commit_stream(commits, 0), 1):
        data = event["data"]
        if event["op"] == "life" and event["actor"] == CONTROLLER and data.get("kind") == "run-start":
            run = data["run"]
            if run in pending:
                # The life projection starts empty. Before its first event,
                # the verified prefix still proves there were no requests.
                depth, _ = review_wait(state, event["at"])
                depths[run] = 0 if depth is None else depth
                pending.remove(run)
        state = apply_event(state, event, prior_events=_LazyEventPrefix(record, commits, 0, sequence - 1))
        if not pending:
            return {"verified_head": commit, "verified_through": sequence, "depths": depths}
    raise ValueError(f"missing verified run-start for {len(pending)} requested run(s)")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="trusted source checkout with its attached journal")
    parser.add_argument("run", nargs="+", help="run IDs from the selected journal cohort")
    args = parser.parse_args(argv)
    try:
        result = run_start_depths(Record(args.repo, checkpoint_dir=None), args.run)
    except ValueError as error:
        parser.exit(2, f"review queue run depth: {error}\n")
    except (OSError, subprocess.CalledProcessError):
        parser.exit(2, "review queue run depth: unable to read the trusted journal\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
