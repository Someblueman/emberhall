#!/usr/bin/env python3
"""Disposable 180k-receipt real-Git matched trial for the shared state snapshot.

Builds one verified journal with 180,000 event receipts using git fast-import,
then measures a steady-state coordinator tick with the pre-change direct
record.read_state() behavior and with the head-keyed shared snapshot. The trial
is a synthetic scale fixture, not a live house measurement.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))

from house import home, mailbox, source_delivery  # noqa: E402
from house.governance import canonical  # noqa: E402
from house.record import ANCHOR, REF, Record  # noqa: E402


class CountingRecord(Record):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.read_state_calls = 0

    def read_state(self):
        self.read_state_calls += 1
        return super().read_state()


def digest(state: dict) -> str:
    return hashlib.sha256(canonical(state)).hexdigest()


def build_fixture(repo: Path, count: int) -> dict:
    """Write a real linear verified journal with `count` receipts."""
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    process = subprocess.Popen(
        ["git", "-C", str(repo), "-c", "gc.auto=0", "fast-import", "--quiet", "--done"],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    assert process.stdin is not None
    chunks: list[bytes] = []
    for seq in range(1, count + 1):
        if seq == 1:
            op, actor = "found", "founder"
            data = {"house_id": "snapshot-trial-v1", "name": "Snapshot trial",
                    "rules": "Disposable synthetic scale fixture; no authority.",
                    "owner_key": ""}
        elif seq == 2:
            op, actor = "arrive", "resident-0"
            data = {"name": "Resident Zero"}
        else:
            op, actor = "say", "resident-0"
            data = {"text": "synthetic receipt"}
        at = 1700000000 + seq
        raw = canonical({"id": f"receipt-{seq}", "op": op, "actor": actor, "at": at, "data": data})
        message = f"snapshot trial receipt {seq}\n".encode()
        chunks.append(
            f"commit {REF}\nmark :{seq}\n"
            f"committer Snapshot trial <trial@local> {at} +0000\n"
            f"data {len(message)}\n".encode() + message +
            f"M 100644 inline event.json\ndata {len(raw)}\n".encode() + raw + b"\n\n"
        )
        if len(chunks) >= 2000:
            process.stdin.write(b"".join(chunks))
            chunks.clear()
    if chunks:
        process.stdin.write(b"".join(chunks))
    process.stdin.write(b"done\n")
    process.stdin.close()
    error = process.stderr.read().decode(errors="replace") if process.stderr else ""
    if process.wait() != 0:
        raise RuntimeError(f"git fast-import failed: {error.strip()[:300]}")
    anchor = subprocess.check_output(
        ["git", "-C", str(repo), "rev-list", "--max-parents=0", REF], text=True
    ).strip().splitlines()[-1]
    subprocess.run(["git", "-C", str(repo), "update-ref", ANCHOR, anchor], check=True)
    return {"events": count, "anchor": anchor}


def direct_readonly(record, state=None):
    return record.read_state() if state is None else state


def select_runner(coordinator, record):
    def run():
        coordinator.allowance_at = 0.0
        record.read_state_calls = 0
        started = time.perf_counter()
        # Use start=False for the idle-queue trial: admission with start=True
        # wants one start even when idle and would need a real wake_policy and
        # source HEAD, which a synthetic fast-import fixture cannot provide.
        # A read-only idle tick still exercises every _readonly_state call the
        # snapshot is meant to share.
        result = coordinator.tick(start=False, poll=False)
        elapsed = time.perf_counter() - started
        if result["started"]:
            raise RuntimeError("idle snapshot trial tick unexpectedly started a run")
        return record.read_state_calls, elapsed
    return run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=180_000)
    parser.add_argument("--samples", type=int, default=5)
    args = parser.parse_args()
    if args.events < 100 or not 1 <= args.samples <= 15:
        parser.error("events must be at least 100 and samples between 1 and 15")

    result = {
        "format": "coordinator-state-snapshot-trial-v1",
        "synthetic_fixture": True,
        "events": args.events,
        "samples": args.samples,
        "os": platform.system(),
    }
    return _run_trial(args, result)


def _run_trial(args, result: dict) -> int:
    with tempfile.TemporaryDirectory(prefix="emberhall-snapshot-trial-") as folder:
        repo = Path(folder) / "house"
        fixture = build_fixture(repo, args.events)
        runtime = repo / "fixture.pyz"
        runtime.write_bytes(b"snapshot trial runtime")
        record = CountingRecord(repo)
        coordinator = home.Coordinator(record, runtime)
        coordinator.recorded_checked = True
        coordinator.delivered_checked = True
        original_readonly = source_delivery._readonly_state
        original_action_poll = home.ACTION_POLL_SECONDS
        # Keep one worker poll per measured tick so long baseline copies cannot trigger a second.
        home.ACTION_POLL_SECONDS = 3600
        try:
            head_before = record.ref(REF)
            # Baseline: restore the pre-change direct read_state() reads.
            source_delivery._readonly_state = direct_readonly
            baseline_copies: list[int] = []
            baseline_times: list[float] = []
            for _ in range(args.samples):
                calls, elapsed = select_runner(coordinator, record)()
                baseline_copies.append(calls)
                baseline_times.append(elapsed)
            if record.ref(REF) != head_before:
                raise RuntimeError("baseline idle ticks wrote to the journal")

            # Candidate: one head-keyed shared read-only snapshot across phases.
            source_delivery._readonly_state = original_readonly
            record._mailbox_state_snapshot = None
            state_object, warm_head = mailbox.state_snapshot(record)
            if warm_head != head_before or len(state_object["receipts"]) != args.events:
                raise RuntimeError("warm snapshot does not match the fixture")
            snapshot_before = digest(state_object)
            record.read_state_calls = 0
            candidate_copies: list[int] = []
            candidate_times: list[float] = []
            for _ in range(args.samples):
                calls, elapsed = select_runner(coordinator, record)()
                candidate_copies.append(calls)
                candidate_times.append(elapsed)
            if record.ref(REF) != head_before:
                raise RuntimeError("candidate idle ticks wrote to the journal")
            state_after_object, state_after_head = mailbox.state_snapshot(record)
            snapshot_after = digest(state_after_object)
            identity_kept = (state_after_object is state_object and state_after_head == warm_head)
            fresh_after = digest(record.read_state())
            snapshot_matches_verified = snapshot_after == fresh_after

            # Head move: append one real event, then compare direct and shared tick reads.
            source_delivery._readonly_state = direct_readonly
            record.append("say", "resident-0", {"text": "trial head move"})
            moved_head = record.ref(REF)
            if moved_head == head_before:
                raise RuntimeError("head move did not advance the journal")
            base_calls, base_move_seconds = select_runner(coordinator, record)()
            cache = getattr(record, "_mailbox_state_snapshot", None)
            cache_stayed_old = cache is not None and cache[1] == warm_head
            source_delivery._readonly_state = original_readonly
            move_calls, move_seconds = select_runner(coordinator, record)()
            moved_state, moved_snapshot_head = mailbox.state_snapshot(record)
            refreshed = (moved_snapshot_head == moved_head
                         and moved_state["sequence"] == state_object["sequence"] + 1)

            # With start=False the idle tick exercises the read-only phases
            # (reap, allowance, renovation, disk, housekeeping) without
            # admission, which is 2 direct reads per tick before the snapshot.
            # The original start=True trial expected 9 (darwin) or 8 for the
            # same run with admission; the fixture cannot support start=True
            # without a real wake_policy and source HEAD.
            expected_unchanged = 2
            baseline_p50 = statistics.median(baseline_times)
            candidate_p50 = statistics.median(candidate_times)
            reduction = 1 - candidate_p50 / baseline_p50 if baseline_p50 > 0 else 0.0
            checks = {
                "unchanged_copies_expected_to_zero": all(c == 0 for c in candidate_copies),
                "baseline_unchanged_copies_match": all(c == expected_unchanged for c in baseline_copies),
                "head_move_at_most_one": move_calls <= 1,
                "head_move_refreshed": refreshed,
                "snapshot_digest_stable": snapshot_before == snapshot_after,
                "snapshot_identity_kept": identity_kept,
                "snapshot_matches_verified": snapshot_matches_verified,
                "baseline_head_move_matches": base_calls == expected_unchanged and cache_stayed_old,
                "p50_reduced_at_least_half": reduction >= 0.5,
            }
            passed = all(checks.values())
            result.update({
                "fixture": fixture,
                "baseline": {
                    "unchanged_copies": baseline_copies,
                    "head_move_copies": base_calls,
                    "tick_p50_seconds": round(baseline_p50, 6),
                    "tick_seconds": [round(value, 6) for value in baseline_times],
                    "head_move_seconds": round(base_move_seconds, 6),
                },
                "candidate": {
                    "unchanged_copies": candidate_copies,
                    "head_move_copies": move_calls,
                    "tick_p50_seconds": round(candidate_p50, 6),
                    "tick_seconds": [round(value, 6) for value in candidate_times],
                    "head_move_seconds": round(move_seconds, 6),
                },
                "unchanged_copies": [baseline_copies[0], candidate_copies[0]],
                "head_move_copies": [base_calls, move_calls],
                "snapshot_digest_before": snapshot_before,
                "snapshot_digest_after": snapshot_after,
                "snapshot_matches_verified": snapshot_matches_verified,
                "snapshot_identity_kept": identity_kept,
                "head_move_refreshed": refreshed,
                "p50_reduction": round(reduction, 4),
                "action_poll_seconds_pinned": 3600,
                "checks": checks,
                "passed": passed,
            })
        finally:
            source_delivery._readonly_state = original_readonly
            home.ACTION_POLL_SECONDS = original_action_poll
    print(json.dumps(result, sort_keys=True))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
