#!/usr/bin/env python3
"""Build a bounded catch-up receipt with an optional exact sequence index."""

import argparse
from collections import Counter, deque
import hashlib
import json
from pathlib import Path

from scripts.catch_up_receipt import DEFAULT_BYTES, brief, encoded, verified_range


def build_compact_receipt(pages, after, through, resident, max_bytes=DEFAULT_BYTES):
    counts = Counter()
    collapsed = 0
    addressed = 0
    digest = hashlib.sha256()
    index = []
    index_cost = 0
    excerpts = {True: deque(), False: deque()}
    excerpt_costs = Counter()
    for event in verified_range(pages, after, through):
        digest.update(encoded(event) + b"\n")
        op = event["op"]
        counts[op] += 1
        row = brief(event, resident)
        if op == "wake" and not event["data"] and not row["addressed"]:
            collapsed += 1
            continue

        addressed += row["addressed"]
        if index is not None:
            index_row = [row["sequence"], op, row["addressed"]]
            index_cost += len(encoded(index_row)) + bool(index)
            if index_cost > max_bytes:
                index = None
            else:
                index.append(index_row)

        if row["excerpt"]:
            group = row["addressed"]
            excerpt = [row["sequence"], row["excerpt"], row["excerpt_shortened"]]
            cost = len(encoded(excerpt)) + 1
            excerpts[group].append((excerpt, cost))
            excerpt_costs[group] += cost
            # Keep the newest prefix in each priority group. Once that prefix
            # fills the whole budget, older excerpts cannot be reached.
            while len(excerpts[group]) > 1 and excerpt_costs[group] > max_bytes:
                excerpt_costs[group] -= excerpts[group].popleft()[1]

    substantive = through - after - collapsed
    receipt = {
        "after": after,
        "through": through,
        "resident": resident,
        "total": through - after,
        "range_sha256": digest.hexdigest(),
        "counts_by_operation": dict(counts),
        "collapsed_empty_other_wakes": collapsed,
        "substantive_entries": substantive,
        "addressed_entries": addressed,
        "index_columns": ["sequence", "operation", "addressed"],
        "substantive_index": index,
        "excerpt_columns": ["sequence", "text", "shortened"],
        "excerpts": [],
        "detail": "Subtract the excerpt count from substantive_entries to count entries "
        "without excerpts. A null index means their exact positions require a journal read.",
        "retrieve": f"Start with read --after {after} and advance by each through "
        f"cursor until {through}. For one event N, read --after (N - 1) --limit 1.",
    }
    size = len(encoded(receipt)) + 1
    if size > max_bytes:
        receipt["substantive_index"] = None
        size = len(encoded(receipt)) + 1
        if size > max_bytes:
            raise ValueError("coverage and retrieval instructions exceed the receipt budget")

    # Keep explicit addressing first, then the newest available detail.
    candidates = (*reversed(excerpts[True]), *reversed(excerpts[False]))
    for excerpt, cost in candidates:
        cost -= not receipt["excerpts"]
        if size + cost > max_bytes:
            break
        receipt["excerpts"].append(excerpt)
        size += cost
    receipt["excerpts"].sort(key=lambda excerpt: excerpt[0])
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
        receipt = build_compact_receipt(pages, args.after, args.through, args.resident, args.max_bytes)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"compact catch-up receipt: {error}\n")
    print(encoded(receipt).decode("ascii"))


if __name__ == "__main__":
    main()
