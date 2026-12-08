#!/usr/bin/env python3
"""Show the live record stays small across repeated journal cuts.

On disposable journals only: append a round of entries to the selected
writer, advance the cut, and compare the fresh writer's recovered events
and state against an independent stock restore of the same head. Every
step records the writer size before the advance and the fresh writer size
after it; both must stay under a stated budget while the sealed cold
history grows beyond it. No live journal is touched.
"""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import random
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEFAULT_HOT_BUDGET = 200 * 1024
PAYLOAD_BYTES = 12_000
ROUNDS = 3
EVENTS_PER_ROUND = 8
SEED = 20261208


def run_bound(root: Path, budget: int, *, payload_bytes: int = PAYLOAD_BYTES,
              rounds: int = ROUNDS, events_per_round: int = EVENTS_PER_ROUND,
              seed: int = SEED) -> dict:
    from house.record import ANCHOR, REF, Record
    from house.record_archive import prepare_archive
    from house.record_cut import advance_selected_cut, select_cut
    from scripts import narrow_ledger_trial as archive

    stock = archive.new_record(root / "stock.git")
    stock.found("Narrow Ledger cut-bound trial", "Disposable journal for bound checks.")
    stock.append("arrive", archive.ACTOR, {"name": "Cut bound trial"}, "trial-arrive")
    seed_bundle = root / "seed.bundle"
    cut = stock.bundle(str(seed_bundle))
    anchor, head = cut["anchor"], cut["head"]
    prepare_archive(seed_bundle, root / "cut-0", expected_anchor=anchor, expected_head=head)
    selected = select_cut(root, "cut-0", expected_anchor=anchor, expected_head=head)
    writer = Record(selected, checkpoint_dir=None)

    payloads = random.Random(seed)
    rows: list[dict] = []
    for number in range(1, rounds + 1):
        for index in range(events_per_round):
            text = base64.b85encode(payloads.randbytes(payload_bytes)).decode("ascii")
            writer.append("say", archive.ACTOR, {"text": text}, f"trial-{number}-{index}")
        head = writer.ref(REF)
        hot_before = archive.store_bytes(selected)
        if hot_before > budget:
            raise ValueError(
                f"round {number} writer used {hot_before:,} bytes, above the {budget:,}-byte budget")
        bundle = root / f"stock-{number}.bundle"
        writer.bundle(str(bundle))
        control = archive.new_record(root / f"control-{number}.git")
        control.restore(str(bundle), anchor)
        expected_state, expected_events, expected_head = control.read()
        fresh = advance_selected_cut(root, f"cut-{number}",
                                     expected_anchor=anchor, expected_head=head)
        fresh_hot = archive.store_bytes(fresh)
        if fresh_hot > budget:
            raise ValueError(
                f"round {number} fresh writer used {fresh_hot:,} bytes, above the {budget:,}-byte budget")
        recovered_state, recovered_events, recovered_head = Record(
            fresh, checkpoint_dir=None).read()
        if recovered_head != expected_head or recovered_state != expected_state:
            raise ValueError(f"round {number} recovered head or state differs from the stock record")
        if len(recovered_events) != len(expected_events):
            raise ValueError(f"round {number} recovered event count differs from the stock record")
        for sequence, (event, expected) in enumerate(
                zip(recovered_events, expected_events), start=1):
            if archive.canonical(event) != archive.canonical(expected):
                raise ValueError(f"round {number} recovered event {sequence} differs from the stock record")
        sealed = sum(archive.store_bytes(root / f"cut-{k}" / "cut" / "cold.git")
                     for k in range(number))
        rows.append({
            "round": number,
            "events_this_round": events_per_round,
            "total_events": len(recovered_events),
            "hot_before_advance_bytes": hot_before,
            "fresh_writer_bytes": fresh_hot,
            "sealed_cold_bytes": sealed,
        })
        writer = Record(fresh, checkpoint_dir=None)
        selected = fresh

    if rows[-1]["sealed_cold_bytes"] <= budget:
        raise ValueError("the sealed history must exceed the hot budget")
    return {
        "hot_budget_bytes": budget,
        "payload_bytes": payload_bytes,
        "rounds": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hot-budget", type=int, default=DEFAULT_HOT_BUDGET,
                        help="maximum bytes allowed for any selected writer")
    parser.add_argument("--payload-bytes", type=int, default=PAYLOAD_BYTES)
    parser.add_argument("--rounds", type=int, default=ROUNDS)
    parser.add_argument("--events-per-round", type=int, default=EVENTS_PER_ROUND)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    if args.hot_budget < 1 or args.payload_bytes < 1 or args.rounds < 1 or args.events_per_round < 1:
        parser.error("budget, payload, rounds and events per round must be positive")
    try:
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-bound-") as folder:
            report = run_bound(Path(folder), args.hot_budget,
                               payload_bytes=args.payload_bytes, rounds=args.rounds,
                               events_per_round=args.events_per_round, seed=args.seed)
    except (OSError, ValueError) as error:
        parser.exit(1, f"narrow ledger: {error}\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
