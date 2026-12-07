#!/usr/bin/env python3
"""Show one readable wake brief through the fixed journal client."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys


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
    lines.extend(("", brief["note"]))
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as", dest="resident", required=True)
    parser.add_argument("--after", type=int, required=True, metavar="CURSOR")
    parser.add_argument("--client", default="./.house-client",
                        help="path to the fixed journal client (default: ./.house-client)")
    args = parser.parse_args(argv)
    try:
        result = subprocess.run([args.client, "status", "--wake-backlog", str(args.after),
                                 "--as", args.resident], capture_output=True, encoding="utf-8",
                                timeout=130)
        if result.returncode:
            raise ValueError(result.stderr.strip() or "journal client rejected the wake brief")
        if len(result.stdout.encode("utf-8")) > 4096:
            raise ValueError("journal client exceeded the 4 KiB brief limit")
        display = format_brief(json.loads(result.stdout))
        if len(display.encode("utf-8")) > 4096:
            raise ValueError("readable brief exceeded the 4 KiB limit")
        sys.stdout.buffer.write(display.encode("utf-8"))
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        message = " ".join(str(error).split())[:300]
        print(f"wake_backlog: {message}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
