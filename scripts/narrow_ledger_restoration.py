#!/usr/bin/env python3
"""Restore a cold cut to a writable copy, write again, and reseal.

Runs the seeded trial once for history, restores the final head with
house.record_archive.prepare_archive into a writable cut, appends two more
rounds of events, and reseals into a fresh narrow cold archive. Proves the
restored writer accepts new writes, each round peaks inside the hot budget,
the hot store returns to a small size after every seal, and cold-only
recovery matches an independent stock restore of the restored bundle. Never
touches the live journal.
"""
from __future__ import annotations
import argparse
import base64
import json
import random
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.record import ANCHOR, REF, Record
from house.record_archive import prepare_archive
from scripts import narrow_ledger_trial as trial

ACTOR = "narrow-ledger-fixture"
ROUNDS = 2
EVENTS_PER_ROUND = 12


def run_restoration(root: Path, *, seed_bundle: Path | None = None,
                    expected_anchor: str | None = None) -> dict:
    start = time.perf_counter()
    step1_root = root / "step1"
    step1_root.mkdir(parents=True)
    step1 = trial.run_trial(step1_root, seed_bundle=seed_bundle,
                            expected_anchor=expected_anchor)
    anchor = step1["anchor"]
    old_head = step1["final"]["head"]
    bundle1 = step1_root / "final.bundle"
    if not bundle1.is_file():
        raise ValueError("trial final bundle missing")

    prepared = prepare_archive(bundle1, root / "prepared",
                               expected_anchor=anchor, expected_head=old_head)
    hot = Record(Path(prepared["hot"]), checkpoint_dir=None)
    if hot.ref(ANCHOR) != anchor or hot.ref(REF) != old_head:
        raise ValueError("restored writer does not point at the sealed cut")

    cold2 = root / "cold2"
    (cold2 / "pack").mkdir(parents=True)

    def hot_bytes() -> int:
        return trial.store_bytes(hot.gitdir)

    payloads = random.Random(1)
    trial_id = f"{ACTOR}-{uuid.uuid4().hex}"
    previous_head = old_head
    first_data = first_request = None
    first_sequence = None
    replay = None
    rounds = []
    final_bundle = root / "restored.bundle"
    for number in range(1, ROUNDS + 1):
        peak_hot = hot_bytes()
        if number == 1:
            hot.append("arrive", trial_id, {"name": "Restoration trial"},
                       f"{trial_id}-arrive")
            peak_hot = max(peak_hot, hot_bytes())
        if number == 2:
            replay = hot.append("say", trial_id, first_data, first_request)
            if not replay["replayed"] or replay["sequence"] != first_sequence:
                raise ValueError("stock writer did not replay the restored request")
            if hot.ref(REF) != previous_head or trial.store_bytes(hot.gitdir) != peak_hot:
                raise ValueError("retrying a restored request changed the journal")
        for index in range(EVENTS_PER_ROUND):
            data = {"text": base64.b85encode(payloads.randbytes(trial.PAYLOAD_BYTES)).decode("ascii")}
            request = f"{trial_id}-{number}-{index}"
            receipt = hot.append("say", trial_id, data, request)
            if number == 1 and index == 0:
                first_data, first_request, first_sequence = data, request, receipt["sequence"]
            peak_hot = max(peak_hot, hot_bytes())
            if peak_hot > trial.HOT_BUDGET:
                raise ValueError(f"restored round {number} exceeded the hot budget")
        head = hot.ref(REF)
        if number == ROUNDS:
            hot.bundle(str(final_bundle))
        before_cold = trial.store_bytes(cold2)
        trial.seal(hot, cold2, anchor, head, previous_head if number > 1 else None)
        after_hot = hot_bytes()
        after_cold = trial.store_bytes(cold2)
        if after_hot > trial.HOT_BUDGET or after_cold <= before_cold:
            raise ValueError(f"restored round {number} did not reseal within budget")
        rounds.append({"round": number, "peak_hot_after_write": peak_hot,
                       "after": {"hot": after_hot, "cold": after_cold}})
        previous_head = head

    final = trial.compare_control(final_bundle, cold2, anchor, previous_head)
    if final["events"] != step1["final"]["events"] + 1 + ROUNDS * EVENTS_PER_ROUND:
        raise ValueError("restored event count differs from the sealed history")
    cold1_bytes = trial.store_bytes(step1_root / "cold")
    growth = rounds[-1]["after"]["cold"] - cold1_bytes
    if growth <= trial.HOT_BUDGET:
        raise ValueError("restored archived history must exceed the hot budget")
    replay_start = time.perf_counter()
    state, events, head = trial.recover(cold2, anchor, previous_head)
    replay_seconds = time.perf_counter() - replay_start
    wall = time.perf_counter() - start
    return {
        "seeded": seed_bundle is not None,
        "anchor": anchor,
        "restored_head": old_head,
        "restored_events": step1["final"]["events"],
        "final_head": previous_head,
        "final_events": final["events"],
        "cold1_bytes": cold1_bytes,
        "cold2_bytes": rounds[-1]["after"]["cold"],
        "growth_bytes": growth,
        "live_bytes_after_seal": rounds[-1]["after"]["hot"],
        "hot_budget_bytes": trial.HOT_BUDGET,
        "hot_within_budget": rounds[-1]["after"]["hot"] <= trial.HOT_BUDGET,
        "events_recovered": len(events),
        "head": head,
        "expected_head": previous_head,
        "parity": "ok" if head == previous_head and len(events) == final["events"] else "mismatch",
        "replay_seconds": round(replay_seconds, 4),
        "wall_seconds": round(wall, 4),
        "rounds": rounds,
        "cold_request_retry": replay,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed-bundle", type=Path, help="local full house bundle to copy")
    parser.add_argument("--expected-anchor", help="independently known foundation SHA-1")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-restoration-") as scratch:
            result = run_restoration(Path(scratch), seed_bundle=args.seed_bundle,
                                     expected_anchor=args.expected_anchor)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"narrow ledger restoration: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
