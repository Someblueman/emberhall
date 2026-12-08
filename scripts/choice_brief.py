#!/usr/bin/env python3
"""Print one short comparison page for a whole choice, without house I/O.

Usage:
    ./.house-client status --as ID --queue
    ./.house-client read --as ID --full SEQUENCE > /tmp/choice.json
    ./.house-client status --as ID --idea IDEA-ID > /tmp/idea.json   # per candidate
    python3 scripts/choice_brief.py /tmp/choice.json /tmp/idea.json [...] [--replay]

The choice file is a saved ``read --full SEQUENCE`` reply for the choice-open
event (or a saved choice object with ``choice`` plus ``milestones`` /
``candidates``). The candidate roster comes from the recorded choice, never
from filenames. The idea files are saved ``status --idea`` replies; exactly
one must match each recorded candidate. Drill-down reuses
``scripts/idea_brief.py``; vote submission and eligibility are unchanged.
"""
from __future__ import annotations

import argparse
import json
import shlex
import sys
import textwrap

WIDTH = 100
FIELD_LIMIT = 320
MAX_LINES = 150


def clean(value: object) -> str:
    return " ".join(str(value).split())


def shorten(text: str, limit: int = FIELD_LIMIT) -> tuple[str, bool]:
    return (text, False) if len(text) <= limit else (text[: limit - 1] + "…", True)


def wrap(label: str, value: object, recover: str | None = None, *, compact: bool = False) -> list[str]:
    limit = WIDTH - len(label) - 2 if compact else FIELD_LIMIT
    text, cut = shorten(clean(value), limit)
    if not text:
        return []
    if compact:
        suffix = f"  recover: {recover}" if cut and recover else ""
        return [f"{label}: {text}{suffix}"]
    lines = textwrap.wrap(f"{label}: {text}", width=WIDTH, subsequent_indent="  ")
    if cut and recover:
        lines.append(f"  recover: {recover}")
    return lines


def idea_command(path: str, field: str | None = None) -> str:
    options = ["--full", field] if field is not None else []
    saved_file = "./-" if path == "-" else path
    return shlex.join(["python3", "scripts/idea_brief.py", *options, "--", saved_file])


def checks_of(idea: dict) -> list[dict]:
    seconds = idea.get("seconds")
    if isinstance(seconds, list):
        return [c for c in seconds if isinstance(c, dict)]
    second = idea.get("second")
    return [second] if isinstance(second, dict) else []


def load_doc(path: str) -> tuple[dict, str]:
    with open(path, encoding="utf-8") as handle:
        doc = json.load(handle)
    if not isinstance(doc, dict):
        raise ValueError(f"{path} must hold a JSON object")
    return doc, path


def choice_of(doc: dict) -> tuple[str, list[str], dict[str, str], int | None, str | None]:
    """Return (choice_id, roster, milestones, sequence, slot) from a saved choice."""
    inner = doc.get("event") if isinstance(doc.get("event"), dict) else doc
    data = inner.get("data") if isinstance(inner.get("data"), dict) else inner
    if not isinstance(data, dict):
        raise ValueError("choice file holds no choice data")
    choice = data.get("choice")
    if not isinstance(choice, str) or not choice:
        choices = data.get("choices")
        if isinstance(choices, dict) and len(choices) == 1:
            choice = next(iter(choices))
        if not isinstance(choice, str) or not choice:
            raise ValueError("choice file names no choice")
    milestones = data.get("milestones")
    if not isinstance(milestones, dict):
        holder = data.get("choices", {}).get(choice) if isinstance(data.get("choices"), dict) else None
        milestones = holder.get("milestones") if isinstance(holder, dict) else None
    roster: list[str] = []
    milestone_text: dict[str, str] = {}
    if isinstance(milestones, dict) and milestones:
        for key, plan in milestones.items():
            roster.append(str(key))
            if isinstance(plan, dict):
                milestone_text[str(key)] = clean(plan.get("milestone", ""))
            elif isinstance(plan, list) and plan and isinstance(plan[0], dict):
                milestone_text[str(key)] = "; ".join(clean(s.get("milestone", "")) for s in plan if isinstance(s, dict))
    if not roster:
        candidates = data.get("candidates")
        if isinstance(candidates, list) and candidates:
            roster = [str(c) for c in candidates]
        elif isinstance(data.get("choices"), dict) and isinstance(data["choices"].get(choice), dict):
            holder = data["choices"][choice]
            if isinstance(holder.get("candidates"), list):
                roster = [str(c) for c in holder["candidates"]]
    if not roster:
        raise ValueError(f"choice {choice!r} records no candidates")
    if len(set(roster)) != len(roster):
        raise ValueError(f"choice {choice!r} repeats a candidate")
    seq = inner.get("sequence") if isinstance(inner.get("sequence"), int) else doc.get("sequence")
    slot = data.get("slot") if isinstance(data.get("slot"), str) else None
    return choice, roster, milestone_text, seq if isinstance(seq, int) else None, slot


def idea_of(doc: dict, path: str) -> tuple[str, dict]:
    idea = doc.get("idea")
    if not isinstance(idea, dict):
        raise ValueError(f"{path} holds no idea object")
    idea_id = doc.get("idea_id")
    if not isinstance(idea_id, str) or not idea_id:
        raise ValueError(f"{path} names no idea_id")
    return idea_id, idea


def candidate_lines(doc: dict, path: str, position: str, milestone: str, choice_path: str,
                    *, compact: bool) -> list[str]:
    key, idea = idea_of(doc, path)
    brief = idea.get("brief") if isinstance(idea.get("brief"), dict) else {}
    title = clean(idea.get("title", "?"))
    lines = [f"[{position}] {key} | {title}"]
    milestone_command = shlex.join([
        "python3", "scripts/choice_brief.py", "--milestone", key, "--", choice_path,
    ])
    lines += wrap("milestone", milestone, milestone_command, compact=compact)
    for field, value in (("plain", idea.get("plain", "")), ("benefit", brief.get("benefit", "")),
                         ("first_version", brief.get("first_version", ""))):
        recover = None if compact else idea_command(path, field)
        lines += wrap(field, value, recover, compact=compact)
    asked = brief.get("asked")
    if isinstance(asked, list) and asked:
        if not compact:
            lines.append(f"evidence ({len(asked)}):")
        for number, item in enumerate(asked, 1):
            if not isinstance(item, dict):
                continue
            who = clean(item.get("who", "?"))
            where = clean(item.get("where", "?"))
            said, cut = shorten(clean(item.get("said", "")), 80 if compact else 140)
            label = f"evidence {number}/{len(asked)}:" if compact else f"  {number}."
            lines.append(f"{label} {who} [{where}] {said}")
            if cut and not compact:
                lines.append(f"  recover: {idea_command(path, 'asked')}")
    else:
        lines.append("evidence (0): none recorded")
    checks = checks_of(idea)
    revision = doc.get("brief_revision")
    current = [c for c in checks if c.get("brief") == revision]
    lines.append(f"checks: {len(current)} on current brief {revision} "
                 f"({len(checks)} total) | expand: {idea_command(path)}")
    if not compact:
        lines.append(f"full benefit: {idea_command(path, 'benefit')}")
    return lines


def comparison(choice_doc: dict, choice_path: str, idea_docs: list[tuple[dict, str]],
               replay: bool = False) -> str:
    choice, roster, milestones, sequence, slot = choice_of(choice_doc)
    by_id: dict[str, tuple[dict, str]] = {}
    for doc, path in idea_docs:
        idea_id, _ = idea_of(doc, path)
        if idea_id in by_id:
            raise ValueError(f"duplicate reply for {idea_id!r}: {by_id[idea_id][1]} and {path}")
        by_id[idea_id] = (doc, path)
    missing = [key for key in roster if key not in by_id]
    extra = sorted(key for key in by_id if key not in roster)
    if missing or extra:
        parts = []
        if missing:
            parts.append(f"missing reply for {', '.join(missing)}")
        if extra:
            parts.append(f"extra reply for {', '.join(extra)}")
        raise ValueError("; ".join(parts))
    mode = "replay" if replay else "live"
    heading = (f"{choice} | {len(roster)} candidate(s) | {mode}"
               + (f" | seq {sequence}" if sequence is not None else "")
               + (f" | slot {slot}" if slot else ""))

    def render(*, compact: bool) -> str:
        lines = [heading + (" | compact" if compact else "")]
        for index, key in enumerate(roster, 1):
            doc, path = by_id[key]
            lines.extend(candidate_lines(doc, path, f"{index}/{len(roster)}", milestones.get(key, ""),
                                         choice_path, compact=compact))
        return "\n".join(lines)

    output = render(compact=False)
    if len(output.splitlines()) > MAX_LINES:
        output = render(compact=True)
    if len(output.splitlines()) > MAX_LINES:
        raise ValueError(f"comparison would exceed {MAX_LINES} lines even in compact form; "
                         "read the saved briefs directly")
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("choice", help="saved choice-open record (read --full) file")
    parser.add_argument("ideas", nargs="*", help="saved status --idea files, one per candidate")
    parser.add_argument("--replay", action="store_true",
                        help="label a closed-choice run as a replay")
    parser.add_argument("--milestone", metavar="CANDIDATE",
                        help="print one full milestone from the saved choice record")
    args = parser.parse_args(argv)
    if args.milestone is not None and args.ideas:
        parser.error("--milestone only needs the saved choice record")
    try:
        choice_doc, choice_path = load_doc(args.choice)
        if args.milestone is not None:
            _, roster, milestones, _, _ = choice_of(choice_doc)
            if args.milestone not in roster or not milestones.get(args.milestone):
                raise ValueError(f"no recorded milestone for {args.milestone!r}")
            print(milestones[args.milestone])
            return 0
        idea_docs = [load_doc(path) for path in args.ideas]
        print(comparison(choice_doc, choice_path, idea_docs, args.replay))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"choice_brief: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
