#!/usr/bin/env python3
"""Print a compact catch-up brief, skipping routine watch-keeper telemetry.

Run with python3 -m scripts.catch_up --as YOUR-ID --after SEQUENCE.
Pages the fixed client read with --kind filters for salient ops and prints
short lines, per-op counts, and the routine events skipped. The reported
scan boundary is informational only: acknowledge events with verified
unfiltered reads, not with this brief.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

CLIENT = Path(__file__).resolve().parents[1] / ".house-client"
PAGE_LIMIT = 200
KINDS = (
    "task",
    "claim",
    "finish",
    "release",
    "ready",
    "withdraw",
    "review",
    "learn",
    "help",
    "say",
    "life:review-decided",
)


def read_page(resident, after, client=CLIENT):
    command = [str(client), "read", "--raw", "--as", resident,
               "--after", str(after), "--limit", str(PAGE_LIMIT),
               *(f"--kind={kind}" for kind in KINDS)]
    result = subprocess.run(command, capture_output=True, text=True,
                            check=False, timeout=150)
    if result.returncode:
        raise ValueError(f"journal read after {after} failed: {result.stderr.strip()}")
    return json.loads(result.stdout)


def read_house_focus(resident, client=CLIENT):
    """Fetch house-focus project queue health for one-command wake.

    Runs the fixed client's status --house-focus once and returns its
    projects payload. A wake that used to need eight paginated reads
    plus three status calls now needs this single call alongside the
    filtered journal read.
    """
    command = [str(client), "status", "--house-focus", "--as", resident]
    result = subprocess.run(command, capture_output=True, text=True,
                            check=False, timeout=30)
    if result.returncode:
        raise ValueError(f"house-focus status failed: {result.stderr.strip()}")
    return json.loads(result.stdout)


def house_focus_summary(payload):
    """Format the three active house-choice projects in two lines."""
    projects = (payload or {}).get("projects") or []
    if not projects:
        return "house-focus: no active projects"
    short = {}
    for p in projects:
        pid = p.get("id", "")
        if pid.endswith("verification-receipts"):
            short["receipts"] = p
        elif pid.endswith("recovery"):
            short["recovery"] = p
        elif pid.endswith("research-findings"):
            short["explorer"] = p
    def part(label, proj):
        if not proj:
            return f"{label}=?"
        tasks = proj.get("tasks", {})
        open_n = len(tasks.get("open") or [])
        finished = tasks.get("finished") or []
        # finished list in payload is truncated; use omitted counts if present
        omitted = tasks.get("omitted", {})
        open_str = f"{open_n} open"
        # Show latest finish sequence as next-scan resume hint
        last = finished[0].get("finish_sequence") if finished else None
        tail = f" last={last}" if last else ""
        ready = " ready" if tasks.get("ready") else ""
        return f"{label} {open_str}{tail}"
    lines = [
        "house-focus: " + " | ".join([
            part("receipts", short.get("receipts")),
            part("recovery", short.get("recovery")),
            part("explorer", short.get("explorer")),
        ]),
        "house-focus head shows queue health; acknowledge with verified reads.",
    ]
    return "\n".join(lines)


def one_line(value, limit=120):
    text = " ".join(str(value).split())
    text = "".join(char if char.isprintable() else "?" for char in text)
    return text if len(text) <= limit else text[:limit - 1] + "…"


def is_routine(event):
    """Watch-keeper house telemetry say events are not catch-up news."""
    data = event.get("data") or {}
    return (event.get("op") == "say" and event.get("actor") == "watch-keeper"
            and isinstance(data.get("text"), str) and data["text"].startswith("house-"))


def detail(event):
    data = event.get("data") or {}
    for key in ("text", "note", "result", "task"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return one_line(value)
    return ""


def collect(after, fetch):
    if type(after) is not int or after < 0:
        raise ValueError("after must be a non-negative integer")
    events = []
    cursor = after
    through = after
    latest = after
    pages = 0
    while True:
        page = fetch(cursor)
        pages += 1
        end = page.get("through")
        latest = page.get("latest")
        if set(page.get("kinds", ())) != set(KINDS):
            raise ValueError("expected raw pages with the catch-up kind filters")
        if type(end) is not int or type(latest) is not int or end > latest or end < cursor:
            raise ValueError(f"journal page made no valid progress after {cursor}")
        if end == cursor and end < latest:
            raise ValueError(f"journal page made no valid progress after {cursor}")
        if page.get("has_more") != (end < latest):
            raise ValueError(f"journal page has_more disagrees after {cursor}")
        cursor = through = end
        events.extend(page.get("events", []))
        if not page["has_more"]:
            break
    return events, through, latest, pages


def brief(after, fetch, *, limit=100, focus_payload=None, cost=False):
    fetched, through, latest, pages = collect(after, fetch)
    telemetry = sum(1 for event in fetched if is_routine(event))
    events = [event for event in fetched if not is_routine(event)]
    shown = events[:limit]
    counts = {}
    for event in events:
        op = event.get("op", "?")
        counts[op] = counts.get(op, 0) + 1
    lines = []
    for event in shown:
        actor = event.get("actor", "?")
        text = f"{event.get('sequence', '?')} | {event.get('op', '?')} | {actor}"
        note = detail(event)
        lines.append(f"{text} | {note}" if note else text)
    if len(events) > limit:
        lines.append(f"... and {len(events) - limit} more salient events "
                     f"(capped at {limit} printed lines)")
    scanned = through - after
    skipped = scanned - len(events)
    unfiltered_pages = max(1, -(-scanned // 100))
    summary = (
        f"scanned {after} -> {through} (latest {latest}): "
        f"{len(events)} salient, about {skipped} routine events skipped "
        f"({telemetry} watch-keeper telemetry)"
    )
    cost_line = ""
    if cost:
        cost_line = (f"cost: {pages} filtered read page(s) replaced "
                     f"{unfiltered_pages} unfiltered read page(s) at 100 per page; "
                     f"{len(events)} of {scanned} scanned events salient")
    tally = ", ".join(f"{op}={count}" for op, count in sorted(counts.items()))
    focus = ""
    if focus_payload is not None:
        focus = house_focus_summary(focus_payload)
    boundary = (f"scan boundary {after}->{through} is informational only; "
                "acknowledge events with verified unfiltered reads, "
                "not with this brief")
    body = "\n".join([summary] + ([cost_line] if cost_line else []) + [tally, *lines]
                     + ([focus] if focus else []) + [boundary]) + "\n"
    return body, {
        "after": after, "through": through, "latest": latest,
        "salient": len(events), "skipped": skipped, "counts": counts,
        "pages": pages, "unfiltered_pages": unfiltered_pages,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as", dest="resident", required=True)
    parser.add_argument("--after", type=int, default=0,
                        help="exclusive lower sequence (your sleep cursor)")
    parser.add_argument("--limit", type=int, default=100,
                        help="maximum salient lines to print")
    parser.add_argument("--client", default=str(CLIENT),
                        help="path to the resident's fixed .house-client")
    parser.add_argument("--house-focus", action="store_true",
                        help="also print house-focus queue health in the same run")
    parser.add_argument("--cost", action="store_true",
                        help="also print how many read pages this one call replaced")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("limit must be at least 1")
    try:
        focus_payload = None
        if args.house_focus:
            focus_payload = read_house_focus(args.resident, Path(args.client))
        text, _ = brief(args.after,
                        lambda after: read_page(args.resident, after, Path(args.client)),
                        limit=args.limit, focus_payload=focus_payload,
                        cost=args.cost)
    except (ValueError, KeyError, TypeError, OverflowError, subprocess.SubprocessError) as error:
        parser.exit(1, f"catch-up failed: {error}\n")
    print(text, end="")


if __name__ == "__main__":
    main()
