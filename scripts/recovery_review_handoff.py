#!/usr/bin/env python3
"""Measure a recovered copy's review timeline from saved raw journal pages."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import re

PREFIX = "Recovered review copy published at Unix time "
MARKER = re.compile(re.escape(PREFIX) + r"([0-9]+(?:\.[0-9]+)?)\. ")
TIMELINE_KINDS = {"life:help", "life:run-start", "life:run-finish", "life:review-decided"}
DECISION_OUTCOMES = {"approved", "rejected", "conflict", "tests-failed"}


def event_time(event):
    at = event.get("at")
    if type(at) in (float, int) and math.isfinite(at):
        return at
    return None


def measure(page):
    if "life:help" not in page.get("kinds", []) or not isinstance(page.get("events"), list):
        raise ValueError("expected a raw read page filtered with --kind life:help")
    rows = []
    ordinary = 0
    for event in page["events"]:
        data = event["data"]
        if (event["op"], event["actor"], data.get("kind")) != ("life", "watch-keeper", "help"):
            continue
        run = data.get("review_run")
        reason = data.get("reason", "")
        if not reason.startswith(PREFIX):
            ordinary += bool(run)
            continue
        match = MARKER.match(reason)
        published = float(match[1]) if match else None
        if published is not None and not math.isfinite(published):
            published = None
        requested = event_time(event)
        delay = None
        issue = None
        if not run or not data.get("request"):
            issue = "missing review identity"
        elif published is None or published <= 0:
            issue = "invalid publication time"
        elif requested is None:
            issue = "invalid request time"
        elif requested < published:
            issue = "request predates publication"
        else:
            delay = requested - published
        rows.append({
            "sequence": event["sequence"],
            "review_run": run,
            "request": data.get("request"),
            "published_at": published,
            "requested_at": requested,
            "delay_seconds": delay,
            "issue": issue,
        })
    return {
        "through": page["through"],
        "has_more": page["has_more"],
        "unmarked_review_requests": ordinary,
        "marked_review_requests": rows,
    }


def stop_measurement(row, finish):
    if finish is None:
        return {"issue": "contribution finish not observed"}
    stopped = event_time(finish)
    result = {"sequence": finish["sequence"], "stopped_at": stopped}
    if stopped is None or not 0 < stopped <= row["published_at"] or finish["sequence"] >= row["sequence"]:
        return result | {"issue": "finish does not precede recovery"}
    return result | {"stop_to_publication_seconds": row["published_at"] - stopped}


def decision_measurement(row, start, decisions):
    decision = next((event for event in decisions if event["sequence"] > row["sequence"]), None)
    if decision is None:
        return {"issue": "decision after request not observed"}
    data = decision["data"]
    decided = event_time(decision)
    reviewer, review_run, outcome = data.get("reviewer"), data.get("run"), data.get("outcome")
    result = {"sequence": decision["sequence"], "decided_at": decided,
              "review_run": review_run, "reviewer": reviewer, "outcome": outcome}
    author = start["data"].get("resident") if start else None
    if not author or start["sequence"] >= row["sequence"]:
        return result | {"issue": "contribution author not established"}
    if not reviewer or reviewer == author or not review_run or review_run == row["review_run"]:
        return result | {"issue": "independent reviewer not established"}
    if outcome not in DECISION_OUTCOMES:
        return result | {"issue": "invalid decision outcome"}
    if decided is None or decided < row["requested_at"]:
        return result | {"issue": "decision does not follow request"}
    return result | {"publication_to_decision_seconds": decided - row["published_at"]}


def timeline(pages):
    """Join controller events for the exact recovered contribution run."""
    starts, finishes = {}, {}
    decisions = defaultdict(list)
    rows = []
    ordinary = 0
    through = 0
    has_more = False
    for page in pages:
        if not TIMELINE_KINDS.issubset(page.get("kinds", [])):
            raise ValueError("each timeline page must include " + ", ".join(sorted(TIMELINE_KINDS)))
        report = measure(page)
        if report["through"] <= through:
            raise ValueError("timeline page cursors must advance")
        sequence = through
        through = report["through"]
        has_more = report["has_more"]
        rows.extend(report["marked_review_requests"])
        ordinary += report["unmarked_review_requests"]
        for event in page["events"]:
            if not sequence < event["sequence"] <= through:
                raise ValueError("timeline events must be ordered within advancing page cursors")
            sequence = event["sequence"]
            if event["op"] != "life" or event["actor"] != "watch-keeper":
                continue
            data = event["data"]
            if data["kind"] == "run-start":
                starts[data["run"]] = event
            elif data["kind"] == "run-finish":
                finishes[data["run"]] = event
            elif data["kind"] == "review-decided":
                decisions[data["target"]].append(event)

    for row in rows:
        if row["issue"] is None:
            run = row["review_run"]
            row["finish"] = stop_measurement(row, finishes.get(run))
            row["decision"] = decision_measurement(row, starts.get(run), decisions[run])
    return {"through": through, "has_more": has_more,
            "unmarked_review_requests": ordinary, "marked_review_requests": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page", type=Path, nargs="+")
    parser.add_argument("--timeline", action="store_true",
                        help="join raw pages filtered for help, run start, run finish and review decision")
    args = parser.parse_args()
    if not args.timeline and len(args.page) != 1:
        parser.error("multiple pages require --timeline")
    try:
        pages = [json.loads(path.read_text(encoding="utf-8")) for path in args.page]
        result = timeline(pages) if args.timeline else measure(pages[0])
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
