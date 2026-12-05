"""Explicit project associations and finite scheduling hints; never task ownership."""
from __future__ import annotations

import json
import re

from . import shelf
from .model import require, string

SCOPE = "project-work-routing-20261114"
ADMISSION_SECONDS = 900
PLANNING_RETRY_HOURS = (3, 6, 12, 24)
STALL_HOURS = 48
DROP_VOTE_HOURS = STALL_HOURS + 24
INTEGRATION_NOTICE = "house-integration-v1 "


def _integrated_run(event: dict, runs: dict, sequence: int) -> str | None:
    """Recognize the journal notice emitted for a successful terminal receipt."""
    if event["op"] != "say" or not event["data"]["text"].startswith(INTEGRATION_NOTICE):
        return None
    try:
        receipt = json.loads(event["data"]["text"][len(INTEGRATION_NOTICE):])
    except (ValueError, RecursionError):
        return None
    if not isinstance(receipt, dict) or receipt.get("status") != "integrated":
        return None
    run_id = receipt.get("run")
    if not isinstance(run_id, str):
        return None
    run = runs.get(run_id)
    if (not run or run["status"] != "completed" or run.get("ended_sequence", sequence) >= sequence
            or event["actor"] == run["resident"] or event["actor"] != receipt.get("actor")):
        return None
    if type(receipt.get("test_exit")) is not int or receipt["test_exit"] != 0:
        return None
    if not all(isinstance(receipt.get(key), str) and re.fullmatch(r"[0-9a-f]{40}", receipt[key])
               for key in ("base", "contribution")):
        return None
    # Ordinary integration appends a generated ID. Recovery uses a stable ID.
    # A scheduled resident quoting a receipt uses a run-prefixed mailbox ID.
    request = event["id"]
    if (request != "integrated-for-review-install:" + run_id and not
            re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", request)):
        return None
    return run_id


def _assigned_task(run: dict, requests: dict) -> str | None:
    task = run.get("task")
    if task is None and run["mode"] == "work":
        return requests.get(run.get("help_request"), {}).get("task")
    return task


def _has_work_artifact(task: dict) -> bool:
    return any(not path.startswith(("evidence/", "research/", "docs/")) for path in task["artifacts"])


def _mark_progress(state: dict, key: str | None, at: float) -> None:
    project = state.get("shelf", {}).get("projects", {}).get(key)
    if project and project["status"] == "active" and at > project["last_progress_at"]:
        project["last_progress_at"] = at
        project.pop("drop_votes", None)


def _integration_progress(state: dict, event: dict, sequence: int) -> None:
    life = state.get("life", {})
    runs = life.get("runs", {})
    run = _integrated_run(event, runs, sequence)
    if run is None:
        return
    tasks = state["tasks"]
    assigned = _assigned_task(runs[run], life.get("requests", {}))
    _mark_progress(state, tasks.get(assigned, {}).get("project"), event["at"])
    for key in state["project_run_tasks"].get(run, {}):
        _mark_progress(state, tasks[key].get("project"), event["at"])


def seed_progress(state: dict, events) -> None:
    """Recover the clocks and run task links once, from the verified migration prefix."""
    through = state["sequence"]
    require(len(events) >= through, "council-stalls migration requires the verified journal prefix")
    for project in state.get("shelf", {}).get("projects", {}).values():
        if project["status"] == "active":
            project["last_progress_at"] = events[project["started_sequence"] - 1]["at"]
    for task in state["tasks"].values():
        if "project" in task and task["status"] == "done" and _has_work_artifact(task):
            _mark_progress(state, task["project"], events[task["finished_at"] - 1]["at"])

    run_tasks = state["project_run_tasks"] = {}
    runs = state.get("life", {}).get("runs", {})
    if not runs:
        return
    active = {}
    for sequence, event in enumerate(events[:through], 1):
        op, data, actor = event["op"], event["data"], event["actor"]
        if op == "life" and data["kind"] == "run-start":
            active[data["resident"]] = data["run"]
        elif op == "life" and data["kind"] == "run-finish":
            active.pop(runs[data["run"]]["resident"], None)
        elif op in {"claim", "finish"} and actor in active:
            run_tasks.setdefault(active[actor], {})[data["task"]] = True
        elif op == "say":
            _integration_progress(state, event, sequence)


def track_progress(state: dict, event: dict, sequence: int) -> None:
    """Keep project progress in state so vote validation needs only the current clock."""
    op, data, at = event["op"], event["data"], event["at"]
    if op == "shelf" and data["kind"] == "choice-vote" and "trial" not in data:
        project = state["shelf"]["projects"].get(data["choice"])
        if project and project["status"] == "active" and project["started_sequence"] == sequence:
            project["last_progress_at"] = at
    elif op in {"claim", "finish"}:
        key = data["task"]
        for run_id, run in state.get("life", {}).get("runs", {}).items():
            if run["status"] == "active" and run["resident"] == event["actor"]:
                state["project_run_tasks"].setdefault(run_id, {})[key] = True
                break
        task = state["tasks"][key]
        if op == "finish" and "project" in task and _has_work_artifact(task):
            _mark_progress(state, task["project"], at)
    elif op == "say":
        _integration_progress(state, event, sequence)


def stalled_for(project: dict, at: float, hours: int) -> bool:
    progress = project.get("last_progress_at")
    return project["status"] == "active" and progress is not None and at - progress >= hours * 3600


def drop_vote_projects(state: dict, at: float, resident: str) -> list[str]:
    from . import providers, shelf_gate
    if not providers.council_stalls_changed(state) or not shelf_gate.enabled(state) or not shelf_gate.policy(state):
        return []
    eligible = []
    for key, project in state.get("shelf", {}).get("projects", {}).items():
        if resident == project["owner"] or resident in project.get("drop_votes", {}):
            continue
        if not stalled_for(project, at, DROP_VOTE_HOURS) or active_project(state, key, at) is None:
            continue
        due = shelf.project_due(state, project)
        if due is None or at < due:
            eligible.append(key)
    return eligible


def stalled_projects(state: dict, events: list[dict], at: float, *, owner: str | None = None) -> dict:
    """Find stalled projects from verified journal state and its ordered events."""
    from . import providers
    store = state.get("shelf", {})
    if providers.council_stalls_changed(state):
        return {key: {"owner": project["owner"], "title": store["ideas"][project["idea"]]["title"],
                      "last_progress_at": project["last_progress_at"],
                      "hours": int((at - project["last_progress_at"]) // 3600)}
                for key, project in store.get("projects", {}).items()
                if (owner is None or owner == project["owner"]) and stalled_for(project, at, STALL_HOURS)}
    if not providers.efficiency_changed(state):
        return {}
    cutoff = at - STALL_HOURS * 3600
    projects = {key: project for key, project in store.get("projects", {}).items()
                if project["status"] == "active" and (owner is None or owner == project["owner"])
                and events[project["started_sequence"] - 1]["at"] <= cutoff}
    if not projects:
        return {}
    progress = {key: events[project["started_sequence"] - 1]["at"] for key, project in projects.items()}
    task_projects = {}
    for task_id, task in state["tasks"].items():
        project = task.get("project")
        if project not in projects:
            continue
        task_projects[task_id] = project
        if task["status"] == "done" and _has_work_artifact(task):
            progress[project] = max(progress[project], events[task["finished_at"] - 1]["at"])

    # Private receipts can be pruned. Their journal notices are durable, and
    # only a newer integration can beat the start/finish times already found.
    pending = {key for key in task_projects.values() if progress[key] <= cutoff}
    if pending:
        earliest = min(progress[key] for key in pending)
        life = state.get("life", {})
        runs = life.get("runs", {})
        requests = life.get("requests", {})
        for index in range(len(events) - 1, -1, -1):
            event = events[index]
            if not pending or event["at"] <= earliest:
                break
            run_id = _integrated_run(event, runs, index + 1)
            if run_id is None:
                continue
            run = runs[run_id]
            task = _assigned_task(run, requests)
            linked = {task_projects.get(task)} & pending
            # Unassigned runs can pick up project work. Use actual claims or
            # finishes by the contributor within that run, including old runs
            # with no task recorded at admission.
            if linked != pending:
                for work in events[run["started_sequence"]:run["ended_sequence"] - 1]:
                    if work["op"] in {"claim", "finish"} and work["actor"] == run["resident"]:
                        project = task_projects.get(work["data"]["task"])
                        if project in pending:
                            linked.add(project)
            for project in linked:
                progress[project] = max(progress[project], event["at"])
            pending.difference_update(linked)

    return {key: {"owner": project["owner"], "title": store["ideas"][project["idea"]]["title"],
                  "last_progress_at": progress[key], "hours": int((at - progress[key]) // 3600)}
            for key, project in projects.items() if progress[key] <= cutoff}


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
