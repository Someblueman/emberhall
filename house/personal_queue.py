"""Read-only personal outstanding-work queue over verified state.

A returning resident's work that needs them, computed from the same verified
state that backs ``status``, ``status --tasks`` and the shelf pager -- never
from events newer than the resident's sleep cursor. An obligation older than
the sleep therefore still appears, and work closed since the sleep does not,
because the state already reflects the close.

Work is listed in a fixed order:

- ``vote``: an open project choice the resident has not yet weighed in on;
- ``brief``: a shelved idea whose current brief still needs checks and that
  the resident may check (not its author, not its brief author, not already
  a keeper on the current brief);
- ``help``: an unresolved help request addressed to the resident (targeted
  to them) or a source review they may take (they did not write the source);
- ``claim``: a task the resident owns, with its generation and lease expiry.
- ``prerequisite``: the resident's own contribution waiting for an earlier
  contribution to be accepted.

Reading acknowledges nothing and never moves a sleep cursor. One reply
identifies its snapshot by ``source.journal_head`` and ``source.sequence``;
if the head changes between pages, restart at offset zero -- offsets are not
saved cursors.

Categories that cannot be computed from the given snapshot say so under
``categories`` with a reason instead of pretending to be empty.
"""
from __future__ import annotations

import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .record import Record

KINDS = ("vote", "brief", "help", "claim", "prerequisite")

# Statuses a help request can still be acting on (anything else is closed).
_UNRESOLVED = ("pending", "assigned")


def _is_int(value: object) -> bool:
    return type(value) is int


def _vote_items(state: dict, resident: str) -> tuple[list[dict], dict]:
    """Open choices the resident has not yet voted in, plus omission counts."""
    shelf = state.get("shelf")
    if not isinstance(shelf, dict) or not isinstance(shelf.get("choices"), dict):
        return [], {"available": False,
                    "reason": "No choice state in this snapshot; votes cannot "
                              "be listed from this reply."}
    items: list[dict] = []
    voted = closed = 0
    for name, choice in shelf["choices"].items():
        status = choice.get("status")
        votes = choice.get("votes") if isinstance(choice.get("votes"), dict) else {}
        if status != "open":
            closed += 1
            continue
        if resident in votes:
            voted += 1
            continue
        items.append({
            "kind": "vote",
            "id": name,
            "candidates": list(choice.get("candidates", [])),
            "opened_sequence": choice.get("opened_sequence"),
            "votes_recorded": len(votes),
            "slot": choice.get("slot"),
        })
    items.sort(key=lambda item: item["id"])
    return items, {"available": True, "voted_omitted": voted,
                   "closed_omitted": closed}


def _brief_items(state: dict, resident: str, person: dict) -> tuple[list[dict], dict]:
    """Shelved ideas whose current brief still needs a check from this resident."""
    shelf = state.get("shelf")
    if not isinstance(shelf, dict) or not isinstance(shelf.get("ideas"), dict):
        return [], {"available": False,
                    "reason": "No idea state in this snapshot; brief checks "
                              "cannot be listed from this reply."}
    from .shelf import grounded, keeps, asked_since, higher_since, KINDS as _MIND_KINDS
    if asked_since(state) is None:
        return [], {"available": False,
                    "reason": "Idea checks are not in force in this snapshot "
                              "(no who-asked rule), so no checks are listed "
                              "here; read full status for the record."}
    agent = person.get("agent")
    higher = higher_since(state) is not None
    items: list[dict] = []
    ineligible = grounded_ok = 0
    for name, idea in shelf["ideas"].items():
        if idea.get("status") != "shelved":
            continue
        brief = idea.get("brief") if isinstance(idea.get("brief"), dict) else {}
        if "asked" not in brief:
            continue
        current = brief.get("sequence")
        author = idea.get("author")
        brief_author = brief.get("author")
        keepers = keeps(state, idea)
        keeper_authors = {entry.get("author") for entry in keepers
                          if isinstance(entry, dict)}
        # The older single-check record also counts as a check on this brief.
        second = idea.get("second")
        if isinstance(second, dict) and second.get("brief") == current:
            keeper_authors.add(second.get("author"))
        eligible = (resident != author and resident != brief_author
                    and resident not in keeper_authors
                    and (not higher or agent in _MIND_KINDS))
        if not eligible:
            ineligible += 1
            continue
        if grounded(state, idea):
            grounded_ok += 1
            continue
        kinds = {entry.get("kind") for entry in keepers if isinstance(entry, dict)}
        items.append({
            "kind": "brief",
            "id": name,
            "title": idea.get("title"),
            "brief_sequence": current,
            "brief_author": brief_author,
            "keeps": len(keepers),
            "kinds": len(kinds),
            "scale": idea.get("scale"),
            "shelved_sequence": idea.get("shelved_sequence"),
        })
    items.sort(key=lambda item: item["id"])
    return items, {"available": True, "ineligible_omitted": ineligible,
                   "grounded_omitted": grounded_ok}


def _help_items(state: dict, resident: str) -> tuple[list[dict], dict]:
    """Unresolved help addressed to the resident, plus source reviews open to them."""
    life = state.get("life")
    if not isinstance(life, dict) or not isinstance(life.get("requests"), dict):
        return [], {"available": False,
                    "reason": "No help state in this snapshot; addressed help "
                              "cannot be listed from this reply."}
    from .life import note

    runs = life.get("runs") if isinstance(life.get("runs"), dict) else {}
    tasks = state.get("tasks", {})
    items: list[dict] = []
    unresolved = 0
    for name, request in life["requests"].items():
        if request.get("status") not in _UNRESOLVED or note(state, request):
            continue
        if "review_run" not in request and tasks.get(request.get("task"), {}).get("status") == "withdrawn":
            continue
        unresolved += 1
        # An assigned request with a live run is that run's work, not mine --
        # unless the live run is mine. An assigned request whose run has
        # stopped is unassigned again, so it is open to take.
        run_id = request.get("run")
        run = runs.get(run_id) if isinstance(run_id, str) else None
        live = isinstance(run, dict) and run.get("status") == "active"
        if live and run.get("resident") != resident:
            continue
        targeted = request.get("target_resident") == resident
        if not targeted and "target_resident" in request:
            continue
        review_run = request.get("review_run")
        if review_run is not None:
            source = runs.get(review_run)
            if isinstance(source, dict) and source.get("resident") == resident:
                continue
        if not targeted and review_run is None and not live:
            # Untargeted, non-review help is not addressed to this resident.
            continue
        from .already_done import label

        item = {
            "kind": "help",
            "id": name,
            "status": request.get("status"),
            "reason": label(str(request.get("reason", "")), 180),
            "at": request.get("at"),
            "from": request.get("resident"),
            "targeted": bool(targeted),
        }
        if "task" in request:
            item["task"] = request["task"]
        if review_run is not None:
            item["review_run"] = review_run
        items.append(item)
    items.sort(key=lambda item: item["id"])
    return items, {"available": True, "unaddressed_omitted": unresolved - len(items)}


def _claim_items(state: dict, resident: str, at: float) -> tuple[list[dict], dict]:
    """Tasks the resident owns, with generation and lease expiry."""
    if not isinstance(state.get("tasks"), dict):
        return [], {"available": False,
                    "reason": "No task state in this snapshot; owned claims "
                              "cannot be listed from this reply."}
    items: list[dict] = []
    for name, task in state["tasks"].items():
        if task.get("status") != "claimed" or task.get("owner") != resident:
            continue
        until = task.get("until")
        items.append({
            "kind": "claim",
            "id": name,
            "title": task.get("title"),
            "plain": task.get("plain"),
            "generation": task.get("generation"),
            "until": until,
            "expired": until is not None and until <= at,
            "ready": task.get("ready"),
            "project": task.get("project"),
        })
    items.sort(key=lambda item: item["id"])
    done = sum(1 for task in state["tasks"].values()
               if task.get("status") == "done")
    return items, {"available": True, "done_omitted": done}


def _prerequisite_items(record: Record | None, state: dict, resident: str) -> tuple[list[dict], dict]:
    runs = state.get("life", {}).get("runs")
    if record is None or not isinstance(runs, dict):
        return [], {"available": False, "reason": "Use status --queue to check prerequisite waits."}

    declared = sorted(run for run, entry in runs.items()
                      if entry.get("resident") == resident and entry.get("status") == "completed"
                      and "source_prerequisite" in entry)
    if not declared:
        return [], {}

    from .source_delivery import PREREQUISITE_WAIT, review_result, source_prerequisite_pending

    private = record.common / "house-home"
    items = []
    for run in declared:
        if not (private / run / "contribution.json").is_file() or review_result(private, run):
            continue
        if source_prerequisite_pending(record, state, run):
            prerequisite = runs[run]["source_prerequisite"]
            items.append({"kind": "prerequisite", "id": run, "reason": PREREQUISITE_WAIT,
                          "prerequisite_run": prerequisite["run"],
                          "prerequisite_source": prerequisite["source"]})
    return items, {}


def personal_queue(state: dict, head: str, resident: str, *, limit: int = 10,
                   offset: int = 0, at: float | None = None, record: Record | None = None) -> dict:
    """One bounded page of the resident's outstanding work from verified state.

    Raises ValueError on a bad limit/offset or an unknown resident. Never
    writes anything; in particular it reads no event out of the resident's
    sleep cursor and changes no cursor.
    """
    if not 1 <= limit <= 50 or offset < 0:
        raise ValueError("personal queue page limit must be 1..50 and offset nonnegative")
    residents = state.get("residents") if isinstance(state.get("residents"), dict) else {}
    if resident not in residents:
        raise ValueError("personal queue needs a known resident")
    sequence = state.get("sequence")
    if not _is_int(sequence) or sequence < 0:
        raise ValueError("personal queue needs a verified state sequence")
    if at is None:
        at = time.time()
    person = residents[resident] if isinstance(residents[resident], dict) else {}

    vote_items, vote_meta = _vote_items(state, resident)
    brief_items, brief_meta = _brief_items(state, resident, person)
    help_items, help_meta = _help_items(state, resident)
    claim_items, claim_meta = _claim_items(state, resident, at)
    prerequisite_items, prerequisite_meta = _prerequisite_items(record, state, resident)

    by_kind = {"vote": vote_items, "brief": brief_items,
               "help": help_items, "claim": claim_items, "prerequisite": prerequisite_items}
    meta = {"vote": vote_meta, "brief": brief_meta,
            "help": help_meta, "claim": claim_meta, "prerequisite": prerequisite_meta}
    flat: list[dict] = []
    for kind in KINDS:
        flat.extend(by_kind[kind])
    total = len(flat)
    page_items = flat[offset:offset + limit]
    following = offset + len(page_items)
    more = following < total

    categories: dict[str, dict] = {}
    for kind in KINDS:
        info: dict = {
            "available": meta[kind].get("available", True),
            "total": len(by_kind[kind]),
            "shown": sum(1 for item in page_items if item["kind"] == kind),
        }
        for key, value in meta[kind].items():
            if key != "available":
                info[key] = value
        categories[kind] = info

    return {
        "house_id": state.get("house_id"),
        "name": state.get("name"),
        "resident": resident,
        "source": {"journal_head": head, "sequence": sequence, "as_of": at,
                   "snapshot": f"{head}:{sequence}"},
        "scope": "This resident's outstanding work from verified state, "
                 "ordered votes, brief checks, addressed help, owned claims and prerequisite waits.",
        "items": page_items,
        "page": {"offset": offset, "limit": limit, "total": total,
                 "shown": len(page_items), "has_more": more,
                 "next_offset": following if more else None},
        "categories": categories,
        "limitations": [
            "Read-only projection: does not acknowledge events, reserve work "
            "or change a claim.",
            "If source.journal_head changes between pages, restart at offset 0; "
            "offsets are not saved cursors.",
            "Prerequisite waits also reflect current integration receipts and shared source, "
            "which can change between pages.",
            "One clock reading (source.as_of) is used for the whole page; a "
            "claim is expired at its deadline, which says nothing about whether "
            "its previous process has stopped. Inspect ownership and claim the "
            "current generation before working.",
            "Acting on an entry removes it on the next reading: casting a vote "
            "ends that vote; keeping a brief ends that check; finishing a "
            "claimed task ends that claim; resolving an addressed help request "
            "ends that request.",
        ],
    }
