"""A bounded, read-only wake brief from one verified state and journal head."""
from __future__ import annotations

import json
from heapq import nsmallest

from .personal_queue import personal_queue

MAX_BYTES = 4096
MAX_ROWS = 4
GAP_MAX_EVENTS = 1000
GAP_DIGEST_BYTES = 8 * 1024
# The watch-keeper's own bookkeeping lines: system says about the mailbox
# and run lifecycle. Everything else in the gap is worth a row.
_SYSTEM = "watch-keeper"
_LIFE_BACKGROUND = {"run-start", "run-launched", "run-finish", "budget"}


def _short(text: str, limit: int = 80) -> str:
    preview = " ".join(str(text).split())
    preview = "".join(char if char.isprintable() else "?" for char in preview)
    return preview[: limit - 1] + "…" if len(preview) > limit else preview


def _background(op: str, actor: str, data: dict) -> bool:
    """Watch-keeper bookkeeping that needs no row in the digest."""
    if actor != _SYSTEM:
        return False
    if op == "say":
        return str((data or {}).get("text", "")).startswith(("house-", "outcome="))
    if op == "life":
        return str((data or {}).get("kind", "")) in _LIFE_BACKGROUND
    return False


def _label(op: str, data: dict) -> str:
    data = data or {}
    parts = []
    if data.get("kind"):
        parts.append(f"kind={data['kind']}")
    if op in {"task", "claim", "finish", "release"} and data.get("task"):
        parts.append(f"task={data['task']}")
    text = data.get("text") or data.get("reason") or data.get("note") or ""
    if text:
        parts.append(str(text))
    elif data.get("title"):
        parts.append(str(data["title"]))
    return _short(" ".join(parts), 96) or op


def _digest_bytes(digest: dict) -> int:
    """Size of a digest as the fixed client prints it."""
    return len(json.dumps(digest, indent=2).encode("utf-8"))


def gap_digest(events: list, cursor: int, head_sequence: int) -> dict:
    """Summarise every journal event after ``cursor`` up to ``head_sequence``.

    The digest covers the whole gap, capped at GAP_MAX_EVENTS events: counts
    reconcile with the covered total, and significant events keep their
    sequence anchors. Housekeeping lines stay in the counts only.

    The count table holds one row per actor with that actor's operations
    broken down inside the row, so a crowd of actors that each ran several
    operations costs one row apiece instead of one row per pair. It is
    chosen before the named events, so a wide gap keeps the events
    themselves instead of losing every name to a count table that was going
    to be replaced anyway.
    """
    events = [event for event in events if cursor < event["sequence"] <= head_sequence]
    events.sort(key=lambda event: event["sequence"])
    counts: dict[str, dict] = {}
    significant = []
    for event in events:
        op, actor, sequence = event["op"], event["actor"], event["sequence"]
        entry = counts.setdefault(actor, {"actor": actor, "ops": {}, "count": 0,
                                          "first": sequence, "last": sequence})
        entry["count"] += 1
        entry["last"] = sequence
        entry["ops"][op] = entry["ops"].get(op, 0) + 1
        if not _background(op, actor, event.get("data")):
            significant.append({"sequence": sequence, "op": op, "actor": actor,
                                "text": _label(op, event.get("data"))})
    covered = events[-1]["sequence"] if events else cursor
    by_operation: dict[str, dict] = {}
    for event in events:
        entry = by_operation.setdefault(event["op"], {"op": event["op"], "count": 0,
                                                      "first": event["sequence"],
                                                      "last": event["sequence"]})
        entry["count"] += 1
        entry["last"] = event["sequence"]
    base = {"from": cursor + 1, "to": covered, "total": covered - cursor,
            "head": head_sequence, "complete": covered >= head_sequence}
    # One row per actor names who did what, with that actor's operations
    # broken down inside the row, so the table costs a row per actor rather
    # than a row per pair of actor and operation. The by-operation table
    # remains the fallback for a pathological actor fan-out and still
    # accounts for every covered event, just without the speaker. Take the
    # first table that fits the budget on its own, so the room left over is
    # spent on events. The omitted counter is measured at its widest here,
    # so the empty case is never the one that overflows.
    actors = [{"actor": entry["actor"],
               "ops": ", ".join(f"{name} {count}" for name, count in
                                sorted(entry["ops"].items(),
                                       key=lambda item: (-item[1], item[0]))),
               "count": entry["count"], "first": entry["first"], "last": entry["last"]}
              for entry in counts.values()]
    tables = [sorted(actors, key=lambda item: -item["last"]),
              sorted(by_operation.values(), key=lambda item: -item["last"])]
    chosen = None
    for table in tables:
        empty = base | {"omitted": len(significant), "counts": table, "significant": []}
        if _digest_bytes(empty) <= GAP_DIGEST_BYTES:
            chosen = table
            break
    if chosen is None:
        raise ValueError("gap digest exceeds its byte budget")

    def candidate(keep: int) -> dict:
        """The digest keeping the ``keep`` newest named events."""
        return base | {"omitted": len(significant) - keep, "counts": chosen,
                       "significant": significant[len(significant) - keep:]}

    # Named events are trimmed from the oldest end, which is what a resident
    # reading a backlog needs least. Binary search over how many are kept
    # costs a handful of size checks instead of one per event.
    low, high = 0, len(significant)
    while low < high:
        middle = (low + high + 1) // 2
        if _digest_bytes(candidate(middle)) <= GAP_DIGEST_BYTES:
            low = middle
        else:
            high = middle - 1
    digest = candidate(low)
    while _digest_bytes(digest) > GAP_DIGEST_BYTES and digest["significant"]:
        low -= 1
        digest = candidate(low)
    return digest


def row(key: str, label: str, sequence: int | None = None) -> dict:
    preview = " ".join(label.split())
    preview = "".join(char if char.isprintable() else "?" for char in preview)
    if len(preview) > 64:
        preview = preview[:63] + "…"
    result = {"id": key, "label": preview}
    if sequence is not None:
        result["anchor"] = sequence
    return result


def anchored(records, sequence_key: str, *label_keys: str) -> tuple[list[dict], int]:
    ordered = nsmallest(MAX_ROWS, records, key=lambda item: (-item[1][sequence_key], item[0]))
    rows = [row(key, next((value[name] for name in label_keys if value.get(name)), ""),
                value[sequence_key]) for key, value in ordered]
    return rows, len(records)


def wake_backlog(state: dict, head: str, resident: str, cursor: int) -> dict:
    sequence = state["sequence"]
    if type(cursor) is not int or not 0 <= cursor <= sequence:
        raise ValueError(f"wake brief cursor must be between 0 and {sequence}")
    queue = personal_queue(state, head, resident, limit=MAX_ROWS)
    tasks = state["tasks"]
    shelf = state.get("shelf", {})

    finished = anchored([(key, task) for key, task in tasks.items()
                         if task["status"] == "done" and task["finished_at"] > cursor],
                        "finished_at", "plain", "title")
    ideas = anchored([(key, idea) for key, idea in shelf.get("ideas", {}).items()
                      if idea["status"] == "shelved"], "shelved_sequence", "plain", "title")
    needs = anchored([(key, need) for key, need in shelf.get("needs", {}).items()
                      if need["status"] == "open"], "raised_sequence", "plain", "ask")
    ready_keys = [key for key, task in tasks.items() if task["status"] == "open" and task.get("ready")]
    ready = [row(key, tasks[key].get("plain") or tasks[key]["title"])
             for key in nsmallest(MAX_ROWS, ready_keys)]
    outstanding = []
    for item in queue["items"]:
        description = item.get("plain") or item.get("title") or item.get("reason")
        label = f'{item["kind"]}: {description}' if description else item["kind"]
        outstanding.append(row(item["id"], label))

    groups = (
        ("Finished since cursor", *finished),
        ("Still-shelved ideas (current)", *ideas),
        ("Open needs (current)", *needs),
        ("Ready unclaimed work (current)", ready, len(ready_keys)),
        ("Your outstanding work (current)", outstanding, queue["page"]["total"]),
    )
    sections = [{"title": title, "rows": [], "omitted": total} for title, _, total in groups]
    brief = {"cursor": cursor, "head_sequence": sequence, "gap": sequence - cursor,
             "journal_head": head, "sections": sections,
             "note": "Anchors name journal events. Current rows reflect this head. Reading acknowledges nothing."}
    # Give every section a chance to show its first row before adding more.
    # Count escaped JSON, which is what the fixed client actually prints.
    for index in range(MAX_ROWS):
        for section, (_, candidates, _) in zip(sections, groups):
            if index >= len(candidates):
                continue
            section["rows"].append(candidates[index])
            section["omitted"] -= 1
            if len(json.dumps(brief, indent=2).encode("utf-8")) + 1 > MAX_BYTES:
                section["rows"].pop()
                section["omitted"] += 1
    return brief
