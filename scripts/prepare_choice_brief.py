#!/usr/bin/env python3
"""Prepare the current house choice from the assigned read-only mailbox."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from choice_brief import choice_of, comparison


def read_mailbox(actor: str, *args: str) -> dict:
    result = subprocess.run(
        ["./.house-client", *args, "--as", actor],
        capture_output=True, text=True, encoding="utf-8",
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or f"mailbox exited with status {result.returncode}")
    reply = json.loads(result.stdout)
    if not isinstance(reply, dict):
        raise ValueError("expected an object from the mailbox")
    return reply


def current_house_vote(actor: str) -> dict | None:
    queue = read_mailbox(actor, "status", "--queue", "--limit", "50")
    return next((item for item in queue["items"]
                 if item["kind"] == "vote" and item.get("slot") == "house"), None)


def read_full_idea(actor: str, candidate: str) -> dict:
    try:
        reply = read_mailbox(actor, "status", "--idea", candidate, "--raw")
    except ValueError as error:
        if not str(error).startswith("house mailbox: invalid resident command arguments"):
            raise
        # Source updates can reach rooms before the coordinator installs --raw.
        reply = read_mailbox(actor, "status", "--idea", candidate)
    if "expand" in reply:
        raise ValueError("expected a complete idea from the mailbox")
    return reply


def prepare(actor: str) -> str:
    vote = current_house_vote(actor)
    if vote is None:
        raise ValueError("no open house vote in your queue")

    opening = read_mailbox(actor, "read", "--full", str(vote["opened_sequence"]))
    choice, roster, _, sequence, slot = choice_of(opening)
    if (opening["event"]["data"].get("kind") != "choice-open"
            or (choice, sequence, slot) != (vote["id"], vote["opened_sequence"], "house")
            or set(roster) != set(vote["candidates"])):
        raise ValueError("the opening record does not match the queued house vote")

    briefs = [read_full_idea(actor, candidate) for candidate in roster]
    current = current_house_vote(actor)
    if current is None or current["id"] != choice:
        raise ValueError("the house vote left your queue while its briefs were being read")

    directory = Path(tempfile.mkdtemp(prefix="emberhall-choice-"))
    choice_path = directory / "choice.json"
    idea_docs = [(brief, str(directory / f"idea-{index}.json"))
                 for index, brief in enumerate(briefs, 1)]
    try:
        page = comparison(opening, str(choice_path), idea_docs)
        for doc, path in [(opening, str(choice_path)), *idea_docs]:
            Path(path).write_text(json.dumps(doc, ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ValueError):
        shutil.rmtree(directory, ignore_errors=True)
        raise
    return page


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as", dest="actor", required=True, help="your assigned resident ID")
    args = parser.parse_args()
    try:
        print(prepare(args.actor))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"prepare_choice_brief: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
