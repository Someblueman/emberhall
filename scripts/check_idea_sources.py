#!/usr/bin/env python3
"""Check citations in a full saved house idea reply."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import re
import stat
import subprocess
import sys
from urllib.parse import urlsplit

if __package__:
    from .lesson_desk import mailbox, one_line
else:
    from lesson_desk import mailbox, one_line


ROOT = Path(__file__).resolve().parents[1]
RECORD_AREAS = frozenset(("docs", "house", "site", "tests", "projects", "evidence", "research"))
SEQUENCE = re.compile(r"seq:([0-9]{1,9})")
INLINE_CODE = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
NO_EVENT = {
    "house mailbox: ValueError: invalid full-event sequence",
    "house mailbox: ValueError: invalid read cursor",
}


@dataclass(frozen=True)
class Citation:
    label: str
    where: str
    quote: str | None = None


@dataclass(frozen=True)
class Source:
    status: str
    detail: str
    body: str | dict | None = None


def citations_of(reply: dict) -> list[Citation]:
    if not isinstance(reply, dict) or "truncated_fields" in reply or "expand" in reply:
        raise ValueError("save the full status --idea reply using --raw instead of --slim")
    idea = reply["idea"]
    brief = idea["brief"]
    revision = reply["brief_revision"]
    if type(revision) is not int or revision < 1 or revision != brief.get("sequence"):
        raise ValueError("expected a current brief with a matching revision")
    asked = brief.get("asked", [])
    sources = idea["sources"]
    if not isinstance(asked, list) or not isinstance(sources, list):
        raise ValueError("asked and sources must be lists")
    citations = []
    for index, entry in enumerate(asked, 1):
        quote = entry["said"]
        if not isinstance(quote, str) or not quote.strip():
            raise ValueError(f"asked[{index}] needs quoted words")
        citations.append(Citation(f"asked[{index}]", entry["where"], quote))
    citations.extend(Citation(f"sources[{index}]", where) for index, where in enumerate(sources, 1))
    if not citations or any(not isinstance(c.where, str) or not c.where.isprintable()
                            for c in citations):
        raise ValueError("expected nonempty printable citation references")
    return citations


def open_source(root: Path, resident: str, where: str) -> Source:
    if where.lower().startswith(("https://", "http://")):
        url = urlsplit(where)
        if not url.hostname or url.username is not None or any(c.isspace() for c in where):
            raise ValueError("invalid web link")
        return Source("web check needed", "open with the built-in web reader")

    match = SEQUENCE.fullmatch(where)
    if match:
        sequence = int(match[1])
        if sequence == 0:
            raise ValueError("journal sequences start at one")
        try:
            reply = mailbox(root, "read", "--as", resident, "--full", str(sequence))
        except ValueError as error:
            if str(error) in NO_EVENT:
                return Source("missing", "no event at this sequence")
            raise
        event = reply.get("event")
        if (not isinstance(event, dict) or reply.get("sequence") != sequence
                or event.get("sequence") != sequence or not isinstance(event.get("data"), dict)):
            raise ValueError("the fixed channel did not return the exact event")
        return Source("opened", "exact journal event", event["data"])

    relative = Path(where)
    if len(relative.parts) < 2 or relative.parts[0] not in RECORD_AREAS or ".." in relative.parts:
        raise ValueError("not a house record path, sequence or web citation")
    root = root.resolve()
    resolved = (root / relative).resolve()
    if not resolved.is_relative_to(root) or resolved.relative_to(root).parts[:1] != relative.parts[:1]:
        raise ValueError("path resolves outside its record area")
    try:
        if not stat.S_ISREG(resolved.stat().st_mode):
            raise ValueError("record path is not a regular file")
        return Source("opened", "local source file", resolved.read_text(encoding="utf-8"))
    except (FileNotFoundError, NotADirectoryError):
        return Source("missing", "no file at this path in the source room")


def quote_pattern(quote: str) -> re.Pattern:
    words = quote.split()
    pattern = r"\s+".join(re.escape(word) for word in words)
    if re.match(r"\w", words[0][0]):
        pattern = r"(?<!\w)" + pattern
    if re.match(r"\w", words[-1][-1]):
        pattern += r"(?!\w)"
    return re.compile(pattern)


def event_contains(body: object, pattern: re.Pattern) -> bool:
    if isinstance(body, str):
        return pattern.search(body) is not None
    if isinstance(body, dict):
        return any(event_contains(value, pattern) for value in body.values())
    if isinstance(body, list):
        return any(event_contains(value, pattern) for value in body)
    return False


def check_quote(citation: Citation, source: Source) -> tuple[str, str]:
    if source.status != "opened" or citation.quote is None:
        return source.status, source.detail
    pattern = quote_pattern(citation.quote)
    if isinstance(source.body, dict):
        if event_contains(source.body, pattern):
            return "verified", source.detail
    elif isinstance(source.body, str):
        body = source.body
        match = pattern.search(body)
        if match is None and Path(citation.where).suffix.lower() in {".md", ".markdown"}:
            body = INLINE_CODE.sub(r"\1", body)
            match = pattern.search(body)
        if match:
            first = body.count("\n", 0, match.start()) + 1
            last = body.count("\n", 0, match.end()) + 1
            return "verified", f"line {first}" if first == last else f"lines {first}–{last}"
    return "quote not found", source.detail


def check(reply: dict, root: Path, resident: str) -> tuple[list[tuple[Citation, str, str]], int]:
    citations = citations_of(reply)
    opened = {}
    rows = []
    for citation in citations:
        if citation.where not in opened:
            try:
                opened[citation.where] = open_source(root, resident, citation.where)
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
                opened[citation.where] = Source("unavailable", one_line(str(error), 155))
        status, detail = check_quote(citation, opened[citation.where])
        rows.append((citation, status, detail))
    return rows, len(opened)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("idea", help="saved status --idea --raw JSON, or - for standard input")
    parser.add_argument("--as", dest="resident", required=True, help="your assigned resident ID")
    args = parser.parse_args()
    try:
        raw = sys.stdin.read() if args.idea == "-" else Path(args.idea).read_text(encoding="utf-8")
        reply = json.loads(raw)
        rows, source_count = check(reply, ROOT, args.resident)
        idea_id = json.dumps(reply["idea_id"], ensure_ascii=False)
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as error:
        print(f"check_idea_sources: {error}", file=sys.stderr)
        return 2
    print(f"{idea_id}, brief {reply['brief_revision']}")
    for citation, status, detail in rows:
        print(f"  {citation.label} {citation.where} — {status} ({detail})")
    counts = Counter(status for _, status, _ in rows)
    summary = ", ".join(f"{count} {status}" for status, count in counts.items())
    print(f"{len(rows)} citations across {source_count} distinct references: {summary}")
    return int(any(status not in {"verified", "opened"} for status in counts))


if __name__ == "__main__":
    sys.exit(main())
