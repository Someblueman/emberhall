#!/usr/bin/env python3
"""Exercise cold Git recovery and sealed-tail replay on the same disposable journal."""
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


def run_trial(root: Path, budget: int) -> dict:
    from house import record_checkpoint
    from house.record import ANCHOR, REF, Record
    from scripts.narrow_ledger_checkpoint import replay_tail
    from scripts import narrow_ledger_trial as archive

    hot = root / "hot"
    checkpoint = hot / "checkpoint"
    checkpoint.mkdir(mode=0o700, parents=True)
    fixture_key = checkpoint / record_checkpoint.KEY_NAME
    fixture_key.write_bytes(b"narrow-ledger-combined-fixture!!")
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

    writer.found("Narrow Ledger combined trial", "Disposable copy with a cold archive and hot checkpoint.")
    writer.append("arrive", archive.ACTOR, {"name": "Storage trial"}, "trial-arrive")
    anchor = writer.ref(ANCHOR)
    previous_head = writer.ref(REF)
    check_hot("original seal", alternate_bytes)
    archive.seal(writer, cold, anchor, previous_head, None)
    cold_start = archive.store_bytes(cold)
    state = writer.read_state()
    saved = record_checkpoint.save_checkpoint(checkpoint, anchor, previous_head, state["sequence"], state)
    check_hot("original seal and checkpoint")

    payloads = random.Random(0)
    rounds = []
    for number in range(1, archive.ROUNDS + 1):
        peak_hot = check_hot(f"round {number} start")
        for index in range(archive.EVENTS_PER_ROUND):
            text = base64.b85encode(payloads.randbytes(archive.PAYLOAD_BYTES)).decode("ascii")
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
        replayed, replay_head, tail_count = replay_tail(
            reader, checkpoint, max_tail=archive.EVENTS_PER_ROUND,
        )
        replay_seconds = round(perf_counter() - start, 4)
        if replayed != expected or replay_head != stock.ref(REF) or tail_count != archive.EVENTS_PER_ROUND:
            raise ValueError(f"round {number} checkpoint replay differed from the stock record")

        # The seal moves the old object directory within the hot store while
        # creating a new alternate. Count the short overlap as well.
        peak_hot = max(peak_hot, check_hot(f"round {number} seal", alternate_bytes))
        archive.seal(writer, cold, anchor, head, previous_head)
        old_size = saved.stat().st_size
        saved = record_checkpoint.save_checkpoint(checkpoint, anchor, head, expected["sequence"], expected)
        peak_hot = max(peak_hot, check_hot(f"round {number} checkpoint replacement", old_size))
        rounds.append({
            "round": number,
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
    final = archive.compare_control(bundle, cold, anchor, head)
    return {"hot_budget_bytes": budget, "rounds": rounds, "cold_only_comparison": final}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hot-budget", type=int, default=DEFAULT_HOT_BUDGET,
                        help="maximum logical file bytes in the writer and checkpoint")
    args = parser.parse_args()
    if args.hot_budget < 1:
        parser.error("--hot-budget must be a positive byte count")
    try:
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-combined-") as folder:
            report = run_trial(Path(folder), args.hot_budget)
    except (OSError, ValueError) as error:
        parser.exit(1, f"narrow ledger: {error}\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
