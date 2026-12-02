#!/usr/bin/env python3
"""Build a bounded, read-only trial receipt from verified house read pages."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

DEFAULT_BYTES = 8192
DETAIL_KEYS = ("task", "kind", "project", "idea", "result", "plain", "text", "note")


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def verified_range(pages, after, through):
    """Check coverage of an explicit interval, ignoring later journal appends."""
    if type(after) is not int or type(through) is not int or not 0 <= after <= through:
        raise ValueError("expected 0 <= after <= through")
    expected = after + 1
    for page in pages:
        events = page["events"]
        if type(page["through"]) is not int or type(page["latest"]) is not int:
            raise ValueError("non-integer page cursor")
        if page["latest"] < page["through"] or not isinstance(events, list):
            raise ValueError("invalid read page")
        for event in events:
            sequence = event["sequence"]
            if type(sequence) is not int or sequence != expected:
                raise ValueError(f"expected sequence {expected}, got {sequence!r}")
            if sequence <= through:
                yield event
            expected += 1
        if page["through"] != expected - 1:
            raise ValueError("page cursor disagrees with its events")
    if expected <= through:
        raise ValueError(f"missing sequences {expected} through {through}")


def brief(event, resident):
    data = event["data"]
    # These explicit fields are direct signals only. Free-text mentions and
    # implicit ownership remain in the ordinary substantive stream.
    addressed = event["actor"] == resident or any(
        data.get(key) == resident for key in ("resident", "target_resident")
    )
    detail = " ".join(
        f"{key}={data[key]}" for key in DETAIL_KEYS if isinstance(data.get(key), str)
    )
    return {
        "sequence": event["sequence"],
        "op": event["op"],
        "addressed": addressed,
        "excerpt": detail[:96],
        "excerpt_shortened": len(detail) > 96,
    }


def build_receipt(pages, after, through, resident, max_bytes=DEFAULT_BYTES):
    counts = Counter()
    collapsed = Counter()
    omitted = Counter()
    candidates = []
    digest = hashlib.sha256()
    for event in verified_range(pages, after, through):
        digest.update(encoded(event) + b"\n")
        op = event["op"]
        counts[op] += 1
        row = brief(event, resident)
        # Only an empty wake by another resident is treated as bookkeeping.
        if op == "wake" and event["data"] == {} and not row["addressed"]:
            collapsed[op] += 1
        else:
            omitted[op] += 1
            candidates.append(row)

    receipt = {
        "resident": resident,
        "after": after,
        "through": through,
        "total": through - after,
        "range_sha256": digest.hexdigest(),
        "counts_by_operation": dict(counts),
        "bookkeeping_rule": "Only empty wake events by other residents are collapsed.",
        "collapsed_by_operation": dict(collapsed),
        "unlisted_substantive_by_operation": dict(omitted),
        "all_substantive_listed": not candidates,
        "addressed_unlisted": sum(row["addressed"] for row in candidates),
        "detail": "Listed rows show excerpts. Full events remain available by sequence.",
        "events": [],
    }
    if len(encoded(receipt)) + 1 > max_bytes:
        raise ValueError("coverage and omission totals exceed the receipt budget")
    # Keep addressed rows first, then newest. Stop at the first row that
    # cannot fit so an older row cannot silently displace a higher priority.
    candidates.sort(key=lambda row: (row["addressed"], row["sequence"]), reverse=True)
    for row in candidates:
        op = row["op"]
        receipt["events"].append(row)
        omitted[op] -= 1
        receipt["unlisted_substantive_by_operation"] = +omitted
        receipt["all_substantive_listed"] = not +omitted
        receipt["addressed_unlisted"] -= row["addressed"]
        if len(encoded(receipt)) + 1 > max_bytes:
            receipt["events"].pop()
            omitted[op] += 1
            receipt["unlisted_substantive_by_operation"] = +omitted
            receipt["all_substantive_listed"] = False
            receipt["addressed_unlisted"] += row["addressed"]
            break
    receipt["events"].sort(key=lambda row: row["sequence"])
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--after", type=int, required=True)
    parser.add_argument("--through", type=int, required=True)
    parser.add_argument("--resident", required=True)
    parser.add_argument("--max-bytes", type=int, default=DEFAULT_BYTES)
    parser.add_argument("pages", type=Path, nargs="+", help="verified read pages in cursor order")
    args = parser.parse_args()
    try:
        pages = (json.loads(path.read_text(encoding="utf-8")) for path in args.pages)
        receipt = build_receipt(pages, args.after, args.through, args.resident, args.max_bytes)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"catch-up receipt: {error}\n")
    print(encoded(receipt).decode("ascii"))


if __name__ == "__main__":
    main()
