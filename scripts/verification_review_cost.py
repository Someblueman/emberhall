#!/usr/bin/env python3
"""Measure whole-review cost from the fixed client's journal pages."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import median
import subprocess


KINDS = ("run-start", "review-decided", "run-finish")
FILTERS = tuple(f"life:{kind}" for kind in KINDS)
TOKEN_FIELDS = ("input_tokens", "output_tokens", "total_tokens")
CLIENT = Path(__file__).resolve().parents[1] / ".house-client"


def read_page(resident, after):
    command = [str(CLIENT), "read", "--raw", "--as", resident, "--after", str(after), "--limit", "200"]
    command.extend(f"--kind={kind}" for kind in FILTERS)
    result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=150)
    if result.returncode:
        raise ValueError(f"journal read after {after} failed: {result.stderr.strip()}")
    return json.loads(result.stdout)


def window_events(after, through, fetch):
    if not 0 <= after < through:
        raise ValueError("expected 0 <= after < through")
    cursor = after
    while cursor < through:
        page = fetch(cursor)
        end = page["through"]
        latest = page["latest"]
        if set(page.get("kinds", ())) != set(FILTERS):
            raise ValueError("expected raw pages with all three review event filters")
        if type(end) is not int or type(latest) is not int or not cursor < end <= latest:
            raise ValueError(f"journal page made no valid progress after {cursor}")
        if latest < through or page["has_more"] != (end < latest):
            raise ValueError("journal page does not cover the requested window")
        previous = cursor
        for event in page["events"]:
            sequence = event["sequence"]
            if type(sequence) is not int or not previous < sequence <= end:
                raise ValueError("journal events are out of order or outside their page")
            data = event["data"]
            if event["op"] != "life" or data["kind"] not in KINDS:
                raise ValueError("journal page returned an unexpected event kind")
            if sequence <= through and event["actor"] == "watch-keeper":
                yield event
            previous = sequence
        cursor = end


def resume_runs(report, after):
    if report.get("includes_contribution") is not True:
        raise ValueError("resume requires an export with --include-contribution")
    lower, upper = report["after_exclusive"], report["through_inclusive"]
    if type(lower) is not int or type(upper) is not int or not 0 <= lower < upper == after:
        raise ValueError("resume export must end at --after")
    runs = {}
    last_start = lower
    for row in report["runs"]:
        run, start = row["review_run"], row["start"]
        if not isinstance(run, str) or not run or run in runs:
            raise ValueError("invalid or duplicate review run in resume export")
        if type(start) is not int or not last_start < start <= after:
            raise ValueError("invalid admission sequence in resume export")
        for field in ("finish", "decision"):
            sequence = row[field]
            if sequence is not None and (type(sequence) is not int or not start < sequence <= after):
                raise ValueError(f"{field} outside the resume export window")
        runs[run] = row.copy()
        last_start = start
    if len(runs) != report["all"]["admitted"]:
        raise ValueError("detailed admissions do not match the resume export count")
    return runs


def review_runs(events, *, include_contribution=False, runs=None):
    if runs is None:
        runs = {}
    for event in events:
        data = event["data"]
        run = data["run"]
        kind = data["kind"]
        if kind == "run-start":
            if data["mode"] == "review":
                if run in runs:
                    raise ValueError("duplicate review admission")
                runs[run] = {
                    "route": f"{data['agent']}/{data['model']}",
                    "start": event["sequence"],
                    "finish": None,
                    "decision": None,
                    "decision_outcome": None,
                    "elapsed_seconds": None,
                    "usage": {},
                }
                if include_contribution:
                    runs[run]["review_run"] = run
            continue
        if run not in runs:
            continue
        row = runs[run]
        if kind == "review-decided":
            row.update(decision=event["sequence"], decision_outcome=data["outcome"])
            if include_contribution:
                row["contribution"] = data["target"]
        elif kind == "run-finish":
            row.update(finish=event["sequence"], elapsed_seconds=data["elapsed_seconds"], usage=data["usage"])
    return list(runs.values())


def summarize(runs):
    finished = [run for run in runs if run["finish"] is not None]
    durations = [run["elapsed_seconds"] / 60 for run in finished]
    token_summary = {}
    for field in TOKEN_FIELDS:
        values = [run["usage"][field] for run in finished if field in run["usage"]]
        token_summary[field] = {
            "reported": len(values),
            "missing": len(finished) - len(values),
            "median": median(values) if values else None,
            "sum": sum(values) if values else None,
        }
    return {
        "admitted": len(runs),
        "finished": len(finished),
        "unfinished": len(runs) - len(finished),
        "recorded_source_decisions": sum(run["decision"] is not None for run in runs),
        "finished_without_recorded_source_decision": sum(run["decision"] is None for run in finished),
        "median_elapsed_minutes": round(median(durations), 3) if durations else None,
        "tokens": token_summary,
    }


def measure(after, through, fetch, *, details=False, include_contribution=False, resume=None):
    if resume is None:
        lower, prior = after, None
    else:
        prior = resume_runs(resume, after)
        lower = resume["after_exclusive"]
        include_contribution = True
    runs = review_runs(window_events(after, through, fetch),
                       include_contribution=include_contribution, runs=prior)
    by_route = {}
    for run in runs:
        by_route.setdefault(run["route"], []).append(run)
    report = {
        "after_exclusive": lower,
        "through_inclusive": through,
        "cohort": "Supervisor review-mode admissions, observed through the upper sequence.",
        "scope": "Elapsed time covers the whole resident run. Test time and suite executions are unmeasured.",
        "all": summarize(runs),
        "by_route": {route: summarize(rows) for route, rows in sorted(by_route.items())},
    }
    if details or include_contribution:
        report["runs"] = runs
    if include_contribution:
        report["includes_contribution"] = True
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as", dest="resident", required=True)
    parser.add_argument("--after", type=int, required=True, help="exclusive first sequence")
    parser.add_argument("--through", type=int, required=True, help="inclusive observation cutoff")
    parser.add_argument("--details", action="store_true", help="include start, finish and decision sequences per run")
    parser.add_argument("--include-contribution", action="store_true",
                        help="include review run IDs and the stopped contribution from each decision")
    parser.add_argument("--resume", type=Path,
                        help="extend a prior --include-contribution export ending at --after")
    args = parser.parse_args()
    try:
        resume = None
        if args.resume is not None:
            resume = json.loads(args.resume.read_text(encoding="utf-8"))
            if not isinstance(resume, dict):
                raise ValueError("resume file must contain a review cost export")
        report = measure(args.after, args.through, lambda after: read_page(args.resident, after),
                         details=args.details, include_contribution=args.include_contribution, resume=resume)
    except (ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
    print(json.dumps(report, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
