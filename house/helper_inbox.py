"""Bounded view of the house's open help requests over verified state."""
from __future__ import annotations

import time

from .life import note

REASON_LIMIT = 160


def _reason_preview(reason: str) -> str:
    line = " ".join(reason.split())
    if len(line) > REASON_LIMIT:
        line = line[:REASON_LIMIT - 1] + "…"
    return "".join(char if char.isprintable() else "?" for char in line)


def help_page(state: dict, head: str, *, limit: int, offset: int, at: float | None = None) -> dict:
    from .source_delivery import active_reviewers, review_target
    if not 1 <= limit <= 50 or offset < 0:
        raise ValueError("help inbox page limit must be 1..50 and offset nonnegative")
    if at is None:
        at = time.time()
    requests = state.get("life", {}).get("requests", {})
    tasks = state["tasks"]
    reviewers = active_reviewers(state, at=at)
    open_requests = sorted(
        ((key, request) for key, request in requests.items()
         if request["status"] in ("pending", "assigned") and not note(state, request)
         and ("review_run" in request or tasks.get(request.get("task"), {}).get("status") != "withdrawn")),
        key=lambda entry: (entry[1]["at"], entry[0]),
    )

    items = []
    for key, request in open_requests[offset:offset + limit]:
        requested_at = request["at"]
        item = {
            "id": key,
            "from": request["resident"],
            "status": request["status"],
            "at": requested_at,
            "wait_seconds": int(max(0, at - requested_at)),
            "reason": _reason_preview(request["reason"]),
        }
        for field in ("target_resident", "task", "review_run"):
            if field in request:
                item[field] = request[field]
        holder = reviewers.get(review_target(request, tasks))
        if holder is not None:
            item["holder"] = holder
        items.append(item)

    following = offset + len(items)
    more = following < len(open_requests)
    return {
        "source": {"journal_head": head, "sequence": state["sequence"], "as_of": at},
        "items": items,
        "page": {"offset": offset, "limit": limit, "total": len(open_requests), "shown": len(items),
                 "has_more": more, "next_offset": following if more else None},
    }
