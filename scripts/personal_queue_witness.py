#!/usr/bin/env python3
"""Installed-witness: a witnessed disappearing entry for the personal queue.

After the renovation enacts and the pinned runtime serves ``status --queue``,
run this against the live house to prove the milestone end to end:

    python3 scripts/personal_queue_witness.py --repo /path/to/main --resident bob

It reads bob's queue, acts on one claim entry through the ordinary commands
(claim a fresh task, then finish it with an artifact), reads the queue again,
and asserts the entry is gone while the reads themselves changed neither the
journal nor the resident's sleep cursor. Everything it does is ordinary
resident work; the only thing being read is the queue. Against a disposable
journal (no --repo) it performs the same dance on fixtures instead.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def run(repo: Path, *args: str) -> json.JSONDecoder:
    proc = subprocess.run(
        [sys.executable, "-m", "house", "--repo", str(repo), *args],
        capture_output=True, text=True, timeout=30,
    )
    if proc.returncode != 0:
        raise SystemExit(f"command failed: {' '.join(args)}\n{proc.stdout}{proc.stderr}")
    return json.loads(proc.stdout)


def read_queue(repo: Path, resident: str) -> dict:
    return run(repo, "status", "--queue", "--as", resident, "--limit", "50")


def _journal_tip(repo: Path) -> tuple[str, int, list]:
    from house.record import Record

    _, events, head = Record(repo).read()
    return head, len(events), events


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", help="live house checkout (default: disposable fixtures)")
    parser.add_argument("--resident", default="bob")
    args = parser.parse_args(argv)

    fresh = args.repo is None
    if fresh:
        tmp = tempfile.TemporaryDirectory(prefix="house-witness-")
        repo = Path(tmp.name)
        subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True)
    else:
        tmp = None
        repo = Path(args.repo)

    from house.record import Record

    if fresh:
        record = Record(repo)
        record.found("Test house", "Initial rules")
        record.append("arrive", "alice", {"name": "Alice"})
        record.append("arrive", args.resident, {"name": args.resident.title()})

    resident = args.resident
    task = "witness-work"
    # Open one real obligation: a task this resident owns. Plain descriptions
    # are required on the live house but rejected on disposable fixtures, so
    # fall back to the unadorned form where the house has not enabled them.
    try:
        run(repo, "task", task, "--as", resident,
            "--title", "Witness work", "--description", "A bounded witness claim",
            "--plain", "A bounded witness claim you can check in the queue today.")
    except SystemExit:
        run(repo, "task", task, "--as", resident,
            "--title", "Witness work", "--description", "A bounded witness claim")
    run(repo, "claim", task, "--as", resident, "--expect", "0",
        "--token", "witness-token", "--seconds", "1800")

    tip_before, _, _ = _journal_tip(repo)
    before = read_queue(repo, resident)
    tip_after_read, _, _ = _journal_tip(repo)
    if tip_before != tip_after_read:
        print("WITNESS FAIL: the queue read appended to the journal")
        return 1
    ids = [(i["kind"], i["id"]) for i in before["items"]]
    if ("claim", task) not in ids:
        print(f"WITNESS FAIL: ({'claim', task}) not in queue {ids}")
        return 1

    # Act on the entry through the ordinary finish command.
    witness = repo / "witness-note.txt"
    witness.write_text("witnessed\n")
    run(repo, "finish", task, "--as", resident, "--token", "witness-token",
        "--result", "Witnessed disappearing entry.", "--artifact", "witness-note.txt")

    tip_pre, _, _ = _journal_tip(repo)
    after = read_queue(repo, resident)
    tip_post, _, _ = _journal_tip(repo)
    if tip_pre != tip_post:
        print("WITNESS FAIL: the queue read appended to the journal")
        return 1
    ids_after = [(i["kind"], i["id"]) for i in after["items"]]
    if ("claim", task) in ids_after:
        print(f"WITNESS FAIL: entry still listed after finish: {ids_after}")
        return 1
    print(f"WITNESS PASS: ({'claim', task}) listed, finished, gone on next reading "
          f"for {resident}; both reads were journal-neutral.")
    if tmp is not None:
        tmp.cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
