#!/usr/bin/env python3
"""Join Explorer evidence from saved raw and exact fixed-channel read replies."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.life import CONTROLLER  # noqa: E402
from house.work_metrics import ASSIGNMENT_PREFIX, WAIT_PREFIX, finite  # noqa: E402


RUN_KINDS = {"run-start", "run-launched", "run-finish"}
ROUND_KINDS = {"explore-start", "explore-publish", "explore-release"}
TALLY_FIELDS = ("opened", "repeated", "unclassifiable", "searches", "failed")
TALLY = re.compile(
    r"\bexplorer-source-tally-v1\s+"
    + r"\s+".join(fr"{key}=(?P<{key}>[0-9]{{1,9}}|unknown)" for key in TALLY_FIELDS)
    + r"(?=$|\s|[.,;)])"
)


def count(value):
    return value if type(value) is int and value >= 0 else None


def read_events(replies):
    events = {}
    for reply in replies:
        if not isinstance(reply, dict):
            raise ValueError("expected a raw read page or an exact read reply")
        page = [reply["event"]] if "event" in reply else reply.get("events")
        if not isinstance(page, list):
            raise ValueError("expected a raw read page or an exact read reply")
        for event in page:
            if (not isinstance(event, dict) or not count(event.get("sequence"))
                    or not isinstance(event.get("data"), dict)
                    or not isinstance(event.get("actor"), str)
                    or not isinstance(event.get("op"), str)):
                raise ValueError("invalid journal event in a saved reply")
            seq = event["sequence"]
            if events.setdefault(seq, event) != event:
                raise ValueError(f"saved replies disagree at sequence {seq}")
    return dict(sorted(events.items()))


def index_events(events):
    runs = defaultdict(dict)
    residents = defaultdict(list)
    for seq, event in events.items():
        data = event["data"]
        op, kind = event["op"], data.get("kind")
        if op == "sleep" or (op == "shelf" and kind in ROUND_KINDS):
            residents[event["actor"]].append(event)
        if event["actor"] != CONTROLLER:
            continue
        if op == "say":
            text = data.get("text", "")
            for prefix, label in ((ASSIGNMENT_PREFIX, "assignment"), (WAIT_PREFIX, "timing")):
                if text.startswith(prefix):
                    kind, data = label, json.loads(text[len(prefix):])
                    break
            else:
                continue
        elif op != "life" or kind not in RUN_KINDS:
            continue
        if not isinstance(data, dict) or not isinstance(data.get("run"), str):
            raise ValueError(f"invalid controller record at sequence {seq}")
        run = data["run"]
        if kind in runs[run]:
            raise ValueError(f"multiple controller {kind} records for run {run}")
        runs[run][kind] = (seq, data)
    return runs, residents


def finding_refs(events, assignment, values):
    if values is None:
        return None
    if (not isinstance(values, list) or len(values) > 4
            or any(not count(seq) or seq >= assignment for seq in values)
            or len(set(values)) != len(values)):
        raise ValueError(f"invalid finding references at assignment {assignment}")
    findings = []
    for seq in values:
        event = events.get(seq)
        result = "missing"
        if event is not None:
            result = "matched" if (event["op"] == "shelf"
                                   and event["data"].get("kind") == "explore-release") else "invalid"
        findings.append({"sequence": seq, "status": result})
    return findings


def round_record(events):
    starts = [row for row in events if row["op"] == "shelf"
              and row["data"].get("kind") == "explore-start"]
    if len(starts) != 1:
        return None
    start = starts[0]
    round_id = start["data"]["round"]
    closes = [row for row in events if row["op"] == "shelf"
              and row["sequence"] > start["sequence"]
              and row["data"].get("round") == round_id
              and row["data"].get("kind") in {"explore-release", "explore-publish"}]
    close = closes[0] if len(closes) == 1 else None
    data = close["data"] if close else {}
    return {"round": round_id, "start_sequence": start["sequence"],
            "close_sequence": close["sequence"] if close else None,
            "close_kind": data.get("kind"),
            "published_ideas": len(data.get("ideas", ())) if close else None}


def source_tally(events):
    matches = [(row["sequence"], match) for row in events if row["op"] == "sleep"
               for match in TALLY.finditer(row["data"].get("note", ""))]
    if len(matches) != 1:
        return None
    seq, match = matches[0]
    counts = {key: None if value == "unknown" else int(value)
              for key, value in match.groupdict().items()}
    opened = counts["opened"]
    if opened is not None and sum(counts[key] or 0 for key in ("repeated", "unclassifiable")) > opened:
        return None
    return {"sequence": seq, **counts}


def report(replies):
    events = read_events(replies)
    runs, residents = index_events(events)
    rows = []
    for run, records in runs.items():
        assignment_seq, assignment = records.get("assignment", (None, {}))
        if (assignment.get("lane") != "explore" or assignment.get("helper") is not False
                or assignment.get("reason") == "direct"):
            continue
        start_seq, start = records.get("run-start", (None, {}))
        launch_seq, _ = records.get("run-launched", (None, {}))
        finish_seq, finish = records.get("run-finish", (None, {}))
        timing_seq, timing = records.get("timing", (None, {}))
        bounded = (start_seq is not None and launch_seq is not None and finish_seq is not None
                   and start_seq < assignment_seq < launch_seq < finish_seq)
        wake_events = [event for event in residents.get(start.get("resident"), ())
                       if bounded and launch_seq < event["sequence"] < finish_seq]
        usage = finish.get("usage", {})
        elapsed = finish.get("elapsed_seconds")
        rows.append({
            "run": run, "assignment_sequence": assignment_seq, "launch_sequence": launch_seq,
            "finish_sequence": finish_seq, "outcome": finish.get("outcome"),
            "agent": start.get("agent"), "model": start.get("model"),
            "findings": finding_refs(events, assignment_seq, assignment.get("prior_finding_sequences")),
            "round": round_record(wake_events), "source_tally": source_tally(wake_events),
            "timing_sequence": timing_seq, "measured_requests": count(timing.get("measured_requests")),
            "unmeasured_requests": count(timing.get("unmeasured_requests")),
            "journal_read_replies": count(timing.get("journal_read_replies")),
            "journal_read_pickups": count(timing.get("journal_read_pickups")),
            "journal_read_result_bytes": count(timing.get("journal_read_result_bytes")),
            "journal_read_tokens": None,
            "run_elapsed_seconds": elapsed if finite(elapsed) else None,
            "run_input_tokens": count(usage.get("input_tokens")),
            "run_output_tokens": count(usage.get("output_tokens")),
        })
    return sorted(rows, key=lambda row: row["assignment_sequence"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reply", type=Path, nargs="+", help="saved raw pages or exact read replies")
    parser.add_argument("--run", help="show only this complete controller run ID")
    args = parser.parse_args()
    try:
        rows = report(json.loads(path.read_bytes()) for path in args.reply)
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    if args.run is not None:
        rows = [row for row in rows if row["run"] == args.run]
        if not rows:
            parser.exit(2, "no automatic Explorer assignment for the requested run in these replies\n")
    for row in rows:
        print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
