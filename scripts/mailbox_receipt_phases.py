#!/usr/bin/env python3
"""Separate saved mailbox receipt intervals; never opens a journal or sends a request."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import statistics

LIMIT = 4_000_000
FIELDS = {"request_key", "queued_at", "first_seen", "response_ready_at"}
KEY = re.compile(r"[0-9a-f]{64}\Z")


def number(value: object) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def union(intervals: list[tuple[float, float]]) -> float:
    """Measure elapsed coverage, counting overlapping intervals once."""
    total = 0.0
    end = None
    for start, stop in sorted(intervals):
        if end is None or start > end:
            total += stop - start
        elif stop > end:
            total += stop - end
        end = stop if end is None else max(end, stop)
    if not number(total):
        raise ValueError("interval coverage must be finite")
    return total


def analyze(receipts: object, wall: object = None) -> dict:
    if not isinstance(receipts, list) or not 1 <= len(receipts) <= 10000:
        raise ValueError("require one to ten thousand projected receipts")
    seen = set()
    rows, queued, serving, complete = [], [], [], []
    for item in receipts:
        if not isinstance(item, dict) or set(item) != FIELDS:
            raise ValueError("receipt requires only identity and three timestamp fields")
        key = item["request_key"]
        if not isinstance(key, str) or not KEY.fullmatch(key) or key in seen:
            raise ValueError("receipt identities must be unique lowercase SHA256 keys")
        seen.add(key)
        q, first, ready = (item[k] for k in ("queued_at", "first_seen", "response_ready_at"))
        if not all(number(v) for v in (q, first, ready)) or not 0 <= q <= first <= ready:
            raise ValueError("receipt timestamps must be finite, nonnegative and ordered")
        # Huge JSON integers may be finite but cannot be represented by a float.
        duration = ready - q
        if not number(duration):
            raise ValueError("receipt duration must be finite")
        rows.append({"request_key": key, "queue_seconds": first - q,
                     "service_seconds": ready - first, "receipt_seconds": duration})
        queued.append((q, first)); serving.append((first, ready)); complete.append((q, ready))
    if wall is not None:
        if not isinstance(wall, dict) or set(wall) != seen:
            raise ValueError("wall measurements must match every receipt identity exactly")
        for row in rows:
            value = wall[row["request_key"]]
            if not number(value) or value <= 0 or value < row["receipt_seconds"]:
                raise ValueError("wall seconds must be finite, positive and cover the receipt")
            row.update(wall_seconds=value, other_wall_seconds=value - row["receipt_seconds"])
    rows.sort(key=lambda row: row["request_key"])
    return {
        "kind": "saved mailbox receipt phases", "version": 1, "requests": rows,
        "request_count": len(rows),
        "receipt_union_seconds": union(complete), "queue_union_seconds": union(queued),
        "service_union_seconds": union(serving),
        "median_queue_seconds": statistics.median(r["queue_seconds"] for r in rows),
        "max_queue_seconds": max(r["queue_seconds"] for r in rows),
        "median_service_seconds": statistics.median(r["service_seconds"] for r in rows),
        "installed_acceptance": False,
        "limits": ("Saved wall-clock boundaries only. Service includes dispatch and receipt writing; "
                   "other wall combines startup, polling and delivery. Phase unions can overlap each "
                   "other and must not be added. No replay counts, causal coordinator phase, "
                   "historical speedup or fairness guarantee is inferred."),
    }


def read_json(path: Path) -> tuple[object, str]:
    with path.open("rb") as stream:
        body = stream.read(LIMIT + 1)
    if len(body) > LIMIT:
        raise ValueError("input exceeds byte limit")
    return json.loads(body), hashlib.sha256(body).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipts", type=Path, required=True,
                        help="JSON list: request_key, queued_at, first_seen, response_ready_at only")
    parser.add_argument("--wall", type=Path, help="optional JSON object of request_key to client wall seconds")
    parser.add_argument("--output", type=Path, required=True, help="new report file; existing files are preserved")
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError("output already exists")
        receipts, receipt_hash = read_json(args.receipts)
        wall, wall_hash = read_json(args.wall) if args.wall else (None, None)
        result = analyze(receipts, wall)
        result["receipt_projection_sha256"] = receipt_hash
        if wall_hash is not None:
            result["wall_projection_sha256"] = wall_hash
        with args.output.open("x") as stream:
            json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
        print(json.dumps({k: result[k] for k in (
            "request_count", "receipt_union_seconds", "max_queue_seconds", "installed_acceptance")}))
        return 0
    except (OSError, ValueError, TypeError, OverflowError):
        # Never echo private input, payload fields, filesystem paths or decoder excerpts.
        parser.exit(2, "receipt phases: invalid input or unavailable new output; no acceptance claimed\n")


if __name__ == "__main__":
    raise SystemExit(main())
