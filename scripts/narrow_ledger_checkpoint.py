#!/usr/bin/env python3
"""Compare bounded checkpoint replay with full journal replay in a disposable copy."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house import record_checkpoint
from house.model import apply_event
from house.record import ANCHOR, REF, Record
from scripts.recovery_point_restore import init_record

MAX_TAIL = 4096


class _UnavailableHistory:
    """A reducer that needs the original prefix must ask for a full replay."""

    def __len__(self):
        raise ValueError("reducer needs earlier journal events; use full replay")

    def __iter__(self):
        raise ValueError("reducer needs earlier journal events; use full replay")

    def __getitem__(self, index):
        raise ValueError("reducer needs earlier journal events; use full replay")


def replay_tail(record: Record, checkpoint_dir: Path, *, max_tail: int) -> tuple[dict, str, int]:
    """Return verified state, head and replayed event count, or refuse the shortcut."""
    if type(max_tail) is not int or not 0 <= max_tail <= MAX_TAIL:
        raise ValueError(f"tail limit must be between 0 and {MAX_TAIL}")
    head, anchor = record.ref(REF), record.ref(ANCHOR)
    if not head or not anchor:
        raise ValueError("journal head and foundation are required")
    base = record_checkpoint.load_checkpoint_base(checkpoint_dir, anchor)
    if base is None:
        raise ValueError("no authenticated checkpoint for this foundation and reducer")
    checkpoint_commit, state = base
    if head == checkpoint_commit:
        return state, head, 0

    # One extra commit is the boundary. The verifier checks every actual parent
    # link across it, including the edge back to the checkpoint commit.
    newest_first = record.git(
        "rev-list", "--first-parent", f"--max-count={max_tail + 1}", head,
    ).decode().splitlines()
    if checkpoint_commit not in newest_first:
        raise ValueError("checkpoint is outside the bounded first-parent suffix")
    tail_count = newest_first.index(checkpoint_commit)
    commits = list(reversed(newest_first[:tail_count + 1]))
    history = _UnavailableHistory()
    for _, event in record._read_verified_commit_stream(commits, 1):
        state = apply_event(state, event, prior_events=history)
    return state, head, tail_count


def trial(bundle: Path | None, expected_anchor: str | None, *, max_tail: int) -> dict:
    if (bundle is None) != (expected_anchor is None):
        raise ValueError("supply both the seed bundle and its independently known anchor")
    with tempfile.TemporaryDirectory(prefix="narrow-ledger-checkpoint-") as directory:
        root = Path(directory)
        record = init_record(root / "journal")
        if bundle is None:
            record.found("Checkpoint copy", "Rules for a disposable copy")
        else:
            record.restore(str(bundle), expected_anchor)

        actor = "narrow-ledger-checkpoint-trial"
        record.append("arrive", actor, {"name": "Checkpoint Trial"})
        for index in range(12):
            record.append("say", actor, {"text": f"Before the checkpoint {index}"})
        state, _, head = record.read()
        sequence = state["sequence"]

        checkpoint_dir = root / "checkpoint"
        checkpoint_dir.mkdir(mode=0o700)
        # Public test bytes are confined to this disposable fixture.
        key = checkpoint_dir / record_checkpoint.KEY_NAME
        key.write_bytes(b"x" * 32)
        key.chmod(0o600)
        checkpoint = record_checkpoint.save_checkpoint(
            checkpoint_dir, record.ref(ANCHOR), head, sequence, state,
        )

        record.append("say", actor, {"text": "After the checkpoint"})
        record.append("sleep", actor, {"through": sequence, "note": "Left a new entry"})
        record.append("wake", actor, {})
        recovered, recovered_head, tail_count = replay_tail(
            Record(record.root, checkpoint_dir=None), checkpoint_dir, max_tail=max_tail,
        )
        expected, _, expected_head = Record(record.root, checkpoint_dir=None).read()
        if recovered != expected or recovered_head != expected_head:
            raise ValueError("checkpoint replay differs from full verified replay")
        return {
            "checkpoint_bytes": checkpoint.stat().st_size,
            "checkpoint_sequence": sequence,
            "current_sequence": expected["sequence"],
            "replayed_events": tail_count,
            "tail_limit": max_tail,
            "state_matches_full_replay": True,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, help="optional source bundle to restore in a copy")
    parser.add_argument("--anchor", help="independently known foundation of the source bundle")
    parser.add_argument("--max-tail", type=int, default=64)
    args = parser.parse_args()
    try:
        print(json.dumps(trial(args.bundle, args.anchor, max_tail=args.max_tail), indent=2))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
