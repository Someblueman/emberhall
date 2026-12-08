#!/usr/bin/env python3
"""Print a council reading packet from the assigned resident's verified journal."""

import argparse
from collections import Counter, deque
import json
import re
import subprocess


PAGE_SIZE = 200
ROWS_PER_SECTION = 24
DAY = 24 * 60 * 60
SECTIONS = ("Failures", "Reviews", "Lessons", "Steward and enacted changes", "Possible Hearth complaints")
INTEGRATION_NOTICE = "house-integration-v1 "
REVIEW_RESULTS = {"integrated", "reviewed", "rejected", "tests-failed", "conflict"}
INTEGRATOR_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
TELEMETRY = re.compile(r"^house-[a-z0-9-]+-v\d+(?:\s|$)")
COMPLAINT = re.compile(
    r"\b(?:blocked|broken|cannot|complain\w*|crash\w*|denied|error\w*|fail\w*|"
    r"lost|missing|problem\w*|stuck|timed out|timeout\w*|won['’]t)\b", re.IGNORECASE
)


def read_mailbox(actor, after, limit):
    result = subprocess.run(
        ["./.house-client", "read", "--raw", "--as", actor,
         "--after", str(after), "--limit", str(limit)],
        capture_output=True, text=True, encoding="utf-8",
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or f"journal read exited with status {result.returncode}")
    return json.loads(result.stdout)


def one_line(text, limit=180):
    clean = " ".join(text.split())
    clean = "".join(char if char.isprintable() else "?" for char in clean)
    return clean if len(clean) <= limit else clean[:limit - 1] + "…"


def integration_report(event, text):
    try:
        report = json.loads(text[len(INTEGRATION_NOTICE):])
    except (ValueError, RecursionError):
        return None
    if not isinstance(report, dict):
        return None
    run, status = report.get("run"), report.get("status")
    if not isinstance(run, str) or not isinstance(status, str) or status not in REVIEW_RESULTS:
        return None
    request = event["id"]
    if report.get("actor") != event["actor"]:
        return None
    if (INTEGRATOR_ID.fullmatch(request) or request == f"integrated-for-review-install:{run}"
            or (event["actor"] == "watch-keeper"
                and request in {f"source-review-present-{run}", f"source-review-stale-{run}"})):
        return report
    return None


def classify(event):
    op, data = event["op"], event["data"]
    if op == "life" and data["kind"] == "run-finish":
        outcome, exit_code = data["outcome"], data["exit_code"]
        if outcome != "success" or exit_code not in (None, 0):
            exit_detail = "" if exit_code is None else f" (exit {exit_code})"
            return "Failures", f"Run {data['run']} ended {outcome}{exit_detail}"
    elif op == "renovation-failed":
        return "Failures", f"Renovation {data['proposal']} failed. {data['reason']}"
    elif op == "review":
        return "Reviews", f"Lesson {data['lesson']} reviewed. {data['evidence']}"
    elif op == "learn":
        return "Lessons", f"{data['lesson']}. {data['claim']}"
    elif op.startswith("owner-") or op in {"steward", "council-enact", "ratify"}:
        subject = data.get("scope") or data.get("proposal") or ""
        return "Steward and enacted changes", f"{op.replace('-', ' ').capitalize()} {subject}"
    elif op == "say":
        speech = data["text"]
        if speech.startswith(INTEGRATION_NOTICE):
            report = integration_report(event, speech)
            if report:
                status = report["status"]
                section = "Failures" if status in {"tests-failed", "conflict"} else "Reviews"
                reason = report.get("reason") or ""
                return section, f"Integration reported {status} for run {report['run']}. {reason}"
        elif not TELEMETRY.match(speech):
            speech = " ".join(speech.split())
            match = COMPLAINT.search(speech)
            if match:
                if match.end() + len(event["actor"]) > 165:
                    speech = "…" + speech[max(0, match.start() - 55):]
                return "Possible Hearth complaints", f"{event['actor']}: {speech}"
    return None


def build_packet(read_page, after, through=None):
    if after < 0 or (through is not None and through < after):
        raise ValueError("use a nonnegative --after and a --through at or after it")

    sections = {name: deque(maxlen=ROWS_PER_SECTION) for name in SECTIONS}
    totals = Counter()
    cursor = last = after
    latest_at_start = cutoff = None
    end = through
    while True:
        limit = PAGE_SIZE if end is None else max(1, min(PAGE_SIZE, end - cursor))
        page = read_page(cursor, limit)
        events, latest = page["events"], page["latest"]
        if (page["through"] != min(cursor + limit, latest) or len(events) != page["through"] - cursor
                or any(event["sequence"] != seq for seq, event in enumerate(events, cursor + 1))):
            raise ValueError(f"incomplete or noncontiguous journal page after {cursor}")

        if latest_at_start is None:
            latest_at_start = latest
            if end is None:
                end = latest
                if events:
                    cutoff = events[0]["at"] + DAY
        if latest < end:
            raise ValueError(f"journal ends at {latest}, before requested sequence {end}")

        for event in events:
            if event["sequence"] > end or (cutoff is not None and event["at"] >= cutoff):
                end = last
                break
            last = event["sequence"]
            item = classify(event)
            if item:
                section, detail = item
                totals[section] += 1
                sections[section].append(f"- seq:{last} {one_line(detail)}")
        cursor = page["through"]
        if cursor >= end:
            break

    lines = ["Council packet", f"Scanned after {after} through {last} ({last - after} events). "
             f"Latest at first read was {latest_at_start}.",
             "Open an anchor with ./.house-client read --as YOUR-ID --full SEQUENCE"]
    for section, rows in sections.items():
        total = totals[section]
        lines.append(f"{section} ({total})")
        if total > len(rows):
            lines.append(f"- {total - len(rows)} older entries omitted. Use a narrower window to read them.")
        lines.extend(reversed(rows))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as", dest="actor", required=True, help="your assigned resident ID")
    parser.add_argument("--after", type=int, required=True, help="exclusive starting sequence")
    parser.add_argument("--through", type=int, help="inclusive ending sequence (default: up to 24 hours)")
    args = parser.parse_args()
    try:
        print(build_packet(lambda after, limit: read_mailbox(args.actor, after, limit), args.after, args.through))
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        parser.exit(2, f"council packet: {one_line(str(error))}\n")


if __name__ == "__main__":
    main()
