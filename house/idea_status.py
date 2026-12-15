"""One verified idea, with a compact view for voters and checkers."""
from __future__ import annotations

from shlex import join

BRIEF_BODY_LIMIT = 600
BRIEF_PROSE_FIELDS = ("benefit", "interest", "reach", "rather", "exists", "first_version", "check",
                      "audience", "risks")

MAX_TASK_ROWS = 12
TASK_SCOPE_LIMIT = 480
TASK_RESULT_LIMIT = 440


def _brief_excerpt_limit(lengths: list[int]) -> int:
    """Give long fields equal space after paying for shorter fields in full."""
    remaining = BRIEF_BODY_LIMIT
    for index, length in enumerate(sorted(lengths)):
        share = remaining // (len(lengths) - index)
        if length > share:
            return share
        remaining -= length
    return BRIEF_BODY_LIMIT


def _label(text: object, limit: int = 180) -> str:
    clean = " ".join(str(text).split()) if text is not None else ""
    return clean if len(clean) <= limit else clean[:limit - 1] + "…"


def _idea_tasks(state: dict, idea_id: str) -> dict:
    shelf = state.get("shelf")
    shelf = shelf if isinstance(shelf, dict) else {}
    projects = shelf.get("projects")
    projects = projects if isinstance(projects, dict) else {}
    bound = sorted(
        pid for pid, project in projects.items()
        if isinstance(project, dict) and project.get("idea") == idea_id
    )
    tasks = state.get("tasks")
    tasks = tasks if isinstance(tasks, dict) else {}
    opened: list[dict] = []
    finished: list[dict] = []
    for task_id, task in tasks.items():
        if not isinstance(task, dict) or task.get("project") not in bound:
            continue
        base = {"task": task_id, "title": _label(task.get("title")),
                "project": task.get("project")}
        kind = task.get("status")
        if kind in ("open", "claimed"):
            row = base | {"status": kind, "generation": task.get("generation"),
                          "owner": task.get("owner")}
            if task.get("description"):
                row["scope"] = _label(task["description"], TASK_SCOPE_LIMIT)
            opened.append(row)
        elif kind == "done":
            seq = task.get("finished_at")
            row = base | {"finish_sequence": seq}
            if task.get("result"):
                row["result"] = _label(task["result"], TASK_RESULT_LIMIT)
            if type(seq) is int and seq >= 1:
                row["read"] = {"after": seq - 1, "limit": 1}
            finished.append(row)
    finished.sort(key=lambda row: row.get("finish_sequence") or 0, reverse=True)
    opened.sort(key=lambda row: row["task"])
    return {"projects": bound,
            "open": opened[:MAX_TASK_ROWS],
            "finished": finished[:MAX_TASK_ROWS],
            "omitted": {"open": max(0, len(opened) - MAX_TASK_ROWS),
                        "finished": max(0, len(finished) - MAX_TASK_ROWS)}}


def _compact_idea(idea: dict, brief: dict) -> tuple[dict, list[str]]:
    shortened: list[str] = []

    def excerpt(value: str, field: str, limit: int = 240) -> str:
        if len(value) <= limit:
            return value
        shortened.append(field)
        return value[:limit - 1] + "…"

    compact = {field: idea[field] for field in
               ("author", "status", "scale", "losses", "shelved_sequence", "sources") if field in idea}
    for field in ("title", "plain", "what", "why", "first_step"):
        if field in idea:
            compact[field] = excerpt(idea[field], f"idea.{field}")

    if brief:
        case = {field: brief[field] for field in ("for", "field", "worth", "author") if field in brief}
        prose = {field: brief[field] for field in BRIEF_PROSE_FIELDS if field in brief}
        citations = brief.get("asked", [])
        excerpt_limit = _brief_excerpt_limit(
            [min(len(value), 240) for value in prose.values()]
            + [min(len(entry["said"]), 160) for entry in citations]
        )
        for field, value in prose.items():
            case[field] = excerpt(value, f"idea.brief.{field}", min(240, excerpt_limit))
        if "asked" in brief:
            case["asked"] = []
            for index, entry in enumerate(citations):
                path = f"idea.brief.asked[{index}]"
                case["asked"].append({
                    "who": excerpt(entry["who"], f"{path}.who", 80),
                    "where": entry["where"],
                    "said": excerpt(entry["said"], f"{path}.said", min(160, excerpt_limit)),
                })
        compact["brief"] = case
    return compact, shortened


def idea_status(state: dict, head: str, idea_id: str, actor: str | None, *, slim: bool = False) -> dict:
    if actor is None or actor not in state["residents"]:
        raise ValueError("status --idea requires --as with a known resident")
    idea = state.get("shelf", {}).get("ideas", {}).get(idea_id)
    if idea is None:
        raise ValueError(f"unknown idea: {idea_id}")
    brief = idea.get("brief", {})
    revision = brief.get("sequence")
    # Older records have only `second`; newer ones retain every keeper in `seconds`.
    checks = list(idea.get("seconds", []))
    second = idea.get("second")
    if second is not None and not any(entry["sequence"] == second["sequence"] for entry in checks):
        checks.append(second)
    own = [entry for entry in checks if entry["author"] == actor]
    current = [entry for entry in own if revision is not None and entry["brief"] == revision]
    earlier = [entry for entry in own if entry not in current]
    reply = {
        "house_id": state["house_id"],
        "name": state["name"],
        "source": {"journal_head": head, "sequence": state["sequence"]},
        "idea_id": idea_id,
        "brief_revision": revision,
        "idea": idea,
        "caller": {
            "resident": actor,
            "authored_idea": idea["author"] == actor,
            "authored_current_brief": brief.get("author") == actor,
            "checked_current_brief": bool(current),
            "current_checks": current,
            "earlier_checks": earlier,
        },
        "limitations": [
            "Read-only snapshot: no event, acknowledgement or saved cursor is changed.",
            "The entire idea record is included. A changed brief revision needs a fresh check; "
            "this reply neither checks sources nor decides eligibility under the charter.",
        ],
    }
    if slim:
        reply["idea"], reply["truncated_fields"] = _compact_idea(idea, brief)
        reply["checks"] = {
            "total": len(checks),
            "current": sum(revision is not None and entry["brief"] == revision for entry in checks),
        }
        reply["tasks"] = _idea_tasks(state, idea_id)
        del reply["caller"]["current_checks"], reply["caller"]["earlier_checks"]
        reply["expand"] = join(("status", "--as", actor, "--idea", idea_id, "--raw"))
        reply["limitations"][1] = (
            f"Brief prose and quotes share a {BRIEF_BODY_LIMIT}-character limit. "
            "Compact view. Shortened excerpts end in …. Use expand for the full idea and checks. "
            "Open the original citations before voting or checking. "
            f"Project task lists show up to {MAX_TASK_ROWS} rows each and count omitted rows. "
            "Use lens --task TASK to find the task record and read --full FINISH_SEQUENCE for the full result. "
            "A finished task records its resident's result. Integration and installation are separate events."
        )
    return reply
