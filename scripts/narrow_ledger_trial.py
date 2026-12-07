#!/usr/bin/env python3
"""Trial incremental cold packs with stock journal verification in disposable repositories."""

from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.governance import canonical
from house.record import ANCHOR, REF, Record


ROUNDS = 3
EVENTS_PER_ROUND = 12
PAYLOAD_BYTES = 12_000
HOT_BUDGET = 160 * 1024
ACTOR = "narrow-ledger-fixture"


def new_record(path: Path) -> Record:
    # An inherited object database or Git directory could invalidate the isolation.
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
                 "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_INDEX_FILE"):
        if name in os.environ:
            raise ValueError(f"unset {name} before starting the copy trial")
    path.mkdir()
    subprocess.run(["git", "init", "--quiet", "--bare", "--template=", "--object-format=sha1",
                    str(path)], check=True, capture_output=True)
    record = Record(path, checkpoint_dir=None)
    record.git("config", "--local", "core.logAllRefUpdates", "false")
    record.git("config", "--local", "gc.auto", "0")
    return record


def point_at_cold_objects(record: Record, cold: Path) -> None:
    info = record.gitdir / "objects" / "info"
    info.mkdir(parents=True, exist_ok=True)
    (info / "alternates").write_text(f"{cold.resolve()}\n", encoding="utf-8")


class ArchivedRecord(Record):
    """Supply the two recorded identities without creating refs or writing objects."""

    def __init__(self, path: Path, anchor: str, head: str):
        super().__init__(path, checkpoint_dir=None)
        self.cut = {ANCHOR: anchor, REF: head}

    def ref(self, name: str) -> str | None:
        return self.cut.get(name)


def recover(cold: Path, anchor: str, head: str) -> tuple[dict, list[dict], str]:
    """Recover from sealed packs and independently supplied SHA-1 identities alone."""
    if not all(re.fullmatch(r"[0-9a-f]{40}", oid) for oid in (anchor, head)):
        raise ValueError("recovery requires full foundation and head identities")
    pack_dir = cold / "pack"
    if not pack_dir.is_dir() or pack_dir.is_symlink() or set(cold.iterdir()) != {pack_dir}:
        raise ValueError("cold archive must contain only sealed pack files")
    indexes = sorted(pack_dir.glob("*.idx"))
    pack_files = set(indexes) | {index.with_suffix(".pack") for index in indexes}
    if not indexes or set(pack_dir.iterdir()) != pack_files:
        raise ValueError("cold archive has missing pack or index files")
    if any(path.is_symlink() or not path.is_file() for path in pack_files):
        raise ValueError("cold archive pack and index files must be regular files")
    with tempfile.TemporaryDirectory(prefix="narrow-ledger-reader-") as scratch:
        empty = new_record(Path(scratch) / "reader.git")
        for index in indexes:
            empty.git("verify-pack", str(index.resolve()))
        point_at_cold_objects(empty, cold)
        return ArchivedRecord(empty.root, anchor, head).read()


def seal(record: Record, cold: Path, anchor: str, head: str, previous_head: str | None) -> None:
    revisions = [head]
    if previous_head is not None:
        revisions.append(f"^{previous_head}")
    objects = record.git("rev-list", "--objects", "--no-object-names", *revisions)
    pack = record.git("-c", "pack.writeReverseIndex=false", "pack-objects", "--window=0",
                      "--no-reuse-delta", str(cold / "pack" / "pack"),
                      data=objects).decode().strip()
    index = cold / "pack" / f"pack-{pack}.idx"
    entries = record.git("show-index", data=index.read_bytes()).splitlines()
    if {line.split()[1] for line in entries} != set(objects.splitlines()):
        raise ValueError("sealed pack does not contain the exact range object set")

    # A fresh reader sees only the cold packs even while the original hot objects exist.
    state, _, _ = recover(cold, anchor, head)
    if state != record.read_state():
        raise ValueError("cold state differs from the source before retiring objects")

    hot_objects = record.gitdir / "objects"
    with tempfile.TemporaryDirectory(dir=record.gitdir.parent) as scratch:
        hot_objects.rename(Path(scratch) / "verified-objects")
        point_at_cold_objects(record, cold)


def store_bytes(path: Path) -> int:
    return sum(file.stat().st_size for file in path.rglob("*") if file.is_file())


def compare_control(bundle: Path, cold: Path, anchor: str, head: str) -> dict:
    # Restore the actual writes independently. A second writer would invent new
    # timestamps and object identities, so its history could not serve as the oracle.
    with tempfile.TemporaryDirectory(prefix="narrow-ledger-control-") as scratch:
        control = new_record(Path(scratch) / "stock.git")
        control.restore(str(bundle), anchor)
        expected_state, expected_events, expected_head = control.read()
        state, events, recovered_head = recover(cold, anchor, head)
        if recovered_head != head or expected_head != head or state != expected_state:
            raise ValueError("recovered head or full state differs from the stock record")
        if len(events) != len(expected_events):
            raise ValueError("recovered event count differs from the stock record")
        for sequence, (event, expected) in enumerate(zip(events, expected_events), start=1):
            if canonical(event) != canonical(expected):
                raise ValueError(f"recovered event {sequence} differs from the stock record")
        return {"events": len(events), "stock_bytes": store_bytes(control.gitdir)}


def run_trial(root: Path, *, seed_bundle: Path | None = None,
              expected_anchor: str | None = None) -> dict:
    if (seed_bundle is None) != (expected_anchor is None):
        raise ValueError("supply the seed bundle and its independently known foundation together")
    if seed_bundle is not None and not seed_bundle.is_file():
        raise ValueError("seed bundle must be a local file")

    writer = new_record(root / "hot.git")
    if seed_bundle is None:
        writer.found("Narrow Ledger copy trial", "Disposable journal for the storage trial.")
    else:
        writer.restore(str(seed_bundle), expected_anchor)
    cold = root / "cold"
    (cold / "pack").mkdir(parents=True)

    def sizes() -> dict:
        return {"hot": store_bytes(writer.gitdir), "cold": store_bytes(cold)}

    # Keep real copied journals intact at their original cut. Trial events use a
    # fresh resident and request namespace so they cannot collide with seed events.
    anchor, original_head = writer.ref(ANCHOR), writer.ref(REF)
    original_bundle = root / "original.bundle"
    writer.bundle(str(original_bundle))
    original_before = sizes()
    seal(writer, cold, anchor, original_head, None)
    original_after = sizes()
    original = compare_control(original_bundle, cold, anchor, original_head)

    payloads = random.Random(0)
    trial_id = f"{ACTOR}-{uuid.uuid4().hex}"
    previous_head = original_head
    replay = None
    rounds = []
    final_bundle = root / "final.bundle"
    for number in range(1, ROUNDS + 1):
        before = sizes()
        peak_hot = before["hot"]
        if number == 1:
            writer.append("arrive", trial_id, {"name": "Storage trial"}, f"{trial_id}-arrive")
            peak_hot = max(peak_hot, sizes()["hot"])
        if number == 2:
            replay = writer.append("say", trial_id, first_data, first_request)
            if not replay["replayed"] or replay["sequence"] != first_sequence:
                raise ValueError("stock writer did not replay the cold request")
            if writer.ref(REF) != previous_head or sizes() != before:
                raise ValueError("retrying a cold request changed the journal")
        for index in range(EVENTS_PER_ROUND):
            data = {"text": base64.b85encode(payloads.randbytes(PAYLOAD_BYTES)).decode("ascii")}
            request = f"{trial_id}-{number}-{index}"
            receipt = writer.append("say", trial_id, data, request)
            if number == 1 and index == 0:
                first_data, first_request, first_sequence = data, request, receipt["sequence"]
            peak_hot = max(peak_hot, sizes()["hot"])
            if peak_hot > HOT_BUDGET:
                raise ValueError(f"round {number} exceeded the {HOT_BUDGET}-byte hot budget")

        head = writer.ref(REF)
        before_seal = sizes()
        if number == ROUNDS:
            writer.bundle(str(final_bundle))
        seal(writer, cold, anchor, head, previous_head)
        after = sizes()
        if after["hot"] > HOT_BUDGET or after["cold"] <= before["cold"]:
            raise ValueError(f"round {number} did not seal history within the hot budget")
        rounds.append({"round": number, "before": before, "before_seal": before_seal,
                       "peak_hot_after_write": peak_hot, "after": after})
        previous_head = head

    if rounds[-1]["after"]["cold"] - original_after["cold"] <= HOT_BUDGET:
        raise ValueError("the later archived history must exceed the hot budget")
    final = compare_control(final_bundle, cold, anchor, head)
    return {"anchor": anchor, "hot_budget_bytes": HOT_BUDGET, "rounds": rounds,
            "original": {"head": original_head, "before": original_before,
                         "after": original_after, **original},
            "final": {"head": head, **final}, "cold_request_retry": replay}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed-bundle", type=Path, help="local full house bundle to copy")
    parser.add_argument("--expected-anchor", help="independently known foundation SHA-1")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="narrow-ledger-") as scratch:
            result = run_trial(Path(scratch), seed_bundle=args.seed_bundle,
                               expected_anchor=args.expected_anchor)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"narrow ledger trial: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
