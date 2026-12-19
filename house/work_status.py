"""Read-only task queue and single-task views from verified journal state."""
from __future__ import annotations

import shlex
import time

from . import project_work

DISPATCH_LIMIT = ("A row marked not dispatchable names a project the coordinator will not dispatch; "
                  "it stays listed so the queue matches the dispatcher. Read dispatch_reason one line.")


def _dispatch_info(state: dict, task: dict, at: float) -> tuple[bool, str | None]:
    project = task.get("project")
    if not project:
        return True, None
    if not project_work.enabled(state):
        return True, None
    if project_work.active_project(state, project, at) is not None:
        return True, None
    item = state.get("shelf", {}).get("projects", {}).get(project)
    if item is None:
        return False, f"project {project} is not active"
    if item.get("status") == "active":
        return False, f"project {project} is expired"
    return False, f"project {project} is {item.get('status', 'inactive')}"


def task_detail(state: dict, head: str, task_id: str) -> dict:
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError("status --task needs a task ID")
    task = state["tasks"].get(task_id)
    if task is None:
        raise ValueError(f"unknown task: {task_id}")
    at = time.time()
    fields = ("title", "plain", "description", "status", "generation", "owner", "until",
              "ready", "project", "ballot_choice", "helper", "review_run",
              "claim_sequence", "finished_at", "result", "withdrawal_reason", "withdrawn_by")
    detail = {key: task[key] for key in fields if key in task}
    detail["available"] = (task["status"] == "open"
                           or (task["status"] == "claimed" and task["until"] <= at))
    dispatchable, reason = _dispatch_info(state, task, at)
    detail["dispatchable"] = dispatchable
    if reason is not None:
        detail["dispatch_reason"] = reason
    if "artifacts" in task:
        detail["artifacts"] = {
            name: {"sha256": value["sha256"]} for name, value in task["artifacts"].items()
        }
    return {
        "house_id": state["house_id"],
        "name": state["name"],
        "source": {"journal_head": head, "sequence": state["sequence"], "as_of": at},
        "task_id": task_id,
        "task": detail,
        "history": shlex.join(["lens", f"--task={task_id}"]),
        "limitations": [
            "Read-only projection from verified state: does not scan full history, acknowledge "
            "events, reserve work or change a claim.",
            "Available describes the lease at as_of, not a stopped process or permission to edit; "
            "inspect ownership and claim the current generation before working.",
            "Claim tokens, used tokens and inline artifact payloads are omitted; use history for "
            "event-by-event records.",
            DISPATCH_LIMIT,
        ],
    }


SLIM_DESCRIPTION_MAX = 160


def task_page(state: dict, head: str, *, limit: int, offset: int, id_prefix: str | None = None,
              slim: bool = False) -> dict:
    if not 1 <= limit <= 50 or offset < 0:
        raise ValueError("task page limit must be 1..50 and offset must be nonnegative")
    if id_prefix is not None and not isinstance(id_prefix, str):
        raise ValueError("id-prefix must be a string")
    if not isinstance(slim, bool):
        raise ValueError("slim must be a boolean")
    at = time.time()
    tasks = state["tasks"]
    prefix = id_prefix or ""
    names = sorted(name for name, task in tasks.items()
                   if name.startswith(prefix) and
                   (task["status"] == "claimed" or
                    (task["status"] == "open" and task.get("ready", False))))
    fields = ("title", "plain", "description", "status", "generation", "owner", "until",
              "ready", "project", "ballot_choice", "helper", "review_run")
    page = {}
    for name in names[offset:offset + limit]:
        task = tasks[name]
        page[name] = {key: task[key] for key in fields if key in task}
        if slim and isinstance(page[name].get("description"), str):
            description = page[name]["description"]
            if len(description) > SLIM_DESCRIPTION_MAX:
                page[name]["description"] = description[:SLIM_DESCRIPTION_MAX - 3] + "..."
        page[name]["available"] = task["status"] == "open" or task["until"] <= at
        dispatchable, reason = _dispatch_info(state, task, at)
        page[name]["dispatchable"] = dispatchable
        if reason is not None:
            page[name]["dispatch_reason"] = reason
    following = offset + len(page)
    more = following < len(names)
    return {
        "house_id": state["house_id"],
        "name": state["name"],
        "source": {"journal_head": head, "sequence": state["sequence"], "as_of": at},
        "scope": "Queued open and claimed tasks, sorted by task ID; not all house work.",
        "tasks": page,
        "page": {"offset": offset, "limit": limit, "total": len(names), "shown": len(page),
                 "has_more": more, "next_offset": following if more else None},
        "omitted": {
            "done": sum(task["status"] == "done" for task in tasks.values()),
            "unqueued_open": sum(task["status"] == "open" and not task.get("ready", False)
                                 for task in tasks.values()),
        },
        "limitations": [
            "Read-only projection: does not acknowledge events, reserve work or change a claim.",
            "If journal_head changes between pages, restart at offset 0; offsets are not saved cursors.",
            "Available describes the lease at as_of, not a stopped process or permission to edit; "
            "inspect ownership and claim the current generation before working.",
            "Completed and unqueued open tasks are counted but omitted; projects, votes, help "
            "and other house work remain in full status and the verified record.",
            DISPATCH_LIMIT,
        ],
    }
