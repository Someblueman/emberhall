"""Join process-bound readability evidence to verified source-review starts."""

import re

from house.life import CONTROLLER
from scripts.review_queue_live_comparison import require


def audit(record, first, last, captures, *, runtime_sha256):
    """Audit inclusive journal bounds using trusted installed-process captures.

    Missing observations leave a zero unknown. A matched unreadable start is
    still a violation if part of the window has no observation.
    """
    require(type(first) is int and type(last) is int and 1 <= first <= last,
            "expected inclusive journal sequence bounds")
    require(isinstance(runtime_sha256, str) and re.fullmatch(r"[0-9a-f]{64}", runtime_sha256),
            "expected installed archive digest")
    state, events, head = record.read()
    require(head and len(events) == state["sequence"] and last <= len(events),
            "verified journal does not cover the requested window")

    requests, runs = state["life"]["requests"], state["life"]["runs"]
    tasks = state["tasks"]
    starts = {}
    for seq in range(first, last + 1):
        event = events[seq - 1]
        if event["actor"] != CONTROLLER or event["op"] != "life":
            continue
        data = event["data"]
        if data["kind"] != "run-start":
            continue
        run = data["run"]
        request = requests.get(data.get("help_request"), {})
        # Task completion changes its status but preserves the review target.
        task_review = any(tasks.get(item.get("task"), {}).get("review_run") for item in (request, data))
        if runs[run].get("review", {}).get("target") or request.get("review_run") or task_review:
            starts[seq] = run

    observed = {}
    instrumented = False
    for capture in captures:
        require(capture.runtime_sha256 == capture.process.runtime_sha256 == runtime_sha256
                and capture.runtime_embedded and capture.runtime_binding == "executing-archive",
                "review admission evidence is not bound to the installed archive")
        if capture.review_admissions is None:
            continue
        instrumented = True
        for row in capture.review_admissions:
            if not first <= row.sequence <= last:
                continue
            require(starts.get(row.sequence) == row.run,
                    f"review admission does not match journal start at {row.sequence}")
            require(row.sequence not in observed, f"duplicate review admission at {row.sequence}")
            observed[row.sequence] = row.readable

    missing = sorted(starts.keys() - observed.keys())
    violations = sorted(seq for seq, readable in observed.items() if not readable)
    complete = instrumented and not missing
    return {"journal_head": head, "window": [first, last], "complete": complete,
            "review_starts_observed": len(observed), "missing_sequences": missing,
            "unreadable_reviews_admitted": len(violations) if complete or violations else None,
            "violation_sequences": violations}
