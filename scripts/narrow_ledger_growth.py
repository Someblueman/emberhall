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


def _check_budget(store_bytes, stage: str, used: int, budget: int, overlap: int = 0) -> int:
    total = used + overlap
    if total > budget:
        raise ValueError(f"{stage} used {total:,} hot bytes, above the {budget:,}-byte budget")
    return total


def run_trial(root: Path, *, budget: int, rounds: int, events_per_round: int,
              payload_bytes: int) -> dict:
    from house import record_checkpoint
    from house.record import ANCHOR, REF, Record
    from scripts.narrow_ledger_checkpoint import replay_tail
    from scripts import narrow_ledger_trial as archive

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

    def hot_bytes() -> int:
        return archive.store_bytes(hot)

    writer.found("Narrow Ledger growth trial", "Disposable copy with a cold archive and hot checkpoint.")
    writer.append("arrive", archive.ACTOR, {"name": "Storage trial"}, "growth-arrive")
    anchor = writer.ref(ANCHOR)
    previous_head = writer.ref(REF)
    _check_budget(hot_bytes, "original seal", hot_bytes(), budget, alternate_bytes)
    archive.seal(writer, cold, anchor, previous_head, None)
    state = writer.read_state()
    saved = record_checkpoint.save_checkpoint(checkpoint, anchor, previous_head, state["sequence"], state)
    _check_budget(hot_bytes, "original seal and checkpoint", hot_bytes(), budget)

    payloads = random.Random(0)
    records = []
    for number in range(1, rounds + 1):
        peak_hot = _check_budget(hot_bytes, f"round {number} start", hot_bytes(), budget)
        for index in range(events_per_round):
            text = base64.b85encode(payloads.randbytes(payload_bytes)).decode("ascii")
            writer.append("say", archive.ACTOR, {"text": text}, f"growth-{number}-{index}")
            peak_hot = max(peak_hot, _check_budget(
                hot_bytes, f"round {number} write {index + 1}", hot_bytes(), budget))

        head = writer.ref(REF)
        bundle = root / f"cut-{number}.bundle"
        writer.bundle(str(bundle))
        stock = archive.new_record(root / f"stock-{number}.git")
        stock.restore(str(bundle), anchor)
        expected = stock.read_state()
        start = perf_counter()
        reader = Record(writer.root, checkpoint_dir=None)
        replayed, replay_head, tail_count = replay_tail(
            reader, checkpoint, max_tail=events_per_round,
        )
        replay_seconds = round(perf_counter() - start, 4)
        if replayed != expected or replay_head != stock.ref(REF) or tail_count != events_per_round:
            raise ValueError(f"round {number} checkpoint replay differed from the stock record")

        peak_hot = max(peak_hot, _check_budget(
            hot_bytes, f"round {number} seal", hot_bytes(), budget, alternate_bytes))
        archive.seal(writer, cold, anchor, head, previous_head)
        old_size = saved.stat().st_size
        saved = record_checkpoint.save_checkpoint(checkpoint, anchor, head, expected["sequence"], expected)
        peak_hot = max(peak_hot, _check_budget(
            hot_bytes, f"round {number} checkpoint replacement", hot_bytes(), budget, old_size))
        records.append({
            "round": number,
            "tail_events": tail_count,
            "sealed_replay_seconds": replay_seconds,
            "peak_hot_bytes": peak_hot,
            "hot_after_seal_bytes": _check_budget(
                hot_bytes, f"round {number} after seal", hot_bytes(), budget),
            "checkpoint_bytes": saved.stat().st_size,
            "cold_bytes": archive.store_bytes(cold),
        })
        previous_head = head

    final = archive.compare_control(bundle, cold, anchor, head)
    return {
        "hot_budget_bytes": budget,
        "rounds": rounds,
        "events_per_round": events_per_round,
        "payload_bytes": payload_bytes,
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
    args = parser.parse_args()
    if args.hot_budget < 1:
        parser.error("--hot-budget must be a positive byte count")
    if args.rounds < 1:
        parser.error("--rounds must be a positive count")
    if args.events_per_round < 1:
        parser.error("--events-per-round must be a positive count")
    if args.payload_bytes < 1:
        parser.error("--payload-bytes must be a positive count")
    try:
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-growth-") as folder:
            report = run_trial(Path(folder), budget=args.hot_budget, rounds=args.rounds,
                               events_per_round=args.events_per_round,
                               payload_bytes=args.payload_bytes)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"narrow ledger growth: {error}\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
