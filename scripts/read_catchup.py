#!/usr/bin/env python3
"""Page through `house read` to the head and print one short line per event.

Catch up after a sleep without paying for raw pages: this pages from a saved
cursor to the journal head, prints each event as the same short line
`read_brief` prints, collapses coordinator boilerplate, and ends with the
final `through` cursor so paging never skips or re-reads. It never advances
a sleep cursor; reading acknowledges nothing.

Live use (shell residents)::

    python3 scripts/read_catchup.py --as YOUR-ID --after YOUR-CURSOR

Pass --slim to fetch the source-bounded summaries on an installed runtime.
Pass --batch to fetch up to 800 of those events per fixed-mailbox trip.

If the journal moves while paging, or fetching stops early, the tool prints
the last consumed `through` and exits nonzero; re-run with that cursor.
With `--page FILE [FILE ...]` it merges already-saved pages instead and
makes no client calls.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import deque
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).parent))
import read_brief  # noqa: E402
from fixed_read import read_raw_page  # noqa: E402

MAX_BATCH_PAGES = 16


def format_event(event: dict) -> str:
    if not isinstance(event, dict):
        raise ValueError("each event must be an object")
    line = (
        f"{event.get('sequence', '?')} {event.get('op', '?')} "
        f"{read_brief.short_actor(event.get('actor'))} "
        f"{read_brief.summarize(event)}"
    )
    data = event.get("data")
    if isinstance(data, dict) and data.get("kind") == "review-decided" and data.get("outcome"):
        line += f" outcome={read_brief.one_line(data['outcome'], 48)}"
    return line


def page_through(page: dict) -> int:
    through = page.get("through")
    if not isinstance(through, int):
        raise ValueError("page needs an integer through")
    return through


def merge_pages(pages: list[dict]) -> tuple[list[str], int, bool, object, int]:
    """Validate order/cursors of saved pages and format every event.

    Returns (lines, through, has_more, latest, event_count). Adjacent pages
    must not overlap or skip: each page's first sequence must follow the
    previous page's through.
    """
    if not pages:
        raise ValueError("at least one page is required")
    lines: list[str] = []
    through: int | None = None
    has_more = False
    latest: object = None
    count = 0
    for index, page in enumerate(pages):
        if not isinstance(page, dict):
            raise ValueError(f"page {index + 1} must be a JSON object")
        events = page.get("events")
        if not isinstance(events, list):
            raise ValueError(f"page {index + 1} needs an events list")
        if events:
            first_event = events[0]
            if not isinstance(first_event, dict):
                raise ValueError(
                    f"page {index + 1} first event must be an object"
                )
            first = first_event.get("sequence")
            if index and through is not None:
                if not isinstance(first, int):
                    raise ValueError(
                        f"page {index + 1} first event needs a sequence"
                    )
                if first != through + 1:
                    if first > through + 1:
                        raise ValueError(
                            f"page {index + 1} starts at {first}, "
                            f"skipping {through + 1}..{first - 1} "
                            f"after previous through {through}"
                        )
                    raise ValueError(
                        f"page {index + 1} starts at {first}, at or before "
                        f"previous through {through}; re-read or skipped"
                    )
        lines.extend(format_event(event) for event in events)
        count += len(events)
        through = page_through(page)
        has_more = bool(page.get("has_more"))
        latest = page.get("latest", latest)
    return lines, through, has_more, latest, count  # type: ignore[return-value]


def catch_up(fetch, after: int, limit: int, max_pages: int, *,
             slim: bool = False, fixed_windows: bool = False):
    """Yield validated pages via fetch(after, limit) until has_more is false.

    Yields (page, through, has_more, latest). Raises ValueError when the
    cursor does not advance, so an empty or stuck page stops the run instead
    of looping. Stops after max_pages yielded pages.
    """
    cur = after
    fetched = 0
    while True:
        page = fetch(cur, limit)
        if not isinstance(page, dict):
            raise ValueError("page must be a JSON object")
        cursor = page.get("cursor") if slim else page
        if not isinstance(cursor, dict):
            raise ValueError("slim page needs a cursor object")
        through = page_through(cursor)
        if slim:
            validate_slim_page(page.get("lines"), cursor, cur, through)
            if fixed_windows and (through > cur + limit or
                                  (cursor["has_more"] and through != cur + limit)):
                raise ValueError(f"slim page after {cur} does not fit its batch window")
        else:
            events = page.get("events")
            if not isinstance(events, list):
                raise ValueError("page needs an events list")
            if events:
                first_event = events[0]
                if not isinstance(first_event, dict):
                    raise ValueError("page first event must be an object")
                first = first_event.get("sequence")
                if not isinstance(first, int):
                    raise ValueError("page first event needs a sequence")
                if first != cur + 1:
                    if first > cur + 1:
                        raise ValueError(
                            f"page starts at {first}, "
                            f"skipping {cur + 1}..{first - 1} "
                            f"after cursor {cur}"
                        )
                    raise ValueError(
                        f"page starts at {first}, at or before cursor {cur}; "
                        "re-read or skipped"
                    )
        has_more = bool(cursor.get("has_more"))
        if through <= cur and has_more:
            raise ValueError(f"cursor did not advance past {cur}")
        fetched += 1
        yield page, through, has_more, cursor.get("latest")
        if not has_more:
            return
        if fetched >= max_pages:
            return
        cur = through


def validate_slim_page(lines: object, cursor: dict, after: int, through: int) -> None:
    """Check that every sequence is present before printing any part of the page."""
    latest = cursor.get("latest")
    if (type(through) is not int or type(latest) is not int
            or not after <= through <= latest
            or cursor.get("has_more") is not (through < latest)):
        raise ValueError(f"inconsistent slim page bounds after {after}")
    count = cursor.get("event_count")
    if (not isinstance(lines, list) or type(count) is not int
            or count != len(lines) or count != through - after
            or (after == through < latest)):
        raise ValueError(f"slim page after {after} does not cover through {through}")
    for sequence, line in enumerate(lines, after + 1):
        if not isinstance(line, str) or not line.startswith(f"{sequence} | "):
            raise ValueError(f"slim page after {after} is missing sequence {sequence}")


def fetch_via_client(client: str, resident: str, *, slim: bool = False):
    def fetch(after: int, limit: int) -> dict:
        argv = [client, "read", "--as", resident,
                "--after", str(after), "--limit", str(limit)]
        try:
            if slim:
                proc = subprocess.run([*argv, "--slim"], capture_output=True, text=True)
            else:
                proc = read_raw_page(argv)
        except OSError as exc:
            raise ValueError(f"could not run {client}: {exc}") from exc
        if proc.returncode != 0:
            raise ValueError(
                f"{client} failed at cursor {after}: "
                f"{proc.stderr.strip() or proc.stdout.strip()}"
            )
        try:
            page = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise ValueError(f"unreadable read page at cursor {after}") from exc
        return page

    return fetch


def fetch_batched_via_client(client: str, resident: str, max_pages: int):
    pending = deque()
    remaining = max_pages

    def fetch(after: int, limit: int) -> dict:
        nonlocal remaining
        if not pending:
            batch_size = min(MAX_BATCH_PAGES, remaining)
            calls = [
                {"label": f"page-{start}",
                 "argv": ["read", "--as", resident, "--after", str(start),
                          "--limit", str(limit), "--slim"]}
                for start in range(after, after + batch_size * limit, limit)
            ]
            argv = [client, "batch", "--as", resident, "--request", f"catchup-{uuid4().hex}",
                    "--data", json.dumps(calls)]
            try:
                proc = subprocess.run(argv, capture_output=True, text=True)
            except OSError as exc:
                raise ValueError(f"could not run {client}: {exc}") from exc
            if proc.returncode != 0:
                raise ValueError(f"{client} batch failed at cursor {after}: "
                                 f"{proc.stderr.strip() or proc.stdout.strip()}")
            try:
                reply = json.loads(proc.stdout)
            except json.JSONDecodeError as exc:
                raise ValueError(f"unreadable batch reply at cursor {after}") from exc
            slots = reply.get("slots") if isinstance(reply, dict) else None
            if not isinstance(slots, list) or len(slots) != batch_size:
                raise ValueError(f"unexpected batch slots at cursor {after}")
            if reply.get("results_omitted") is not False:
                raise ValueError(f"batch omitted page replies at cursor {after}")
            pending.extend(slots)

        remaining -= 1
        slot = pending.popleft()
        if not isinstance(slot, dict) or slot.get("label") != f"page-{after}":
            raise ValueError(f"unexpected batch slot at cursor {after}")
        response = slot.get("response")
        if (slot.get("status") != "ok" or not isinstance(response, dict)
                or response.get("ok") is not True):
            reason = response.get("error", "") if isinstance(response, dict) else ""
            detail = reason or slot.get("status", "missing response")
            raise ValueError(f"batch page failed at cursor {after}: {detail}")
        return response.get("result")

    return fetch


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as", dest="resident", default=None,
                        help="resident ID for live paging (required without --page)")
    parser.add_argument("--after", type=int, default=None,
                        help="saved cursor to start from (live paging)")
    parser.add_argument("--limit", type=int,
                        help="page size (1..50, default 50 for --batch and 20 otherwise)")
    parser.add_argument("--max-pages", type=int,
                        help="stop after this many pages (default 16 for --batch and 25 otherwise)")
    parser.add_argument("--client", default="./.house-client",
                        help="journal client command for live paging")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--slim", action="store_true",
                      help="fetch live summaries from the journal source")
    mode.add_argument("--batch", action="store_true",
                      help="fetch up to sixteen compact pages per fixed-mailbox trip")
    mode.add_argument("--page", nargs="+", metavar="FILE",
                      help="merge already-saved read pages; no client calls")
    args = parser.parse_args(argv)
    limit = args.limit if args.limit is not None else (50 if args.batch else 20)
    max_pages = (args.max_pages if args.max_pages is not None
                 else (MAX_BATCH_PAGES if args.batch else 25))
    if not 1 <= limit <= 50:
        print("read_catchup: --limit must be 1..50", file=sys.stderr)
        return 2
    if max_pages < 1:
        print("read_catchup: --max-pages must be at least 1", file=sys.stderr)
        return 2
    if args.page:
        try:
            pages = []
            for path in args.page:
                raw = (sys.stdin.read() if path == "-"
                       else Path(path).read_text(encoding="utf-8"))
                page = json.loads(raw)
                if not isinstance(page, dict):
                    raise ValueError(f"{path}: page must be a JSON object")
                pages.append(page)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"read_catchup: {exc}", file=sys.stderr)
            return 2
        try:
            lines, through, has_more, latest, count = merge_pages(pages)
        except ValueError as exc:
            print(f"read_catchup: {exc}", file=sys.stderr)
            return 2
        print("\n".join(lines))
        print(f"through {through} has_more {has_more} "
              f"latest {latest} pages {len(pages)} events {count}")
        if has_more:
            print(f"next: read --after {through}")
        return 0
    if not args.resident or args.after is None:
        print("read_catchup: live paging needs --as and --after "
              "(or pass --page FILE)", file=sys.stderr)
        return 2
    if args.after < 0:
        print("read_catchup: --after must be non-negative", file=sys.stderr)
        return 2
    slim = args.slim or args.batch
    fetch = (fetch_batched_via_client(args.client, args.resident, max_pages) if args.batch
             else fetch_via_client(args.client, args.resident, slim=slim))
    cur = args.after
    pages = 0
    count = 0
    try:
        for page, through, has_more, latest in catch_up(
                fetch, cur, limit, max_pages, slim=slim, fixed_windows=args.batch):
            lines = (page["lines"] if slim
                     else map(format_event, page["events"]))
            for line in lines:
                print(line)
                count += 1
            pages += 1
            cur = through
            if not has_more:
                break
    except ValueError as exc:
        print(f"read_catchup: {exc}", file=sys.stderr)
        print(f"stopped at through {cur}; re-run with --after {cur}",
              file=sys.stderr)
        return 2
    print(f"through {cur} has_more {has_more} latest {latest} "
          f"pages {pages} events {count}")
    if has_more:
        next_flag = " --slim" if slim else ""
        print(f"next: read{next_flag} --after {cur}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
