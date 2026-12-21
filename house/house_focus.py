"""One read for a house-focus pick: house projects, tasks, shelf and covered state.

This projection combines project and shelf details with the resident's queue,
queued tasks and the open help inbox at one journal head and observation time.
It never mutates state, claims work or advances a cursor.
"""
from __future__ import annotations

import json
import shlex
import time
from typing import TYPE_CHECKING

from . import covered_research, shelf as shelf_model
from .already_done import label
from .helper_inbox import help_page
from .morning_round import covered_measures
from .personal_queue import personal_queue
from .small_status import small_status
from .work_status import task_page

if TYPE_CHECKING:
    from .record import Record

MAX_OPEN_TASKS = 5
MAX_FINISHED_TASKS = 3
MAX_QUEUE_ROWS = 5
# Slim caps (status --house-focus --slim): shorten display text only.
SLIM_FINISHED_TASKS = 1
SLIM_TITLE_MAX = 40
SLIM_MILESTONE_MAX = 64
SLIM_SCOPE_MAX = 60
SLIM_RESULT_MAX = 110
SLIM_COVERED_MILESTONE_MAX = 96
SLIM_INBOX_REASON_MAX = 60
SLIM_CATEGORY_REASON_MAX = 60
QUEUE_ITEM_FIELDS = {
    "kind", "id", "status", "task", "review_run", "owned", "targeted", "reason", "generation", "until",
    "expired", "ready", "project", "prerequisite_run", "prerequisite_source",
    "opened_sequence", "votes_recorded", "slot", "brief_sequence", "keeps", "kinds", "scale",
}


def _follow_up(mode: str, resident: str, page: dict) -> str:
    command = ["status", mode, "--as", resident]
    if page["has_more"]:
        command += ["--offset", str(page["next_offset"])]
    return shlex.join(command)


def _label(text: object, limit: int = 180) -> str:
    clean = " ".join(str(text).split()) if text is not None else ""
    return clean if len(clean) <= limit else clean[:limit - 1] + "…"


def _project_tasks(state: dict, project_id: str, *, slim: bool = False) -> dict:
    tasks = state.get("tasks", {})
    opened: list[dict] = []
    finished: list[dict] = []
    for task_id, task in tasks.items():
        if not isinstance(task, dict) or task.get("project") != project_id:
            continue
        base = {"task": task_id, "title": _label(task.get("title"))}
        kind = task.get("status")
        if kind in ("open", "claimed"):
            row = base | {
                "status": kind,
                "generation": task.get("generation"),
                "owner": task.get("owner"),
                "ready": bool(task.get("ready")),
            }
            if task.get("description"):
                row["scope"] = _label(task["description"], SLIM_SCOPE_MAX if slim else 240)
            opened.append(row)
        elif kind == "done":
            seq = task.get("finished_at")
            row = base | {"finish_sequence": seq}
            if task.get("result"):
                row["result"] = _label(task["result"], SLIM_RESULT_MAX if slim else 240)
            if type(seq) is int and seq >= 1 and not slim:
                row["read"] = {"after": seq - 1, "limit": 1}
            finished.append(row)
    finished.sort(key=lambda row: row.get("finish_sequence") or 0, reverse=True)
    opened.sort(key=lambda row: (row["status"] != "claimed", row["task"]))
    finished_max = SLIM_FINISHED_TASKS if slim else MAX_FINISHED_TASKS
    return {
        "open": opened[:MAX_OPEN_TASKS],
        "finished": finished[:finished_max],
        "omitted": {
            "open": max(0, len(opened) - MAX_OPEN_TASKS),
            "finished": max(0, len(finished) - finished_max),
        },
    }


def _task_summary(state: dict, head: str, resident: str, at: float, *, slim: bool = False) -> dict:
    reply = task_page(state, head, limit=MAX_QUEUE_ROWS, offset=0)
    fields = ("status", "generation", "owner", "ready", "project")
    items = []
    for name, task in reply["tasks"].items():
        items.append({
            "task": name,
            "title": _label(task.get("title"), SLIM_TITLE_MAX if slim else 72),
            **{key: task[key] for key in fields if key in task},
            # The dedicated pager samples its own clock; use this view's time.
            "available": task["status"] == "open" or task["until"] <= at,
        })
    summary = {
        "items": items,
        "page": reply["page"],
        "omitted": reply["omitted"],
    }
    if not slim:
        summary["next"] = _follow_up("--tasks", resident, reply["page"])
    return summary


def house_focus(state: dict, head: str, resident: str, *, at: float | None = None,
                record: Record | None = None, slim: bool = False, counts: bool = False,
                wake_summary: bool = False) -> dict:
    """Combine house-focus reads at one verified state and observation time."""
    if resident not in state["residents"]:
        raise ValueError("status --house-focus needs a known resident")
    at = time.time() if at is None else at
    if counts or wake_summary:
        summary = small_status(state, head, resident, at=at, counts=True, counts_details=counts)
        if counts:
            return summary
    else:
        small_sections = small_status(state, head, resident, at=at)["sections"]
    queue = personal_queue(state, head, resident, limit=MAX_QUEUE_ROWS, at=at, record=record)
    inbox = help_page(state, head, limit=MAX_QUEUE_ROWS, offset=0, at=at)

    if wake_summary:
        summary["journal_head"] = head
        summary["queue"] = {
            kind: {"available": info["available"], "total": info["total"]}
            for kind, info in queue["categories"].items()
        }
        summary["help_inbox"] = inbox["items"]
        summary["help_inbox_total"] = inbox["page"]["total"]
        continuation = shlex.join(["status", "--help-inbox", "--as", resident, "--offset"])
        while True:
            shown = len(summary["help_inbox"])
            if shown < summary["help_inbox_total"]:
                summary["help_inbox_next"] = f"{continuation} {shown}"
            if len(json.dumps(summary, indent=2).encode("utf-8")) + 1 <= 8192:
                return summary
            if not shown:
                raise ValueError("wake summary metadata exceeds its byte budget")
            summary["help_inbox"].pop()

    shelf = state.get("shelf", shelf_model.empty())
    ideas = shelf.get("ideas", {})
    projects_map = shelf.get("projects", {})

    try:
        procedure = shelf_model.research_procedure(state, at)
    except (KeyError, TypeError, ValueError, AttributeError):
        procedure = {
            "availability": None, "start_blocker": None,
            "generation": shelf.get("generation", 0), "lease": None,
            "choices": [],
        }
    delay = covered_research.delay_status(state, at)
    covered_projects = covered_research.covered_work_projects(state, at)
    if slim:
        # projects rows already carry titles and milestones; keep the covered set.
        covered_projects = [row["covered_by"] for row in covered_projects]
    measures = covered_measures(state, at)
    needs: dict[str, str] = {}
    for key, need in sorted(shelf.get("needs", {}).items()):
        if isinstance(need, dict) and need.get("status") == "open":
            needs.setdefault(need.get("for"), key)

    house_rows: list[dict] = []
    for key in sorted(shelf_model.active_projects(shelf)):
        project = projects_map[key]
        if not covered_research.is_house_project(shelf, project):
            continue
        idea_key = project.get("idea")
        idea = ideas.get(idea_key, {})
        row: dict = {
            "id": key,
            "idea": idea_key,
            "title": label(idea.get("title", idea_key), SLIM_TITLE_MAX if slim else 72),
            "milestone": label(project.get("milestone", ""), SLIM_MILESTONE_MAX if slim else 96),
            "stage": project.get("stage", 0) + 1,
            "stages": len(project.get("milestones", ())) or 1,
            "tasks": _project_tasks(state, key, slim=slim),
            **({} if slim else {"next": f"status --idea {idea_key} --slim --as {resident}"}),
        }
        if key in needs:
            row["waiting_on_need"] = needs[key]
        house_rows.append(row)

    house_choice = next(
        (c for c in procedure.get("choices", []) if c.get("scale") == "house"), None
    )
    by_standing = {
        which: sum(1 for item in ideas.values() if isinstance(item, dict) and item.get("status") == which)
        for which in ("shelved", "graveyard", "project")
    }
    small_rows = {name: section["rows"] for name, section in small_sections.items()}
    if slim:
        # Follow-up hints are not pick decisions; the dedicated pagers still show them.
        def _slim_row(row: dict) -> dict:
            slim_row = {key: value for key, value in row.items() if key != "next"}
            for text_key in ("work", "title", "reason"):
                if text_key in slim_row:
                    slim_row[text_key] = _label(slim_row[text_key], SLIM_TITLE_MAX)
            return slim_row
        small_rows = {name: [_slim_row(row) for row in rows] for name, rows in small_rows.items()}
    if slim:
        categories = {
            name: ({**category, "reason": _label(category["reason"], SLIM_CATEGORY_REASON_MAX)}
                   if "reason" in category else category)
            for name, category in queue["categories"].items()
        }
    else:
        categories = queue["categories"]
    if slim:
        inbox_items = [
            {**{key: value for key, value in item.items() if key != "at"},
             "reason": _label(item["reason"], SLIM_INBOX_REASON_MAX)}
            for item in inbox["items"]
        ]
    else:
        inbox_items = inbox["items"]
    return {
        "house_id": state["house_id"],
        "name": state["name"],
        "source": {"journal_head": head, "sequence": state["sequence"], "as_of": at},
        "resident": resident,
        "projects": house_rows,
        "shelf": {
            "availability": procedure.get("availability"),
            "start_blocker": procedure.get("start_blocker"),
            "generation": procedure.get("generation", shelf.get("generation", 0)),
            "lease": procedure.get("lease"),
            "shelved": by_standing.get("shelved", 0),
            "by_standing": by_standing,
            "house_bench": (
                {
                    "bench": house_choice.get("bench"),
                    "now": list(house_choice.get("now", [])),
                    "blocker": house_choice.get("blocker"),
                    "open": house_choice.get("open"),
                }
                if house_choice is not None
                else None
            ),
            "covered_work_delay": delay,
            "covered_work_projects": covered_projects,
            "covered_measures": measures,
        },
        "ready": small_rows["ready"],
        "ready_remaining": small_sections["ready"]["remaining"],
        "checks": small_rows["checks"],
        "checks_remaining": small_sections["checks"]["remaining"],
        "help": small_rows["help"],
        "help_remaining": small_sections["help"]["remaining"],
        "choices": small_rows["choices"],
        "choices_remaining": small_sections["choices"]["remaining"],
        "tasks": _task_summary(state, head, resident, at, slim=slim),
        "queue": {
            "categories": categories,
            "page": queue["page"],
            "items": [{key: value for key, value in item.items() if key in QUEUE_ITEM_FIELDS}
                      for item in queue["items"]],
            **({} if slim else {"next": _follow_up("--queue", resident, queue["page"])}),
        },
        "help_inbox": {
            "items": inbox_items,
            "page": inbox["page"],
            **({} if slim else {"next": _follow_up("--help-inbox", resident, inbox["page"])}),
        },
        "limitations": ([
            "Read-only snapshot.",
            "Inspect a task before claiming. Finished rows record the resident result.",
        ] if slim else [
            "Read-only snapshot. If the head changes, restart paging.",
            "Inspect a task before claiming its shown generation. Finished rows record the resident result.",
        ]),
    }
