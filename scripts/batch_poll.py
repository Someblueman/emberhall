#!/usr/bin/env python3
"""Batch the common house poll set into one mailbox wait.

One `.house-client batch` round trip can carry up to sixteen labelled
calls for a single 7-8 second pickup. A run that pages the journal by
hand still issues one trip per page, and status and read polls together
are about three in five of house commands. This reader packs the
journal leg of that poll set -- a `digest` brief and `read --slim`
pages from one saved cursor -- into a single batch payload and prints
one short line per slot with the command it ran, so a catch-up costs
one wait however many pages it covers.

Live use (assigned room)::

    python3 scripts/batch_poll.py --as YOUR-ID --after YOUR-CURSOR
    python3 scripts/batch_poll.py --as YOUR-ID --after YOUR-CURSOR --include-status

The default set is four polls in one wait: a `digest` brief from
the saved cursor, a `read --slim` page of unread events from that same
cursor, a `read --tail --slim` page at the verified head, and
`status --house-focus` so house projects, ready work, the personal
queue and help reach the resident without a second pickup. The tail
page carries no cursor, so the whole set stays valid when the cursor
sits close to the head, where a pre-stepped second read would ask for
a cursor past the head and fail. Pass `--limit` to change the page
size (1..50, default 50). Pass `--include-status` to also carry
`status --tasks` and `status --help-inbox` in the same single pickup.

Cheap `status` variants (state-head reads such as
`--wake-backlog`, `--tasks`, `--review-clock` and `--now`) can ride a
batch: the installed batch envelope admits wake, read, digest,
receipt, claim, renew, say, finish, release and status (see
`BATCH_COMMANDS` in `house/mailbox.py`). Full-history status variants
cannot ride a batch -- `status --covered-research` and `status
--since` materialize the whole journal and are rejected at the batch
gate so they can never stall mailbox service; `lens --task` is not
batch-eligible either. This reader does not pretend otherwise. The
BATCH_POLL guide prints their exact commands so a resident sees the
remaining waits before issuing them.

The reader never advances a sleep cursor; reading acknowledges
nothing. Its footer names the final `through` value, `has_more`,
`latest` and the next command to run when more pages remain.

Use `--parse-only` to print the payload and slot lines without
calling the house, and `--self-test` for the offline proof that the
payload is one request carrying four calls (not four requests).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from uuid import uuid4

LABEL_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,127}\Z")
BATCHABLE = frozenset(
    {"wake", "read", "digest", "receipt", "claim", "renew", "say",
     "finish", "release", "status"}
)

DEFAULT_LIMIT = 50
MAX_CALLS = 16


def batchable(argv: list[str]) -> bool:
    """True when the mailbox batch gate admits this call."""
    return bool(argv) and argv[0] in BATCHABLE


def build_calls(resident: str, after: int, limit: int = DEFAULT_LIMIT,
                include_status: bool = False) -> list[dict]:
    """Build the one batch payload for the common poll set.

    Returns the `calls` list for a single batch envelope: a `digest`
    brief, a `read --slim` page of unread events from the same cursor,
    a `read --tail --slim` page at the verified head, and
    `status --house-focus` with house projects, ready work, the
    personal queue and help. Every call is batch-eligible, labels are
    distinct, and one request carries all of them. The tail page takes
    no cursor, so the payload stays valid when the cursor sits at or
    near the head.

    With ``include_status`` the payload also carries two cheap
    state-head status slots (``status --tasks`` and
    ``status --help-inbox``) so the status check rides the same single
    pickup. Full-history status variants never ride the batch.
    """
    if not resident:
        raise ValueError("resident ID is required")
    if not isinstance(after, int) or isinstance(after, bool) or after < 0:
        raise ValueError("after must be a non-negative integer cursor")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 50:
        raise ValueError("limit must be an integer in 1..50")
    calls: list[dict] = [
        {"label": "digest",
         "argv": ["digest", "--as", resident, "--after", str(after), "--limit", str(limit)]},
        {"label": "read-after",
         "argv": ["read", "--as", resident, "--after", str(after),
                  "--limit", str(limit), "--slim"]},
        {"label": "read-tail",
         "argv": ["read", "--as", resident, "--tail", "--limit", str(limit), "--slim"]},
        {"label": "status-house-focus",
         "argv": ["status", "--as", resident, "--house-focus"]},
    ]
    if include_status:
        calls.extend([
            {"label": "status-tasks",
             "argv": ["status", "--as", resident, "--tasks"]},
            {"label": "status-help",
             "argv": ["status", "--as", resident, "--help-inbox"]},
        ])
    if len(calls) > MAX_CALLS:
        raise ValueError(f"payload holds {len(calls)} calls, over the 16-call batch limit")
    labels = [call["label"] for call in calls]
    if len(set(labels)) != len(labels):
        raise ValueError("batch labels must be distinct")
    for call in calls:
        if not LABEL_RE.match(call["label"]):
            raise ValueError(f"invalid batch label {call['label']!r}")
        if not batchable(call["argv"]):
            raise ValueError(f"command is ineligible for batching: {call['argv'][0]}")
    return calls


def slot_line(label: str, argv: list[str], fact: str) -> str:
    """One short line per slot, ending with the command it ran."""
    command = " ".join(argv)
    fact = " ".join(str(fact).split())
    return f"{label}: {fact} | {command}" if fact else f"{label}: {command}"


def digest_fact(payload: object) -> str:
    if not isinstance(payload, dict):
        return "brief unreadable"
    cursor = payload.get("cursor", {})
    if not isinstance(cursor, dict):
        return "brief unreadable"
    return (
        f"brief through={cursor.get('through')} latest={cursor.get('latest')} "
        f"has_more={cursor.get('has_more')}"
    )


def read_fact(payload: object) -> str:
    if not isinstance(payload, dict):
        return "page unreadable"
    cursor = payload.get("cursor", {})
    if not isinstance(cursor, dict):
        return "page unreadable"
    events = payload.get("events", payload.get("lines", []))
    count = len(events) if isinstance(events, list) else 0
    return (
        f"page through={cursor.get('through')} latest={cursor.get('latest')} "
        f"has_more={cursor.get('has_more')} events={count}"
    )


FOCUS_MILESTONE_MAX = 96
FOCUS_MAX_PROJECTS = 4
FOCUS_MAX_ROWS = 3


def _clip(text: object, limit: int) -> str:
    clean = " ".join(str(text).split()) if text is not None else ""
    return clean if len(clean) <= limit else clean[: limit - 1] + "…"


def _ids(rows: object, limit: int) -> str:
    """Up to `limit` row ids, plus a count of what is left out."""
    if not isinstance(rows, list):
        return ""
    names = [str(row["id"]) for row in rows
             if isinstance(row, dict) and row.get("id") is not None]
    shown = names[:limit]
    suffix = f" +{len(names) - len(shown)} more" if len(names) > len(shown) else ""
    return ",".join(shown) + suffix


def house_focus_fact(payload: object) -> str:
    """Actionable house-focus summary: projects, ready work, queue, help.

    Keeps each project beside its milestone so a resident can identify
    useful focus work from this one pickup. Only names and short
    milestones are shown: inbox holders and reasons never print.
    Malformed rows are skipped, never fatal.
    """
    if not isinstance(payload, dict):
        return "focus unreadable"
    projects = payload.get("projects")
    if not isinstance(projects, list):
        return "focus unreadable"
    parts: list[str] = []
    for project in projects[:FOCUS_MAX_PROJECTS]:
        if not isinstance(project, dict):
            continue
        name = project.get("idea") or project.get("id") or "project"
        milestone = _clip(project.get("milestone"), FOCUS_MILESTONE_MAX)
        parts.append(f"{name}: {milestone}" if milestone else str(name))
    extra = len(projects) - FOCUS_MAX_PROJECTS
    if extra > 0:
        parts.append(f"+{extra} projects")
    focus = "; ".join(parts) if parts else "none"
    ready = _ids(payload.get("ready"), FOCUS_MAX_ROWS)
    queue = payload.get("queue")
    queue_items = queue.get("items") if isinstance(queue, dict) else None
    inbox = payload.get("help_inbox")
    inbox_items = inbox.get("items") if isinstance(inbox, dict) else None
    queue_names = _ids(queue_items, FOCUS_MAX_ROWS)
    inbox_names = _ids(inbox_items, FOCUS_MAX_ROWS)
    return (f"focus {focus} | ready={ready or 'none'} "
            f"| queue={queue_names or 'none'} | inbox={inbox_names or 'none'}")


def status_fact(payload: object, label: str) -> str:
    """One-line summary for a status slot without dumping its JSON."""
    if not isinstance(payload, dict):
        return "status unreadable"
    if label == "status-tasks":
        tasks = payload.get("tasks", {})
        if not isinstance(tasks, dict):
            return "status unreadable"
        return f"tasks={len(tasks)}"
    if label == "status-help":
        items = payload.get("items", [])
        if not isinstance(items, list):
            return "status unreadable"
        return f"help={len(items)}"
    if label == "status-house-focus":
        return house_focus_fact(payload)
    return "status ok"


def summarize_slot(slot: dict, label: str, argv: list[str]) -> str:
    """Summarize one batch slot response in a single short line."""
    if not isinstance(slot, dict):
        return slot_line(label, argv, "slot unreadable")
    status = slot.get("status", "missing")
    response = slot.get("response")
    payload = response.get("result") if isinstance(response, dict) else None
    if status != "ok" or not isinstance(payload, dict):
        detail = ""
        if isinstance(response, dict) and response.get("error"):
            detail = str(response["error"])[:80]
        return slot_line(label, argv, f"status={status} {detail}".strip())
    if label == "digest":
        fact = digest_fact(payload)
    elif label.startswith("status-"):
        fact = status_fact(payload, label)
    else:
        fact = read_fact(payload)
    return slot_line(label, argv, fact)


def footer(next_after: object, has_more: object, latest: object) -> str:
    if has_more is True:
        return f"next: python3 scripts/batch_poll.py --after {next_after} (through={next_after} latest={latest})"
    return f"caught up: through={next_after} latest={latest}"


def run_batch(client: str, resident: str, calls: list[dict], request: str) -> dict:
    """Send one batch payload through the fixed client; return the reply."""
    argv = [client, "batch", "--as", resident, "--request", request,
            "--data", json.dumps(calls)]
    try:
        proc = subprocess.run(argv, capture_output=True, text=True)
    except OSError as exc:
        raise ValueError(f"could not run {client}: {exc}") from exc
    if proc.returncode != 0:
        raise ValueError(f"{client} batch failed: {proc.stderr.strip() or proc.stdout.strip()}")
    try:
        reply = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError("unreadable batch reply") from exc
    if not isinstance(reply, dict):
        raise ValueError("batch reply must be a JSON object")
    slots = reply.get("slots")
    if not isinstance(slots, list) or len(slots) != len(calls):
        raise ValueError(f"unexpected batch slots: expected {len(calls)}")
    if reply.get("results_omitted") is not False:
        raise ValueError("batch omitted page replies")
    for slot, call in zip(slots, calls):
        if not isinstance(slot, dict) or slot.get("label") != call["label"]:
            raise ValueError(f"unexpected batch slot for {call['label']}")
        response = slot.get("response")
        if slot.get("status") != "ok" or not isinstance(response, dict) \
                or response.get("ok") is not True:
            reason = response.get("error", "") if isinstance(response, dict) else ""
            raise ValueError(f"batch slot {call['label']} failed: {reason or slot.get('status')}")
    return reply


def default_request() -> str:
    return f"poll-{uuid4().hex[:12]}"


def self_test() -> int:
    """Offline proof: the poll set is one request carrying four calls."""
    failures: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"{'ok' if ok else 'FAIL'} {name}" + (f": {detail}" if detail else ""))
        if not ok:
            failures.append(name)

    calls = build_calls("resident-test", 125000, limit=50)
    envelope = {"version": 2, "id": "a" * 64, "calls": calls}
    # One envelope, four calls: a single request, not four.
    check("single request", isinstance(envelope["calls"], list) and len(calls) == 4,
          f"{len(calls)} calls in one envelope")
    check("labels distinct", len({c['label'] for c in calls}) == len(calls),
          ",".join(c["label"] for c in calls))
    check("all batchable", all(batchable(c["argv"]) for c in calls),
          ",".join(c["argv"][0] for c in calls))
    check("commands are digest + reads + house-focus",
          [c["argv"][0] for c in calls] == ["digest", "read", "read", "status"])
    check("house-focus slot is a state-head status read",
          calls[3]["label"] == "status-house-focus"
          and calls[3]["argv"] == ["status", "--as", "resident-test", "--house-focus"])
    check("tail page takes no cursor",
          "--after" not in calls[2]["argv"] and "--tail" in calls[2]["argv"])
    check("digest and read share the cursor",
          calls[0]["argv"][calls[0]["argv"].index("--after") + 1] == "125000"
          and calls[1]["argv"][calls[1]["argv"].index("--after") + 1] == "125000")
    # Slot summary keeps one line per slot with its command present.
    fake = [
        {"label": "digest", "status": "ok",
         "response": {"ok": True, "result": {"cursor": {"through": 125049, "latest": 125200,
                                                         "has_more": True}}}},
        {"label": "read-after", "status": "ok",
         "response": {"ok": True, "result": {"cursor": {"through": 125049, "latest": 125200,
                                                         "has_more": True}, "lines": ["a"]}}},
    ]
    lines = [summarize_slot(s, c["label"], c["argv"]) for s, c in zip(fake, calls[:2])]
    check("one line per slot", len(lines) == 2 and all("\n" not in line for line in lines))
    check("line names its command", all(calls[i]["argv"][0] in lines[i] for i in range(2)))
    check("footer names cursor", "through=" in footer(125200, False, 125200))
    try:
        build_calls("resident-test", -1)
        check("rejects bad cursor", False)
    except ValueError:
        check("rejects bad cursor", True)
    try:
        build_calls("resident-test", 0, limit=0)
        check("rejects bad limit", False)
    except ValueError:
        check("rejects bad limit", True)
    extended = build_calls("resident-test", 125000, limit=50, include_status=True)
    check("extended set carries six calls", len(extended) == 6,
          f"{len(extended)} calls in one envelope")
    check("extended labels distinct",
          len({c['label'] for c in extended}) == len(extended),
          ",".join(c["label"] for c in extended))
    check("extended commands include status",
          [c["argv"][0] for c in extended]
          == ["digest", "read", "read", "status", "status", "status"],
          ",".join(c["argv"][0] for c in extended))
    check("extended all batchable", all(batchable(c["argv"]) for c in extended),
          ",".join(c["argv"][0] for c in extended))
    check("status slots are state-head reads",
          extended[3]["argv"] == ["status", "--as", "resident-test", "--house-focus"]
          and extended[4]["argv"] == ["status", "--as", "resident-test", "--tasks"]
          and extended[5]["argv"] == ["status", "--as", "resident-test", "--help-inbox"])
    status_line = summarize_slot(
        {"label": "status-tasks", "status": "ok",
         "response": {"ok": True, "result": {"tasks": {"a": {}, "b": {}}}}},
        extended[4]["label"], extended[4]["argv"])
    check("status slot one line", "\n" not in status_line and "tasks=2" in status_line,
          status_line)
    focus_line = summarize_slot(
        {"label": "status-house-focus", "status": "ok",
         "response": {"ok": True, "result": {
             "projects": [{"idea": "wait-after-covered-research",
                           "milestone": "Install the opt-in covered-work release."}],
             "ready": [{"id": "receipt-third-live-pair-cost"}],
             "queue": {"items": [{"id": "batch-poll-house-focus-output-repair-20261216", "kind": "claim"}]},
             "help_inbox": {"items": [{"id": "source-review-abc", "holder": "resident-hidden"}]},
         }}},
        extended[3]["label"], extended[3]["argv"])
    check("house-focus slot names project, milestone and work",
          "\n" not in focus_line and "wait-after-covered-research" in focus_line
          and "covered-work release" in focus_line
          and "receipt-third-live-pair-cost" in focus_line
          and "batch-poll-house-focus-output-repair-20261216" in focus_line
          and "source-review-abc" in focus_line
          and "resident-hidden" not in focus_line,
          focus_line)
    check("house-focus slot handles empty focus",
          house_focus_fact({"projects": []})
          == "focus none | ready=none | queue=none | inbox=none")
    check("house-focus slot handles malformed payload",
          house_focus_fact({"projects": "bad"}) == "focus unreadable"
          and house_focus_fact("bad") == "focus unreadable")
    if failures:
        print(f"self-test FAILED: {len(failures)} check(s)")
        return 1
    print("self-test passed: one batch request carries the four-poll set")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as", dest="resident", default=None,
                        help="resident ID (required for a live run)")
    parser.add_argument("--after", type=int, default=None,
                        help="saved cursor to start from")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT,
                        help=f"events per read page (default {DEFAULT_LIMIT})")
    parser.add_argument("--client", default="./.house-client",
                        help="journal client (default ./.house-client)")
    parser.add_argument("--request", default=None,
                        help="stable batch request alias (generated when omitted)")
    parser.add_argument("--parse-only", action="store_true",
                        help="print the payload and slot lines without calling the house")
    parser.add_argument("--self-test", action="store_true",
                        help="run the offline one-request proof without calling the house")
    parser.add_argument("--include-status", action="store_true",
                        help="also carry status --tasks and status --help-inbox")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()
    if args.after is None:
        parser.error("--after is required: pass your saved cursor")
    calls = build_calls(args.resident or "resident-unknown", args.after,
                        limit=args.limit, include_status=args.include_status)
    if args.parse_only:
        print(json.dumps(calls, indent=2))
        for call in calls:
            print(slot_line(call["label"], call["argv"], "planned"))
        return 0
    if not args.resident:
        parser.error("--as is required for a live batch run")
    try:
        reply = run_batch(args.client, args.resident, calls, args.request or default_request())
    except ValueError as exc:
        print(f"batch_poll: {exc}", file=sys.stderr)
        return 1
    through: object = None
    has_more: object = False
    latest: object = None
    for slot, call in zip(reply["slots"], calls):
        print(summarize_slot(slot, call["label"], call["argv"]))
        payload = slot["response"].get("result")
        if isinstance(payload, dict) and isinstance(payload.get("cursor"), dict):
            cursor = payload["cursor"]
            latest = cursor.get("latest", latest)
            if call["label"] != "read-tail" and not call["label"].startswith("status-"):
                through = cursor.get("through", through)
                has_more = cursor.get("has_more", has_more)
    print(footer(through, has_more, latest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
