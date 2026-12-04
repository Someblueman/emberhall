"""Measure an offline status delta against canonical status snapshots.

Pass the target snapshot and at least three older snapshots exported by a
verified reader. This experiment does not open a journal or change the CLI.
"""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median


def canonical(status):
    """Match the normal status command's stdout, including its newline."""
    return (json.dumps(status, indent=2, sort_keys=True) + "\n").encode("utf-8")


def wire(delta):
    return (json.dumps(delta, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def digest(status):
    return hashlib.sha256(canonical(status)).hexdigest()


def validate_cursor(since, head, horizon):
    if any(type(value) is not int for value in (since, head, horizon)):
        raise ValueError("status cursors must be integers")
    if not 0 <= horizon <= head or not 0 <= since <= head:
        raise ValueError("invalid status cursor")
    if since < horizon:
        raise ValueError("status cursor is older than the fallback horizon; request full status")


def map_delta(before, after):
    patch = {"upsert": {}, "delete": sorted(before.keys() - after.keys())}
    nested = {}
    for key, value in after.items():
        previous = before.get(key)
        if isinstance(previous, dict) and isinstance(value, dict):
            child = map_delta(previous, value)
            if child:
                if len(wire(child)) < len(wire(value)):
                    nested[key] = child
                else:
                    patch["upsert"][key] = value
        # Membership distinguishes a new null from an absent key. JSON
        # distinguishes booleans from numbers even when Python equality doesn't.
        elif key not in before or wire(value) != wire(previous):
            patch["upsert"][key] = value
    if nested:
        patch["rows"] = nested
    return patch if any(patch.values()) else None


def frame(before, after, horizon):
    since, head = before["sequence"], after["sequence"]
    validate_cursor(since, head, horizon)
    if before["house_id"] != after["house_id"]:
        raise ValueError("status snapshots belong to different houses")
    removed = sorted(before.keys() - after.keys())
    replaced = {}
    rows = {}
    for key, value in after.items():
        previous = before.get(key)
        if isinstance(previous, dict) and isinstance(value, dict):
            patch = map_delta(previous, value)
            if patch:
                rows[key] = patch
        elif key != "sequence" and (key not in before or wire(previous) != wire(value)):
            replaced[key] = value
    return {
        "since": since, "head": head, "horizon": horizon,
        "base_sha256": digest(before), "head_sha256": digest(after),
        "removed": removed, "replaced": replaced, "rows": rows,
    }


def apply_rows(before, patch):
    deleted = set(patch["delete"])
    section = {row: value for row, value in before.items() if row not in deleted}
    section.update(patch["upsert"])
    for key, child in patch.get("rows", {}).items():
        section[key] = apply_rows(section[key], child)
    return section


def reconstruct(before, delta):
    """Apply a frame to the exact saved snapshot and verify the target bytes."""
    validate_cursor(delta["since"], delta["head"], delta["horizon"])
    if before["sequence"] != delta["since"] or digest(before) != delta["base_sha256"]:
        raise ValueError("status delta does not match the saved snapshot")
    result = {key: value for key, value in before.items() if key not in delta["removed"]}
    result.update(delta["replaced"])
    for key, patch in delta["rows"].items():
        result[key] = apply_rows(result[key], patch)
    result["sequence"] = delta["head"]
    output = canonical(result)
    if hashlib.sha256(output).hexdigest() != delta["head_sha256"]:
        raise ValueError("reconstructed status does not match the target snapshot")
    return output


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
