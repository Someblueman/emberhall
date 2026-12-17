#!/usr/bin/env python3
"""Measure a recovered copy's handoff from a saved raw help-event page."""

import argparse
import json
import math
from pathlib import Path
import re

PREFIX = "Recovered review copy published at Unix time "
MARKER = re.compile(re.escape(PREFIX) + r"([0-9]+(?:\.[0-9]+)?)\. ")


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
        requested = event.get("at")
        if type(requested) not in (float, int) or not math.isfinite(requested):
            requested = None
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page", type=Path)
    args = parser.parse_args()
    try:
        result = measure(json.loads(args.page.read_text(encoding="utf-8")))
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
