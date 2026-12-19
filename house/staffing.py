"""Owner-gated staffing and bounded helper admissions, never task ownership."""
from __future__ import annotations

from .model import require

SCOPE = "helper-staffing-20261114"
HELPER_MODELS = ("gpt-6-luna", "gpt-6.1-terra")
ROLES = {"build", "review"}


def enabled(state: dict) -> bool:
    # Unlike older synthetic fixtures, absence of a wake policy grants nothing.
    return SCOPE in state.get("maintenance", {}).get("migrations", {})


def helper(route: dict) -> bool:
    return route.get("agent") == "codex" and route.get("model") in HELPER_MODELS


# More residents at home (Steward, 17 November, evening). Checks, votes and research were waiting on
# the two or three residents who were awake. From the momentum migration three ordinary residents
# are home at all times, a fourth and fifth come for waiting work, and three helpers may be home.
MOMENTUM = "upgrade-20261117-momentum"


def momentum(state: dict) -> bool:
    return enabled(state) and MOMENTUM in state.get("maintenance", {}).get("migrations", {})


# Light runs (Steward, 20 November: "Seems like we ran out of a weeks worth of tokens in like a few hours").
# From 23:11 to 11:43 five to seven Codex sessions ran at every moment, 201 in all, about 2.1 billion input
# tokens; a session's median input had grown from 2.4 million on 15 November to 6 to 8 million. From this
# migration at most three Codex sessions run at once, helpers included.
LIGHT = "upgrade-20261120-light-runs"
CODEX_AT_ONCE = 3


def codex_room(state: dict) -> bool:
    """False while the Codex cap is in force and that many Codex sessions are already running."""
    if LIGHT not in state.get("maintenance", {}).get("migrations", {}):
        return True
    runs = state.get("life", {}).get("runs", {}).values()
    return sum(run["status"] == "active" and run["agent"] == "codex" for run in runs) < CODEX_AT_ONCE


# Reviews keep up (Steward, 30 November: "make sure this actually increases the number of active residents
# if there's a lot of review work to clear"). From the owner migration providers.ROUTES up to three
# source reviews are open at once (source_delivery.queue_review), and each one waiting or under way adds a
# place to every limit, so reviewers come on top of the building runs rather than in their place. The
# coordinator offers waiting help, reviews included, the first start of each round.
REVIEW_SLOTS = 8
LIGHTER_REVIEW_SLOTS = 3  # from providers.REVIEW_LOAD


def review_slots(state: dict) -> int:
    from .providers import review_load_changed, review_queue_changed, routes_changed
    if review_load_changed(state):
        return LIGHTER_REVIEW_SLOTS
    if review_queue_changed(state):
        return REVIEW_SLOTS
    if routes_changed(state):
        return 3
    return 0


def review_room(state: dict) -> int:
    """Extra places for source reviews waiting or under way (none before the migration)."""
    from .life import CONTROLLER
    slots = review_slots(state)
    if not slots:
        return 0
    life = state.get("life", {})
    runs = life.get("runs", {})
    open_reviews = sum(1 for request in life.get("requests", {}).values() if "review_run" in request and request.get("resident") == CONTROLLER and (
        request["status"] == "pending"
        or (request["status"] == "assigned" and runs.get(request.get("run"), {}).get("status") == "active")))
    return min(slots, open_reviews)


def capacity(state: dict) -> dict:
    active = [r for r in state.get("life", {}).get("runs", {}).values() if r["status"] == "active"]
    helpers = sum(helper(r) for r in active)
    more = momentum(state)
    extra = review_room(state)
    return {"baseline": 3 if more else 2 if enabled(state) else 1,
            "total_limit": (7 if more else 4 if enabled(state) else 3) + extra,
            "regular_limit": (5 if more else 3) + extra,
            "helper_limit": (3 if more else 2 if enabled(state) else 0) + extra,
            "regular": len(active) - helpers, "helpers": helpers, "total": len(active)}


def metadata(state: dict, value: str, *, clear: bool = False) -> None:
    require(enabled(state), "helper staffing requires activation migration")
    require(isinstance(value, str) and (value in ROLES or (clear and value == "none")),
            "invalid helper role")


def task_eligible(task: dict) -> bool:
    return (task.get("helper") in ROLES and task.get("ready") is True
            and task.get("status") not in {"done", "withdrawn"})


def help_eligible(state: dict, request: dict, at: float, *, help_id: str | None = None) -> bool:
    from . import project_work
    if "review_run" in request:
        source = state.get("life", {}).get("runs", {}).get(request["review_run"], {})
        return source.get("status") == "completed"
    task_id = request.get("task")
    return (task_eligible(state["tasks"].get(task_id, {}))
            and project_work.available(state, task_id, at, help_id=help_id))


def validate_help(state: dict, request: dict) -> None:
    if helper(request):
        require(enabled(state), "helper staffing requires activation migration")
        require("review_run" in request or task_eligible(state["tasks"].get(request.get("task"), {})),
                "helper help requires an eligible task or independent source review")


def early_helper_help(state: dict, active_helpers: int) -> bool:
    from . import project_work, shelf
    return (active_helpers == 0 and project_work.reasoned_wakes(state)
            and shelf.house_only(state) and shelf.house_work_matters(state))


def validate_admission(state: dict, data: dict, at: float) -> None:
    """Called inside the journal writer before any reservation is published."""
    from . import project_work
    help_id = data.get("help_request")
    request = state.get("life", {}).get("requests", {}).get(help_id, {})
    # Help dispatch may name its task only in the request, including for regulars.
    for task_id in (data.get("task"), request.get("task")):
        task = state["tasks"].get(task_id, {})
        if "review_run" in task:
            source = state["life"]["runs"][task["review_run"]]
            require(data["resident"] != source["resident"], "task reviewer must be independent")
    c = capacity(state)
    if not helper(data):
        require(c["total"] < c["total_limit"] and c["regular"] < c["regular_limit"],
                "resident capacity reached" if enabled(state) else "three residents are already home")
        return
    require(enabled(state), "helper staffing requires activation migration")
    require((c["regular"] >= 2 or (helper(request) and early_helper_help(state, c["helpers"])))
            and c["helpers"] < c["helper_limit"] and c["total"] < c["total_limit"],
            "helper capacity changed")
    require("explore_generation" not in data, "helper cannot explore")
    if help_id is not None:
        require(request.get("status") == "pending" and help_eligible(state, request, at, help_id=help_id),
                "helper help demand changed")
        if helper(request):
            require(data["model"] == request["model"], "helper requested model changed")
        else:
            require("model" not in request and request.get("agent", "codex") == "codex",
                    "helper cannot replace an explicit ordinary route")
        if "review_run" in request:
            source = state["life"]["runs"][request["review_run"]]
            require(data["resident"] != source["resident"], "source reviewer must be independent")
            require(not {"task", "task_generation", "backlog"} & data.keys()
                    and data["mode"] == "review", "invalid helper source review admission")
            return
        require(data.get("task") == request.get("task"), "helper task binding changed")
    require("task" in data and "task_generation" in data, "helper requires a bounded task")
    task_id = data["task"]
    task = state["tasks"].get(task_id, {})
    require(type(data["task_generation"]) is int and data["task_generation"] == task.get("generation"),
            "helper task generation changed")
    require(task_eligible(task) and project_work.available(state, task_id, at, help_id=help_id),
            "helper task demand changed")
    require((help_id is not None and "backlog" not in data) or
            (help_id is None and data.get("backlog") is True), "invalid helper task admission")
    require(data["mode"] == ("review" if task["helper"] == "review" else "work"),
            "helper task role changed")
    # Ordinary unassigned residents already cover this many ready tasks.
    if help_id is None:
        from .life import workload
        require(workload(state, at)["uncovered_tasks"] > 0, "helper task coverage changed")


def select(state: dict, at: float, demand: dict, *, skip_unavailable: bool = False) -> dict | None:
    """Select real eligible demand; keep project-first ordering among candidates."""
    from . import ballot_work, project_work
    from .life import model_available, provider_available, return_eligible
    c = capacity(state)
    explicit_only = c["regular"] < 2
    if (not enabled(state) or (explicit_only and not early_helper_help(state, c["helpers"]))
            or c["helpers"] >= c["helper_limit"]
            or c["total"] >= c["total_limit"] or not provider_available(state, "codex", at)
            or not codex_room(state)):
        return None
    requests = state.get("life", {}).get("requests", {})
    pending = [k for k in demand["pending_help"] if help_eligible(state, requests[k], at, help_id=k)
               and (helper(requests[k]) or
                    ("model" not in requests[k] and requests[k].get("agent", "codex") == "codex"))]
    candidates = (demand["uncovered_task_ids"] if ballot_work.enabled(state) and
                  any("ballot_choice" in state["tasks"][k] for k in demand["ready_tasks"])
                  else demand["ready_tasks"])
    ready = [k for k in candidates if task_eligible(state["tasks"][k])] if demand["uncovered_tasks"] else []
    available_models = [model for model in HELPER_MODELS if model_available(state, "codex", model, at)]
    install_wait = project_work.install_wait(state)

    def eligible_models(task_id: str | None, request: dict) -> list[str]:
        models = [model for model in available_models if request.get("model", model) == model]
        task = state["tasks"].get(task_id, {})
        if (ballot_work.enabled(state) and "ballot_choice" in task
                and state["shelf"]["choices"][task["ballot_choice"]]["status"] == "open"):
            targets = [request["target_resident"]] if "target_resident" in request else state["residents"]
            models = [model for model in models if any(
                ballot_work.eligible(state, task, resident) and return_eligible(state, resident, "codex", model, at)
                for resident in targets)]
        if install_wait and not request and "review_run" in task:
            author = state["life"]["runs"][task["review_run"]]["resident"]
            models = [model for model in models if any(
                resident != author and ballot_work.eligible(state, task, resident)
                and return_eligible(state, resident, "codex", model, at) for resident in state["residents"])]
        return models

    if install_wait:
        blocked = {key for key in ready if "review_run" in state["tasks"][key] and not eligible_models(key, {})}
        if blocked:
            ready = [key for key in ready if key not in blocked]
            candidates = [key for key in candidates if key not in blocked]

    pending_demand = demand["pending_help"]
    if explicit_only:
        # A named helper can take its request without waiting for unrelated ordinary runs.
        ready = candidates = []
        pending = pending_demand = [key for key in pending if helper(requests[key])
                                    and eligible_models(requests[key].get("task"), requests[key])]
    elif skip_unavailable:
        # The caller has already limited demand to project work. Rank only tasks and requests
        # that a helper can actually take, without substituting a model for an explicit request.
        ready = [key for key in ready if eligible_models(key, {})]
        pending = [key for key in pending if eligible_models(requests[key].get("task"), requests[key])]
        candidates, pending_demand = ready, pending
    # Eligibility cannot let unrelated helpers jump ahead of selected-project work.
    selected = project_work.first(state, at,
        candidates if demand["uncovered_tasks"] else [], pending_demand)
    if selected and not (selected.get("task") in ready or selected.get("help_request") in pending):
        return None
    if selected is None:
        selected = {"help_request": pending[0]} if pending else (
            {"task": ready[0], "task_generation": state["tasks"][ready[0]]["generation"]} if ready else None)
    if selected is None:
        return None
    request = requests.get(selected.get("help_request"), {})
    if "task" in request and "review_run" not in request:
        selected.update(task=request["task"], task_generation=state["tasks"][request["task"]]["generation"])
    models = eligible_models(selected.get("task"), request)
    if not models:
        return None
    if len(models) > 1:
        previous = (r for r in state.get("life", {}).get("runs", {}).values() if helper(r))
        last = max(previous, key=lambda r: r["started_sequence"], default={}).get("model")
        if last == models[0]:
            models.reverse()
    selected["helper_model"] = models[0]
    return selected
