#!/usr/bin/env python3
"""Compare completed source-review runs using verified `read --raw` journal pages."""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from statistics import median

BASELINE = (129350, 129654)
CONTROLLER = "watch-keeper"
MAILBOX_PREFIX = "house-mailbox-time-v1 "
INTEGRATION_PREFIX = "house-integration-v1 "
REJECTION_REQUESTS = ("successful", "failed", "unfinished", "unmeasured")


def load_pages(paths):
    events = {}
    for path in paths:
        page = json.loads(path.read_text(encoding="utf-8"))
        for event in page["events"]:
            sequence = event["sequence"]
            if sequence in events and events[sequence] != event:
                raise ValueError(f"conflicting events at sequence {sequence}")
            events[sequence] = event
    return events


def mailbox_wait(observation):
    total = observation.get("mailbox_seconds")
    voluntary = observation.get("voluntary_seconds")
    if not all(type(value) in (int, float) and math.isfinite(value)
               for value in (total, voluntary)) or not 0 <= voluntary <= total:
        return None
    if observation.get("measured_requests", 0) <= 0:
        return None
    return total - voluntary


def rejection_timing(observation):
    seconds = observation.get("rejection_seconds")
    counts = {kind: observation.get(f"rejection_{kind}_requests")
              for kind in REJECTION_REQUESTS}
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
        return None
    if any(type(count) is not int or count < 0 for count in counts.values()):
        return None
    return seconds, counts


def measure(events, window, size, *, installed_at=None):
    first, last = window
    earlier = [sequence for sequence in events if sequence <= last]
    if not earlier:
        raise ValueError(f"no journal events through {last}")
    scan_start = min(min(earlier), first)
    starts, outcomes, mailboxes, rejections = {}, {}, {}, {}
    review_tasks, review_requests = set(), set()
    finished, missing_starts = [], []
    preinstall_finishes = 0
    for sequence in range(scan_start, last + 1):
        if sequence not in events:
            raise ValueError(f"missing journal event {sequence}")
        event = events[sequence]
        data, actor = event["data"], event["actor"]
        if event["op"] == "say":
            message = data.get("text", "")
            if actor == CONTROLLER and message.startswith(MAILBOX_PREFIX):
                observation = json.loads(message[len(MAILBOX_PREFIX):])
                mailboxes[observation["run"]] = observation
            elif message.startswith(INTEGRATION_PREFIX):
                receipt = json.loads(message[len(INTEGRATION_PREFIX):])
                if receipt.get("status") == "rejected" and receipt.get("review_assignment"):
                    rejections[receipt["review_assignment"]] = (actor, receipt["run"])
            continue
        if event["op"] == "task" and data.get("review_run"):
            review_tasks.add(data["task"])
        if event["op"] != "life":
            continue
        kind, run = data.get("kind"), data.get("run")
        if kind == "help" and (data.get("review_run") or data.get("task") in review_tasks):
            review_requests.add(data["request"])
        if actor != CONTROLLER:
            continue
        if kind == "run-start":
            request = data.get("help_request", "")
            source_review = (request.startswith("source-review-") or request in review_requests
                             or data.get("task") in review_tasks or "review_lease_seconds" in data)
            starts[run] = (sequence, source_review)
        elif kind in {"review-decided", "review-expired"}:
            outcomes[run] = data
        elif kind == "run-finish" and sequence >= first:
            finished.append((sequence, run))

    eligible = []
    for sequence, run in finished:
        if run not in starts:
            missing_starts.append(sequence)
            continue
        started, source_review = starts[run]
        if not (source_review or run in outcomes):
            continue
        if installed_at is not None and started <= installed_at:
            preinstall_finishes += 1
            continue
        eligible.append((sequence, run))

    outcome_counts = Counter()
    reject_waits = []
    matched_receipts = partial_reject_waits = 0
    request_waits = []
    request_counts = Counter(dict.fromkeys(REJECTION_REQUESTS, 0))
    incomplete_requests_by_outcome = Counter()
    observed_request_timing = 0
    cohort = eligible[:size]
    for _, run in cohort:
        decision = outcomes.get(run, {})
        outcome = decision.get("outcome")
        if outcome is None:
            outcome = "expired" if decision else "no_recorded_outcome"
        outcome_counts[outcome] += 1
        observation = mailboxes.get(run, {})
        timing = rejection_timing(observation)
        if timing is not None:
            seconds, counts = timing
            observed_request_timing += 1
            request_counts.update(counts)
            if counts["successful"] or counts["failed"]:
                request_waits.append(seconds)
            if counts["unfinished"] or counts["unmeasured"]:
                incomplete_requests_by_outcome[outcome] += 1
        if outcome != "rejected":
            continue
        if rejections.get(run) == (decision["reviewer"], decision["target"]):
            matched_receipts += 1
        wait = mailbox_wait(observation)
        if wait is not None:
            reject_waits.append(wait)
            partial_reject_waits += observation.get("unmeasured_requests") != 0

    return {
        "window": window,
        "eligible_finishes": len(eligible),
        "cohort_size": len(cohort),
        "cohort_complete": len(cohort) == size and not missing_starts,
        "cohort_finish_sequences": [sequence for sequence, _ in cohort],
        "missing_run_starts_at_finishes": missing_starts,
        "excluded_preinstall_finishes": preinstall_finishes,
        "outcomes": dict(outcome_counts),
        "matched_rejection_receipts": matched_receipts,
        "measured_reject_waits": len(reject_waits),
        "partial_reject_waits": partial_reject_waits,
        "missing_reject_waits": outcome_counts["rejected"] - len(reject_waits),
        "median_reject_nonvoluntary_mailbox_seconds": median(reject_waits) if reject_waits else None,
        "explicit_rejection_wait": {
            "runs_with_observation": observed_request_timing,
            "runs_without_observation": len(cohort) - observed_request_timing,
            "request_counts": dict(request_counts),
            "runs_with_incomplete_requests_by_outcome": dict(incomplete_requests_by_outcome),
            "timed_runs": len(request_waits),
            "min_seconds": min(request_waits, default=None),
            "median_seconds": median(request_waits) if request_waits else None,
            "max_seconds": max(request_waits, default=None),
        },
    }


def comparison(before, after):
    key = "median_reject_nonvoluntary_mailbox_seconds"
    if not all(report["cohort_complete"] and report[key] is not None
               and not report["missing_reject_waits"]
               and report["matched_rejection_receipts"] == report["outcomes"].get("rejected", 0)
               for report in (before, after)):
        return None
    if before[key] <= 0:
        return None
    return {"observed_reduction_percent": (1 - after[key] / before[key]) * 100,
            "observed_under_120_seconds": after[key] < 120,
            "observed_at_least_75_percent_lower": after[key] <= before[key] * 0.25}


def sequence_window(value):
    try:
        first, last = map(int, value.split(":"))
        if 1 <= first <= last:
            return first, last
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected START:END with 1 <= START <= END")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=sequence_window, default=BASELINE)
    parser.add_argument("--before-pages", nargs="+", required=True, type=Path)
    parser.add_argument("--after", type=sequence_window)
    parser.add_argument("--after-pages", nargs="+", type=Path)
    parser.add_argument("--installed-at", type=int, help="verified runtime installation sequence")
    parser.add_argument("--size", default=20, type=int, help="first N eligible finishes per window")
    args = parser.parse_args()
    if args.size < 1:
        parser.error("cohort size must be positive")
    if any(value is not None for value in (args.after, args.after_pages, args.installed_at)):
        if not (args.after_pages and args.after and args.installed_at
                and args.before[1] < args.installed_at < args.after[0]):
            parser.error("supply after pages and a window strictly after installation, with before ending before it")
    try:
        before = measure(load_pages(args.before_pages), args.before, args.size)
        report = {"before": before, "after": None, "comparison": None,
                  "queue_cause_attributed": False}
        if args.after:
            after = measure(load_pages(args.after_pages), args.after, args.size,
                            installed_at=args.installed_at)
            report.update(after=after, comparison=comparison(before, after), installed_at=args.installed_at)
    except (KeyError, TypeError, ValueError) as error:
        parser.error(f"invalid journal pages: {error}")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
