"""Measure an offline status delta against canonical status snapshots.

Pass the target snapshot and at least three older snapshots exported by a
verified reader. This experiment does not open a journal or change the CLI.
"""

import argparse
import json
import sys
from pathlib import Path
from statistics import median


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.status_delta import (
    apply_rows,
    canonical,
    digest,
    frame,
    map_delta,
    reconstruct,
    validate_cursor,
    wire,
)


def load_snapshot(path):
    original = path.read_bytes()
    snapshot = json.loads(original)
    if not isinstance(snapshot, dict) or not {"house_id", "sequence"} <= snapshot.keys():
        raise ValueError(f"{path} is missing the status identity or cursor")
    if canonical(snapshot) != original:
        raise ValueError(f"{path} is not canonical status output")
    return snapshot, original


def measure(target, bases, horizon):
    after, original = load_snapshot(target)
    samples = []
    seen = set()
    for path in bases:
        before, _ = load_snapshot(path)
        delta = frame(before, after, horizon)
        since = delta["since"]
        if since in seen:
            raise ValueError(f"duplicate base cursor {since}")
        seen.add(since)
        payload = wire(delta)
        if reconstruct(before, json.loads(payload)) != original:
            raise ValueError("reconstructed status differs from the original bytes")
        samples.append({
            "since": since, "events": delta["head"] - since,
            "full_bytes": len(original), "delta_bytes": len(payload),
        })
    return {
        "head": after["sequence"], "horizon": horizon, "samples": samples,
        "median_full_bytes": median(row["full_bytes"] for row in samples),
        "median_delta_bytes": median(row["delta_bytes"] for row in samples),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--horizon", type=int, required=True)
    parser.add_argument("target", type=Path)
    parser.add_argument("bases", type=Path, nargs="+")
    args = parser.parse_args()
    if len(args.bases) < 3:
        parser.error("supply at least three distinct base snapshots")
    try:
        report = measure(args.target, args.bases, args.horizon)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
