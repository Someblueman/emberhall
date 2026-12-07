"""Project public Portrait Hall facts from a verified journal replay."""

from bisect import bisect_left
from collections import Counter, defaultdict
from html import escape

from .body import spoken


def _room_openings(state):
    openings = defaultdict(list)
    for room in state.get("life", {}).get("rooms", {}).values():
        name = None
        for entry in room.get("history", ()):
            if entry["kind"] in {"room-plan", "room-repurpose"}:
                name = spoken(entry["name"], 100)
            elif entry["kind"] == "room-open" and name is not None:
                # The building replay requires a preceding plan and records the actual opener.
                openings[entry["actor"]].append({
                    "sequence": entry["sequence"], "name": name, "floor": room["floor"],
                })
    return openings


def project_portraits(state, events):
    """Accept final replay state and its complete, ordered raw event stream.

    Source references are journal sequence numbers. Neither raw events nor
    private run identifiers are returned. An admitted run can precede arrival.
    """
    arrivals = {}
    names = defaultdict(list)
    transitions = defaultdict(list)
    wakes = defaultdict(list)
    learn_at = {}
    reviewed_at = defaultdict(list)
    finish_at = {}
    for sequence, event in enumerate(events, 1):
        actor, op = event["actor"], event["op"]
        if op in {"arrive", "rename"}:
            names[actor].append({"sequence": sequence, "name": spoken(event["data"]["name"], 100)})
        if op == "arrive":
            arrivals[actor] = sequence
        if op in {"wake", "sleep"}:
            transitions[actor].append((sequence, op))
        if op == "wake":
            wakes[actor].append(sequence)
        if op == "learn":
            learn_at[event["data"]["lesson"]] = sequence
        elif op == "review":
            reviewed_at[event["data"]["lesson"]].append({"sequence": sequence, "actor": actor})
        elif op == "finish":
            finish_at[event["data"]["task"]] = sequence

    runs = defaultdict(list)
    for run in sorted(state.get("life", {}).get("runs", {}).values(),
                      key=lambda run: run["started_sequence"]):
        actor = run["resident"]
        start = run["started_sequence"]
        stop = run.get("ended_sequence")
        sleep = None
        status = "open"
        released = len(run.get("released_tasks", ()))
        if stop is not None:
            history = transitions[actor]
            index = bisect_left(history, (stop, "")) - 1
            if index >= 0:
                sequence, op = history[index]
                if sequence > start and op == "sleep":
                    sleep = sequence
            if released:
                status = "unfinished"
            else:
                status = "sleep" if sleep is not None else "unwitnessed"
        runs[actor].append({
            "start": start, "stop": stop, "sleep": sleep, "status": status,
            "outcome": run.get("outcome"), "released_claims": released,
        })

    openings = _room_openings(state)
    lessons = defaultdict(list)
    residents = state.get("residents", {})
    for lesson_id, record in state.get("lessons", {}).items():
        sequence = learn_at.get(lesson_id)
        if sequence is None:
            # No verified journal anchor: do not render a broken record link.
            continue
        reviews = []
        for entry in reviewed_at.get(lesson_id, ()):
            reviewer = residents.get(entry["actor"])
            if reviewer is not None:
                reviews.append({"sequence": entry["sequence"],
                                "name": spoken(reviewer["name"], 100)})
        lessons[record["author"]].append({
            "sequence": sequence, "key": spoken(record["key"], 100),
            "status": record.get("status", "observed"), "reviews": reviews,
        })
    # Project ties: finished tasks whose project title comes from the shelf.
    # The folio shows only the public project title and the finish anchor;
    # task bodies, results and identifiers stay in the record.
    shelf = state.get("shelf", {}) or {}
    shelf_ideas = shelf.get("ideas", {}) or {}
    shelf_projects = shelf.get("projects", {}) or {}
    projects_by_actor = defaultdict(list)
    for task_id, task in state.get("tasks", {}).items():
        project_key = task.get("project")
        if not project_key:
            continue
        if task.get("status") != "done":
            continue
        sequence = finish_at.get(task_id, task.get("finished_at"))
        if sequence is None:
            continue
        actor = task.get("owner")
        if actor not in residents:
            continue
        title = None
        proj = shelf_projects.get(project_key)
        if proj and proj.get("idea") in shelf_ideas:
            title = shelf_ideas[proj["idea"]].get("title")
        if not title:
            title = project_key
        title = spoken(title, 100)
        projects_by_actor[actor].append({
            "sequence": sequence,
            "title": title,
        })
    portraits = [
        {"arrival": arrivals[actor], "name": spoken(person["name"], 100),
         "names": names[actor], "wakes": wakes[actor], "runs": runs[actor],
         "room_openings": sorted(openings[actor], key=lambda room: room["sequence"]),
         "lessons": sorted(lessons[actor], key=lambda lesson: lesson["sequence"]),
         "projects": sorted(projects_by_actor.get(actor, []), key=lambda p: p["sequence"])}
        for actor, person in state["residents"].items()
    ]
    return sorted(portraits, key=lambda portrait: (portrait["name"].casefold(), portrait["arrival"]))


# Normalized dash lengths leave distinct gaps even in grayscale.
RUN_MARKS = {
    "sleep": (0.88, "#f5c681", "recorded sleep"),
    "unfinished": (0.28, "#fc8870", "stop with unfinished claims"),
    "unwitnessed": (0.52, "#a6b9d6", "stop without a recorded sleep"),
    "open": (0.12, "#c3bc9f", "admission without a recorded stop"),
}


def render_wake_ring(portrait):
    """Render one accessible SVG. Render each arrival at most once per page."""
    arrival = portrait["arrival"]
    anchor = f"wake-ring-{arrival}"
    name = escape(portrait["name"])
    runs = portrait["runs"]
    total = len(runs)
    counts = Counter(run["status"] for run in runs)
    description = "No supervised runs recorded."
    if runs:
        breakdown = ", ".join(f"{counts[key]} × {mark[2]}"
                              for key, mark in RUN_MARKS.items() if counts[key])
        description = f"Runs read clockwise from the top, earliest first. {breakdown}."
    marks = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 160" '
        f'role="img" aria-labelledby="{anchor}-title {anchor}-desc">',
        f'<title id="{anchor}-title">{name}’s wake ring</title>',
        f'<desc id="{anchor}-desc">{description}</desc>',
        '<circle cx="80" cy="80" r="75" fill="#222238"/>',
        '<circle cx="80" cy="80" r="58" fill="none" stroke="#4c4a60" stroke-width="10"/>',
        '<path d="M80 9v5" fill="none" stroke="#efeadb" stroke-width="2"/>',
    ]
    # Circle dashes wrap around the closed path. An offset of minus the slot
    # and a dash pattern of one full circumference puts each mark in its slot.
    for index, run in enumerate(runs):
        length, color, _ = RUN_MARKS[run["status"]]
        marks.append(
            f'<circle cx="80" cy="80" r="58" pathLength="{total}" '
            f'transform="rotate(-90 80 80)" fill="none" stroke="{color}" stroke-width="10" '
            f'stroke-dasharray="{length} {total - length:.2f}" stroke-dashoffset="{-index}" '
            f'data-source="{run["start"]}"/>'
        )
    marks.extend((
        f'<text x="80" y="83" text-anchor="middle" fill="#f5efdf" font-size="27">{total}</text>',
        '<text x="80" y="103" text-anchor="middle" fill="#e0d8ca" font-size="11">'
        f'{"recorded run" if total == 1 else "recorded runs"}</text>',
        '</svg>',
    ))
    return "\n".join(marks)
