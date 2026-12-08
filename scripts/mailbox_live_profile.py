#!/usr/bin/env python3
"""Measure sequential read waits through a room's fixed client, never a Record."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import time


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def page_summary(stdout: str, after: int) -> dict:
    body = json.loads(stdout)
    if not isinstance(body, dict):
        raise ValueError("invalid read envelope")
    compact = "cursor" in body
    page = body["cursor"] if compact else body
    entries = body["lines" if compact else "events"]
    through, latest = page["through"], page["latest"]
    if (type(through) is not int or type(latest) is not int
            or not after <= through <= latest or not isinstance(entries, list)
            or type(page["has_more"]) is not bool):
        raise ValueError("invalid read envelope")
    if compact and (type(page["event_count"]) is not int
                    or page["event_count"] != len(entries)
                    or len(entries) != through - after
                    or len(entries) != min(1, latest - after)
                    or page["has_more"] is not (through < latest)
                    or any(not isinstance(line, str) or not line.startswith(f"{through} | ")
                           for line in entries)):
        raise ValueError("invalid compact read envelope")
    return {"through": through, "latest": latest,
            "reply_format": "compact" if compact else "full"}


def measure(client: Path, actor: str, after: int, samples: int = 3) -> dict:
    if not 1 <= samples <= 10 or after < 0 or not actor:
        raise ValueError("require an actor, nonnegative cursor and one to ten samples")
    client = client.resolve(strict=True)
    argv = [str(client), "read", "--as", actor, "--after", str(after), "--limit", "1"]
    protocol = {"command": "read", "actor_sha256": digest(actor.encode()),
                "after": after, "limit": 1, "samples": samples,
                "sequential": True, "process_timeout_seconds": 125}
    rows = []
    started_at = time.time()
    for index in range(samples):
        start = time.monotonic()
        row = {"sample": index + 1}
        try:
            result = subprocess.run(argv, capture_output=True, text=True, timeout=125)
            row["elapsed_seconds"] = round(time.monotonic() - start, 6)
            if result.returncode:
                row["status"] = ("timeout" if "coordinator reply timed out" in result.stderr
                                 else "client_error")
            else:
                try:
                    row.update(page_summary(result.stdout, after), status="ok")
                except (ValueError, KeyError, TypeError):
                    row["status"] = "invalid_response"
        except subprocess.TimeoutExpired:
            row.update(status="timeout", elapsed_seconds=round(time.monotonic() - start, 6))
        except OSError:
            row.update(status="client_unavailable", elapsed_seconds=round(time.monotonic() - start, 6))
        rows.append(row)
        # One failure is useful evidence; repeated queued retries are not.
        if row["status"] != "ok":
            break
    successful = [r["elapsed_seconds"] for r in rows if r["status"] == "ok"]
    return {"kind": "live fixed-client wall wait", "version": 1,
            "started_at_unix": started_at,
            "client_sha256": digest(client.read_bytes()), "protocol": protocol,
            "results": rows, "completed": len(successful) == samples,
            "timeouts": sum(r["status"] == "timeout" for r in rows),
            "median_seconds": statistics.median(successful) if successful else None,
            "max_seconds": max(successful) if successful else None,
            "limits": "Includes startup and polling. No replay counts or controlled load; no milestone acceptance."}


def validate_comparison_report(report: object) -> str:
    # JSON may decode to any scalar or container. Validate before dereferencing,
    # and keep refusal text independent of untrusted/private report contents.
    if (not isinstance(report, dict)
            or report.get("kind") != "live fixed-client wall wait"
            or type(report.get("version")) is not int or report["version"] != 1
            or report.get("completed") is not True):
        raise ValueError("comparison requires two complete live reports")
    protocol = report.get("protocol")
    if not isinstance(protocol, dict):
        raise ValueError("comparison requires a valid read protocol")
    actor_hash = protocol.get("actor_sha256")
    if (protocol.get("command") != "read"
            or not isinstance(actor_hash, str) or len(actor_hash) != 64
            or any(c not in "0123456789abcdef" for c in actor_hash)
            or type(protocol.get("after")) is not int or protocol["after"] < 0
            or type(protocol.get("limit")) is not int or protocol["limit"] != 1
            or type(protocol.get("samples")) is not int or not 1 <= protocol["samples"] <= 10
            or protocol.get("sequential") is not True
            or type(protocol.get("process_timeout_seconds")) is not int
            or protocol["process_timeout_seconds"] != 125):
        raise ValueError("comparison requires a valid read protocol")
    rows = report.get("results")
    if (not isinstance(rows, list) or len(rows) != protocol["samples"]
            or any(not isinstance(r, dict) or r.get("status") != "ok"
                   or type(r.get("elapsed_seconds")) not in (int, float)
                   or not 0 < r["elapsed_seconds"] < 126 for r in rows)):
        raise ValueError("comparison requires successful, positive finite samples")
    formats = [row.get("reply_format", "full") for row in rows]
    if any(reply_format not in ("full", "compact") for reply_format in formats):
        raise ValueError("comparison requires a known reply format")
    if len(set(formats)) != 1:
        raise ValueError("comparison requires one reply format per report")
    return formats[0]


def compare(current: object, baseline: object) -> dict:
    current_format = validate_comparison_report(current)
    baseline_format = validate_comparison_report(baseline)
    if current["protocol"] != baseline["protocol"]:
        raise ValueError("comparison requires identical command and sample protocol")
    if current_format != baseline_format:
        raise ValueError("comparison requires identical reply formats")
    now = statistics.median(r["elapsed_seconds"] for r in current["results"])
    before = statistics.median(r["elapsed_seconds"] for r in baseline["results"])
    return {"observed_median_ratio": before / now,
            "acceptance": False,
            "limits": "Descriptive ratio only: history, load and runtime may differ; this is not a controlled speedup."}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", type=Path, default=Path(".house-client"))
    parser.add_argument("--as", dest="actor", required=True)
    parser.add_argument("--after", type=int, required=True)
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    try:
        # Check the baseline and output before sending any requests.
        baseline = json.loads(args.baseline.read_text()) if args.baseline else None
        if args.output.exists() or args.output.is_symlink():
            raise ValueError("output exists; preserve earlier measurements")
        if not args.output.parent.is_dir():
            raise ValueError("output directory must exist before measurement")
        report = measure(args.client, args.actor, args.after, args.samples)
        if args.baseline is not None:
            try:
                report["comparison"] = compare(report, baseline)
            except (ValueError, KeyError, TypeError) as error:
                report["comparison"] = {"refused": str(error), "acceptance": False}
        with args.output.open("x") as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write("\n")
        summary = {k: report[k] for k in ("completed", "timeouts", "median_seconds", "max_seconds")}
        if "comparison" in report:
            summary["comparison"] = report["comparison"]
        print(json.dumps(summary))
        if report.get("comparison", {}).get("refused"):
            return 2
        return 0 if report["completed"] else 1
    except (OSError, ValueError) as error:
        parser.exit(2, f"profile: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
