#!/usr/bin/env python3
"""Compare cold and warm mailbox dispatch in a disposable, synthetic journal.

Never opens the live house or changes its refs. Counts are the acceptance signal;
timings describe this fixture and machine, not installed coordinator latency.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house import mailbox, record as record_module
from house.__main__ import run as dispatch
from house.record import Record


def profile(events: int = 100, samples: int = 3) -> dict:
    with tempfile.TemporaryDirectory(prefix="house-mailbox-profile-") as temporary:
        root = Path(temporary)
        repo = root / "journal"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True)
        record = Record(repo)
        record.found("Synthetic mailbox profile", "Fixture rules")
        record.append("arrive", "profiler", {"name": "Fixture"})
        record.append("learn", "profiler", {"lesson": "sample", "key": "sample",
            "claim": "Synthetic claim", "evidence": "Synthetic fixture"})
        for i in range(events):
            record.append("say", "profiler", {"text": f"Synthetic event {i}"})
        room = root / "room"
        room.mkdir()
        receipts = root / "receipts"
        receipts.mkdir()
        mailbox.snapshot(record)
        commands = (("read", "--as", "profiler", "--after", "0", "--limit", "5"),
                    ("status", "--tasks"), ("rules",),
                    ("lesson", "sample", "--as", "profiler"))
        rows = []
        counter = 0
        original = record_module.apply_event
        for argv in commands:
            outputs = {}
            observed_at = time.time()
            for mode in ("cold", "warm"):
                durations, counts = [], []
                for _ in range(samples):
                    counter += 1
                    key = mailbox.alias_id(str(counter))
                    request = {"version": 1, "id": key, "argv": list(argv)}
                    applied = 0
                    def apply(state, event, **kwargs):
                        nonlocal applied
                        applied += 1
                        return original(state, event, **kwargs)
                    # Cold reproduces the old mailbox call, discarding the
                    # injected Record; warm uses the candidate dispatch.
                    def selected(args, *, record):
                        return dispatch(args, **({"record": record} if mode == "warm" else {}))
                    with mailbox.directory(receipts) as fd, \
                            patch("time.time", return_value=observed_at), \
                            patch("house.record.apply_event", side_effect=apply), \
                            patch("house.mailbox.dispatch", side_effect=selected):
                        start = time.perf_counter()
                        response = mailbox.process(record, room, "profiler", "fixture",
                                                   key, request, fd)
                        durations.append(time.perf_counter() - start)
                    if not response["ok"]:
                        raise ValueError(response["error"])
                    outputs[mode] = response["result"]
                    counts.append(applied)
                rows.append({"command": argv[0], "mode": mode, "kind": "read",
                             "apply_event_counts": counts,
                             "median_seconds": round(statistics.median(durations), 6)})
            if outputs["cold"] != outputs["warm"]:
                raise ValueError(f"cold/warm output mismatch: {argv[0]}")
        # Count new-event validation separately from catch-up. No claim is made
        # that append has already advanced its private replay: snapshot() below
        # deliberately synchronizes before each measured request.
        (room / "result.txt").write_text("Synthetic profile artifact\n")
        for command in ("wake", "say", "claim", "finish", "sleep"):
            durations, counts = [], []
            for sample in range(samples):
                argv = [command, "--as", "profiler"]
                if command == "say":
                    argv.append("Synthetic measured write")
                elif command in {"claim", "finish"}:
                    task = f"profile-{command}-{sample}"
                    record.append("task", "profiler", {"task": task, "title": "Fixture",
                                  "description": "Synthetic profiling task"})
                    argv += [task, "--token", "fixture-token"]
                    if command == "claim":
                        argv += ["--expect", "0", "--seconds", "1800"]
                    else:
                        record.append("claim", "profiler", {"task": task, "token": "fixture-token",
                                      "expect": 0, "seconds": 1800})
                        argv += ["--result", "Synthetic finish", "--artifact", "result.txt"]
                elif command == "sleep":
                    sequence = record.read()[0]["sequence"]
                    argv += ["--through", str(sequence), "--note", "Synthetic handoff"]
                mailbox.snapshot(record)
                counter += 1
                key = mailbox.alias_id(str(counter))
                request = {"version": 1, "id": key, "argv": argv}
                applied = 0
                def apply_write(state, event, **kwargs):
                    nonlocal applied
                    applied += 1
                    return original(state, event, **kwargs)
                with mailbox.directory(receipts) as fd, \
                        patch("house.record.apply_event", side_effect=apply_write):
                    start = time.perf_counter()
                    response = mailbox.process(record, room, "profiler", "fixture", key, request, fd)
                    durations.append(time.perf_counter() - start)
                if not response["ok"]:
                    raise ValueError(response["error"])
                counts.append(applied)
            rows.append({"command": command, "mode": "warm", "kind": "write",
                         "apply_event_counts": counts,
                         "median_seconds": round(statistics.median(durations), 6)})
        valid = all(row["apply_event_counts"] == [0] * samples
                    for row in rows if row["mode"] == "warm" and row["kind"] == "read")
        writes_valid = all(row["apply_event_counts"] == [1] * samples
                           for row in rows if row["kind"] == "write")
        return {"kind": "synthetic disposable journal; not installed-use evidence",
                "journal_events": events + 3, "samples": samples,
                "outputs_equal": True, "warm_zero_replay": valid,
                "warm_writes_validate_one": writes_valid, "results": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=100, help="synthetic say events (0..10000)")
    parser.add_argument("--samples", type=int, default=3, help="samples per command and mode (1..20)")
    args = parser.parse_args()
    if not 0 <= args.events <= 10000 or not 1 <= args.samples <= 20:
        parser.error("events must be 0..10000 and samples 1..20")
    result = profile(args.events, args.samples)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["warm_zero_replay"] and result["warm_writes_validate_one"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
