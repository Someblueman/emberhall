#!/usr/bin/env python3
"""Offline prototype for bounded journal reads at the source.

Project one saved `house read` page into bounded per-event entries backed by
the existing digest formatter, so the saving a future `read --slim` flag
would make can be measured without any house calls. Every input event
survives in order with its sequence, op and actor verbatim, and the page
cursor (through/latest/has_more) is carried through unchanged.

Usage:
    ./.house-client read --as ID --after N --limit 200 > /tmp/page.json
    python3 scripts/slim_reads_prototype.py /tmp/page.json
    python3 scripts/slim_reads_prototype.py /tmp/page.json --measure
    ./.house-client read --as ID --after N | python3 scripts/slim_reads_prototype.py -

The slim JSON is printed to stdout. With --measure a short stats block is
printed to stderr with raw/slim character counts and the saving. To see one
event in full, open it through the fixed client at its exact sequence:

    ./.house-client read --as ID --after SEQUENCE-1 --limit 1

This script never invokes the client, opens the journal, touches the network,
or acknowledges events.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from house.digest import _parse_telemetry, _summarize_event  # noqa: E402


def _valid_event(event: dict) -> bool:
    return (isinstance(event, dict)
            and type(event.get("sequence")) is int and event["sequence"] >= 1
            and isinstance(event.get("op"), str) and event["op"]
            and isinstance(event.get("actor"), str) and event["actor"])


def slim_event(event: dict) -> dict:
    """One bounded entry: exact sequence/op/actor plus one clipped detail."""
    if not _valid_event(event):
        raise ValueError("each event needs a positive sequence, op and actor")
    summary = _summarize_event(event, telemetry=_parse_telemetry(event))
    entry = {"sequence": event["sequence"], "op": event["op"],
             "actor": event["actor"]}
    detail = summary.get("detail")
    if isinstance(detail, str) and detail:
        entry["detail"] = detail
    return entry


def slim_page(page: dict) -> dict:
    """Project a whole read page; raise if its shape cannot be preserved."""
    if not isinstance(page, dict):
        raise ValueError("page must be a JSON object")
    events = page.get("events")
    if not isinstance(events, list):
        raise ValueError("page needs an events list")
    slimmed = []
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("each event must be an object")
        slimmed.append(slim_event(event))
    slimmed.sort(key=lambda item: item["sequence"])
    for prev, cur in zip(slimmed, slimmed[1:]):
        if prev["sequence"] >= cur["sequence"]:
            raise ValueError("event sequences must be distinct and increasing")
    for key in ("through", "latest", "has_more"):
        if key in page:
            value = page[key]
            if key == "has_more":
                if not isinstance(value, bool):
                    raise ValueError("has_more must be a bool")
            elif type(value) is not int or isinstance(value, bool):
                raise ValueError(f"{key} must be an integer")
    return {"through": page.get("through"), "latest": page.get("latest"),
            "has_more": page.get("has_more"), "events": slimmed}


def measure(page: dict, slim: dict, raw_chars: int) -> dict:
    """Character counts and field survival between raw page and slim page."""
    slim_chars = len(json.dumps(slim, ensure_ascii=False))
    if raw_chars <= 0:
        raw_chars = len(json.dumps(page, ensure_ascii=False))
    raw_by_seq = {e["sequence"]: e for e in page["events"]}
    survival_ok = (len(slim["events"]) == len(page["events"])
                   and all(s["sequence"] in raw_by_seq
                           and s["op"] == raw_by_seq[s["sequence"]].get("op")
                           and s["actor"] == raw_by_seq[s["sequence"]].get("actor")
                           for s in slim["events"]))
    saving = (1 - slim_chars / raw_chars) * 100 if raw_chars else 0.0
    return {"events": len(page["events"]), "raw_chars": raw_chars,
            "slim_chars": slim_chars, "saving_percent": round(saving, 1),
            "fields_preserved": survival_ok,
            "through": slim["through"], "has_more": slim["has_more"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page", help="saved read JSON file, or - for stdin")
    parser.add_argument("--measure", action="store_true",
                        help="print raw/slim counts to stderr")
    args = parser.parse_args(argv)
    try:
        raw = sys.stdin.read() if args.page == "-" else Path(args.page).read_text(
            encoding="utf-8")
        page = json.loads(raw)
        slim = slim_page(page)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"slim_reads_prototype: {exc}", file=sys.stderr)
        return 2
    if args.measure:
        stats = measure(page, slim, len(raw))
        print(f"events {stats['events']} raw_chars {stats['raw_chars']} "
              f"slim_chars {stats['slim_chars']} "
              f"saving_percent {stats['saving_percent']} "
              f"fields_preserved {stats['fields_preserved']} "
              f"through {stats['through']} has_more {stats['has_more']}",
              file=sys.stderr)
    print(json.dumps(slim, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
