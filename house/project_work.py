"""Explicit project associations and finite scheduling hints; never task ownership."""
from __future__ import annotations

from . import shelf
from .model import require, string

SCOPE = "project-work-routing-20261114"
ADMISSION_SECONDS = 900
PLANNING_RETRY_HOURS = (3, 6, 12, 24)


def enabled(state: dict) -> bool:
    return "wake_policy" not in state or SCOPE in state.get("maintenance", {}).get("migrations", {})


def active_project(state: dict, project: str, at: float) -> dict | None:
    item = state.get("shelf", {}).get("projects", {}).get(project)
    # The shelf materializes automatic drops at the next event. Do not schedule
    # already overdue work in the interval before that transition is recorded.
    if item and item["status"] == "active" and at < shelf.project_expiry(state, item):
        return item
    return None


def planning_route(state: dict, project: str, at: float, *, check_schedule: bool = True) -> tuple[str, str] | None:
    """A taskless project's owner can plan on their existing supervised route."""
    from . import providers, staffing
    from .life import latest_run, lived, model_available, provider_available, return_eligible
    if not providers.review_loop_changed(state):
        return None
    item = active_project(state, project, at)
    if item is None or any(task.get("project") == project and task["status"] != "withdrawn"
                           for task in state["tasks"].values()):
        return None
    owner = item.get("owner")
    if owner not in state["residents"]:
        return None
    if check_schedule:
        completed = 0
        last_end = 0
        for run in state["life"]["runs"].values():
            if run.get("planning_project") != project:
                continue
            if run["status"] == "active":
                return None
            completed += 1
            last_end = max(last_end, run["ended_at"])
        if completed:
            hours = PLANNING_RETRY_HOURS[min(completed, len(PLANNING_RETRY_HOURS)) - 1]
            if at < last_end + hours * 3600:
                return None
    previous = latest_run(state, owner)
    if previous is None or staffing.helper(previous):
        return None
    agent = previous["agent"]
    model = lived(state, agent, previous["model"])
    if (not return_eligible(state, owner, agent, model, at) or not provider_available(state, agent, at)
            or not model_available(state, agent, model, at) or (agent == "codex" and not staffing.codex_room(state))):
        return None
    return agent, model


def review_turn_exhausted(state: dict) -> bool:
    from . import providers
    if not providers.review_loop_changed(state):
        return False
    migration = state["maintenance"]["migrations"][providers.REVIEW_LOOP]
    reviews = 0
    # The reducer inserts runs in admission order. Unrelated work doesn't reset the count.
    for run in reversed(state["life"]["runs"].values()):
        if run["started_sequence"] <= migration["sequence"] or "building_project" in run:
            break
        if run["mode"] == "review":
            reviews += 1
            if reviews == 2:
                return True
    return False


def association(state: dict, data: dict, at: float) -> str:
    require(enabled(state), "project work runtime not enabled")
    project = string(data, "project", 100)
    require(active_project(state, project, at) is not None, "unknown or inactive project")
    return project


def reserved(run: dict, at: float, task: dict) -> bool:
    return (run["status"] == "active" and "task" in run
            and run.get("task_generation") == task.get("generation")
            and at < run["started_at"] + ADMISSION_SECONDS)


def available(state: dict, task_id: str, at: float, *, help_id: str | None = None) -> bool:
    task = state["tasks"].get(task_id, {})
    runs = state.get("life", {}).get("runs", {})
    active = {key: run for key, run in runs.items() if run["status"] == "active"}
    if (task.get("ready") is not True or task.get("status") in {"done", "withdrawn"} or task.get("until", 0) > at
            or any(run["resident"] == task.get("owner") for run in active.values())
            or any(run.get("task") == task_id and reserved(run, at, task) for run in active.values())):
        return False
    if "project" in task and active_project(state, task["project"], at) is None:
        return False
    return not any(key != help_id and request.get("task") == task_id
                   and ((request["status"] == "pending" and help_id is None) or
                        (request["status"] == "assigned" and request.get("run") in active))
                   for key, request in state.get("life", {}).get("requests", {}).items())


def help_available(state: dict, request: dict, at: float, *, help_id: str) -> bool:
    """A project-bound help task cannot become an ordinary dispatch fallback."""
    task = state["tasks"].get(request.get("task"), {})
    if task.get("status") == "withdrawn" and "review_run" not in request:
        return False
    if not enabled(state) or "project" not in task:
        return True
    if "review_run" in request:
        # Reviewing a completed deliverable is separate from claiming its task.
        return active_project(state, task["project"], at) is not None
    return available(state, request["task"], at, help_id=help_id)


def help_projects(state: dict, request: dict, at: float, *, help_id: str) -> set[str]:
    """Follow typed task/run receipts only; prose and source paths are not links."""
    tasks = state["tasks"]
    linked = set()
    task_id = request.get("task")
    if task_id in tasks and available(state, task_id, at, help_id=help_id):
        linked.add(task_id)
    if "review_run" in request:
        run = state.get("life", {}).get("runs", {}).get(request["review_run"], {})
        if run.get("status") == "completed":
            if run.get("task") in tasks:
                linked.add(run["task"])
            # Older runs have no admission binding. An immutable task finish
            # within that exact resident's run is also an explicit source link.
            linked.update(key for key, task in tasks.items()
                          if task.get("status") == "done" and task.get("owner") == run["resident"]
                          and run["started_sequence"] < task.get("finished_at", 0) < run["ended_sequence"])
    return {tasks[key]["project"] for key in linked
            if "project" in tasks[key] and tasks[key].get("status") != "withdrawn"
            and active_project(state, tasks[key]["project"], at) is not None}


def first(state: dict, at: float, ready: list[str], pending: list[str], *, planning=()) -> dict | None:
    """Least-staffed project first, then deadline, project ID and task/request ID.

    Counting the runs already pointed at each project spreads builders across
    the active projects instead of sending every one to the same project.
    """
    if not enabled(state):
        return None
    busy: dict[str, int] = {}
    for run in state.get("life", {}).get("runs", {}).values():
        task = state["tasks"].get(run.get("task"), {})
        staffed = None
        if run["status"] == "active" and task.get("status") != "withdrawn":
            staffed = task.get("project", run.get("planning_project"))
        if staffed:
            busy[staffed] = busy.get(staffed, 0) + 1
    choices = []
    for task_id in ready:
        task = state["tasks"][task_id]
        project = task.get("project")
        if project and available(state, task_id, at):
            item = active_project(state, project, at)
            if item:
                choices.append(((busy.get(project, 0), item["deadline"], project, task_id, ""),
                                {"task": task_id, "task_generation": task["generation"]}))
    for key in pending:
        request = state["life"]["requests"][key]
        for project in help_projects(state, request, at, help_id=key):
            item = active_project(state, project, at)
            choices.append(((busy.get(project, 0), item["deadline"], project, request.get("task", ""), key),
                            {"help_request": key}))
    for project in planning:
        item = state["shelf"]["projects"][project]
        choices.append(((busy.get(project, 0), item["deadline"], project, "", ""), {"planning_project": project}))
    return min(choices, key=lambda pair: pair[0])[1] if choices else None


def validate_admission(state: dict, data: dict, at: float) -> None:
    require(enabled(state), "project work runtime not enabled")
    task_id = string(data, "task", 100)
    task = state["tasks"].get(task_id, {})
    require(type(data.get("task_generation")) is int
            and data["task_generation"] == task.get("generation"), "project task generation changed")
    require("project" in task and available(state, task_id, at), "project task demand changed")
    require(data.get("backlog") is True and not {"help_request", "explore_generation"} & data.keys(),
            "invalid project task admission")
