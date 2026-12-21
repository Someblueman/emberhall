"""Explicit project associations and finite scheduling hints; never task ownership."""
from __future__ import annotations

import json
import re
from bisect import bisect_left, bisect_right
from operator import itemgetter

from . import shelf
from .model import require, string

SCOPE = "project-work-routing-20261114"
STAGED_MILESTONES = "upgrade-20261218-staged-milestones"
REASONED_WAKES = "upgrade-20261219-reasoned-wakes"
INSTALL_WAIT = "upgrade-20261219-install-wait"
DELIVERY_WAIT_SECONDS = 6 * 3600
WHOLE_PIECES = "upgrade-20261219-whole-pieces"
OPEN_PIECE_RETRY_SECONDS = 2 * 3600
ADMISSION_SECONDS = 900
PLANNING_RETRY_HOURS = (3, 6, 12, 24)
STALL_HOURS = 48
DROP_VOTE_HOURS = STALL_HOURS + 24
INTEGRATION_NOTICE = "house-integration-v1 "
SPINNING_FINISHES = 4
SOURCE_CHANGE = "changes_outside_evidence"


def staged_milestones(state: dict) -> bool:
    return STAGED_MILESTONES in state.get("maintenance", {}).get("migrations", {})


def reasoned_wakes(state: dict) -> bool:
    return REASONED_WAKES in state.get("maintenance", {}).get("migrations", {})


def install_wait(state: dict) -> bool:
    return INSTALL_WAIT in state.get("maintenance", {}).get("migrations", {})


def whole_pieces(state: dict) -> bool:
    return WHOLE_PIECES in state.get("maintenance", {}).get("migrations", {})


def building_task(task: dict) -> bool:
    return task.get("helper") in (None, "build") and {"ballot_choice", "review_run"}.isdisjoint(task)


def builder_run(state: dict, run: dict, *, focus: str | None = None) -> bool:
    """Whether this assignment can take ordinary project building work."""
    from . import staffing

    if (run.get("mode") == "review" or staffing.helper(run)
            or {"explore_generation", "candidate_wake", "review", "review_run", "ballot_open"} & run.keys()
            or run.get("wake_reason") in {"council", "choice-open", "choice-vote", "upkeep"}
            or focus in {"council", "checks", "research", "tend", "upkeep"}):
        return False
    request = state.get("life", {}).get("requests", {}).get(run.get("help_request"), {})
    return "review_run" not in request and building_task(state["tasks"].get(run.get("task", request.get("task")), {}))


def bound_backlog(state: dict) -> bool:
    return install_wait(state) and reasoned_wakes(state) and shelf.house_only(state) and shelf.house_work_matters(state)


def _owner_installed(queued: dict, install: dict) -> bool:
    manifest = install["protected_files"]
    return install["source_head"] == queued["commit"] or all(
        digest is not None and manifest.get(path) == digest for path, digest in queued["files"].items())


def install_runs(state: dict) -> dict[str, float]:
    maintenance = state.get("maintenance", {})
    queued = maintenance.get("review_install")
    if queued is None:
        return {}
    sequence = state["receipts"][queued["request"]]
    if any(item["sequence"] > sequence and _owner_installed(queued, item)
           for item in maintenance["migrations"].values()):
        return {}
    return state.get("project_install_runs", {queued["run"]: state["at"]})


def seed_install_wait(state: dict, events) -> None:
    """Recover contributions coalesced into a batch before this scope."""
    from .providers import INSTALL_AFTER_REVIEW

    if not install_runs(state):
        return
    maintenance = state["maintenance"]
    first = maintenance["migrations"][INSTALL_AFTER_REVIEW]["sequence"]
    for request, entry in maintenance.get("renovations", {}).items():
        if request.startswith("review-install:"):
            first = max(first, entry["sequence"])
    runs, installed = {}, []
    for event in reversed(list(events[first:state["sequence"]])):
        op, data = event["op"], event["data"]
        if op in {"renovation-install", "renovation-failed"} and data["proposal"].startswith("review-install:"):
            break
        if op == "owner-migrate":
            installed.append(data)
        elif op == "renovation-request":
            if data["status"] == "cleared":
                break
            if data["status"] == "queued":
                if any(_owner_installed(data, install) for install in installed):
                    break
                runs[data["run"]] = event["at"]
    if runs:
        state["project_install_runs"] = runs


def delivery_waits(state: dict) -> dict[str, float]:
    """Earliest outstanding review or install record for each linked project."""
    from .source_delivery import review_target

    tasks, life = state["tasks"], state.get("life", {})
    runs, requests = life.get("runs", {}), life.get("requests", {})
    integrated = state.get("project_integrated_runs", {})
    sources = install_runs(state).copy()

    def add_review(target, at):
        if target is not None and target not in integrated:
            sources[target] = min(at, sources.get(target, at))

    for request in requests.values():
        if request["status"] in {"pending", "assigned"}:
            add_review(review_target(request, tasks), request["at"])
    for run in runs.values():
        if run["status"] != "active":
            continue
        review = run.get("review")
        if review is None:
            add_review(review_target(run, tasks), run["started_at"])
        elif "expired_at" not in review and review.get("outcome") in (None, "approved"):
            add_review(review["target"], run["started_at"])
    if not sources:
        return {}
    finishes: dict[str, list[tuple[int, str]]] = {}
    for task in tasks.values():
        if task["status"] == "done" and task.get("project") and task.get("finished_at"):
            finishes.setdefault(task["owner"], []).append((task["finished_at"], task["project"]))
    finish_sequence = itemgetter(0)
    for finished in finishes.values():
        finished.sort(key=finish_sequence)
    projects = {}
    for source, at in sources.items():
        run = runs.get(source, {})
        if run.get("status") != "completed":
            continue
        linked = {_assigned_task(run, requests), *state.get("project_run_tasks", {}).get(source, {})}
        keys = {tasks[key]["project"] for key in linked if "project" in tasks.get(key, {})}
        # Unbound builders may have finished a piece without an admission task.
        finished = finishes.get(run["resident"], ())
        first = bisect_right(finished, run["started_sequence"], key=finish_sequence)
        stop = bisect_left(finished, run["ended_sequence"], key=finish_sequence)
        keys.update(project for _, project in finished[first:stop])
        for key in keys:
            projects[key] = min(at, projects.get(key, at))
    return projects


def delivery_wait_projects(state: dict, at: float | None = None) -> set[str]:
    if at is None:
        at = state["at"]
    waits = state.get("project_delivery_wait_since")
    if waits is None:
        waits = delivery_waits(state)
    return {key for key, since in waits.items() if at < since + DELIVERY_WAIT_SECONDS}


def delivery_change(event: dict) -> bool:
    op, data = event["op"], event["data"]
    return (op in {"renovation-request", "renovation-install", "renovation-failed", "owner-migrate",
                   "finish", "ready", "withdraw"}
            or (op == "life" and data.get("kind") in {"help", "review-claimed", "review-decided", "review-expired",
                                                     "help-resolved", "run-start", "run-finish"})
            or (op == "say" and isinstance(data.get("text"), str) and data["text"].startswith(INTEGRATION_NOTICE)))


def track_delivery_wait(state: dict, event: dict, waiting: dict, queued: dict, sequence: int) -> None:
    op, data = event["op"], event["data"]
    if op == "renovation-request" and data["status"] == "queued":
        # A newer target contains the combined runtime delta of the pending batch.
        state["project_install_runs"] = queued | {data["run"]: event["at"]}
    elif not install_runs(state):
        state.pop("project_install_runs", None)
    projects = state.get("shelf", {}).get("projects", {})
    attempts = state.get("open_piece_wakes", {})
    current = delivery_waits(state)
    state["project_delivery_wait_since"] = {key: waiting.get(key, event["at"]) for key in sorted(current)}
    for key in sorted(waiting.keys() - current.keys()):
        if key in projects:
            projects[key]["last_delivery_sequence"] = sequence
        attempts.pop(key, None)


def house_piece_projects(state: dict, at: float | None = None) -> list[str]:
    """Active house projects that can take new pieces."""
    waiting = {need.get("for") for need in state.get("shelf", {}).get("needs", {}).values()
               if need.get("status") == "open"}
    blocked = waiting | spinning_projects(state)
    if install_wait(state):
        blocked |= delivery_wait_projects(state, at)
    return [key for key in shelf.house_projects(state) if key not in blocked]


def task_wake_blockers(state: dict, at: float) -> tuple[set[str], set[str]]:
    """Return projects blocked by recent unfinished tasks, and by leases or active runs."""
    scoped = install_wait(state)
    projects = state.get("shelf", {}).get("projects", {})
    assigned, active = set(), set()
    if scoped:
        life = state.get("life", {})
        requests = life.get("requests", {})
        for run in life.get("runs", {}).values():
            if run["status"] == "active":
                assigned.update((run.get("task"), requests.get(run.get("help_request"), {}).get("task")))
                active.add(run["resident"])
    busy, protected = set(), set()
    for task_id, task in state.get("tasks", {}).items():
        key, status = task.get("project"), task["status"]
        if not key or status == "withdrawn":
            continue
        if scoped and (task_id in assigned or (status == "claimed" and (
                task["until"] > at or task.get("owner") in active))):
            protected.add(key)
        if status != "done" and (not scoped or at <
                projects.get(key, {}).get("last_task_activity_at", at) + DELIVERY_WAIT_SECONDS):
            busy.add(key)
    return busy, protected


def open_piece(state: dict, at: float) -> str | None:
    from .source_delivery import review_target

    projects = house_piece_projects(state, at)
    if not projects:
        return None
    tasks, life = state["tasks"], state.get("life", {})
    runs, requests = life.get("runs", {}), life.get("requests", {})
    waiting_for_delivery = install_wait(state)
    busy, protected = task_wake_blockers(state, at)
    busy |= protected
    for run in runs.values():
        if run["status"] != "active":
            continue
        request = requests.get(run.get("help_request"), {})
        task = run.get("task") or request.get("task")
        busy.update((tasks.get(task, {}).get("project"), run.get("planning_project"), run.get("wake_project")))
        if not waiting_for_delivery:
            source = run.get("review", {}).get("target") or review_target(request, tasks) or review_target(run, tasks)
            if source is not None:
                busy.update(help_projects(state, {"review_run": source}, at, help_id=None))
    for key in projects:
        if key in busy or active_project(state, key, at) is None:
            continue
        attempt = state.get("open_piece_wakes", {}).get(key)
        if attempt is None or at - runs.get(attempt, {}).get("ended_at", 0) >= OPEN_PIECE_RETRY_SECONDS:
            return key
    return None


def track_reasoned_wakes(state: dict, event: dict, *, previous_project: str | None) -> None:
    """Project retry state is derived from existing assignment observations and work events."""
    op, data = event["op"], event["data"]
    runs = state.get("life", {}).get("runs", {})
    whole = state.get("shelf", {})
    attempts = state.get("open_piece_wakes", {})
    if op == "say":
        from .life import CONTROLLER
        from .work_metrics import ASSIGNMENT_PREFIX
        text = data["text"]
        if event["actor"] != CONTROLLER or not text.startswith(ASSIGNMENT_PREFIX):
            return
        try:
            observation = json.loads(text[len(ASSIGNMENT_PREFIX):])
        except (ValueError, RecursionError):
            return
        if not isinstance(observation, dict) or not isinstance(observation.get("run"), str):
            return
        run_id = observation["run"]
        run = runs.get(run_id)
        reason, project = observation.get("wake_reason"), observation.get("wake_project")
        if (event["id"] != f"home-{run_id}-assignment" or not run or run["status"] != "active"
                or reason not in ("open-piece", "closing-owner", "scout", "choice-vote", "choice-open", "council")):
            return
        known_project = isinstance(project, str) and project in whole.get("projects", {})
        if reason == "open-piece" and not known_project:
            return
        run["wake_reason"] = reason
        if known_project:
            run["wake_project"] = project
            if reason == "open-piece":
                state.setdefault("open_piece_wakes", {})[project] = run_id
        return
    if not attempts:
        return
    projects = set()
    if op in {"task", "ready", "finish", "withdraw"}:
        task = data["task"]
        projects.add(state["tasks"][task].get("project"))
        projects.add(previous_project)
    elif op == "shelf" and "trial" not in data:
        projects.add(data.get("project"))
        idea = None
        if data["kind"].startswith("need-"):
            idea = whole.get("needs", {}).get(data.get("need"), {}).get("for")
            projects.add(idea)
        elif data["kind"].startswith("idea-"):
            idea = data.get("idea")
        if idea is not None:
            projects.update(key for key in attempts if whole["projects"][key].get("idea") == idea)
    for project in projects & attempts.keys():
        del attempts[project]  # The run still reserves its wake_project until it finishes.


def changes_source(paths) -> bool:
    return any(not path.startswith("evidence/") for path in paths)


def spinning_projects(state: dict) -> set[str]:
    """Find active milestones whose latest four finish artifacts were evidence only."""
    if not staged_milestones(state):
        return set()
    stages = {key: project.get("completed", []) for key, project in
              state.get("shelf", {}).get("projects", {}).items() if project["status"] == "active"}
    finishes: dict[str, list[dict]] = {}
    for task in state["tasks"].values():
        key = task.get("project")
        if key in stages and task["status"] == "done":
            stages_done = stages[key]
            if not stages_done or task.get("finished_at", 0) > stages_done[-1]["sequence"]:
                finishes.setdefault(key, []).append(task)
    spinning = set()
    for key, tasks in finishes.items():
        latest = sorted(tasks, key=lambda task: task.get("finished_at", 0))[-SPINNING_FINISHES:]
        if len(latest) == SPINNING_FINISHES and all(
                (paths := task.get("artifacts")) and not changes_source(paths) for task in latest):
            spinning.add(key)
    return spinning


def _integration_notice_run(event: dict, runs: dict, sequence: int, *, review_activity: bool = False) -> str | None:
    """Recognize journal notices emitted by the integration worker."""
    if event["op"] != "say" or not event["data"]["text"].startswith(INTEGRATION_NOTICE):
        return None
    try:
        receipt = json.loads(event["data"]["text"][len(INTEGRATION_NOTICE):])
    except (ValueError, RecursionError):
        return None
    if not isinstance(receipt, dict):
        return None
    status = receipt.get("status")
    if status != "integrated" and (not review_activity or status not in (
            "reviewed", "rejected", "conflict", "tests-failed", "tests-timeout")):
        return None
    run_id = receipt.get("run")
    if not isinstance(run_id, str):
        return None
    run = runs.get(run_id)
    if (not run or run["status"] != "completed" or run.get("ended_sequence", sequence) >= sequence
            or event["actor"] == run["resident"] or event["actor"] != receipt.get("actor")):
        return None
    if status == "integrated" and (type(receipt.get("test_exit")) is not int or receipt["test_exit"] != 0):
        return None
    if not all(isinstance(receipt.get(key), str) and re.fullmatch(r"[0-9a-f]{40}", receipt[key])
               for key in ("base", "contribution")):
        return None
    # Ordinary integration appends a generated ID. Recovery uses a stable ID.
    # A scheduled resident quoting a receipt uses a run-prefixed mailbox ID.
    request = event["id"]
    if review_activity and status == "rejected":
        from .life import CONTROLLER
        if event["actor"] == CONTROLLER and request in ("source-review-stale-" + run_id, "source-review-present-" + run_id):
            return run_id
    if (request != "integrated-for-review-install:" + run_id and not
            re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", request)):
        return None
    return run_id


def _assigned_task(run: dict, requests: dict) -> str | None:
    task = run.get("task")
    if task is None and run["mode"] == "work":
        return requests.get(run.get("help_request"), {}).get("task")
    return task


def _integration_tasks(event: dict, sequence: int, life: dict, run_tasks: dict, integrated_runs: dict,
                       *, source_only: bool = False):
    runs = life.get("runs", {})
    run = _integration_notice_run(event, runs, sequence)
    if run is None or run in integrated_runs:
        return ()
    integrated_runs[run] = sequence
    if source_only and event["data"].get(SOURCE_CHANGE) is not True:
        return ()
    assigned = _assigned_task(runs[run], life.get("requests", {}))
    worked = run_tasks.get(run, {})
    if assigned is None or assigned in worked:
        return worked
    return (assigned, *worked)


def _historical_progress(state: dict, events, projects: dict, *, source_only: bool = False) -> tuple[dict, dict, dict]:
    """Read progress and first integration receipts using the links at each receipt."""
    progress = {}
    for key, project in projects.items():
        sequence = project["started_sequence"]
        for field in ("completed", "owners"):
            if project.get(field):
                sequence = max(sequence, project[field][-1]["sequence"])
        progress[key] = events[sequence - 1]["at"]

    run_tasks, integrated_runs = {}, {}
    life = state.get("life", {})
    runs = life.get("runs", {})
    if not runs and not source_only:
        return progress, run_tasks, integrated_runs
    active, task_projects = {}, {}
    for sequence, event in enumerate(events, 1):
        op, data, actor = event["op"], event["data"], event["actor"]
        if op == "life" and data["kind"] == "run-start":
            active[data["resident"]] = data["run"]
        elif op == "life" and data["kind"] == "run-finish":
            active.pop(runs[data["run"]]["resident"], None)
        elif op in {"task", "ready"}:
            if "project" in data:
                task_projects[data["task"]] = data["project"]
            elif data.get("clear_project"):
                task_projects.pop(data["task"], None)
        if op in {"claim", "finish"} and actor in active:
            run_tasks.setdefault(active[actor], {})[data["task"]] = True
        elif op == "say":
            for task in _integration_tasks(event, sequence, life, run_tasks, integrated_runs,
                                           source_only=source_only):
                key = task_projects.get(task)
                if key in progress:
                    progress[key] = max(progress[key], event["at"])
                    if source_only:
                        projects[key]["last_work_sequence"] = sequence
        if source_only and op in {"task", "ready", "finish", "withdraw"}:
            project = projects.get(task_projects.get(data["task"]))
            if project:
                project["last_work_sequence"] = sequence
    return progress, run_tasks, integrated_runs


def seed_progress(state: dict, events) -> None:
    """Recover clocks and integration bookkeeping from the verified migration prefix."""
    through = state["sequence"]
    source_only = staged_milestones(state)
    by = "staged-milestones" if source_only else "council-stalls"
    require(len(events) >= through, f"{by} migration requires the verified journal prefix")
    projects = {key: project for key, project in state.get("shelf", {}).get("projects", {}).items()
                if project["status"] == "active"}
    progress, state["project_run_tasks"], state["project_integrated_runs"] = _historical_progress(
        state, events[:through], projects, source_only=source_only)
    for key, at in progress.items():
        if source_only:
            # Older receipts carry no source-change signal: every active project gets a fresh window from here.
            _reset_progress(projects[key], max(at, state["at"]))
            continue
        projects[key]["last_progress_at"] = at


def _reset_progress(project: dict, at: float) -> None:
    project["last_progress_at"] = at
    project.pop("drop_votes", None)


def _review_projects(state: dict, *items: dict) -> set[str]:
    """Follow review tasks and their source runs to project task associations."""
    tasks, life = state["tasks"], state.get("life", {})
    linked = set()
    for item in items:
        task_id = item.get("task")
        source = item.get("review_run") or item.get("review", {}).get("target") or tasks.get(task_id, {}).get("review_run")
        if source is None:
            continue
        run = life["runs"][source]
        linked.update((task_id, _assigned_task(run, life.get("requests", {}))))
        linked.update(state.get("project_run_tasks", {}).get(source, {}))
    return {tasks[key]["project"] for key in linked if "project" in tasks.get(key, {})}


def _mark_task_activity(projects: dict, keys, at: float) -> None:
    for key in keys:
        if key in projects and projects[key]["status"] == "active":
            project = projects[key]
            project["last_task_activity_at"] = max(at, project.get("last_task_activity_at", at))


def seed_task_activity(state: dict, events) -> None:
    """Start the scoped clock from the recorded work, claims, and reviews."""
    projects = state.get("shelf", {}).get("projects", {})
    sequences = {key: project.get("last_work_sequence", project["started_sequence"])
                 for key, project in projects.items() if project["status"] == "active"}
    if not sequences:
        return
    for task in state["tasks"].values():
        key = task.get("project")
        if key in sequences:
            sequences[key] = max(sequences[key], task.get("claim_sequence", 0))
    for key, sequence in sequences.items():
        _mark_task_activity(projects, (key,), events[sequence - 1]["at"])
    life = state.get("life", {})
    requests = life.get("requests", {})
    for request in requests.values():
        at = max(request["at"], request.get("resolved_at", 0), request.get("expired_at", 0))
        _mark_task_activity(projects, _review_projects(state, request), at)
    for run in life.get("runs", {}).values():
        if run["mode"] == "review" or "review" in run:
            review = run.get("review", {})
            at = max(run["started_at"], run.get("ended_at", 0), review.get("decided_at", 0), review.get("expired_at", 0))
            _mark_task_activity(projects, _review_projects(state, run, requests.get(run.get("help_request"), {})), at)


def track_task_activity(state: dict, event: dict, sequence: int, previous_project: str | None) -> None:
    op, data = event["op"], event["data"]
    projects = state.get("shelf", {}).get("projects", {})
    if not projects:
        return
    if op in {"task", "ready", "finish", "withdraw", "claim"}:
        task = state["tasks"][data["task"]]
        keys = {task.get("project"), previous_project} | _review_projects(state, task)
    elif op == "life":
        life, kind = state["life"], data["kind"]
        if kind in {"help", "help-resolved"}:
            keys = _review_projects(state, life["requests"][data["request"]])
        elif kind in {"run-start", "run-finish", "review-claimed", "review-decided", "review-expired", "review-finding"}:
            run = life["runs"][data["reviewer_run"] if kind == "review-finding" else data["run"]]
            request = life["requests"].get(run.get("help_request"), {})
            keys = _review_projects(state, run, request, {"review_run": data.get("target")})
        else:
            return
    elif op == "say":
        source = _integration_notice_run(event, state.get("life", {}).get("runs", {}), sequence, review_activity=True)
        if source is None:
            return
        keys = _review_projects(state, {"review_run": source})
        keys.update(task.get("project") for task in state["tasks"].values() if task.get("review_run") == source)
    else:
        return
    _mark_task_activity(projects, keys, event["at"])


def track_progress(state: dict, event: dict, sequence: int) -> None:
    """Keep project progress in state so vote validation needs only the current clock."""
    op, data, at = event["op"], event["data"], event["at"]
    source_only = staged_milestones(state)
    if source_only and op in {"task", "ready", "finish", "withdraw"}:
        key = state["tasks"][data["task"]].get("project")
        project = state.get("shelf", {}).get("projects", {}).get(key)
        if project and project["status"] == "active":
            project["last_work_sequence"] = sequence
    if op == "shelf" and "trial" not in data:
        projects = state["shelf"]["projects"]
        kind = data["kind"]
        if kind == "choice-vote":
            project = projects.get(data["choice"])
            if project and project["status"] == "active" and project["started_sequence"] == sequence:
                _reset_progress(project, at)
        elif kind == "project-done":
            # A great work's next stage starts a fresh clock; a closed project no longer stalls.
            _reset_progress(projects[data["project"]], at)
        elif kind == "project-vote":
            project = projects[data["project"]]
            owners = project.get("owners", [])
            if owners and owners[-1]["sequence"] == sequence:
                _reset_progress(project, at)
    elif op in {"claim", "finish"}:
        for run_id, run in state.get("life", {}).get("runs", {}).items():
            if run["status"] == "active" and run["resident"] == event["actor"]:
                state["project_run_tasks"].setdefault(run_id, {})[data["task"]] = True
                break
    elif op == "say":
        tasks = _integration_tasks(event, sequence, state.get("life", {}), state["project_run_tasks"],
                                   state["project_integrated_runs"], source_only=source_only)
        projects = state.get("shelf", {}).get("projects", {})
        for task in tasks:
            project = projects.get(state["tasks"].get(task, {}).get("project"))
            if project and project["status"] == "active":
                _reset_progress(project, at)
                if source_only:
                    project["last_work_sequence"] = sequence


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
    if providers.council_stalls_changed(state) or staged_milestones(state):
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
    progress, _, _ = _historical_progress(state, events, projects)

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


def association(state: dict, data: dict, at: float, actor: str | None = None) -> str:
    require(enabled(state), "project work runtime not enabled")
    project = string(data, "project", 100)
    require(active_project(state, project, at) is not None, "unknown or inactive project")
    if actor is not None and project in spinning_projects(state):
        owner = state["shelf"]["projects"][project]["owner"]
        require(actor == owner, "this project's last finishes were evidence only: only its owner opens new pieces "
                                "(stage the trial, close, raise a need or drop)")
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


def help_projects(state: dict, request: dict, at: float, *, help_id: str | None) -> set[str]:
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
    require(("project" in task or bound_backlog(state)) and available(state, task_id, at), "project task demand changed")
    require(data.get("backlog") is True and not {"help_request", "explore_generation"} & data.keys(),
            "invalid project task admission")
