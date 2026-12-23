#!/usr/bin/env python3
"""Compare whole-history and bounded custodian receipt reads on a disposable Git house."""
from __future__ import annotations

import argparse
import gc
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import tracemalloc
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house import custodian
from house.governance import canonical
from house.record import ANCHOR, REF, Record

CLOCK = 1_795_000_000


def fixture(root: Path, event_count: int) -> Path:
    """A disposable real-Git house with a receipt and a long history."""
    repo = root / "house"
    subprocess.run(["git", "init", "-q", "--object-format=sha1", str(repo)], check=True)
    record = Record(repo, checkpoint_dir=None)
    tree = record.git("mktree", data=b"").decode().strip()
    identity = {
        "GIT_AUTHOR_NAME": "Trial", "GIT_COMMITTER_NAME": "Trial",
        "GIT_AUTHOR_EMAIL": "trial@local", "GIT_COMMITTER_EMAIL": "trial@local",
        "GIT_AUTHOR_DATE": f"{CLOCK} +0000", "GIT_COMMITTER_DATE": f"{CLOCK} +0000",
    }
    base = subprocess.check_output(
        ["git", "-C", str(repo), "-c", "commit.gpgsign=false", "commit-tree", tree, "-m", "Fixture"],
        env={**os.environ, **identity}, text=True,
    ).strip()
    record.git("update-ref", "HEAD", base)
    record.found("State-only trial", "Disposable measurement fixture")
    record.append("arrive", "alice", {"name": "Alice"}, "trial-alice")
    record.append("say", "alice", {"text": "A durable note for the receipt."}, "trial-receipt")

    # Seed the history in one process. A fresh Record below verifies and applies
    # every commit before the timed reads.
    state = record.read_state()
    first = state["sequence"] + 1
    stream = bytearray()
    for sequence in range(first, event_count + 1):
        raw = canonical({
            "op": "say", "id": f"history-{sequence}", "at": state["at"], "actor": "alice",
            "data": {"text": f"Historical message {sequence} for the disposable house."},
        })
        stream.extend(f"commit {REF}\ncommitter Trial <trial@local> {CLOCK} +0000\n"
                      "data 7\nhistory\n".encode())
        if sequence == first:
            stream.extend(f"from {record.ref(REF)}\n".encode())
        stream.extend(f"M 100644 inline event.json\ndata {len(raw)}\n".encode())
        stream.extend(raw)
        stream.extend(b"\n\n")
    if stream:
        record.git("fast-import", "--quiet", data=bytes(stream))
    return repo


def timed(function):
    """Return the value and the wall seconds and traced peak bytes of one call."""
    tracemalloc.start()
    try:
        started = time.perf_counter()
        value = function()
        seconds = time.perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return value, {"seconds": round(seconds, 6), "traced_peak_bytes": peak}


def measure_reader(repo: Path, anchor: str, request: dict, *, baseline: bool) -> dict:
    record = Record(repo, checkpoint_dir=None)
    read_counts = []
    real_read = record.read

    def counted_read():
        value = real_read()
        read_counts.append(len(value[1]))
        return value

    def whole_receipt(receipt_id):
        state, events, _ = record.read()
        sequence = state["receipts"][receipt_id]
        return state, sequence, events[sequence - 1]

    def handle():
        return custodian.handle(record, anchor, "alice", request)

    # Keep request handling the same in both arms and substitute the former
    # Record.read() lookup only for the baseline.
    reader = whole_receipt if baseline else record.read_receipt
    with patch.object(record, "read", counted_read), patch.object(record, "read_receipt", reader):
        cold_reply, cold_cost = timed(handle)
        warm_reply, warm_cost = timed(handle)

    if cold_reply != warm_reply:
        raise RuntimeError("cold and warm receipts differ")
    return {
        "cold": cold_cost,
        "warm": warm_cost,
        "whole_journal_reads": len(read_counts),
        "events_per_full_read": read_counts,
        "event_cache_materialized": record._replay["events"] is not None,
        "reply": warm_reply,
    }


def measure(root: Path, event_count: int) -> dict:
    repo = fixture(root, event_count)
    verifier = Record(repo, checkpoint_dir=None)
    state, sequence, event = verifier.read_receipt("trial-receipt")
    if state["sequence"] != event_count or sequence is None:
        raise RuntimeError("disposable journal did not verify at the requested length")
    anchor = verifier.ref(ANCHOR)
    request = {"version": 1, "house": state["house_id"], "resident": "alice",
               "request": "trial-request", "action": "receipt", "data": {"id": "trial-receipt"}}
    del verifier, state
    gc.collect()
    before = measure_reader(repo, anchor, request, baseline=True)
    gc.collect()
    after = measure_reader(repo, anchor, request, baseline=False)

    before_reply = before.pop("reply")
    after_reply = after.pop("reply")
    if before_reply != after_reply or after_reply["result"] != {"sequence": sequence, "event": event}:
        raise RuntimeError("receipt replies differ from the verified journal")
    if before["events_per_full_read"] != [event_count, event_count]:
        raise RuntimeError("baseline did not read the entire verified journal twice")
    if after["whole_journal_reads"] or after["event_cache_materialized"]:
        raise RuntimeError("bounded receipt materialized the full event history")
    return {
        "verified_history_events": event_count,
        "receipt_sequence": after_reply["result"]["sequence"],
        "same_receipt": True,
        "before": before,
        "after": after,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=20_000,
                        help="number of events in the disposable journal")
    args = parser.parse_args()
    if args.events < 10:
        parser.error("--events must be at least 10")
    with tempfile.TemporaryDirectory(prefix="state-only-readers-") as directory:
        print(json.dumps(measure(Path(directory).resolve(), args.events), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
