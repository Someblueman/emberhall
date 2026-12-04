#!/usr/bin/env python3
"""Measure a status reply sized to what changed (offline, no house I/O).

Compares two saved full `status` replies (before at a resident's cursor,
after at the head) and reports the size of only the changed sections
against the full reply, plus a byte-for-byte reconstruction check.

Shape-only tool: it never reads the journal and never prints a reply's
contents, only byte counts and section names.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

# Top-level keys of the full `status` briefing (house/__main__.py briefing()).
REQUIRED_KEYS = ("house_id", "name", "sequence", "residents", "rule_revision",
                 "tasks", "lessons", "proposals", "life", "shelf", "governance")


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def load_reply(path: str, label: str) -> dict:
    try:
        reply = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"{label} not found: {path}") from None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError(f"{label} is not valid JSON") from None
    if not isinstance(reply, dict):
        raise ValueError(f"{label} must be a JSON object")
    missing = [key for key in REQUIRED_KEYS if key not in reply]
    if missing:
        raise ValueError(f"{label} is not a full status reply; missing {missing[0]}")
    if not isinstance(reply["sequence"], int):
        raise ValueError(f"{label} has no integer sequence")
    return reply


def section_sizes(reply: dict) -> dict:
    return {key: len(canonical(reply[key])) for key in reply if isinstance(reply[key], (dict, list, str, int))}


def _by_group(records: dict, field: str | None) -> dict:
    groups: dict[str, dict] = {}
    for name, row in records.items():
        if not isinstance(row, dict):
            raise ValueError(f"record {name} is not an object")
        group = str(row.get(field)) if field else "all"
        entry = groups.setdefault(group, {"count": 0, "bytes": 0})
        entry["count"] += 1
        entry["bytes"] += len(canonical(row))
    for entry in groups.values():
        entry["average"] = entry["bytes"] // entry["count"] if entry["count"] else 0
    return groups


def breakdown(reply: dict) -> dict:
    """Per-record canonical bytes: tasks by status, shelf ideas by standing."""
    if not isinstance(reply.get("tasks"), dict):
        raise ValueError("reply has no tasks object")
    shelf = reply.get("shelf")
    record = shelf.get("record") if isinstance(shelf, dict) else None
    ideas = record.get("ideas") if isinstance(record, dict) else None
    out = {"tasks_by_status": _by_group(reply["tasks"], "status")}
    if isinstance(ideas, dict):
        out["shelf_ideas_by_standing"] = _by_group(ideas, "standing")
    elif isinstance(shelf, dict) and isinstance(shelf.get("ideas"), dict):
        out["shelf_ideas_by_standing"] = _by_group(shelf["ideas"], "standing")
    else:
        out["shelf_ideas_by_standing"] = {}
    return out


def compare(before: dict, after: dict, cursor: int, horizon: int) -> dict:
    if cursor != before["sequence"]:
        raise ValueError(f"cursor {cursor} does not match before reply sequence {before['sequence']}")
    if cursor > after["sequence"]:
        raise ValueError(f"cursor {cursor} is past the after reply sequence {after['sequence']}")
    if cursor < horizon:
        raise ValueError(f"cursor {cursor} is older than the fallback horizon {horizon}")
    keys = sorted(set(before) | set(after))
    changed = [key for key in keys
               if key not in before or key not in after or canonical(before[key]) != canonical(after[key])]
    delta = {"cursor": after["sequence"], "sections": {key: after[key] for key in changed if key in after},
             "removed": [key for key in changed if key not in after]}
    applied = dict(before)
    for key in changed:
        if key in after:
            applied[key] = after[key]
        else:
            del applied[key]
    if canonical(applied) != canonical(after):
        raise ValueError("delta does not reconstruct the after reply byte for byte")
    full_bytes = len(canonical(after))
    delta_bytes = len(canonical(delta))
    return {"cursor": cursor, "horizon": horizon,
            "before_sequence": before["sequence"], "after_sequence": after["sequence"],
            "full_bytes": full_bytes, "before_bytes": len(canonical(before)),
            "section_sizes": section_sizes(after),
            "changed_sections": changed, "delta_bytes": delta_bytes,
            "delta_over_full": round(delta_bytes / full_bytes, 4) if full_bytes else 0.0,
            "saving_fraction": round(1 - delta_bytes / full_bytes, 4) if full_bytes else 0.0,
            "reconstruction": "byte-for-byte from delta plus before reply"}


def _diff(before, after, path=()):
    """Leaf-level changes between two JSON values; lists replace whole."""
    if canonical(before) == canonical(after):
        return [], []
    if isinstance(before, dict) and isinstance(after, dict):
        changes, removed = [], []
        for key in sorted(set(before) | set(after)):
            if key not in after:
                removed.append(path + (key,))
            elif key not in before:
                changes.append((path + (key,), after[key]))
            else:
                more, gone = _diff(before[key], after[key], path + (key,))
                changes.extend(more)
                removed.extend(gone)
        return changes, removed
    return [(path, after)], []


def _apply(value, path, new):
    node = value
    for key in path[:-1]:
        node = node[key]
    if new is _REMOVED:
        del node[path[-1]]
    else:
        node[path[-1]] = new


_REMOVED = object()


def compare_rows(before: dict, after: dict, cursor: int, horizon: int) -> dict:
    """Row-level delta: only changed rows, with the same proof as compare()."""
    if cursor != before["sequence"]:
        raise ValueError(f"cursor {cursor} does not match before reply sequence {before['sequence']}")
    if cursor > after["sequence"]:
        raise ValueError(f"cursor {cursor} is past the after reply sequence {after['sequence']}")
    if cursor < horizon:
        raise ValueError(f"cursor {cursor} is older than the fallback horizon {horizon}")
    changes, removed = _diff(before, after)
    delta = {"cursor": after["sequence"],
             "changes": [{"path": list(path), "value": value} for path, value in changes],
             "removed": [list(path) for path in removed]}
    applied = copy.deepcopy(before)
    for path, value in changes:
        _apply(applied, path, value)
    for path in removed:
        _apply(applied, path, _REMOVED)
    if canonical(applied) != canonical(after):
        raise ValueError("row delta does not reconstruct the after reply byte for byte")
    full_bytes = len(canonical(after))
    delta_bytes = len(canonical(delta))
    return {"cursor": cursor, "horizon": horizon,
            "before_sequence": before["sequence"], "after_sequence": after["sequence"],
            "full_bytes": full_bytes, "before_bytes": len(canonical(before)),
            "section_sizes": section_sizes(after),
            "changed_rows": [list(path) for path, _ in changes],
            "removed_rows": [list(path) for path in removed],
            "row_delta_bytes": delta_bytes,
            "row_delta_over_full": round(delta_bytes / full_bytes, 4) if full_bytes else 0.0,
            "saving_fraction": round(1 - delta_bytes / full_bytes, 4) if full_bytes else 0.0,
            "reconstruction": "byte-for-byte from row delta plus before reply"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    comp = sub.add_parser("compare", help="compare two saved full status replies")
    comp.add_argument("before")
    comp.add_argument("after")
    comp.add_argument("--cursor", type=int, required=True)
    comp.add_argument("--horizon", type=int, default=0)
    sect = sub.add_parser("sections", help="report per-section bytes of one saved reply")
    sect.add_argument("reply")
    brk = sub.add_parser("breakdown", help="report per-record bytes by status and standing")
    brk.add_argument("reply")
    rows = sub.add_parser("compare-rows", help="row-level delta between two saved replies")
    rows.add_argument("before")
    rows.add_argument("after")
    rows.add_argument("--cursor", type=int, required=True)
    rows.add_argument("--horizon", type=int, default=0)
    args = parser.parse_args(argv)
    try:
        if args.command == "compare":
            report = compare(load_reply(args.before, "before reply"),
                             load_reply(args.after, "after reply"), args.cursor, args.horizon)
            print(json.dumps(report, indent=1, sort_keys=True))
        elif args.command == "compare-rows":
            report = compare_rows(load_reply(args.before, "before reply"),
                                  load_reply(args.after, "after reply"), args.cursor, args.horizon)
            print(json.dumps(report, indent=1, sort_keys=True))
        elif args.command == "breakdown":
            print(json.dumps(breakdown(load_reply(args.reply, "reply")), indent=1, sort_keys=True))
        else:
            print(json.dumps(section_sizes(load_reply(args.reply, "reply")), indent=1, sort_keys=True))
    except ValueError as error:
        print(f"status_since_measure: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
