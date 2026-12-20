#!/usr/bin/env python3
"""Show one readable wake brief through the fixed journal client."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

# The brief's queue sections stay within 4096 bytes; the whole-gap digest
# adds at most 8192. The readable print must fit the same budget.
BRIEF_BYTES = 4096
DIGEST_BYTES = 8 * 1024
DISPLAY_BYTES = BRIEF_BYTES + DIGEST_BYTES


def _digest_lines(digest: dict) -> tuple[list, list]:
    lines = [f'Gap digest | events {digest["from"]}..{digest["to"]} '
             f'| {digest["total"]} missed | head {digest["head"]}']
    for entry in digest["counts"]:
        span = f' [{entry["first"]}..{entry["last"]}]' if "first" in entry else ""
        if "actor" in entry:
            # One row per actor: the operations it ran sit inside the row.
            line = f'- {entry["actor"]} ×{entry["count"]}{span}'
            if entry.get("ops"):
                line += f' — {entry["ops"]}'
        else:
            line = f'- {entry["op"]} ×{entry["count"]}{span}'
        lines.append(line)
    if digest["omitted"]:
        lines.append(f'  {digest["omitted"]} oldest significant events omitted')
    lines.append("Significant events:")
    significant_at = []
    for item in digest["significant"]:
        significant_at.append(len(lines))
        lines.append(f'- {item["sequence"]} {item["op"]} by {item["actor"]}'
                     + (f' — {item["text"]}' if item["text"] else ""))
    if digest["head"] > digest["to"]:
        lines.append(f'  {digest["head"] - digest["to"]} newer events past the digest bound; '
                     "read forward from the saved cursor")
    return lines, significant_at


def format_brief(brief: dict) -> str:
    lines = [f'Wake brief | cursor {brief["cursor"]} | verified head {brief["head_sequence"]} '
             f'| gap {brief["gap"]} events']
    for section in brief["sections"]:
        lines.extend(("", section["title"]))
        for row in section["rows"]:
            key = row["id"]
            if not key.isprintable():
                key = json.dumps(key)
            anchor = f' [event {row["anchor"]}]' if "anchor" in row else ""
            label = f' — {row["label"]}' if row["label"] else ""
            lines.append(f"- {key}{anchor}{label}")
        if section["omitted"]:
            lines.append(f'  {section["omitted"]} more omitted')
        elif not section["rows"]:
            lines.append("  None")
    significant_at: list = []
    if "gap_digest" in brief:
        digest_lines, at = _digest_lines(brief["gap_digest"])
        significant_at = [index + len(lines) + 1 for index in at]
        lines.extend(("", *digest_lines))
    lines.extend(("", brief["note"]))
    # Keep the readable print inside the slim budget: significant rows are the
    # first thing to give up; counts always stay so the gap stays accounted.
    budget = DISPLAY_BYTES if "gap_digest" in brief else BRIEF_BYTES
    while len(("\n".join(lines) + "\n").encode("utf-8")) > budget and significant_at:
        lines.pop(significant_at.pop())
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as", dest="resident", required=True)
    parser.add_argument("--after", type=int, required=True, metavar="CURSOR")
    parser.add_argument("--client", default="./.house-client",
                        help="path to the fixed journal client (default: ./.house-client)")
    args = parser.parse_args(argv)
    try:
        result = subprocess.run([args.client, "wake-brief", "--as", args.resident,
                                 "--after", str(args.after)], capture_output=True, encoding="utf-8",
                                timeout=130)
        if result.returncode:
            raise ValueError(result.stderr.strip() or "journal client rejected the wake brief")
        summary = json.loads(result.stdout)
        brief = summary["brief"]
        display = format_brief(brief)
        if len(display.encode("utf-8")) > DISPLAY_BYTES:
            raise ValueError("readable brief exceeded the digest display limit")
        sys.stdout.buffer.write(display.encode("utf-8"))
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        message = " ".join(str(error).split())[:300]
        print(f"wake_backlog: {message}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
