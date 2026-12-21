"""Current work from one verified journal state, with a fixed reply budget."""
from __future__ import annotations

import json
import shlex
import time

from . import ballot_work, shelf as shelf_model
from .already_done import label
from .personal_queue import _brief_items, _help_items


MAX_BYTES = 4096
SECTIONS = ("choices", "projects", "ready", "checks", "help", "gates")


def _choices(state: dict, shelf: dict, resident: str) -> list[dict]:
    rows = []
    ideas = shelf.get("ideas", {})
    for key, choice in shelf.get("choices", {}).items():
        if choice["status"] != "open":
            continue
        candidates = choice["candidates"]
        votes = choice["votes"]
        can_vote = resident not in votes and shelf_model.choice_allowed(state, choice.get("slot"))
        row = {
            "id": key, "candidates": candidates[:2], "other_candidates": max(0, len(candidates) - 2),
            "votes": sum(vote["counted"] for vote in votes.values()), "votes_needed": 3,
            "can_vote": can_vote,
            "next": shlex.join(["read", "--full", str(choice["opened_sequence"]), "--as", resident]),
        }
        if can_vote and any(ideas[idea]["author"] == resident for idea in candidates):
            counted_options = "another candidate"
            if choice.get("selection_version", 1) >= 2:
                counted_options += " or 'none of these'"
            row["vote_hint"] = (
                f"A vote for {counted_options} counts toward the three. "
                "A vote for your own idea is recorded without adding to the count."
            )
        rows.append(row)
    return sorted(rows, key=lambda row: (not row["can_vote"], row["id"]))


def _project_task_progress(tasks: list[tuple[str, dict]]) -> dict:
    open_tasks = []
    claimed = []
    finished = []
    for task_id, task in tasks:
        if task["status"] == "open":
            open_tasks.append((task_id, task))
        elif task["status"] == "claimed":
            claimed.append((task_id, task))
        elif task["status"] == "done":
            finished.append((task["finished_at"], task_id))

    unfinished = sorted(claimed) + sorted(open_tasks, key=lambda item: (not item[1].get("ready"), item[0]))
    progress = {
        "open": len(open_tasks), "claimed": len(claimed), "finished": len(finished),
        "unfinished": [{"task": task_id, "status": task["status"], "ready": bool(task.get("ready"))}
                       for task_id, task in unfinished[:2]],
    }
    if finished:
        sequence, task_id = max(finished)
        progress["latest_finish"] = {"task": task_id, "sequence": sequence}
    return progress


def _projects(shelf: dict, resident: str, *, tasks: dict | None = None) -> list[dict]:
    needs = {}
    for key, need in sorted(shelf.get("needs", {}).items()):
        if need["status"] == "open":
            needs.setdefault(need["for"], key)
    projects = sorted(shelf_model.active_projects(shelf))
    project_tasks = {key: [] for key in projects}
    if tasks is not None:
        for task_id, task in tasks.items():
            project = task.get("project")
            if project in project_tasks:
                project_tasks[project].append((task_id, task))
    rows = []
    for key in projects:
        project = shelf["projects"][key]
        idea = project["idea"]
        title = shelf.get("ideas", {}).get(idea, {}).get("title", idea)
        row = {
            "id": key, "title": label(title, 72), "milestone": label(project["milestone"], 96),
            "stage": project.get("stage", 0) + 1, "stages": len(project.get("milestones", ())) or 1,
            "next": shlex.join(["status", "--idea", idea, "--slim", "--as", resident]),
        }
        if key in needs:
            row["waiting_on_need"] = needs[key]
        if tasks is not None:
            row["task_progress"] = _project_task_progress(project_tasks[key])
        rows.append(row)
    return rows


def _ready(state: dict, shelf: dict, resident: str, at: float) -> list[dict]:
    active = set(shelf_model.active_projects(shelf))
    eligible = ((key, task) for key, task in state["tasks"].items()
                if task.get("ready") and (task["status"] == "open"
                                          or task["status"] == "claimed" and task["until"] <= at)
                and ("project" not in task or task["project"] in active)
                and ballot_work.eligible(state, task, resident))
    rows = []
    for key, task in sorted(eligible, key=lambda item: (item[1].get("project") not in active, item[0])):
        generation = task["generation"]
        rows.append({
            "id": key, "work": label(task.get("plain") or task["title"], 72),
            "generation": generation, "owner": task["owner"],
            "next": shlex.join(["status", "--task", key, "--as", resident]),
        })
    return rows


def _checks(state: dict, resident: str) -> list[dict]:
    items, _ = _brief_items(state, resident, state["residents"][resident])
    return [{"id": item["id"], "title": label(item["title"], 72), "keeps": item["keeps"],
             "next": shlex.join(["status", "--idea", item["id"], "--raw", "--as", resident])}
            for item in items]


def _help(state: dict, resident: str, at: float | None = None) -> list[dict]:
    items, _ = _help_items(state, resident, at=at)
    rows = []
    for item in items:
        if "task" in item:
            follow = ["status", "--task", item["task"], "--as", resident]
        else:
            follow = ["status", "--queue", "--as", resident]
        rows.append({"id": item["id"], "status": item["status"], "reason": label(item["reason"], 72),
                     "next": shlex.join(follow)})
    return rows


def _is_available(task: dict, at: float) -> bool:
    return bool(task.get("ready")) and (
        task.get("status") == "open"
        or (task.get("status") == "claimed" and task.get("until", 0) <= at)
    )


def _gates(state: dict, shelf: dict, resident: str, at: float) -> list[dict]:
    """One row per active project naming its next available window task.

    Intended candidate: among state tasks whose project equals the row
    project, those available (ready and open or expired with until <= at)
    and ballot-eligible for the resident, in the same ready-list
    precedence as _ready (active-project first, then task id). Only that
    project pool is considered, so unrelated work never becomes the
    pointer, and a live lease (until > at) is never available so it
    cannot hide an expired task. When no candidate exists the row
    reports no-window-task with null window_task/generation so callers do
    not mistake a live, finished or absent task for available work.
    """
    active = set(shelf_model.active_projects(shelf))
    rows = []
    for project_key in sorted(active):
        idea = shelf["projects"][project_key].get("idea", project_key)
        candidates = [
            (task_id, task)
            for task_id, task in state["tasks"].items()
            if task.get("project") == project_key
            and _is_available(task, at)
            and ballot_work.eligible(state, task, resident)
        ]
        candidates.sort(key=lambda item: (item[1].get("project") not in active, item[0]))
        if candidates:
            task_id, task = candidates[0]
            rows.append({
                "id": project_key, "status": "ready",
                "window_task": task_id, "generation": task.get("generation"),
                "sequence": state["sequence"], "at": at,
                "next": shlex.join(["status", "--task", task_id, "--as", resident]),
            })
        else:
            rows.append({
                "id": project_key, "status": "no-window-task",
                "window_task": None, "generation": None,
                "sequence": state["sequence"], "at": at,
                "next": shlex.join(["status", "--idea", idea, "--slim", "--as", resident]),
            })
    return rows


def small_status(state: dict, head: str, resident: str, *, section: str = "all",
                 offset: int | None = None, at: float | None = None,
                 counts: bool = False, counts_details: bool = True) -> dict:
    if resident not in state["residents"]:
        raise ValueError("status --now needs a known resident")
    if section != "all" and section not in SECTIONS:
        raise ValueError(f"status --now section must be one of {', '.join(SECTIONS)}")
    if offset is not None and (section == "all" or offset < 0):
        raise ValueError("status --now --offset needs a single section and a nonnegative offset")
    if counts and offset is not None:
        raise ValueError("status --now --counts takes no --offset")
    at = time.time() if at is None else at
    shelf = state.get("shelf", shelf_model.empty())
    readers = {
        "choices": lambda: _choices(state, shelf, resident),
        "projects": lambda: _projects(shelf, resident, tasks=state["tasks"] if section == "projects" else None),
        "ready": lambda: _ready(state, shelf, resident, at),
        "checks": lambda: _checks(state, resident),
        "help": lambda: _help(state, resident, at),
        "gates": lambda: _gates(state, shelf, resident, at),
    }
    names = SECTIONS if section == "all" else (section,)
    if counts:
        wanted = ("ready", "checks", "choices", "help") if section == "all" else names
        items = {name: readers[name]() for name in wanted}
        result = {"as_of": at, "sequence": state["sequence"],
                  "counts": {name: len(rows) for name, rows in items.items()}}
        if section != "all" or not counts_details:
            return result
        gates = readers["gates"]()
        ready = items["ready"]
        result.update(claimable=bool(ready), ready_ids=[], gates=[],
                      omitted={"ready_ids": len(ready), "gates": len(gates)})
        summaries = (
            ("gates", ({key: row[key] for key in ("id", "status", "window_task", "generation")}
                       for row in gates)),
            ("ready_ids", (row["id"] for row in ready)),
        )
        for name, entries in summaries:
            for entry in entries:
                result[name].append(entry)
                result["omitted"][name] -= 1
                if len(json.dumps(result, indent=2).encode("utf-8")) + 1 > MAX_BYTES:
                    result[name].pop()
                    result["omitted"][name] += 1
                    break
        return result
    start = offset or 0
    pending = {name: readers[name]()[start:] for name in names}
    pages = {name: {"rows": [], "remaining": len(pending[name])} for name in names}
    result = {
        "journal_head": head, "sequence": state["sequence"],
        "cursor": state["residents"][resident].get("cursor", 0), "as_of": at,
        "offset": start, "sections": pages,
        "follow_up": "Prefix commands with your house client. For more rows use status --now SECTION "
                     "--offset OFFSET --as ID. Add this offset to the number of rows shown and restart "
                     "at zero if the head changes. Inspect a task before claiming its shown generation. "
                     "Reading changes no cursor or claim.",
    }
    # Give every section one turn before trying additional rows. A section
    # whose next row does not fit keeps it at the start of its next page.
    while pending:
        for name in tuple(pending):
            page = pages[name]
            index = len(page["rows"])
            if index == len(pending[name]):
                del pending[name]
                continue
            row = pending[name][index]
            page["rows"].append(row)
            page["remaining"] -= 1
            if len(json.dumps(result, indent=2).encode("utf-8")) + 1 > MAX_BYTES:
                if section == "ready" and index == 0:
                    # The status --task command can repeat a historically valid long task ID.
                    page["rows"][0] = {key: row[key] for key in ("id", "generation", "owner")}
                    if len(json.dumps(result, indent=2).encode("utf-8")) + 1 <= MAX_BYTES:
                        continue
                if section == "projects" and index == 0:
                    # Exact task IDs can be long. Retain counts and the finish receipt
                    # so a wide row still advances the continuation.
                    progress = row["task_progress"]
                    compact = {key: progress[key] for key in ("open", "claimed", "finished")}
                    if "latest_finish" in progress:
                        compact["latest_finish"] = {"sequence": progress["latest_finish"]["sequence"]}
                    page["rows"][0] = row | {"task_progress": compact}
                    if len(json.dumps(result, indent=2).encode("utf-8")) + 1 <= MAX_BYTES:
                        continue
                page["rows"].pop()
                page["remaining"] += 1
                del pending[name]
    return result
