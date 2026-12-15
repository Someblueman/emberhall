"""Opt-in covered-work release and bounded automatic Explorer admission delay.

Project: house-choice-20261213-covered-research-or-leaf-row
(Wait Briefly When Research Finds the Work Already Covered).

When an Explorer explicitly releases a round with ``covered_by`` naming an
active house project, automatic Explorer admission waits up to 30 minutes
while that project remains active, at least one kept house candidate stays
on the shelf, and no relevant shelf, project or need input changes.
The release may record a shorter ``wait_seconds``.

Ordinary volunteer leases (``explore-start``) are never blocked by this delay.
Because ``covered_by`` is opt-in, historical journal events without it replay
identically.
"""
from __future__ import annotations

import math

from .model import require

DELAY_SECONDS = 30 * 60


def is_house_project(shelf: dict, project: dict) -> bool:
    """Whether a shelf project record belongs to the house scale/slot."""
    if project.get("slot") == "house":
        return True
    idea = shelf.get("ideas", {}).get(project.get("idea"))
    return isinstance(idea, dict) and idea.get("scale") == "house"


def covered_work_projects(state: dict, at: float) -> list[dict]:
    """Project references and short descriptions for the shelf read and Explorer assignment."""
    from . import shelf as shelf_model

    shelf = state.get("shelf", {})
    ideas = shelf.get("ideas", {})
    return [
        {"covered_by": key, "title": ideas.get(project.get("idea"), {}).get("title", key),
         "milestone": project.get("milestone", "")[:240]}
        for key, project in sorted(shelf.get("projects", {}).items())
        if (project.get("status") == "active" and is_house_project(shelf, project)
            and at < shelf_model.project_expiry(state, project))
    ]


def validate_covered_by(state: dict, shelf: dict, value: object) -> str:
    """Validate an opt-in covered_by reference on explore-release."""
    from . import shelf as shelf_model

    key = shelf_model.identifier({"covered_by": value}, "covered_by")
    project = shelf.get("projects", {}).get(key)
    require(
        isinstance(project, dict)
        and project.get("status") == "active"
        and is_house_project(shelf, project),
        "covered_by must name an active house project",
    )
    return key


def kept_house_candidates(state: dict, shelf: dict, at: float) -> list[str]:
    """Kept, house-eligible shelved house ideas that have not expired by ``at``."""
    from . import shelf as shelf_model

    if not isinstance(shelf.get("ideas"), dict):
        return []
    frozen = {
        idea_key
        for choice in shelf.get("choices", {}).values()
        if choice.get("status") == "open"
        for idea_key in choice.get("candidates", ())
    }
    kept = []
    for key in shelf_model.shelf_ids(shelf):
        idea = shelf["ideas"][key]
        if shelf_model.scale(idea) != "house":
            continue
        if not shelf_model.grounded(state, idea):
            continue
        if not shelf_model.house_eligible(state, idea.get("brief")):
            continue
        due = shelf_model.brief_due(state, idea)
        if due is not None and at >= due and key not in frozen:
            continue
        kept.append(key)
    return sorted(kept)


def _is_covered_release(expedition: dict) -> bool:
    return expedition.get("status") == "released" and isinstance(expedition.get("covered_by"), str)


def latest_covered_release(state: dict, *, include_superseded: bool = False) -> dict | None:
    """Find a covered release, optionally looking behind a newer Explorer round."""
    shelf = state.get("shelf")
    if not isinstance(shelf, dict):
        return None
    rounds = shelf.get("rounds")
    if not isinstance(rounds, dict) or not rounds:
        return None
    candidates = rounds.items()
    if include_superseded:
        candidates = (item for item in rounds.items() if _is_covered_release(item[1]))
    chosen = max(
        candidates,
        key=lambda item: (item[1].get("started_sequence", 0), item[0]),
        default=None,
    )
    if chosen is None:
        return None
    latest_key, latest = chosen
    if not _is_covered_release(latest):
        return None
    closed_at = latest.get("closed_at")
    closed_seq = latest.get("closed_sequence")
    if (
        type(closed_at) not in (int, float)
        or not math.isfinite(closed_at)
        or type(closed_seq) is not int
    ):
        return None
    return {
        "round": latest_key,
        "covered_by": latest["covered_by"],
        "owner": latest.get("owner"),
        "released_at": float(closed_at),
        "released_sequence": closed_seq,
        "retry_at": float(closed_at) + latest.get("wait_seconds", DELAY_SECONDS),
    }


def _relevant_need(house_only: bool, shelf: dict, need: dict) -> bool:
    if not house_only:
        return True
    target = need.get("for")
    if target in shelf.get("projects", {}):
        return is_house_project(shelf, shelf["projects"][target])
    if target in shelf.get("ideas", {}):
        return shelf["ideas"][target].get("scale") == "house"
    return False


def _relevant_project_changed(
    state: dict, shelf: dict, house_only: bool, covered_by: str, rel_seq: int, at: float
) -> bool:
    from . import shelf as shelf_model

    projects = shelf.get("projects", {})
    covered = projects.get(covered_by)
    if (
        not isinstance(covered, dict)
        or covered.get("status") != "active"
        or not is_house_project(shelf, covered)
    ):
        return True

    for project in projects.values():
        if house_only and not is_house_project(shelf, project):
            continue
        for field in ("started_sequence", "closed_sequence", "extended_sequence"):
            if project.get(field, 0) > rel_seq:
                return True
        for nested in ("brief", "second"):
            entry = project.get(nested)
            if isinstance(entry, dict) and entry.get("sequence", 0) > rel_seq:
                return True
        for seq_list in ("completed", "owners", "rejected"):
            if any(entry.get("sequence", 0) > rel_seq for entry in project.get(seq_list, ())):
                return True
        if project.get("status") == "active":
            if at >= shelf_model.project_expiry(state, project):
                return True
            due = shelf_model.project_due(state, project)
            if due is not None and at >= due:
                return True
    return False


def _relevant_shelf_changed(
    state: dict, shelf: dict, house_only: bool, rel_seq: int, at: float
) -> bool:
    from . import shelf as shelf_model

    if shelf.get("house_only_end", {}).get("sequence", 0) > rel_seq:
        return True
    for choice in shelf.get("choices", {}).values():
        if house_only and choice.get("slot") != "house":
            continue
        if choice.get("opened_sequence", 0) > rel_seq or choice.get("closed_sequence", 0) > rel_seq:
            return True

    frozen = {
        idea_key
        for choice in shelf.get("choices", {}).values()
        if choice.get("status") == "open"
        for idea_key in choice.get("candidates", ())
    }
    for key, idea in shelf.get("ideas", {}).items():
        if house_only and shelf_model.scale(idea) != "house":
            continue
        if idea.get("shelved_sequence", 0) > rel_seq:
            return True
        for nested in ("brief", "second"):
            entry = idea.get(nested)
            if isinstance(entry, dict) and entry.get("sequence", 0) > rel_seq:
                return True
        for seq_list in ("seconds", "history"):
            if any(entry.get("sequence", 0) > rel_seq for entry in idea.get(seq_list, ())):
                return True
        if idea.get("status") == "shelved":
            due = shelf_model.brief_due(state, idea)
            if due is not None and at >= due and key not in frozen:
                return True
    return False


def _relevant_need_changed(shelf: dict, house_only: bool, rel_seq: int) -> bool:
    for need in shelf.get("needs", {}).values():
        if not _relevant_need(house_only, shelf, need):
            continue
        if need.get("raised_sequence", 0) > rel_seq or need.get("closed_sequence", 0) > rel_seq:
            return True
    return False


def delay_status(state: dict, at: float, *, include_superseded: bool = True) -> dict | None:
    """Inspect the latest covered-work release and whether its admission delay holds at ``at``."""
    from . import shelf as shelf_model

    release = latest_covered_release(state, include_superseded=include_superseded)
    if release is None:
        return None
    shelf = state["shelf"]
    rel_seq = release["released_sequence"]
    house_only = shelf_model.house_research(state)

    cleared_by = None
    if shelf.get("explorer") is not None or any(
        r.get("started_sequence", 0) > rel_seq for r in shelf.get("rounds", {}).values()
    ):
        cleared_by = "newer-round"
    elif _relevant_need_changed(shelf, house_only, rel_seq):
        cleared_by = "need-changed"
    elif _relevant_project_changed(state, shelf, house_only, release["covered_by"], rel_seq, at):
        cleared_by = "project-changed"
    elif _relevant_shelf_changed(state, shelf, house_only, rel_seq, at):
        cleared_by = "shelf-changed"
    elif not kept_house_candidates(state, shelf, at):
        cleared_by = "empty-bench"
    elif at >= release["retry_at"]:
        cleared_by = "expired"

    active = cleared_by is None
    return {
        **release,
        "active": active,
        "cleared_by": cleared_by,
        "remaining_seconds": max(0.0, release["retry_at"] - at) if active else 0.0,
        "volunteer_allowed": True,
    }


def admission_delay(state: dict, at: float) -> dict | None:
    """Return the active covered-work admission delay at ``at``, or ``None`` if clear."""
    status = delay_status(state, at, include_superseded=False)
    return status if status is not None and status["active"] else None
