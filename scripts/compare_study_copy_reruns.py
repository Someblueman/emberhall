#!/usr/bin/env python3
"""Compare two saved reports from the bounded journal study."""

import argparse
import json
import math
from pathlib import Path
import re


CHECKS = {"coverage", "replay", "size"}
TIMINGS = {("journal", "timings"), ("closed_runs", "archive_verification_s")}
PACK_MEASUREMENTS = {
    ("journal", "bytes"),
    ("journal", "earlier_cut", "stock"),
    ("journal", "earlier_cut", "candidate"),
    ("scratch_peak_observed_bytes",),
} | {
    (layout, field) for layout in ("stock", "candidate")
    for field in ("included_bytes", "hot_bytes_over_cap", "net_journal_bytes_per_day", "projected_total_bytes")
}


def report_evidence(report):
    if not isinstance(report, dict) or "error" in report:
        raise ValueError("the study did not produce a complete report")
    if report.get("input") not in ("fixture", "approved-copies"):
        raise ValueError("unknown study input kind")
    for section in ("journal", "closed_runs", "checks", "limits", "window", "stock", "candidate"):
        if not isinstance(report.get(section), dict) or not report[section]:
            raise ValueError(f"missing study section {section}")
    checks = report["checks"]
    if checks.keys() != CHECKS or any(value not in ("pass", "fail", "unverified") for value in checks.values()):
        raise ValueError("missing or unknown study check results")
    journal = report["journal"].get("source")
    runs = report["closed_runs"].get("source")
    if not isinstance(journal, dict) or not isinstance(runs, dict):
        raise ValueError("missing journal or closed-run source details")
    for source, key, length in ((journal, "head", 40), (journal, "bundle_sha256", 64),
                                (journal, "ordered_events_sha256", 64), (runs, "sha256", 64)):
        value = source.get(key)
        if not isinstance(value, str) or not re.fullmatch(rf"[0-9a-f]{{{length}}}", value):
            raise ValueError(f"missing or invalid source field {key}")
    return {"head": journal["head"], "bundle_sha256": journal["bundle_sha256"],
            "closed_runs_sha256": runs["sha256"]}


def differences(left, right, path=()):
    if path in TIMINGS:
        return
    if isinstance(left, dict) and isinstance(right, dict):
        for key in sorted(left.keys() | right.keys()):
            if key not in left or key not in right:
                yield (*path, key)
            else:
                yield from differences(left[key], right[key], (*path, key))
    elif type(left) is not type(right) or left != right:
        yield path


def pack_measurement(path):
    return any(path[:len(prefix)] == prefix for prefix in PACK_MEASUREMENTS)


def compare(producer, recipient):
    evidence = {}
    incomplete = {}
    for side, report in (("producer", producer), ("recipient", recipient)):
        try:
            evidence[side] = report_evidence(report)
        except ValueError as error:
            incomplete[side] = str(error)

    result = {
        "inputs": evidence,
        "study_checks": {
            "producer": producer.get("checks") if isinstance(producer, dict) else None,
            "recipient": recipient.get("checks") if isinstance(recipient, dict) else None,
        },
    }
    if incomplete:
        return result | {"comparison": "incomplete", "issues": incomplete}
    changed = []
    pack_changes = []
    for path in differences(producer, recipient):
        fields = pack_changes if pack_measurement(path) else changed
        fields.append(".".join(path))
    result["pack_measurements"] = {
        "changed_fields": pack_changes,
        "candidate_included_bytes": {"producer": producer["candidate"].get("included_bytes"),
                                     "recipient": recipient["candidate"].get("included_bytes")},
        "candidate_projected_total_bytes": {"producer": producer["candidate"].get("projected_total_bytes"),
                                            "recipient": recipient["candidate"].get("projected_total_bytes")},
    }
    if changed:
        return result | {"comparison": "different", "changed_fields": changed}
    verified = all(value == "pass" for value in recipient["checks"].values())
    return result | {"comparison": "match", "study_verified": verified}


def seconds(value):
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError("expected finite, nonnegative seconds")
    return number


def count(value):
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("expected a nonnegative integer")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("producer", type=Path, help="saved report made before handoff")
    parser.add_argument("recipient", type=Path, help="saved report from the independent rerun")
    parser.add_argument("--provisioning-seconds", type=seconds, help="wall time to open and verify the held copy")
    parser.add_argument("--blocked-attempts", type=count, help="study attempts blocked by unavailable inputs")
    parser.add_argument("--repeated-attempts", type=count, help="extra attempts after an input problem")
    parser.add_argument("--lost-study-seconds", type=seconds, help="wall time spent on attempts discarded after input problems")
    parser.add_argument("--retained-bytes", type=count, help="logical bytes charged for the hold")
    args = parser.parse_args(argv)
    try:
        producer = json.loads(args.producer.read_text(encoding="utf-8"))
        recipient = json.loads(args.recipient.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        parser.exit(2, f"could not read the saved study reports: {error}\n")
    result = compare(producer, recipient)
    result["handoff"] = {"provisioning_seconds": args.provisioning_seconds,
                         "blocked_attempts": args.blocked_attempts,
                         "repeated_attempts": args.repeated_attempts,
                         "lost_study_seconds": args.lost_study_seconds,
                         "retained_bytes": args.retained_bytes}
    print(json.dumps(result, sort_keys=True))
    if result["comparison"] == "different":
        return 1
    return 0 if result.get("study_verified") else 2


if __name__ == "__main__":
    raise SystemExit(main())
