#!/usr/bin/env python3
"""Compare saved installed-runtime mailbox observations without accessing the house."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

FORMAT = "warm-mailbox-installed-pair-v1"
MAX_BYTES = 1024 * 1024
MAX_ROWS = 256
CASES = {"unchanged", "external-append", "authority-allow", "authority-deny", "load"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key: {key}")
        result[key] = value
    return result


def read_json(path):
    with Path(path).open("rb") as source:
        data = source.read(MAX_BYTES + 1)
    require(len(data) <= MAX_BYTES, f"file exceeds {MAX_BYTES} bytes: {path}")
    return json.loads(data, object_pairs_hook=unique_object), hashlib.sha256(data).hexdigest()


def digest(value, label):
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value),
            f"{label} must be a SHA-256")


def number(value, label, minimum=0):
    require(type(value) is int and value >= minimum, f"invalid {label}")
    return value


def rows(value, label, minimum=1):
    require(isinstance(value, list) and minimum <= len(value) <= MAX_ROWS,
            f"{label} requires {minimum} to {MAX_ROWS} rows")
    result = {}
    for row in value:
        key = row["id"]
        require(isinstance(key, str) and 0 < len(key) <= 96 and key not in result,
                f"invalid or duplicate {label} id")
        result[key] = row
    return result


def plan_fields(plan):
    require(plan["format"] == FORMAT, "unknown plan format")
    digest(plan["traffic_sha256"], "traffic manifest")
    baseline, installed = (plan["runtime_sha256"][phase] for phase in ("before", "after"))
    digest(baseline, "before runtime")
    digest(installed, "after runtime")
    require(baseline != installed, "plan requires distinct runtime manifests")
    requests = rows(plan["requests"], "planned requests")
    require({row["case"] for row in requests.values()} == CASES, "missing or unknown request cases")
    require(sum(row["case"] == "load" for row in requests.values()) >= 2,
            "plan requires at least two load requests")
    for row in requests.values():
        digest(row["input_sha256"], "request input")
        digest(row["expected_reply_sha256"], "expected reply")
    ticks = rows(plan["ticks"], "planned ticks", minimum=2)
    offsets = [number(row["due_ms"], "tick due time") for row in ticks.values()]
    require(offsets == sorted(set(offsets)), "tick due times must increase")
    number(plan["max_tick_lateness_ms"], "tick lateness bound", minimum=1)
    number(plan["max_tick_duration_ms"], "tick duration bound", minimum=1)
    return requests, ticks


def capture_fields(capture, phase, plan, plan_sha, requests, ticks):
    require(capture["format"] == FORMAT and capture["phase"] == phase,
            f"wrong capture format or phase: {phase}")
    require(capture["plan_sha256"] == plan_sha, f"{phase} plan mismatch")
    require(capture["runtime_sha256"] == plan["runtime_sha256"][phase],
            f"{phase} runtime mismatch")
    require(capture["traffic_sha256"] == plan["traffic_sha256"], f"{phase} traffic mismatch")
    digest(capture["raw_trace_sha256"], f"{phase} raw trace")
    require(number(capture["dropped_rows"], "dropped rows") == 0, f"{phase} trace lost rows")
    actual_requests = rows(capture["requests"], f"{phase} requests")
    require(actual_requests.keys() == requests.keys(), f"{phase} request set mismatch")
    for key, row in actual_requests.items():
        planned = requests[key]
        require(row["input_sha256"] == planned["input_sha256"], f"{phase} altered request: {key}")
        digest(row["reply_sha256"], f"{phase} reply: {key}")
        number(row["read_calls"], "verified read count")
        number(row["replay_applies"], "replay apply count")
        number(row["enqueued_ms"], "request enqueue time")
        number(row["dispatch_ms"], "request dispatch time", row["enqueued_ms"])
        number(row["done_ms"], "request completion time", row["dispatch_ms"])
        number(row["head_delta"], "observed ledger head delta")

    actual_ticks = rows(capture["ticks"], f"{phase} ticks", minimum=0)
    require(actual_ticks.keys() <= ticks.keys(), f"{phase} unexpected tick")
    previous_end = 0
    for key, plan_tick in ticks.items():
        if key not in actual_ticks:
            continue
        row = actual_ticks[key]
        start = number(row["start_ms"], "tick start", max(previous_end, plan_tick["due_ms"]))
        previous_end = number(row["end_ms"], "tick end", start)
        require(type(row["serviced"]) is bool, "invalid tick service flag")
    return actual_requests, actual_ticks


def assess_capture(plan, requests, ticks, actual_requests, actual_ticks):
    late, slow, missing, unserviced, concurrent, pending = [], [], [], [], [], []
    load = [row for key, row in actual_requests.items() if requests[key]["case"] == "load"]
    for key, planned in ticks.items():
        due = planned["due_ms"]
        if sum(r["enqueued_ms"] <= due < r["done_ms"] for r in load) >= 2:
            pending.append(key)
        if key not in actual_ticks:
            missing.append(key)
            continue
        row = actual_ticks[key]
        if row["end_ms"] - planned["due_ms"] > plan["max_tick_lateness_ms"]:
            late.append(key)
        if row["end_ms"] - row["start_ms"] > plan["max_tick_duration_ms"]:
            slow.append(key)
        if not row["serviced"]:
            unserviced.append(key)
        load_active = sum(
            r["dispatch_ms"] <= row["start_ms"] and row["end_ms"] < r["done_ms"]
            for r in load
        )
        if load_active >= 2 and row["serviced"]:
            concurrent.append(key)
    return {
        "reply_mismatches": [key for key, r in actual_requests.items()
                             if r["reply_sha256"] != requests[key]["expected_reply_sha256"]],
        "unchanged_replay_applies": {key: r["replay_applies"] for key, r in actual_requests.items()
                                    if requests[key]["case"] == "unchanged"},
        "invalid_head_delta": [
            key for key, r in actual_requests.items()
            if requests[key]["case"] != "load"
            and r["head_delta"] != int(requests[key]["case"] == "external-append")
        ],
        "missing_verified_reads": [key for key, r in actual_requests.items()
                                   if requests[key]["case"] in {"unchanged", "external-append"}
                                   and not r["read_calls"]],
        "external_append_replay_applies": {
            key: r["replay_applies"] for key, r in actual_requests.items()
            if requests[key]["case"] == "external-append"
        },
        "missing_ticks": missing,
        "late_ticks": late,
        "slow_ticks": slow,
        "unserviced_ticks": unserviced,
        "ticks_with_pending_load_at_due_time": pending,
        "ticks_with_concurrent_dispatch": concurrent,
    }


def compare(plan, plan_sha, captures):
    requests, ticks = plan_fields(plan)
    fields = {phase: capture_fields(capture, phase, plan, plan_sha, requests, ticks)
              for phase, capture in captures.items()}
    observations = {phase: assess_capture(plan, requests, ticks, *pair)
                    for phase, pair in fields.items()}
    missing = [phase for phase in ("before", "after") if phase not in fields]
    if missing:
        return {"status": "missing-captures", "missing": missing, "observations": observations}

    before, after = observations["before"], observations["after"]
    parity = [key for key in requests
              if fields["before"][0][key]["reply_sha256"] != fields["after"][0][key]["reply_sha256"]]
    criteria = {
        "expected_reply_parity": not parity and not (before["reply_mismatches"] or after["reply_mismatches"]),
        "matched_verified_reads": all(not (o["invalid_head_delta"] or o["missing_verified_reads"])
                                     for o in observations.values()),
        "zero_replay_on_unchanged": all(n == 0 for n in after["unchanged_replay_applies"].values()),
        "single_replay_on_external_append": all(n == 1 for n in after["external_append_replay_applies"].values()),
        "matched_concurrent_dispatch": len(
            set(before["ticks_with_pending_load_at_due_time"])
            & set(after["ticks_with_pending_load_at_due_time"])
            & set(after["ticks_with_concurrent_dispatch"])
        ) >= 2,
        "bounded_post_install_tick_service": not any(
            after[key] for key in ("missing_ticks", "late_ticks", "slow_ticks", "unserviced_ticks")
        ),
    }
    return {"status": "matched-pass" if all(criteria.values()) else "matched-fail",
            "criteria": criteria, "reply_parity_mismatches": parity, "observations": observations}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan")
    parser.add_argument("--before")
    parser.add_argument("--after")
    args = parser.parse_args()
    try:
        plan, plan_sha = read_json(args.plan)
        captures = {}
        for phase in ("before", "after"):
            path = getattr(args, phase)
            if path:
                capture, _ = read_json(path)
                captures[phase] = capture
        report = compare(plan, plan_sha, captures)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        print(json.dumps({"status": "rejected", "reason": str(exc)}))
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return {"matched-pass": 0, "missing-captures": 3, "matched-fail": 1}[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
