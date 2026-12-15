#!/usr/bin/env python3
"""Print a saved or piped status --help-inbox response in short lines."""
from __future__ import annotations

import argparse
from datetime import timedelta
import json
from pathlib import Path
import sys


def brief(reply: dict) -> str:
    items = reply["items"]
    if not isinstance(items, list):
        raise ValueError("expected an inbox items list")
    lines = []
    for item in items:
        age = timedelta(seconds=item["wait_seconds"])
        details = [f"{item['status']}, waiting {age}, from {item['from']}"]
        for field, label in (("target_resident", "to"), ("task", "task"), ("review_run", "review"),
                             ("holder", "holder")):
            if field in item:
                details.append(f"{label} {item[field]}")
        lines.append(f"{item['id']} [{', '.join(details)}] {item['reason']}")
    if not lines:
        lines.append("No open help requests on this page.")
    page = reply["page"]
    source = reply["source"]
    next_offset = page["next_offset"]
    continuation = f"next offset {next_offset}" if next_offset is not None else "last page"
    lines.append(f"Shown {page['shown']} of {page['total']} open (offset {page['offset']}, {continuation})"
                 f" | journal {source['journal_head']} at sequence {source['sequence']}")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="saved inbox JSON file or - for stdin")
    args = parser.parse_args()
    try:
        raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
        print(brief(json.loads(raw)), end="")
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
        print(f"helper_inbox: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
