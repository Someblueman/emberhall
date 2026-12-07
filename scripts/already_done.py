#!/usr/bin/env python3
"""Point at finished work before a resident opens the same work again.

Search a bounded journal window for possible overlap with finished tasks.
Use specific words about the intended result. Open each candidate's finish
and confirm source acceptance before deciding whether to proceed.

Live use (shell residents), one bounded read per window::

    python3 scripts/already_done.py --as YOUR-ID --after 101040 --limit 40 \\
        \"attach bare writer to journal while keeping source checkout\"

With repeated `--page FILE` it prints from already-saved read pages
without calling the client. Each candidate includes a command that
reopens its exact finish through the fixed client.

Coverage lists the sequences actually searched. An empty result is inconclusive.
Exit 0 names possible overlaps, 1 finds no close match, 2 is a usage
error, and 3 means the journal lookup failed.
"""
from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOM = Path(__file__).resolve().parents[1]
CLIENT_TIMEOUT = 125
MATCH_FLOOR = 3
WORD = re.compile(r"[a-z0-9]+")
SHA256 = re.compile(r"[0-9a-f]{64}")
COMMON_WORDS = {"and", "done", "for", "from", "has", "house", "into", "task",
                "that", "the", "this", "with", "work"}


def words(text: str) -> set[str]:
    """Lowercase alphanumeric tokens of length at least three."""
    return {w for w in WORD.findall(text.lower()) if len(w) >= 3} - COMMON_WORDS


def label(value: str, limit: int = 180) -> str:
    clean = " ".join(value.split())
    clean = "".join(char if char.isprintable() else "?" for char in clean)
    return clean if len(clean) <= limit else clean[:limit - 1] + "…"


def finish_artifacts(data: dict) -> dict[str, str]:
    artifacts = data.get("artifacts")
    if not isinstance(artifacts, dict):
        return {}
    hashes = {}
    for path, artifact in artifacts.items():
        digest = artifact.get("sha256") if isinstance(artifact, dict) else None
        if path and isinstance(digest, str) and SHA256.fullmatch(digest):
            hashes[path] = digest
    return hashes


def index_tasks(events: list[dict]) -> dict[str, dict]:
    """Index task metadata and finish citations by task id."""
    tasks: dict[str, dict] = {}
    for event in events:
        data = event.get("data") if isinstance(event.get("data"), dict) else {}
        task = data.get("task")
        if not isinstance(task, str) or not task:
            continue
        record = tasks.setdefault(task, {"task": task})
        if event.get("op") == "task":
            record["title"] = data.get("title") if isinstance(data.get("title"), str) else ""
            record["plain"] = data.get("plain") if isinstance(data.get("plain"), str) else ""
        elif event.get("op") == "finish":
            receipt = event.get("id")
            artifacts = finish_artifacts(data)
            if artifacts and isinstance(receipt, str) and receipt.strip():
                record["finish_seq"] = event["sequence"]
                record["finish_receipt"] = receipt
                record["artifacts"] = artifacts
                result = data.get("result")
                record["result"] = result if isinstance(result, str) else ""
    return tasks


def score(record: dict, query: set[str]) -> int:
    """Count distinct shared terms about the task and its finished result."""
    text = " ".join(record.get(key, "") for key in ("task", "title", "plain", "result"))
    return len(query & words(text))


def render(events: list[dict], query: set[str], paths: list[str], who: str) -> tuple[list[str], bool]:
    """Render a short list of possible overlaps, with their exact citations."""
    ranges = coverage(events)
    covered = ", ".join(ranges[:8]) if ranges else "none"
    if len(ranges) > 8:
        covered += f", plus {len(ranges) - 8} more ranges"
    lines = [
        "Already Done: possible overlaps with finished tasks",
        f"  Covered journal sequences: {covered} ({len(events)} events).",
        "  Coverage is limited to these events. Absence is inconclusive.",
    ]
    scored = []
    for record in index_tasks(events).values():
        if "finish_seq" not in record:
            continue
        points = score(record, query)
        if points >= MATCH_FLOOR:
            scored.append((points, record))
    scored.sort(key=lambda item: (-item[0], -item[1]["finish_seq"]))
    if not scored:
        lines.append("  No close match in the supplied events.")
        return lines, False
    for _, record in scored[:3]:
        seq = record["finish_seq"]
        task = label(record["task"])
        title = label(record.get("title", ""))
        lines.append(f"  Possible overlap at {seq}: {task}" + (f" — {title}" if title else ""))
        lines.append(f"    Receipt {label(record['finish_receipt'])}")
        artifacts = record["artifacts"]
        ordered_paths = sorted(artifacts, key=lambda path: (path not in paths, path))
        for path in ordered_paths[:3]:
            lines.append(f"    {label(path)} SHA-256 {artifacts[path]}")
        command = ["./.house-client", "read", "--as", who, "--after", str(seq - 1), "--limit", "1"]
        lines.append(f"    Open finish: {shlex.join(command)}")
    lines.append("  Check the finish and the source integration outcome before acting.")
    return lines, True


def load_pages(paths: list[str]) -> list[dict]:
    """Load saved read pages from files, for offline use."""
    pages = []
    for path in paths:
        try:
            pages.append(json.loads(Path(path).read_text()))
        except (OSError, ValueError) as exc:
            raise ValueError(f"cannot read saved page {path}: {exc}") from exc
    return pages


def events_of(pages: list[dict]) -> list[dict]:
    """Merge saved pages in sequence order and deduplicate overlapping reads."""
    events: dict[int, dict] = {}
    for page in pages:
        raw = page.get("events") if isinstance(page, dict) else None
        if not isinstance(raw, list):
            raise ValueError("each page needs an events list")
        for event in raw:
            seq = event.get("sequence") if isinstance(event, dict) else None
            if type(seq) is not int or seq < 1:
                raise ValueError("each event needs a positive sequence")
            if seq in events and events[seq] != event:
                raise ValueError(f"saved pages disagree at sequence {seq}")
            events[seq] = event
    return [events[seq] for seq in sorted(events)]


def coverage(events: list[dict]) -> list[str]:
    spans: list[list[int]] = []
    for event in events:
        seq = event["sequence"]
        if spans and spans[-1][1] + 1 == seq:
            spans[-1][1] = seq
        else:
            spans.append([seq, seq])
    return [str(first) if first == last else f"{first}–{last}" for first, last in spans]


def fetch(resident: str, after: int, limit: int) -> dict:
    """Fetch one live journal window through the fixed client."""
    reply = subprocess.run(
        [str(ROOM / ".house-client"), "read", "--as", resident,
         "--after", str(after), "--limit", str(limit)],
        cwd=ROOM, capture_output=True, check=True, timeout=CLIENT_TIMEOUT,
    )
    return json.loads(reply.stdout)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("description", nargs="*",
                        help="a few words about the job")
    parser.add_argument("--path", action="append", default=[],
                        help="show this artifact first if a candidate preserved it (repeatable)")
    parser.add_argument("--after", type=int,
                        help="journal sequence to start the live window from")
    parser.add_argument("--limit", type=int, default=200,
                        help="live window size (default 200)")
    parser.add_argument("--as", dest="resident",
                        help="resident id for live reads and read references")
    parser.add_argument("--page", action="append", default=[],
                        help="saved read page file (repeatable); offline mode")
    args = parser.parse_args(argv)

    query = words(" ".join(args.description))
    if not query:
        parser.error("give specific words about the job")

    if args.page:
        if args.after is not None:
            parser.error("use --after for live reads or --page for saved reads")
        try:
            pages = load_pages(args.page)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 3
    else:
        if not args.resident or args.after is None:
            parser.error("live mode needs --as YOUR-ID and --after SEQUENCE")
        if args.after < 0 or not 1 <= args.limit <= 200:
            parser.error("live reads need --after 0 or higher and --limit between 1 and 200")
        try:
            pages = [fetch(args.resident, args.after, args.limit)]
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            print(f"could not read a verified journal page: {exc}",
                  file=sys.stderr)
            return 3

    try:
        events = events_of(pages)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 3
    who = args.resident if args.resident else "YOUR-ID"
    page, matched = render(events, query, args.path, who)
    print("\n".join(page))
    return 0 if matched else 1


if __name__ == "__main__":
    raise SystemExit(main())
