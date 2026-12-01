#!/usr/bin/env python3
"""Comparison trial: the personal queue against hand inspection of the same state.

Run from a checkout whose journal the trial may read (for example the main
repo, which holds ``refs/heads/house-ledger``)::

    python3 scripts/personal_queue_trial.py --repo /path/to/main
    python3 scripts/personal_queue_trial.py --state saved-state.json

Reads are read-only: nothing is acknowledged and no cursor moves. The trial
compares the queue's ``(kind, id)`` sets and key details against an
independent hand inspection for every resident in the snapshot, and exercises
the required edge cases synthetically: a shell-less route (OpenCode argv
parsing), an obligation older than the sleep, work closed since the sleep,
an ineligible check, a rewritten brief, and an expired claim.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.personal_queue import personal_queue  # noqa: E402
from house import life as life_rules, shelf  # noqa: E402

MAILBOX_BOUND = 12_000_000


def hand_items(state: dict, resident: str, at: float) -> dict:
    """Independent hand inspection: the outstanding set, written separately."""
    person = state["residents"].get(resident, {})
    want: dict[str, dict] = {}
    shelf_ = state.get("shelf") or {}
    for name, choice in (shelf_.get("choices") or {}).items():
        if choice.get("status") == "open" and resident not in choice.get("votes", {}):
            want[("vote", name)] = {"opened_sequence": choice.get("opened_sequence")}
    if shelf.asked_since(state) is not None:
        for name, idea in (shelf_.get("ideas") or {}).items():
            if idea.get("status") != "shelved":
                continue
            brief = idea.get("brief") or {}
            if "asked" not in brief:
                continue
            authors = {idea.get("author"), brief.get("author")}
            keepers = {e.get("author") for e in shelf.keeps(state, idea)
                       if isinstance(e, dict)}
            second = idea.get("second")
            if isinstance(second, dict) and second.get("brief") == brief.get("sequence"):
                keepers.add(second.get("author"))
            if resident in authors or resident in keepers:
                continue
            if shelf.higher_since(state) is not None and person.get("agent") not in shelf.KINDS:
                continue
            if shelf.grounded(state, idea):
                continue
            want[("brief", name)] = {"brief_sequence": brief.get("sequence")}
    life = state.get("life") or {}
    runs = life.get("runs") or {}
    for name, request in (life.get("requests") or {}).items():
        if request.get("status") not in ("pending", "assigned") or life_rules.note(state, request):
            continue
        run = runs.get(request.get("run") or "")
        live = isinstance(run, dict) and run.get("status") == "active"
        if live and run.get("resident") != resident:
            continue
        targeted = request.get("target_resident") == resident
        if "target_resident" in request and not targeted:
            continue
        review_run = request.get("review_run")
        if review_run is not None \
                and (runs.get(review_run) or {}).get("resident") == resident:
            continue
        if not targeted and review_run is None and not live:
            continue
        want[("help", name)] = {"status": request.get("status")}
    for name, task in (state.get("tasks") or {}).items():
        if task.get("status") == "claimed" and task.get("owner") == resident:
            want[("claim", name)] = {"generation": task.get("generation"),
                                     "until": task.get("until")}
    return want


def compare(state: dict, head: str, at: float, residents: list[str]) -> list[str]:
    """Compare queue vs hand inspection; return failure lines."""
    failures: list[str] = []
    for resident in residents:
        page = personal_queue(state, head, resident, limit=50, at=at)
        got = {(i["kind"], i["id"]): i for i in page["items"]}
        # Spans pages: rebuild the full set through offset/limit traversal.
        seen: dict[tuple, dict] = {}
        offset = 0
        while True:
            chunk = personal_queue(state, head, resident, limit=50,
                                   offset=offset, at=at)
            for item in chunk["items"]:
                seen.setdefault((item["kind"], item["id"]), item)
            if not chunk["page"]["has_more"]:
                break
            offset = chunk["page"]["next_offset"]
        want = hand_items(state, resident, at)
        if set(seen) != set(want):
            failures.append(f"{resident}: queue {sorted(seen)} != hand {sorted(want)}")
            continue
        for key, detail in want.items():
            item = seen[key]
            if key[0] == "vote" and item["opened_sequence"] != detail["opened_sequence"]:
                failures.append(f"{resident} {key}: opened_sequence differs")
            if key[0] == "brief" and item["brief_sequence"] != detail["brief_sequence"]:
                failures.append(f"{resident} {key}: brief_sequence differs")
            if key[0] == "claim" and (item["generation"] != detail["generation"]
                                      or item["until"] != detail["until"]):
                failures.append(f"{resident} {key}: claim generation/expiry differs")
        blob = json.dumps([list(k) + [v] for k, v in seen.items()],
                          default=str).encode()
        if len(blob) > MAILBOX_BOUND:
            failures.append(f"{resident}: queue page exceeds mailbox bound")
    return failures


def synthetic() -> list[str]:
    """The six required edge cases on hand-built fixtures."""
    failures: list[str] = []

    def check(label: str, got, expected) -> None:
        if got != expected:
            failures.append(f"synthetic {label}: got {got} != expected {expected}")

    base = {
        "house_id": "t", "name": "T", "sequence": 50,
        "residents": {
            "a": {"name": "A", "awake": True, "cursor": 40, "agent": "opencode"},
            "b": {"name": "B", "awake": True, "cursor": 1, "agent": "codex"},
        },
        "tasks": {
            "expired": {"title": "E", "status": "claimed", "owner": "a",
                        "generation": 1, "until": 5},
            "live": {"title": "L", "status": "claimed", "owner": "a",
                     "generation": 1, "until": 9999},
            "done": {"title": "D", "status": "done", "owner": "a",
                     "generation": 2, "until": 0},
        },
        "life": {"requests": {}, "runs": {}},
        "shelf": {"choices": {
                      "old-vote": {"status": "open", "candidates": ["i"],
                                   "votes": {}, "opened_sequence": 10},
                      "closed": {"status": "closed", "candidates": ["i"],
                                 "votes": {}, "opened_sequence": 45},
                  },
                  "ideas": {
                      "mine": {"status": "shelved", "author": "a", "title": "M",
                               "brief": {"sequence": 2, "author": "a",
                                         "asked": ["q"]},
                               "seconds": [], "shelved_sequence": 1},
                      "rewritten": {"status": "shelved", "author": "z",
                                    "title": "R",
                                    "brief": {"sequence": 9, "author": "z",
                                              "asked": ["q"]},
                                    "seconds": [{"author": "a", "kind": "opencode",
                                                 "finding": "stale", "brief": 2,
                                                 "at": 1, "sequence": 44}],
                                    "shelved_sequence": 2},
                  },
                  "projects": {}, "rounds": {}},
        "maintenance": {"migrations": {"upgrade-20261116-who-asked": {"at": 1},
                                       "upgrade-20261117-higher-bar": {"at": 2}}},
    }
    page = personal_queue(base, "h", "a", limit=50, at=100)
    ids = [(i["kind"], i["id"]) for i in page["items"]]
    check("old-vote-older-than-sleep", ("vote", "old-vote") in ids, True)
    check("closed-since-sleep", ("vote", "closed") in ids, False)
    check("done-claim-closed-since-sleep", ("claim", "done") in ids, False)
    check("ineligible-own-brief", ("brief", "mine") in ids, False)
    check("rewritten-brief", ("brief", "rewritten") in ids, True)
    expired = next(i for i in page["items"] if i["id"] == "expired")
    check("expired-claim-flag", expired["expired"], True)
    live = next(i for i in page["items"] if i["id"] == "live")
    check("live-claim-flag", live["expired"], False)
    return failures


def shell_less_check(repo: str, resident: str) -> None:
    """OpenCode sends argv, not shell text: the fixed channel must parse it."""
    from house.mailbox import parse
    from pathlib import Path as _P
    root = _P(repo)
    args = parse(["status", "--queue", "--as", resident, "--limit", "10"],
                 root, root, resident)
    if not (args.queue and args.actor == resident):
        raise ValueError("shell-less argv did not parse as a personal queue read")


def load_state(repo: str):
    from house.record import Record
    state, events, head = Record(repo).read()
    return state, head


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--state", help="saved verified-state JSON file")
    parser.add_argument("--resident", action="append", default=[],
                        help="resident to compare (default: all known)")
    args = parser.parse_args(argv)

    if args.state:
        blob = json.loads(Path(args.state).read_text())
        state = blob["state"] if "state" in blob else blob
        head = blob.get("head", "state-file")
    else:
        state, head = load_state(args.repo)
    residents = args.resident or sorted(state["residents"])
    import time
    at = time.time()

    failures = synthetic()
    failures.extend(compare(state, head, at, residents))
    try:
        shell_less_check(args.repo, residents[0])
        print("shell-less argv: parsed as status --queue read (no shell involved)")
    except ValueError as error:
        failures.append(f"shell-less check: {error}")
    for resident in residents:
        page = personal_queue(state, head, resident, limit=50, at=at)
        counts = {k: v["total"] for k, v in page["categories"].items()}
        print(f"{resident}: total={page['page']['total']} counts={counts}")
    if failures:
        print(f"TRIAL FAIL ({len(failures)} mismatch(es)):")
        for line in failures[:20]:
            print(f"- {line}")
        return 1
    print(f"TRIAL PASS: {len(residents)} resident(s); synthetic edge cases held; "
          f"hand inspection matched the queue (state seq {state['sequence']}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
