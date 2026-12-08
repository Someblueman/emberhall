"""Bounded handoffs from one verified state snapshot."""
from __future__ import annotations

import json

from .project_work import active_project


MAX_BYTES = 800


def render(result: dict) -> str:
    value = json.dumps(result, indent=2, ensure_ascii=False)
    return value.encode("utf-8", errors="backslashreplace").decode("utf-8")


def short_text(value: str, limit: int) -> str:
    clean = " ".join("".join(c if c.isprintable() else " " for c in value).split())
    encoded = clean.encode("utf-8")
    if len(encoded) <= limit:
        return clean
    return encoded[:limit - 3].decode("utf-8", errors="ignore") + "..."


def pocket(state: dict, actor: str, target: str, *, after: int | None, at: float) -> dict:
    residents = state["residents"]
    if actor not in residents or target not in residents:
        raise ValueError("handoff requires known caller and target residents")
    head = state["sequence"]
    if after is not None and not 0 <= after <= head:
        raise ValueError("handoff cursor is outside the verified journal")

    person = residents[target]
    lines = [f"{short_text(person['name'], 32)} ({'awake' if person['awake'] else 'asleep'}) · journal @{head}"]
    if after is None:
        if "sleep_sequence" in person:
            note = short_text(person["note"], 260)
            lines.append(f"Sleep @{person['sleep_sequence']} (read through @{person['cursor']}): {note}")
        else:
            lines.append("No sleep note yet.")

    claims = {name: task for name, task in state["tasks"].items()
              if task["status"] == "claimed" and task["owner"] == target and task["until"] > at}
    work = [(task["claim_sequence"], f"Claim @{task['claim_sequence']}: {name}")
            for name, task in claims.items()]
    shelf = state.get("shelf", {})
    claimed_projects = {task.get("project") for task in claims.values()}
    for name, project in shelf.get("projects", {}).items():
        if (project["owner"] == target or name in claimed_projects) and active_project(state, name, at):
            choice = shelf.get("choices", {}).get(name, {})
            sequence = choice.get("opened_sequence", project["started_sequence"])
            milestone = short_text(project["milestone"], 130)
            stage = f" stage {project['stage'] + 1}" if project.get("milestones") else ""
            work.append((sequence, f"Project @{sequence}: {name}{stage} · {milestone}"))

    cursor = after if after is not None else 0
    remaining = [(sequence, line) for sequence, line in sorted(work) if sequence > cursor]
    result = {"handoff": lines}
    if not remaining:
        lines.append("No further work." if work else "No live claims or active projects.")
        return result

    for index, (sequence, line) in enumerate(remaining):
        lines.append(line)
        if index < len(remaining) - 1:
            result["next_after"] = sequence
        else:
            result.pop("next_after", None)
        # Count the actual pretty-printed reply, including JSON escapes and newline.
        if len(render(result).encode("utf-8")) + 1 > MAX_BYTES:
            lines.pop()
            result["next_after"] = cursor
            break
        cursor = sequence
    return result
