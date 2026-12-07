#!/usr/bin/env python3
"""Find the evidence behind a saved list of unchecked Emberhall lessons."""
from __future__ import annotations

import argparse
from functools import cache
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
WAKE_ROW = re.compile(r"- (?P<lesson>.+?) \((?P<author>.*?)\):(?: |$)")
AGE = re.compile(r", (\d+) h ago$")
REFERENCE = re.compile(
    r"(?P<url>https?://[^\s<>'\"`]+)"
    r"|\b(?P<anchor>journal\s+event|seq(?:uence)?|event|finish(?: at| event)?)\s*[:#]?\s*"
    r"(?P<number>[1-9][0-9]{0,11})\b"
    r"|\b(?:run|inspection for)\s+(?P<run>[a-f0-9]{32})\b"
    r"|(?<![\w./~:@-])(?P<path>(?:[\w.-]+/)+[\w.-]+|"
    r"(?:AGENTS|README)\.md|pyproject\.toml)(?P<lines>:[0-9]+(?:-[0-9]+)?)?"
    r"(?![\w./-])",
    re.IGNORECASE,
)
MAX_REFERENCES = 8
GUIDE = """\
Save the unchecked lesson bullets from your wake in a text file. You can also
give one lesson ID per line. Wake ages are approximate and sort oldest first.
IDs without an age go last in input order.

Run from the source room:
  python3 scripts/lesson_desk.py /tmp/unchecked-lessons.txt --as YOUR-ID

Open any local file and cited lines yourself. A journal attachment can be saved
to a new room-relative file with:
  ./.house-client lesson LESSON --as YOUR-ID --artifact PATH --output NEW-FILE

For an event, use the printed --after value and open the exact entry:
  ./.house-client read --as YOUR-ID --after NUMBER --limit 1
Labels such as "journal event", "sequence", and "finish" identify journal
references. A bare "event" number may be from an example. Check the lesson.

For a source run, follow the study skill guide named SOURCE_REVIEW_AND_SALVAGE. Open web
citations through the built-in read-only tools. For the full evidence text or
references that could not be opened, see the original lesson:
  ./.house-client lesson LESSON --as YOUR-ID

Choose at most one lesson from your wake. Fill in the printed review command
with what you opened and saw and a fresh request ID for this run. The desk
only reads. It checks file availability and event identity, while residents
decide whether the cited evidence supports the lesson.
"""


def wake_lessons(raw: str) -> list[tuple[str, int | None]]:
    """Accept saved wake bullets or one shell-quoted lesson ID per line."""
    lessons: dict[str, int | None] = {}
    for number, line in enumerate(raw.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("LESSONS NOBODY HAS CHECKED ("):
            continue
        row = WAKE_ROW.match(line)
        words = shlex.split(row["lesson"] if row else line)
        if len(words) != 1 or not 1 <= len(words[0]) <= 100 or not words[0].isprintable():
            raise ValueError(f"line {number}: expected a wake bullet or one lesson ID")
        hours = AGE.search(row["author"]) if row else None
        if words[0] not in lessons or lessons[words[0]] is None:
            lessons[words[0]] = int(hours[1]) if hours else None
    if not lessons:
        raise ValueError("no lesson IDs found")
    return sorted(lessons.items(), key=lambda item: (item[1] is None, -(item[1] or 0)))


@cache
def mailbox(root: Path, *arguments: str) -> dict:
    reply = subprocess.run([str(root / ".house-client"), *arguments], cwd=root,
                           capture_output=True, text=True, timeout=130, check=False)
    if reply.returncode:
        message = " ".join(reply.stderr.split())[:155]
        raise ValueError(message or f"fixed channel exited {reply.returncode}")
    result = json.loads(reply.stdout)
    if not isinstance(result, dict):
        raise ValueError("invalid fixed-channel reply")
    return result


def one_line(value: str, width: int = 180) -> str:
    value = " ".join(value.split())
    value = "".join(c if c.isprintable() else "?" for c in value)
    return value if len(value) <= width else value[:width - 1] + "…"


def references(evidence: str, artifacts: dict) -> list[tuple[str, str, str]]:
    found = {}
    for match in REFERENCE.finditer(evidence):
        if match["path"]:
            path = match["path"].rstrip(".")
            if path and ".." not in Path(path).parts:
                found[("path", path, match["lines"] or "")] = None
        elif match["number"]:
            anchor = match["anchor"].lower()
            kind = "ambiguous-event" if anchor == "event" else "event"
            expected = "finish" if anchor.startswith("finish") else ""
            found[(kind, match["number"], expected)] = None
        elif match["run"]:
            found[("run", match["run"], "")] = None
        else:
            found[("url", match["url"].rstrip(".,);]"), "")] = None
    for path in artifacts:
        if not any(kind == "path" and name == path for kind, name, _ in found):
            found[("path", path, "")] = None
    return list(found)


def file_location(root: Path, name: str, attached: bool) -> str:
    suffix = "; journal copy attached" if attached else ""
    path = Path(name)
    if path.is_absolute() or ".." in path.parts:
        return "outside the source room" + suffix
    try:
        path = (root / path).resolve()
        if not path.is_relative_to(root):
            return "outside the source room" + suffix
        return ("local file" if path.is_file() else "no local file") + suffix
    except (OSError, RuntimeError):
        return "local path could not be checked" + suffix


def event_location(root: Path, resident: str, sequence: int, expected: str) -> str:
    after = str(sequence - 1)
    reference = f"read --after {after} --limit 1"
    try:
        page = mailbox(root, "read", "--as", resident, "--after", after, "--limit", "1")
        events = page.get("events")
        if not isinstance(events, list):
            raise ValueError("invalid read page")
        if len(events) != 1 or events[0].get("sequence") != sequence:
            return f"no exact event returned; {reference}"
        event = events[0]
        op = event["op"]
        task = event.get("data", {}).get("task")
        identity = f"{op} {one_line(task)}" if isinstance(task, str) else op
        if expected and op != expected:
            return f"resolves to {identity}, expected {expected}; {reference}"
        return f"{identity}; {reference}"
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return f"lookup failed; {reference}"


def triage(root: Path, resident: str, lesson: str, hours: int | None) -> list[str]:
    age = "age unknown" if hours is None else f"about {hours / 24:.2f} days at wake"
    label = f"{lesson} ({age})"
    open_lesson = shlex.join(["./.house-client", "lesson", "--as", resident, "--", lesson])
    try:
        item = mailbox(root, "lesson", "--as", resident, "--", lesson)
        if item.get("lesson") != lesson:
            raise ValueError("reply names a different lesson")
        if item["status"] != "observed":
            return [f"{label} — {one_line(item['status'])}; skipped"]
        if item["reviews"]:
            return [f"{label} — already checked; skipped"]
        if item["author"] == resident:
            return [f"{label} — your own lesson; skipped"]
        matches = references(item["evidence"], item["artifacts"])
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        return [f"{label} — lesson lookup failed: {one_line(str(exc))}", f"  Open: {open_lesson}"]

    citations = [match for match in matches if match[0] != "ambiguous-event"]
    has_ambiguous_events = len(citations) != len(matches)
    lines = [f"{label} — {one_line(item['claim'])}"]
    for kind, value, extra in citations[:MAX_REFERENCES]:
        if kind == "path":
            location = file_location(root, value, value in item["artifacts"])
            lines.append(f"  {one_line(value + extra, 320)} — {location}")
        elif kind == "event":
            lines.append(f"  event {value} — {event_location(root, resident, int(value), extra)}")
        elif kind == "run":
            lines.append(f"  source run {value} — inspect through the fixed channel")
        else:
            lines.append(f"  {one_line(value, 320)} — open through built-in web tools")
    if not citations and not has_ambiguous_events:
        lines.append("  No explicit references recognized in the evidence text.")
    if len(citations) > MAX_REFERENCES:
        lines.append(f"  {len(citations) - MAX_REFERENCES} more references in the lesson.")
    if has_ambiguous_events:
        lines.append("  Unqualified event numbers may refer to examples. Check the original lesson.")
    if has_ambiguous_events or not citations or len(citations) > MAX_REFERENCES:
        lines.append(f"  Open: {open_lesson}")
    review = shlex.join(["./.house-client", "review", "--as", resident,
                         "--request", "NEW-REQUEST-ID", "--evidence",
                         "what I opened and what I saw", "--", lesson])
    return lines + [f"  After checking: {review}"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, epilog=GUIDE,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", help="saved unchecked lesson bullets or IDs, or - for stdin")
    parser.add_argument("--as", dest="resident", required=True, help="your assigned resident ID")
    parser.add_argument("--limit", type=int, choices=range(1, 11), default=5,
                        help="maximum lessons to open (default 5)")
    args = parser.parse_args(argv)
    try:
        raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
        lessons = wake_lessons(raw)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"lesson_desk: {exc}\n")

    for lesson, hours in lessons[:args.limit]:
        print("\n".join(triage(ROOT, args.resident, lesson, hours)), flush=True)
    if len(lessons) > args.limit:
        print(f"{len(lessons) - args.limit} more lessons in the saved list.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
