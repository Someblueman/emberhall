#!/usr/bin/env python3
"""Measure checkpoint and hot storage growth over many seal-and-append rounds.

Disposable copies only. Reuses the integrated cold-seal helper and the
bounded checkpoint replay so each round proves event and state parity
against an independent stock restore before the next seal.
"""
from __future__ import annotations

import argparse
import base64
import json
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEFAULT_HOT_BUDGET = 160 * 1024
DEFAULT_ROUNDS = 12
DEFAULT_EVENTS_PER_ROUND = 4
DEFAULT_PAYLOAD_BYTES = 2000


def run_trial(root: Path, *, budget: int, rounds: int, events_per_round: int,
              payload_bytes: int, checkpoint_cap: int | None = None) -> dict:
    from house import record_checkpoint
    from house.record import ANCHOR, REF, Record
    from scripts.narrow_ledger_checkpoint import replay_tail
    from scripts import narrow_ledger_trial as archive

    if checkpoint_cap is not None and checkpoint_cap < 1:
        raise ValueError("checkpoint cap must be a positive byte count")
    hot = root / "hot"
    checkpoint = hot / "checkpoint"
    checkpoint.mkdir(mode=0o700, parents=True)
    fixture_key = checkpoint / record_checkpoint.KEY_NAME
    fixture_key.write_bytes(b"x" * 32)
    fixture_key.chmod(0o600)
    writer = archive.new_record(hot / "journal.git")
    cold = root / "cold"
    (cold / "pack").mkdir(parents=True)
    alternate_bytes = len(f"{cold.resolve()}\n".encode("utf-8"))

    def check_hot(stage: str, overlap: int = 0) -> int:
        used = archive.store_bytes(hot) + overlap
        if used > budget:
            raise ValueError(f"{stage} used {used:,} hot bytes, above the {budget:,}-byte budget")
        return used

    def stage_checkpoint(commit: str, state: dict, stage: str) -> tuple[int, int, bool]:
        # Keep the installed checkpoint intact while sizing the exact signed
        # envelope. The staged file and its key are inside the measured tree.
        with tempfile.TemporaryDirectory(prefix=".candidate-", dir=checkpoint) as scratch:
            staging = Path(scratch)
            shutil.copy2(fixture_key, staging / record_checkpoint.KEY_NAME)
            candidate = record_checkpoint.save_checkpoint(
                staging, anchor, commit, state["sequence"], state,
            )
            size = candidate.stat().st_size
            peak = check_hot(stage)
            accepted = checkpoint_cap is None or size <= checkpoint_cap
            if accepted:
                candidate.replace(checkpoint / record_checkpoint.CHECKPOINT_NAME)
            return size, peak, accepted

    writer.found("Narrow Ledger growth trial", "Disposable copy with a cold archive and hot checkpoint.")
    writer.append("arrive", archive.ACTOR, {"name": "Storage trial"}, "growth-arrive")
    anchor = writer.ref(ANCHOR)
    previous_head = writer.ref(REF)
    initial_peak = check_hot("original seal", alternate_bytes)
    archive.seal(writer, cold, anchor, previous_head, None)
    state = writer.read_state()
    initial_size, staged_peak, accepted = stage_checkpoint(previous_head, state, "initial checkpoint candidate")
    if not accepted:
        raise ValueError(f"initial checkpoint requires {initial_size:,} bytes, above the {checkpoint_cap:,}-byte checkpoint cap")
    initial_peak = max(initial_peak, staged_peak)
    checkpoint_sequence = state["sequence"]
    checkpoint_bytes = initial_size
    checkpoint_peak_bytes = initial_size
    checkpoint_frozen_after = None

    payloads = random.Random(0)
    records = []
    for number in range(1, rounds + 1):
        peak_hot = check_hot(f"round {number} start")
        for index in range(events_per_round):
            text = base64.b85encode(payloads.randbytes(payload_bytes)).decode("ascii")
            writer.append("say", archive.ACTOR, {"text": text}, f"growth-{number}-{index}")
            peak_hot = max(peak_hot, check_hot(f"round {number} write {index + 1}"))

        head = writer.ref(REF)
        bundle = root / f"cut-{number}.bundle"
        writer.bundle(str(bundle))
        stock = archive.new_record(root / f"stock-{number}.git")
        stock.restore(str(bundle), anchor)
        expected = stock.read_state()
        start = perf_counter()
        reader = Record(writer.root, checkpoint_dir=None)
        tail_limit = expected["sequence"] - checkpoint_sequence
        replayed, replay_head, tail_count = replay_tail(
            reader, checkpoint, max_tail=tail_limit,
        )
        replay_seconds = round(perf_counter() - start, 4)
        if replayed != expected or replay_head != stock.ref(REF) or tail_count != tail_limit:
            raise ValueError(f"round {number} checkpoint replay differed from the stock record")

        peak_hot = max(peak_hot, check_hot(f"round {number} seal", alternate_bytes))
        archive.seal(writer, cold, anchor, head, previous_head)
        candidate_bytes = candidate_hot_bytes = None
        if checkpoint_frozen_after is None:
            candidate_bytes, candidate_hot_bytes, accepted = stage_checkpoint(
                head, expected, f"round {number} checkpoint candidate",
            )
            peak_hot = max(peak_hot, candidate_hot_bytes)
            if accepted:
                checkpoint_sequence = expected["sequence"]
                checkpoint_bytes = candidate_bytes
                checkpoint_peak_bytes = max(checkpoint_peak_bytes, candidate_bytes)
            else:
                checkpoint_frozen_after = number
        records.append({
            "round": number,
            "tail_events": tail_count,
            "sealed_replay_seconds": replay_seconds,
            "peak_hot_bytes": peak_hot,
            "hot_after_seal_bytes": check_hot(f"round {number} after seal"),
            "checkpoint_bytes": checkpoint_bytes,
            "checkpoint_frozen": checkpoint_frozen_after is not None,
            "checkpoint_candidate_bytes": candidate_bytes,
            "checkpoint_candidate_hot_bytes": candidate_hot_bytes,
            "cold_bytes": archive.store_bytes(cold),
        })
        previous_head = head

    final = archive.compare_control(bundle, cold, anchor, head)
    return {
        "hot_budget_bytes": budget,
        "rounds": rounds,
        "events_per_round": events_per_round,
        "payload_bytes": payload_bytes,
        "initial_peak_hot_bytes": initial_peak,
        "initial_checkpoint_bytes": initial_size,
        "checkpoint_cap_bytes": checkpoint_cap,
        "checkpoint_frozen_after_round": checkpoint_frozen_after,
        "checkpoint_peak_bytes": checkpoint_peak_bytes,
        "round_records": records,
        "cold_only_comparison": final,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hot-budget", type=int, default=DEFAULT_HOT_BUDGET,
                        help="maximum logical file bytes in the writer and checkpoint")
    parser.add_argument("--rounds", type=int, default=DEFAULT_ROUNDS)
    parser.add_argument("--events-per-round", type=int, default=DEFAULT_EVENTS_PER_ROUND)
    parser.add_argument("--payload-bytes", type=int, default=DEFAULT_PAYLOAD_BYTES)
    parser.add_argument("--checkpoint-bytes", type=int,
                        help="maximum saved checkpoint bytes; freeze at the first larger candidate")
    args = parser.parse_args()
    if args.hot_budget < 1:
        parser.error("--hot-budget must be a positive byte count")
    if args.rounds < 1:
        parser.error("--rounds must be a positive count")
    if args.events_per_round < 1:
        parser.error("--events-per-round must be a positive count")
    if args.payload_bytes < 1:
        parser.error("--payload-bytes must be a positive count")
    if args.checkpoint_bytes is not None and args.checkpoint_bytes < 1:
        parser.error("--checkpoint-bytes must be a positive byte count")
    try:
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-growth-") as folder:
            report = run_trial(Path(folder), budget=args.hot_budget, rounds=args.rounds,
                               events_per_round=args.events_per_round,
                               payload_bytes=args.payload_bytes, checkpoint_cap=args.checkpoint_bytes)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"narrow ledger growth: {error}\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
