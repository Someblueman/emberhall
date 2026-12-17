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

from house import explorer_findings  # noqa: E402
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
PAIR_FIELDS = (
    "measured_requests", "unmeasured_requests", "mailbox_seconds",
    "journal_read_replies", "journal_read_pickups", "journal_read_result_bytes", "journal_read_tokens",
    "run_elapsed_seconds", "run_input_tokens", "run_output_tokens",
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


def finding_content_status(events, assignment, findings):
    key = "prior_finding_content_sha256"
    if key not in assignment:
        return None
    digest = assignment[key]
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        return "invalid"
    if findings is None or any(finding["status"] != "matched" for finding in findings):
        return "unverified"
    rows = []
    for finding in findings:
        event = events[finding["sequence"]]
        at, reason = event.get("at"), event["data"].get("reason")
        if type(at) not in (int, float) or not isinstance(reason, str) or not reason.strip():
            return "invalid"
        try:
            rows.append(explorer_findings.content(event["sequence"], at, reason))
        except (OSError, OverflowError, ValueError):
            return "invalid"
    return "matched" if explorer_findings.content_sha256(rows) == digest else "mismatch"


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


def wake_rows(events):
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
        mailbox_seconds = timing.get("mailbox_seconds")
        findings = finding_refs(events, assignment_seq, assignment.get("prior_finding_sequences"))
        rows.append({
            "run": run, "start_sequence": start_seq,
            "assignment_sequence": assignment_seq, "launch_sequence": launch_seq,
            "finish_sequence": finish_seq, "outcome": finish.get("outcome"),
            "agent": start.get("agent"), "model": start.get("model"),
            "findings": findings, "finding_content_status": finding_content_status(events, assignment, findings),
            "round": round_record(wake_events), "source_tally": source_tally(wake_events),
            "timing_sequence": timing_seq, "measured_requests": count(timing.get("measured_requests")),
            "unmeasured_requests": count(timing.get("unmeasured_requests")),
            "mailbox_seconds": mailbox_seconds if finite(mailbox_seconds) else None,
            "journal_read_replies": count(timing.get("journal_read_replies")),
            "journal_read_pickups": count(timing.get("journal_read_pickups")),
            "journal_read_result_bytes": count(timing.get("journal_read_result_bytes")),
            "journal_read_tokens": None,
            "run_elapsed_seconds": elapsed if finite(elapsed) else None,
            "run_input_tokens": count(usage.get("input_tokens")),
            "run_output_tokens": count(usage.get("output_tokens")),
        })
    return sorted(rows, key=lambda row: row["assignment_sequence"])


def report(replies):
    return wake_rows(read_events(replies))


def pair_metrics(row):
    measured, unmeasured = row["measured_requests"], row["unmeasured_requests"]
    tally = row["source_tally"] or {}
    return {
        **{field: row[field] for field in PAIR_FIELDS},
        "mailbox_requests": measured + unmeasured if None not in (measured, unmeasured) else None,
        "source_opens": tally.get("opened"),
        "repeated_source_opens": tally.get("repeated"),
        "unclassifiable_source_opens": tally.get("unclassifiable"),
        "published_ideas": row["round"]["published_ideas"],
    }


def compare_wakes(replies, install_sequence, before_run, after_run):
    events = read_events(replies)
    install = events.get(install_sequence)
    if not install or install["op"] != "renovation-install" or install["actor"] != CONTROLLER:
        raise ValueError(f"missing controller installation record at sequence {install_sequence}")

    rows = {row["run"]: row for row in wake_rows(events)}
    for label, run in (("before", before_run), ("after", after_run)):
        wake = rows.get(run)
        if wake is None or wake["outcome"] != "success" or not (wake["round"] or {}).get("close_sequence"):
            raise ValueError(f"{label} run {run} has no completed successful automatic Explorer round")
        if any(finding["status"] != "matched" for finding in wake["findings"] or ()):
            raise ValueError(f"{label} run {run} has unverified original findings")
        if wake["finding_content_status"] not in (None, "matched"):
            raise ValueError(f"{label} run {run} has unverified finding content")

    before, after = rows[before_run], rows[after_run]
    if not before["finish_sequence"] < install_sequence < after["start_sequence"]:
        raise ValueError("the before run must finish before installation and the after run must start after it")
    if not after["findings"]:
        raise ValueError(f"after run {after_run} has no recorded original findings to witness")
    route = before["agent"], before["model"]
    if not all(route) or route != (after["agent"], after["model"]):
        raise ValueError("the two wakes need the same recorded agent and model")
    if before["round"]["close_kind"] != after["round"]["close_kind"]:
        raise ValueError("the two rounds need the same publishing or release outcome")

    baseline, observed = pair_metrics(before), pair_metrics(after)
    metrics = {}
    for field, old in baseline.items():
        new = observed[field]
        metrics[field] = {"before": old, "after": new,
                          "change": new - old if None not in (old, new) else None}
    return {"install_sequence": install_sequence, "before": before, "after": after, "metrics": metrics}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reply", type=Path, nargs="+", help="saved raw pages or exact read replies")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--run", help="show only this complete controller run ID")
    selection.add_argument("--pair", nargs=2, metavar=("BEFORE_RUN", "AFTER_RUN"),
                           help="compare two complete controller run IDs")
    parser.add_argument("--install", type=int, metavar="SEQUENCE", help="installation event for --pair")
    args = parser.parse_args()
    if (args.pair is None) != (args.install is None):
        parser.error("--pair and --install are required together")
    try:
        replies = (json.loads(path.read_bytes()) for path in args.reply)
        rows = ([compare_wakes(replies, args.install, *args.pair)] if args.pair else report(replies))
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
