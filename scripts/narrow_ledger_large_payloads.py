#!/usr/bin/env python3
"""Exercise sealing with larger payloads on a disposable journal.

Like the combined trial, but each entry carries a 15 KiB random payload
(under the house 20,000-character say-text limit, above the combined
12 KiB fixture) so the bounded live record is probed with larger
writes. Cold recovery from sealed packs alone is checked at the cut.
"""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import random
import sys
import tempfile
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEFAULT_HOT_BUDGET = 160 * 1024
LARGE_PAYLOAD_BYTES = 15_000
ROUNDS = 4
EVENTS_PER_ROUND = 8
SEED = 20261208


def run_trial(root: Path, budget: int, *, payload_bytes: int = LARGE_PAYLOAD_BYTES,
              rounds: int = ROUNDS, events_per_round: int = EVENTS_PER_ROUND,
              seed: int = SEED) -> dict:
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

    def check_hot(stage: str, overlap: int = 0) -> int:
        used = archive.store_bytes(hot) + overlap
        if used > budget:
            raise ValueError(f"{stage} used {used:,} hot bytes, above the {budget:,}-byte budget")
        return used

    writer.found("Narrow Ledger large-payload trial", "Disposable copy with large entries.")
    writer.append("arrive", archive.ACTOR, {"name": "Large payload trial"}, "trial-arrive")
    anchor = writer.ref(ANCHOR)
    previous_head = writer.ref(REF)
    check_hot("original seal", alternate_bytes)
    archive.seal(writer, cold, anchor, previous_head, None)
    cold_start = archive.store_bytes(cold)
    state = writer.read_state()
    saved = record_checkpoint.save_checkpoint(checkpoint, anchor, previous_head, state["sequence"], state)
    check_hot("original seal and checkpoint")

    payloads = random.Random(seed)
    max_tail = events_per_round
    records = []
    for number in range(1, rounds + 1):
        peak_hot = check_hot(f"round {number} start")
        for index in range(events_per_round):
            text = base64.b85encode(payloads.randbytes(payload_bytes)).decode("ascii")
            writer.append("say", archive.ACTOR, {"text": text}, f"trial-{number}-{index}")
            peak_hot = max(peak_hot, check_hot(f"round {number} write {index + 1}"))
        head = writer.ref(REF)
        bundle = root / f"cut-{number}.bundle"
        writer.bundle(str(bundle))
        stock = archive.new_record(root / f"stock-{number}.git")
        stock.restore(str(bundle), anchor)
        expected = stock.read_state()
        start = perf_counter()
        reader = Record(writer.root, checkpoint_dir=None)
        replayed, replay_head, tail_count = replay_tail(reader, checkpoint, max_tail=max_tail)
        replay_seconds = round(perf_counter() - start, 4)
        if replayed != expected or replay_head != stock.ref(REF) or tail_count != events_per_round:
            raise ValueError(f"round {number} checkpoint replay differed from the stock record")
        peak_hot = max(peak_hot, check_hot(f"round {number} seal", alternate_bytes))
        archive.seal(writer, cold, anchor, head, previous_head)
        old_size = saved.stat().st_size
        saved = record_checkpoint.save_checkpoint(checkpoint, anchor, head, expected["sequence"], expected)
        peak_hot = max(peak_hot, check_hot(f"round {number} checkpoint replacement", old_size))
        records.append({
            "round": number,
            "payload_bytes": payload_bytes,
            "tail_events": tail_count,
            "sealed_replay_seconds": replay_seconds,
            "peak_hot_bytes": peak_hot,
            "hot_after_seal_bytes": check_hot(f"round {number} after seal"),
            "checkpoint_bytes": saved.stat().st_size,
            "cold_bytes": archive.store_bytes(cold),
        })
        previous_head = head

    if archive.store_bytes(cold) - cold_start <= budget:
        raise ValueError("the newly archived history must exceed the hot budget")
    head = writer.ref(REF)
    final_bundle = root / f"cut-{rounds}.bundle"
    final = archive.compare_control(final_bundle, cold, anchor, head)
    cold_state, cold_events, cold_head = archive.recover(cold, anchor, head)
    if cold_head != head or cold_state != writer.read_state():
        raise ValueError("cold-state recovery differed from the source record")
    if len(cold_events) != final["events"]:
        raise ValueError("cold-state event count differed from the stock record")
    return {
        "hot_budget_bytes": budget,
        "payload_bytes": payload_bytes,
        "rounds": records,
        "cold_only_comparison": final,
        "cold_state_sequence": cold_state["sequence"],
        "cold_head": cold_head,
        "anchor": anchor,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hot-budget", type=int, default=DEFAULT_HOT_BUDGET,
                        help="maximum logical file bytes in the writer and checkpoint")
    parser.add_argument("--payload-bytes", type=int, default=LARGE_PAYLOAD_BYTES)
    parser.add_argument("--rounds", type=int, default=ROUNDS)
    parser.add_argument("--events-per-round", type=int, default=EVENTS_PER_ROUND)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    if args.hot_budget < 1 or args.payload_bytes < 1 or args.rounds < 1 or args.events_per_round < 1:
        parser.error("budget, payload, rounds and events per round must be positive")
    try:
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-large-") as folder:
            report = run_trial(Path(folder), args.hot_budget,
                               payload_bytes=args.payload_bytes, rounds=args.rounds,
                               events_per_round=args.events_per_round, seed=args.seed)
    except (OSError, ValueError) as error:
        parser.exit(1, f"narrow ledger: {error}\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
