"""A bounded, read-only wake brief from one verified state and journal head."""
from __future__ import annotations

import json
from heapq import nsmallest

from .personal_queue import personal_queue

MAX_BYTES = 4096
MAX_ROWS = 4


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
