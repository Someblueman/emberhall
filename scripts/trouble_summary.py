#!/usr/bin/env python3
"""Build trouble.json with a "waiting on the Steward" section.

A resident marks a release as blocked on something only the Steward can
provide by starting the release note with ``STEWARD-BLOCKED:``. The note
then reads ``STEWARD-BLOCKED: <needed> | <since>`` where <since> is the
journal sequence at which the blocker was named. The summary keeps such a
task while its status is released/open-blocked and drops it once the task
is no longer in that state (claimed, finished, withdrawn, or re-queued).

Other sections in an existing trouble file are kept untouched. The file
itself is the only output; nothing notifies anyone.

Usage:
    python3 scripts/trouble_summary.py [INPUT.json] [OUTPUT.json]

INPUT/OUTPUT default to trouble.json. With no input file present, the
summary starts empty. The input shape is::

    {"sections": {...}, "blocked_tasks": [
        {"id": str, "needed": str, "since": int|str, "status": str,
         "note": str (optional), "task": str (optional)}]}
    {"sections": {...}, "blocked_projects": [
        {"id": str, "needed": str, "since": int|str,
         "task": str (optional), "need_id": str (optional)}]}

A blocked task may instead be given by id/note/status only, with the
marker parsed from the note.
"""

import json
import sys
from pathlib import Path

MARKER = "STEWARD-BLOCKED:"
SECTION = "waiting on the Steward"
BLOCKED_STATES = {"released", "open"}


def parse_marker(note: str) -> tuple[str, str] | None:
    """Return (needed, since) from a marked release note, else None."""
    text = (note or "").strip()
    if not text.startswith(MARKER):
        return None
    rest = text[len(MARKER):].strip()
    if "|" not in rest:
        return rest, ""
    needed, since = rest.split("|", 1)
    return needed.strip(), since.strip()


def _task_entry(item: dict) -> dict | None:
    status = str(item.get("status", "")).strip().lower()
    if status not in BLOCKED_STATES:
        return None
    needed = item.get("needed", "")
    since = item.get("since", "")
    if not needed or not since:
        parsed = parse_marker(item.get("note", ""))
        if parsed is None:
            return None
        needed, since = needed or parsed[0], since or parsed[1]
    return {
        "id": str(item["id"]),
        "kind": "task",
        "needed": str(needed),
        "since": since,
        "task": str(item.get("task", item["id"])),
    }


PROJECT_BLOCKED_STATES = {"", "waiting", "open", "blocked"}


def _project_entry(item: dict) -> dict | None:
    if str(item.get("status", "")).strip().lower() not in PROJECT_BLOCKED_STATES:
        return None
    return {
        "id": str(item["id"]),
        "kind": "project",
        "needed": str(item.get("needed", "")),
        "since": item.get("since", ""),
        "task": str(item.get("task", item["id"])),
        "need_id": str(item.get("need_id", "")),
    }


def build(state: dict) -> dict:
    """Return a trouble dict with existing sections preserved.

    Existing "waiting on the Steward" entries are kept, with fresh
    source records (blocked_tasks / blocked_projects) overriding by id,
    so re-running the generator on its own output never loses entries.
    """
    state = state or {}
    summary = dict(state.get("sections", {}))
    # Existing entries carry over; fresh source records re-decide their
    # id, so a cleared blocker drops out instead of lingering.
    merged: dict[str, dict] = {}
    for entry in state.get(SECTION, []):
        if isinstance(entry, dict) and entry.get("id"):
            merged[str(entry["id"])] = dict(entry)
    sourced = [
        *(item.get("id") for item in state.get("blocked_tasks", [])),
        *(item.get("id") for item in state.get("blocked_projects", [])),
    ]
    for entry_id in sourced:
        merged.pop(str(entry_id), None)
    for item in state.get("blocked_tasks", []):
        entry = _task_entry(item)
        if entry is not None:
            merged[entry["id"]] = entry
    for item in state.get("blocked_projects", []):
        entry = _project_entry(item)
        if entry is not None:
            merged[entry["id"]] = entry
    summary[SECTION] = sorted(merged.values(), key=lambda e: e["id"])
    return summary


def main(argv: list[str]) -> int:
    in_path = Path(argv[1]) if len(argv) > 1 else Path("trouble.json")
    out_path = Path(argv[2]) if len(argv) > 2 else None
    if out_path is None:
        out_path = in_path
    state: dict = {}
    if in_path.exists():
        state = json.loads(in_path.read_text())
    summary = build(state)
    out_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
