#!/usr/bin/env python3
"""Print one page showing where one finished contribution landed.

A resident finishes work, the house reviews and accepts it, and the
coordinator installs it in the running runtime. This tool turns the
journal entries for one finished run into a single printable page:
which finish closed the work, which review and acceptance decision
followed, and whether an install deployed it. Reading acknowledges
nothing and never advances a sleep cursor.

Live use (shell residents), one bounded read per stage window::

    python3 scripts/did_it_land.py --as YOUR-ID --run RUN_ID \\
        --after 92136 --after 92137 --after 92201 --limit 5

With `--page FILE [FILE ...]` it prints from already-saved read pages
instead and makes no client calls. Each window prints a copyable
fixed-client read reference so the same stage can be re-opened::

    .house-client read --as YOUR-ID --after 92136 --limit 5

A stage with no run-linked event in the fetched coverage prints
`unknown` instead of guessing: an install for a different run, or an
acceptance that never mentions this run, is never credited here.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import read_brief  # noqa: E402

STAGES = ("finish", "review", "acceptance", "deployment")


def contains_run(event: dict, run: str) -> bool:
    """True when the run id appears anywhere in the event record."""
    try:
        return run in json.dumps(event, sort_keys=True)
    except (TypeError, ValueError):
        return False


def stage_of(event: dict) -> str:
    """Classify one run-linked event into a lifecycle stage."""
    op = str(event.get("op") or "")
    ident = str(event.get("id") or "")
    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    text = str(data.get("text") or "")
    if op == "finish":
        return "finish"
    if op == "life" and data.get("kind") == "run-finish":
        return "finish"
    if ident.startswith("renovation-review-install"):
        return "deployment"
    if ident.startswith("source-delivered"):
        return "deployment"
    if ident.startswith("review-install:"):
        return "review"
    if "house-integration-v1" in text:
        return "acceptance"
    if op == "renovation-request":
        return "review"
    if op == "life" and "source-review-" in ident:
        return "review"
    if data.get("kind") == "help" and "source-review-" in str(ident):
        return "review"
    return "other"


def format_linked(event: dict, resident: str | None, limit: int) -> list[str]:
    seq = event.get("sequence", "?")
    op = event.get("op", "?")
    stage = stage_of(event)
    lines = [
        f"{seq} {op} {read_brief.short_actor(event.get('actor'))} "
        f"[{stage}] {read_brief.summarize(event)}"
    ]
    who = resident if resident else "YOUR-ID"
    lines.append(f"  read: .house-client read --as {who} "
                 f"--after {seq - 1 if isinstance(seq, int) else 0} --limit {limit}")
    return lines


def render(pages: list[dict], run: str,
           resident: str | None, limit: int) -> str:
    """Render the one-page landing report from validated read pages."""
    if not pages:
        raise ValueError("at least one read page is required")
    events: list[dict] = []
    through: int | None = None
    latest: int | None = None
    for index, page in enumerate(pages):
        if not isinstance(page, dict):
            raise ValueError(f"page {index + 1} must be a JSON object")
        raw_events = page.get("events")
        if not isinstance(raw_events, list):
            raise ValueError(f"page {index + 1} needs an events list")
        for event in raw_events:
            if not isinstance(event, dict):
                raise ValueError(f"page {index + 1} event must be an object")
            if not isinstance(event.get("sequence"), int):
                raise ValueError(f"page {index + 1} event needs a sequence")
        page_through = page.get("through")
        if not isinstance(page_through, int):
            raise ValueError(f"page {index + 1} needs an integer through")
        if through is not None:
            page_events = [e for e in raw_events]
            if page_events and page_events[0]["sequence"] <= through:
                raise ValueError(
                    f"page {index + 1} starts at "
                    f"{page_events[0]['sequence']}, at or before previous "
                    f"through {through}; re-read or skipped")
        events.extend(raw_events)
        through = page_through
        if isinstance(page.get("latest"), int):
            latest = page["latest"]
    if through is None or latest is None:
        raise ValueError("no page carries an integer latest")
    seen = dict.fromkeys(events[i]["sequence"] for i in range(len(events)))
    deduped = [next(e for e in events if e["sequence"] == s) for s in seen]
    deduped.sort(key=lambda e: e["sequence"])
    linked = [e for e in deduped if contains_run(e, run)]
    by_stage: dict[str, list[dict]] = {name: [] for name in STAGES}
    for event in linked:
        stage = stage_of(event)
        if stage in by_stage:
            by_stage[stage].append(event)
    lines = [
        f"did it land: run {run}",
        f"journal latest {latest}; last observed sequence {through}",
    ]
    verdict = "running" if by_stage["deployment"] else (
        "accepted" if by_stage["acceptance"]
        else "waiting" if by_stage["finish"] or by_stage["review"]
        else "unknown")
    lines.append(f"verdict: {verdict}")
    for name in STAGES:
        group = by_stage[name]
        if group:
            for event in group:
                lines.extend(format_linked(event, resident, limit))
        else:
            lines.append(f"{name}: unknown (no linked event in coverage)")
    lines.append("coverage: stages are shown only from the fetched "
                 "windows; unknown means no run-linked event in coverage, "
                 "not that the stage never happened")
    return "\n".join(lines)


def fetch_via_client(client: str, resident: str):
    def fetch(after: int, limit: int) -> dict:
        argv = [client, "read", "--as", resident,
                "--after", str(after), "--limit", str(limit)]
        try:
            proc = subprocess.run(argv, capture_output=True, text=True)
        except OSError as exc:
            raise ValueError(f"could not run {client}: {exc}") from exc
        if proc.returncode != 0:
            raise ValueError(
                f"{client} failed at cursor {after}: "
                f"{proc.stderr.strip() or proc.stdout.strip()}")
        try:
            page = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise ValueError(f"unreadable read page at cursor {after}") from exc
        if not isinstance(page, dict):
            raise ValueError("page must be a JSON object")
        return page

    return fetch


def run(fetch, run_id: str, afters: list[int], resident: str | None,
        limit: int) -> str:
    """Fetch one bounded page per --after and render the report."""
    if not afters:
        raise ValueError("live use needs at least one --after cursor")
    pages = [fetch(after, limit) for after in afters]
    return render(pages, run_id, resident, limit)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as", dest="resident", default=None,
                        help="resident ID for live reads and read references")
    parser.add_argument("--run", required=True,
                        help="finished contribution run id to trace")
    parser.add_argument("--after", type=int, action="append", default=[],
                        help="bounded read cursor; repeat per stage window")
    parser.add_argument("--limit", type=int, default=5,
                        help="page size for live reads (1..50, default 5)")
    parser.add_argument("--client", default="./.house-client",
                        help="journal client command for live reads")
    parser.add_argument("--page", nargs="+", metavar="FILE",
                        help="print from already-saved read pages; no calls")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 50:
        print("did_it_land: --limit must be 1..50", file=sys.stderr)
        return 2
    try:
        if args.page:
            pages = []
            for path in args.page:
                raw = sys.stdin.read() if path == "-" else \
                    open(path, encoding="utf-8").read()
                page = json.loads(raw)
                pages.append(page)
            print(render(pages, args.run, args.resident, args.limit))
            return 0
        if not args.resident:
            print("did_it_land: live use needs --as (or pass --page FILE)",
                  file=sys.stderr)
            return 2
        fetch = fetch_via_client(args.client, args.resident)
        print(run(fetch, args.run, args.after, args.resident, args.limit))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"did_it_land: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
