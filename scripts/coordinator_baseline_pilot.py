#!/usr/bin/env python3
"""Freeze and resume advisory mailbox measurements through the fixed client."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import time


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class FixedReads:
    def __init__(self, client, resident, limit=10, timeout=120):
        self.client = client
        self.resident = resident
        self.limit = limit
        self.calls = []
        self.timeout = timeout

    def page(self, after, limit=None):
        started = time.monotonic()
        call = {"after": after, "rows": None}
        self.calls.append(call)
        try:
            reply = subprocess.run(
                [str(self.client), "read", "--as", self.resident, "--raw",
                 "--after", str(after), "--limit", str(limit or self.limit)],
                capture_output=True, check=True, text=True, timeout=self.timeout,
            )
            page = json.loads(reply.stdout)
            call["rows"] = len(page["events"])
            return page
        finally:
            call["seconds"] = time.monotonic() - started

    def identity(self):
        rows = self.page(0, 1)["events"]
        if len(rows) != 1 or rows[0]["sequence"] != 1 or rows[0]["op"] != "found":
            raise ValueError("expected the verified journal foundation")
        return digest(rows[0])

    def events(self, after, through):
        if not 0 <= after < through:
            raise ValueError("expected a nonempty pinned sequence window")
        while after < through:
            page = self.page(after, min(self.limit, through - after))
            end = page["through"]
            if (not after < end <= through <= page["latest"]
                    or page["has_more"] != (end < page["latest"])
                    or [row["sequence"] for row in page["events"]] != list(range(after + 1, end + 1))):
                raise ValueError("journal reply does not cover the pinned window")
            yield from page["events"]
            after = end


def measure(rows, plan, arm, witness, *, pending=()):
    """Join only controller-issued assignments and successful timed run finishes."""
    runs = {}
    for row in rows:
        data = row["data"]
        if row["actor"] != "watch-keeper" or row["op"] != "life":
            continue
        if data["kind"] in ("run-start", "run-finish"):
            runs.setdefault(data["run"], {}).setdefault(data["kind"], []).append(row)

    result = {key: [] for key in ("matched", "incomplete", "ambiguous", "cross_install")}
    for run, parts in sorted(runs.items()):
        starts, finishes = parts.get("run-start", []), parts.get("run-finish", [])
        if starts:
            data = starts[0]["data"]
            if [data[k] for k in ("mode", "agent", "model")] != plan["route"]:
                continue
        if len(starts) > 1 or len(finishes) > 1:
            result["ambiguous"].append(run)
            continue
        if not starts or not finishes:
            result["cross_install" if not starts and run in pending else "incomplete"].append(run)
            continue
        start, finish = starts[0], finishes[0]
        exposure = witness.get(run)
        if exposure is None or exposure["archive_sha256"] != arm["archive_sha256"]:
            result["ambiguous"].append(run)
            continue
        if not arm["install_sequence"] < start["sequence"] < finish["sequence"]:
            result["cross_install"].append(run)
            continue
        data = finish["data"]
        seconds = data["elapsed_seconds"]
        if (data["outcome"] != "success" or not math.isfinite(seconds) or seconds < 0):
            result["incomplete"].append(run)
            continue
        result["matched"].append({"run": run, "seconds": seconds, "usage": data["usage"]})
    result["total_seconds"] = sum(row["seconds"] for row in result["matched"])
    return result


def collect(reads, plan, witnesses, saved=None, *, through_phase="after"):
    identity = reads.identity()
    baseline_plan = {key: value for key, value in plan.items() if key != "after"}
    if saved is not None:
        if (saved["version"] != 1 or saved["journal"] != identity
                or saved["plan"] != baseline_plan or saved["before_sha256"] != digest(saved["before"])):
            raise ValueError("checkpoint does not match journal, plan or baseline digest")
        record = dict(saved)
    else:
        arm = plan["before"]
        rows = reads.events(arm["after"], arm["through"])
        before = measure(rows, plan, arm, witnesses)
        record = {"version": 1, "journal": identity, "plan": baseline_plan,
                  "before": before, "before_sha256": digest(before)}
    if through_phase == "after":
        arm = plan["after"]
        if not (plan["before"]["through"] < arm["install_sequence"] <= arm["after"]
                and plan["before"]["archive_sha256"] != arm["archive_sha256"]):
            raise ValueError("after arm needs a distinct installed archive and later window")
        sequence = arm["install_sequence"]
        install, = reads.events(sequence - 1, sequence)
        if (install["op"] != "renovation-install" or install["actor"] != "watch-keeper"
                or install["data"]["runtime_sha256"] != arm["archive_sha256"]
                or install["data"]["previous_runtime_sha256"] != plan["before"]["archive_sha256"]):
            raise ValueError("journal installation does not bind the two measurement arms")
        rows = reads.events(arm["after"], arm["through"])
        record["after"] = measure(rows, plan, arm, witnesses,
                                  pending=record["before"]["incomplete"])
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as", dest="resident", required=True)
    parser.add_argument("--client", type=Path, default=Path.cwd() / ".house-client")
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--witnesses", type=Path, required=True)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--baseline-only", action="store_true")
    args = parser.parse_args()
    reads = FixedReads(args.client, args.resident)
    result = collect(reads, json.loads(args.plan.read_text()),
                     json.loads(args.witnesses.read_text()),
                     json.loads(args.resume.read_text()) if args.resume else None,
                     through_phase="before" if args.baseline_only else "after")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
