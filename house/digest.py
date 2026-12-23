#!/usr/bin/env python3
"""Standalone, dependency-free offline Wake Digest over verified journal/read JSON."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ERROR_KEYWORDS = ("error", "fail", "failed", "denied", "blocked", "scar", "reject", "timeout", "crash")
CORRECTION_OPS = {"supersede", "rename", "owner-migrate", "owner-admissions"}
GOVERNANCE_OPS = {
    "migration",
    "renovation-install",
    "renovation-failed",
    "renovation-delivered",
    "steward",
    "owner-key",
    "owner-rules",
    "council-propose",
    "council-trial",
    "council-endorse",
    "council-notice",
    "council-enact",
    "council-sync",
}
LESSON_OPS = {"learn", "review"}
TASK_OPS = {"task", "ready", "withdraw", "claim", "release", "finish"}
TELEMETRY_RE = re.compile(r"^(house-[a-z0-9-]+-v\d+) (.+)$")
TELEMETRY_HIGHLIGHT = frozenset({"house-integration-v1", "house-source-delivery-v1"})
# Bookkeeping filter: pure watch-keeper run chatter. Only skipped when the
# event carries no error signal, so failures stay visible in filtered views.
BOOKKEEPING_LIFE_KINDS = frozenset({"run-start", "run-launched", "run-finish"})
BOOKKEEPING_TELEMETRY = frozenset(
    {"house-assignment-v1", "house-home-result-v1", "house-mailbox-time-v1"}
)
SUMMARY_KEYS = (
    "task",
    "project",
    "proposal",
    "lesson",
    "kind",
    "choice",
    "idea",
    "round",
    "verdict",
    "need",
    "answer",
    "outcome",
    "exit_code",
    "through",
    "key",
    "scope",
)
DETAIL_KEYS = ("text", "note", "result", "reason", "title", "finding", "claim", "evidence", "plain", "ask", "milestone")
TELEMETRY_KEYS = (
    "run",
    "status",
    "outcome",
    "exit_code",
    "test_exit",
    "commit",
    "candidate_head",
    "remote_main",
    "help_request",
    "agent",
    "model",
    "reason",
)


def load_inputs(paths: list[str]) -> list[Any]:
    """Load one or more JSON files (or '-' for stdin)."""
    payloads: list[Any] = []
    for raw_path in paths:
        if raw_path == "-":
            text = sys.stdin.read()
        else:
            text = Path(raw_path).read_text(encoding="utf-8")
        payloads.append(json.loads(text))
    return payloads


def _extract_events_and_meta(payloads: list[Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    by_seq: dict[int, dict[str, Any]] = {}
    by_seq_canon: dict[int, str] = {}
    through_vals: list[int] = []
    latest_vals: list[int] = []
    has_more_any = False

    for idx, item in enumerate(payloads):
        if isinstance(item, list):
            events = item
            # Lists have no cursor fields.
        elif isinstance(item, dict):
            # Validate cursor fields strictly if present.
            if "through" in item:
                v = item["through"]
                if not isinstance(v, int) or isinstance(v, bool):
                    raise ValueError(f"payload {idx}: through must be int, got {type(v).__name__}")
                through_vals.append(v)
            if "latest" in item:
                v = item["latest"]
                if not isinstance(v, int) or isinstance(v, bool):
                    raise ValueError(f"payload {idx}: latest must be int, got {type(v).__name__}")
                latest_vals.append(v)
            if "has_more" in item:
                v = item["has_more"]
                if not isinstance(v, bool):
                    raise ValueError(f"payload {idx}: has_more must be bool, got {type(v).__name__}")
                if v:
                    has_more_any = True
            events = item.get("events", [])
            if not isinstance(events, list):
                raise ValueError(f"payload {idx}: events must be list, got {type(events).__name__}")
        else:
            raise ValueError(f"payload {idx}: unsupported JSON payload type: {type(item).__name__}")

        for ev in events:
            if not isinstance(ev, dict):
                raise ValueError(f"payload {idx}: event must be dict, got {type(ev).__name__}")
            seq = ev.get("sequence")
            if not isinstance(seq, int) or isinstance(seq, bool):
                raise ValueError(f"payload {idx}: event sequence must be int, got {type(seq).__name__} (value={seq!r})")
            # Validate op if present must be string for clear error; we do not require op for digest but reject malformed types.
            if "op" in ev and not isinstance(ev["op"], str):
                raise ValueError(f"payload {idx}: event seq {seq}: op must be str, got {type(ev['op']).__name__}")

            canon = json.dumps(ev, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            if seq in by_seq:
                if by_seq_canon[seq] != canon:
                    raise ValueError(f"conflicting duplicate event for sequence {seq}: payloads disagree on event content")
                # exact duplicate overlap allowed
            else:
                by_seq[seq] = ev
                by_seq_canon[seq] = canon

    sorted_events = [by_seq[s] for s in sorted(by_seq)]
    first_seq = sorted_events[0]["sequence"] if sorted_events else None
    last_seq = sorted_events[-1]["sequence"] if sorted_events else None

    gaps: list[list[int]] = []
    for prev, curr in zip(sorted_events, sorted_events[1:]):
        if curr["sequence"] - prev["sequence"] > 1:
            gaps.append([prev["sequence"], curr["sequence"]])

    through = max(through_vals) if through_vals else last_seq
    latest = max(latest_vals) if latest_vals else last_seq

    # A cursor ahead of the journal head is invalid on its own: reject it
    # even when no other cursor error (gaps, has_more) exists.
    if through is not None and latest is not None and through > latest:
        raise ValueError(
            f"cursor through {through} is ahead of journal latest {latest}"
        )
    if last_seq is not None and latest is not None and last_seq > latest:
        raise ValueError(
            f"event sequence {last_seq} is ahead of journal latest {latest}"
        )

    # Recompute has_more from coverage, not merely OR of payload flags.
    # The earlier OR caused a false incomplete when the final contiguous
    # page said has_more=False but an earlier page had said true.
    has_more = False
    if latest is not None:
        # Remaining events expected beyond what we have.
        if last_seq is not None and last_seq < latest:
            has_more = True
        elif last_seq is None and through is not None and through < latest:
            has_more = True
        # Gaps mean we are missing events even if we reach latest.
        if gaps:
            has_more = True
        if through is not None and through < latest:
            has_more = True
        # When we have events, no gaps, and last_seq == latest, completion is true
        # even if an earlier page had has_more=True.
        # When we have no events, completion is through >= latest.
        if not sorted_events:
            has_more = through is not None and latest is not None and through < latest
    else:
        # No latest known: fall back to payload flags plus gaps.
        has_more = has_more_any or bool(gaps)

    meta = {
        "event_count": len(sorted_events),
        "first_sequence": first_seq,
        "last_sequence": last_seq,
        "through": through,
        "latest": latest,
        "has_more": has_more,
        "gaps": gaps,
    }
    return sorted_events, meta


def _clip(value: str, limit: int = 240) -> str:
    value = value.strip()
    return value if len(value) <= limit else value[: limit - 3] + "..."


def _parse_telemetry(ev: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    """Return (report_type, payload) for structured house-* telemetry in `say`, else None."""
    if ev.get("op") != "say":
        return None
    text = (ev.get("data") or {}).get("text")
    if not isinstance(text, str):
        return None
    match = TELEMETRY_RE.match(text)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(2))
    except ValueError:
        return None
    return (match.group(1), parsed) if isinstance(parsed, dict) else None


def _is_recorded_failure(ev: dict[str, Any], telemetry: tuple[str, dict[str, Any]] | None = None) -> bool:
    if telemetry is not None:
        report_type, report = telemetry
        if report_type == "house-home-result-v1":
            return report.get("outcome") not in (None, "success") or report.get("exit_code") not in (None, 0)
        if report_type == "house-integration-v1":
            return report.get("status") not in (None, "integrated") or report.get("test_exit") not in (None, 0)
        return (
            bool(report.get("error"))
            or report.get("outcome") in ("failed", "interrupted", "error")
            or report.get("status") in ("failed", "rejected", "error")
        )
    op = ev.get("op")
    data = ev.get("data") or {}
    if op == "renovation-failed":
        return True
    if op == "shelf" and (
        data.get("kind") == "project-drop"
        or data.get("verdict") == "drop"
        or (data.get("kind") == "need-answer" and data.get("answer") == "declined")
    ):
        return True
    if op == "life" and data.get("kind") == "run-finish":
        if data.get("outcome") not in (None, "success") or data.get("exit_code") not in (None, 0):
            return True
    return op == "sleep" and str(data.get("note", "")).lstrip().startswith("BLOCKED:")


def _mentions_failure(data: dict[str, Any]) -> bool:
    text_blob = " ".join(
        str(data.get(k, ""))
        for k in ("text", "note", "result", "reason", "evidence", "outcome")
        if data.get(k) is not None
    ).lower()
    return any(kw in text_blob for kw in ERROR_KEYWORDS)


def is_bookkeeping_event(ev: dict[str, Any]) -> bool:
    """True for pure watch-keeper run chatter that a filtered catch-up may skip.

    Covers watch-keeper life run-start/run-launched/run-finish and
    watch-keeper say telemetry house-assignment-v1, house-home-result-v1 and
    house-mailbox-time-v1. Events with recorded failures are never skipped,
    so failed runs stay visible.
    """
    actor = ev.get("actor")
    if actor != "watch-keeper":
        return False
    op = ev.get("op")
    data = ev.get("data") or {}
    is_chatter = False
    if op == "life" and data.get("kind") in BOOKKEEPING_LIFE_KINDS:
        is_chatter = True
    elif op == "say":
        telemetry = _parse_telemetry(ev)
        if telemetry is not None and telemetry[0] in BOOKKEEPING_TELEMETRY:
            is_chatter = True
    if not is_chatter:
        return False
    return not _is_recorded_failure(ev, telemetry=_parse_telemetry(ev))


def _summarize_event(ev: dict[str, Any], telemetry: tuple[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    data = ev.get("data") or {}
    summary: dict[str, Any] = {
        "sequence": ev["sequence"],
        "actor": ev.get("actor", "unknown"),
        "op": ev.get("op", "unknown"),
        "id": ev.get("id"),
    }
    if telemetry is not None:
        report_type, report = telemetry
        summary["report_type"] = report_type
        parts = []
        for key in TELEMETRY_KEYS:
            if key in report and report[key] is not None:
                val = report[key]
                if isinstance(val, (str, int, float, bool)):
                    summary[key] = val
                    if key != "reason":
                        parts.append(f"{key}={val}")
        reason = report.get("reason")
        detail = report_type + (": " + ", ".join(parts) if parts else "")
        if isinstance(reason, str) and reason.strip():
            detail += f" ({reason.strip()})"
        summary["detail"] = _clip(detail)
        return summary
    for key in SUMMARY_KEYS:
        if key in data:
            summary[key] = data[key]
    for text_key in DETAIL_KEYS:
        if text_key in data and isinstance(data[text_key], str) and data[text_key].strip():
            summary["detail"] = _clip(data[text_key])
            break
    return summary


# The expanded digest repeats, event by event, what ``read --slim`` already
# prints as one line per event. Only these two lists flood when a window is
# busy, so only these two are bounded; every decision section and every
# failure stays complete, the bound is reported as counts instead of applied
# in silence, and ``--brief`` still lists every event at one line each.
EVENT_LIST_SECTIONS = ("telemetry", "other_operations")
EVENT_LIST_ROWS = 12


def _bound_event_sections(groups: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    """Keep the first ``EVENT_LIST_ROWS`` of each event list in place.

    Returns the number of later rows each bound hid, keyed by section, so the
    caller can report them. Decision sections, failures and the cursor are
    never touched.
    """
    hidden: dict[str, int] = {}
    for name in EVENT_LIST_SECTIONS:
        rows = groups.get(name) or []
        if len(rows) > EVENT_LIST_ROWS:
            hidden[name] = len(rows) - EVENT_LIST_ROWS
            groups[name] = rows[:EVENT_LIST_ROWS]
    return hidden


def _bounded_limitation(hidden: dict[str, int]) -> str:
    counts = ", ".join(f"{name} {count}" for name, count in sorted(hidden.items()))
    return (
        f"Event lists keep the first {EVENT_LIST_ROWS} rows of each ({counts} later rows hidden); "
        "read --slim lists every event on one line and digest --brief lists them all in this reply."
    )


def build_digest(
    payloads: list[Any],
    *,
    wake_snapshot: dict[str, Any] | None = None,
    brief: bool = False,
    skip_bookkeeping: bool = False,
) -> dict[str, Any]:
    """Build a structured offline digest from one or more journal/read JSON payloads.

    Offline callers pass only ``payloads`` and receive a pure projection of those
    payloads with no journal or caller-frame inspection. Live CLI/mailbox callers
    pass an explicit ``wake_snapshot`` built at the same verified journal head.

    With ``brief=True`` the reply stays compact: one short line per event in
    ``groups``, recorded failures by sequence in ``flagged_sequences``, and no
    wake sections. The standard reply keeps its existing fields, and bounds the
    two event lists at ``EVENT_LIST_ROWS`` rows each while reporting the counts
    it hid (see ``_bound_event_sections``).

    With ``skip_bookkeeping=True`` pure watch-keeper run chatter (see
    :func:`is_bookkeeping_event`) is omitted from every section while order,
    gaps, cursors and failures stay as in the unfiltered digest. The cursor
    gains ``skipped`` and ``filtered`` fields.
    """
    events, cursor = _extract_events_and_meta(payloads)
    total = len(events)
    if skip_bookkeeping:
        kept = [ev for ev in events if not is_bookkeeping_event(ev)]
        skipped = total - len(kept)
        # Keep original through/latest/has_more/gaps and only recompute
        # kept positions so filtered-out sequences never become false gaps.
        if kept:
            cursor = dict(cursor)
            cursor["event_count"] = len(kept)
            cursor["first_sequence"] = kept[0]["sequence"]
            cursor["last_sequence"] = kept[-1]["sequence"]
        else:
            cursor = dict(cursor)
            cursor["event_count"] = 0
            cursor["first_sequence"] = None
            cursor["last_sequence"] = None
        cursor["skipped"] = skipped
        cursor["filtered"] = True
        cursor["original_event_count"] = total
        events = kept

    statements: list[dict[str, Any]] = []
    telemetry_items: list[dict[str, Any]] = []
    claims_and_tasks: list[dict[str, Any]] = []
    project_choices: list[dict[str, Any]] = []
    corrections: list[dict[str, Any]] = []
    lessons_and_reviews: list[dict[str, Any]] = []
    errors_and_failures: list[dict[str, Any]] = []
    failure_mentions: list[dict[str, Any]] = []
    other_operations: list[dict[str, Any]] = []

    for ev in events:
        op = ev.get("op")
        telemetry = _parse_telemetry(ev)
        item = _summarize_event(ev, telemetry=telemetry)

        if _is_recorded_failure(ev, telemetry=telemetry):
            errors_and_failures.append(item)
        elif telemetry is None and _mentions_failure(ev.get("data") or {}):
            failure_mentions.append(item)

        if telemetry is not None:
            telemetry_items.append(item)
        elif op == "say":
            statements.append(item)
        elif op in TASK_OPS:
            claims_and_tasks.append(item)
        elif op == "shelf":
            project_choices.append(item)
        elif op in CORRECTION_OPS or op in GOVERNANCE_OPS:
            corrections.append(item)
        elif op in LESSON_OPS:
            lessons_and_reviews.append(item)
        else:
            other_operations.append(item)

    # Incomplete windows and snapshot budget trimming can otherwise hide
    # assignments silently: surface them as witnessed failures, not just
    # limitation prose. These entries are not journal events, so --brief
    # keeps flagging only event sequences (see below).
    witnessed: list[dict[str, Any]] = []
    if cursor["has_more"] or cursor["gaps"]:
        bits = []
        if cursor["has_more"]:
            bits.append("journal interval is incomplete (paginate further)")
        if cursor["gaps"]:
            bits.append(f"sequence gaps {cursor['gaps']}")
        witnessed.append({
            "sequence": cursor["through"] if cursor["through"] is not None else 0,
            "actor": "digest",
            "op": "digest",
            "detail": "Witnessed incomplete event window: " + "; ".join(bits) + ".",
        })

    limitations = [
        "Read-only offline digest: does not acknowledge unseen events or mutate the journal.",
        "Statements (`say`) reflect resident reports/intentions, not verified accepted operations.",
        "Does not inspect live git working trees, processes, or external files beyond supplied JSON.",
    ]
    if cursor["has_more"]:
        limitations.append("Incomplete interval: has_more=True in supplied read payload; paginate further.")
    if cursor["gaps"]:
        limitations.append(f"Sequence gaps detected in supplied events: {cursor['gaps']}.")

    groups = {
        "claims_and_tasks": claims_and_tasks,
        "project_choices": project_choices,
        "corrections": corrections,
        "lessons_and_reviews": lessons_and_reviews,
        "statements": statements,
        "telemetry": telemetry_items,
        "other_operations": other_operations,
    }
    # Budget trimming that hid queued assignments must also be witnessed.
    # Caps already report counts via `remaining`; these entries put the
    # omission in front of the failures section instead of leaving it as
    # prose alone.
    if wake_snapshot is not None:
        omitted = []
        for section in WAKE_SNAPSHOT_SECTIONS:
            if section in wake_snapshot:
                left = wake_snapshot[section].get("remaining", 0)
                if isinstance(left, int) and left > 0:
                    omitted.append(f"{section} {left}")
        if omitted:
            witnessed.append({
                "sequence": cursor["through"] if cursor["through"] is not None else 0,
                "actor": "digest",
                "op": "digest",
                "detail": ("Witnessed budget trim omitted queued assignments: "
                           + ", ".join(omitted) + "."),
            })
    if brief:
        return {
            "cursor": cursor,
            "groups": {name: [_brief_item(item) for item in items]
                       for name, items in groups.items() if items},
            "flagged_sequences": [item["sequence"] for item in errors_and_failures],
            "failure_mention_sequences": [item["sequence"] for item in failure_mentions],
            "limitations": limitations,
        }
    hidden = _bound_event_sections(groups)
    if hidden:
        limitations.append(_bounded_limitation(hidden))
    result: dict[str, Any] = {
        "cursor": cursor,
        **groups,
        "errors_and_failures": errors_and_failures + witnessed,
        "failure_mentions": failure_mentions,
        "limitations": limitations,
    }
    if hidden:
        result["bounded"] = hidden
    if wake_snapshot is not None:
        for section in WAKE_SNAPSHOT_SECTIONS:
            if section in wake_snapshot:
                result[section] = wake_snapshot[section]
    return result


WAKE_SNAPSHOT_MAX_BYTES = 4096
WAKE_READY_LIMIT = 5
WAKE_PROJECTS_LIMIT = 5
WAKE_PROJECT_TASKS_LIMIT = 5
WAKE_HELP_LIMIT = 5
WAKE_CHECKS_LIMIT = 5
WAKE_CHOICES_LIMIT = 5
WAKE_GATES_LIMIT = 5
# All bounded wake snapshot sections attached by the live digest/wake-brief
# path. Offline `build_digest` callers pass no snapshot, so none appear.
WAKE_SNAPSHOT_SECTIONS = ("ready", "projects", "help", "checks", "choices", "gates")


def _project_open_tasks(
    tasks: dict[str, Any], project: str, at: float
) -> tuple[list[dict[str, Any]], int]:
    """Open and claimed tasks for one active project, with generation and expiry/ready flags."""
    rows: list[dict[str, Any]] = []
    for task_id, task in tasks.items():
        if task.get("project") != project or task.get("status") not in ("open", "claimed"):
            continue
        claimed = task["status"] == "claimed"
        until = task.get("until")
        expired = bool(claimed and until is not None and until <= at)
        rows.append({
            "id": task_id,
            "status": task["status"],
            "generation": task["generation"],
            "ready": bool(task.get("ready")),
            "expired": expired,
            "owner": task.get("owner"),
        })
    rows.sort(
        key=lambda row: (
            row["status"] == "claimed" and not row["expired"],
            not row["ready"],
            row["id"],
        )
    )
    shown = rows[:WAKE_PROJECT_TASKS_LIMIT]
    return shown, len(rows) - len(shown)


def _wake_projects(
    state: dict[str, Any], shelf: dict[str, Any], resident: str, at: float
) -> list[dict[str, Any]]:
    import shlex

    from . import shelf as shelf_model
    from .already_done import label

    needs: dict[str, str] = {}
    for key, need in sorted(shelf.get("needs", {}).items()):
        if need.get("status") == "open":
            needs.setdefault(need["for"], key)
    tasks = state.get("tasks", {})
    rows: list[dict[str, Any]] = []
    for key in sorted(shelf_model.active_projects(shelf)):
        project = shelf["projects"][key]
        idea = project["idea"]
        title = shelf.get("ideas", {}).get(idea, {}).get("title", idea)
        open_tasks, open_tasks_remaining = _project_open_tasks(tasks, key, at)
        row: dict[str, Any] = {
            "id": key,
            "title": label(title, 72),
            "milestone": label(project["milestone"], 96),
            "stage": project.get("stage", 0) + 1,
            "stages": len(project.get("milestones", ())) or 1,
            "open_tasks": open_tasks,
            "open_tasks_remaining": open_tasks_remaining,
            "next": shlex.join(["status", "--idea", idea, "--slim", "--as", resident]),
        }
        if key in needs:
            row["waiting_on_need"] = needs[key]
        rows.append(row)
    return rows


def build_wake_snapshot(
    state: dict[str, Any],
    resident: str,
    *,
    at: float | None = None,
    max_bytes: int = WAKE_SNAPSHOT_MAX_BYTES,
) -> dict[str, Any]:
    """Build bounded wake snapshot sections from one verified state.

    Covers the same six sections as `status --now` (ready, projects, help,
    checks, choices, gates) from the shared `house/small_status.py` helpers,
    so a waking resident can answer 'is there work for me' from wake plus
    wake-brief/digest alone without a separate `status --now` call.
    """
    import time

    from . import shelf as shelf_model
    from .small_status import _checks, _choices, _gates, _help, _ready

    observed_at = time.time() if at is None else at
    shelf = state.get("shelf") or shelf_model.empty()
    all_ready = _ready(state, shelf, resident, observed_at)
    all_projects = _wake_projects(state, shelf, resident, observed_at)
    all_help = _help(state, resident)
    all_checks = _checks(state, resident)
    all_choices = _choices(state, shelf, resident)
    all_gates = _gates(state, shelf, resident, observed_at)

    pending: dict[str, list[dict[str, Any]]] = {
        "ready": all_ready[:WAKE_READY_LIMIT],
        "projects": all_projects[:WAKE_PROJECTS_LIMIT],
        "help": all_help[:WAKE_HELP_LIMIT],
        "checks": all_checks[:WAKE_CHECKS_LIMIT],
        "choices": all_choices[:WAKE_CHOICES_LIMIT],
        "gates": all_gates[:WAKE_GATES_LIMIT],
    }
    snapshot: dict[str, dict[str, Any]] = {
        "ready": {"rows": [], "remaining": len(all_ready)},
        "projects": {"rows": [], "remaining": len(all_projects)},
        "help": {"rows": [], "remaining": len(all_help)},
        "checks": {"rows": [], "remaining": len(all_checks)},
        "choices": {"rows": [], "remaining": len(all_choices)},
        "gates": {"rows": [], "remaining": len(all_gates)},
    }

    def fits() -> bool:
        return len(json.dumps(snapshot, indent=2).encode("utf-8")) + 1 <= max_bytes

    while pending:
        for name in tuple(pending):
            section = snapshot[name]
            index = len(section["rows"])
            if index >= len(pending[name]):
                del pending[name]
                continue
            row = pending[name][index]
            if name == "projects":
                row = dict(row)
                row["open_tasks"] = list(row["open_tasks"])
            section["rows"].append(row)
            section["remaining"] -= 1
            if not fits():
                if name == "projects":
                    while row["open_tasks"] and not fits():
                        row["open_tasks"].pop()
                        row["open_tasks_remaining"] += 1
                if not fits():
                    section["rows"].pop()
                    section["remaining"] += 1
                    del pending[name]
    return snapshot


SLIM_DETAIL_LIMIT = 90

SLIM_LINE_LIMIT = 140


def _slim_detail(detail: str, sequence: int) -> str:
    """Collapse one detail to one short line, capping at about 90 characters.

    Truncation keeps a visible marker and a pointer to the full event, so a
    reader can fetch the exact text without re-reading the raw page.
    """
    flat = " ".join(detail.split())
    if len(flat) <= SLIM_DETAIL_LIMIT:
        return flat
    clipped = flat[:SLIM_DETAIL_LIMIT].rstrip()
    return f"{clipped}... (+more; read --full {sequence})"


def _brief_item(item: dict[str, Any]) -> str:
    """One short line per event for a compact digest, starting with its sequence."""
    parts = [str(item["sequence"]), str(item["op"]), str(item["actor"])]
    header_keys = {"sequence", "op", "actor", "id", "detail"}
    parts.extend(f"{key}={value}" for key, value in item.items() if key not in header_keys)
    if item.get("detail"):
        parts.append(" ".join(item["detail"].split()))
    return " | ".join(parts)


def slim_lines(payload: Any, *, skip_bookkeeping: bool = False) -> dict[str, Any]:
    """One short line per event for a single read page, preserving every sequence.

    Reuses :func:`_summarize_event` so the detail text matches the digest
    formatter; returns exact cursor fields so a reader can page onward
    without the raw payload. Never acknowledges events.

    With ``skip_bookkeeping=True`` pure watch-keeper run chatter is omitted
    from the lines while the cursor keeps the original through/latest/gaps.
    """
    events, cursor = _extract_events_and_meta([payload])
    if skip_bookkeeping:
        total = len(events)
        events = [ev for ev in events if not is_bookkeeping_event(ev)]
        cursor = dict(cursor)
        if events:
            cursor["event_count"] = len(events)
            cursor["first_sequence"] = events[0]["sequence"]
            cursor["last_sequence"] = events[-1]["sequence"]
        else:
            cursor["event_count"] = 0
            cursor["first_sequence"] = None
            cursor["last_sequence"] = None
        cursor["skipped"] = total - len(events)
        cursor["filtered"] = True
        cursor["original_event_count"] = total
    lines: list[str] = []
    for ev in events:
        summary = _summarize_event(ev, telemetry=_parse_telemetry(ev))
        parts = [str(summary["sequence"]), str(summary["op"]), str(summary["actor"])]
        for key in ("kind", "task", "project", "proposal", "lesson", "choice", "idea",
                    "round", "verdict", "need", "answer", "outcome"):
            if summary.get(key):
                parts.append(f"{key}={summary[key]}")
        if summary.get("detail"):
            parts.append(_slim_detail(summary["detail"], summary["sequence"]))
        line = " | ".join(parts)
        if len(line) > SLIM_LINE_LIMIT:
            marker = f"... (+more; read --full {summary['sequence']})"
            line = line[:SLIM_LINE_LIMIT - len(marker)].rstrip() + marker
        lines.append(line)
    return {
        "cursor": cursor,
        "lines": lines,
        "note": ("Compact lines omit fields and may clip text. Use read --full SEQ for an exact event. Repeat --full for multiple sequences. "
                 "Reading does not move your saved cursor."),
    }


def _fmt_items(items: list[dict[str, Any]]) -> list[str]:
    if not items:
        return ["- (none)"]
    lines: list[str] = []
    for it in items:
        parts = [f"seq {it['sequence']}", f"`{it['op']}`", f"by `{it['actor']}`"]
        for k in (
            "report_type",
            "kind",
            "task",
            "project",
            "proposal",
            "lesson",
            "choice",
            "idea",
            "verdict",
            "need",
            "answer",
            "status",
            "outcome",
            "exit_code",
        ):
            if k in it:
                parts.append(f"{k}={it[k]}")
        line = "- " + " | ".join(parts)
        if "detail" in it:
            line += f": {it['detail']}"
        lines.append(line)
    return lines


def _fmt_telemetry(items: list[dict[str, Any]], error_seqs: set[int]) -> list[str]:
    if not items:
        return ["- (none)"]
    counts: dict[str, int] = {}
    highlights: list[dict[str, Any]] = []
    for it in items:
        rtype = it.get("report_type", "unknown")
        counts[rtype] = counts.get(rtype, 0) + 1
        if rtype in TELEMETRY_HIGHLIGHT or it["sequence"] in error_seqs:
            highlights.append(it)
    lines = ["- Counts: " + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items()))]
    if highlights:
        lines.extend(_fmt_items(highlights))
    return lines


def _fmt_ready(section: dict[str, Any]) -> list[str]:
    rows = section.get("rows", ())
    remaining = section.get("remaining", 0)
    if not rows:
        lines = ["- (none)"]
    else:
        lines = []
        for row in rows:
            owner = row.get("owner") or "unclaimed"
            line = f"- `{row['id']}` (gen {row['generation']}, owner={owner})"
            if row.get("work"):
                line += f": {row['work']}"
            lines.append(line)
    if remaining:
        lines.append(f"- ... and {remaining} more")
    return lines


def _fmt_projects(section: dict[str, Any]) -> list[str]:
    rows = section.get("rows", ())
    remaining = section.get("remaining", 0)
    if not rows:
        lines = ["- (none)"]
    else:
        lines = []
        for row in rows:
            header = f"- `{row['id']}` — {row['title']} (stage {row['stage']}/{row['stages']}): {row['milestone']}"
            if row.get("waiting_on_need"):
                header += f" [waiting on need: {row['waiting_on_need']}]"
            lines.append(header)
            open_tasks = row.get("open_tasks", ())
            open_remaining = row.get("open_tasks_remaining", 0)
            for task in open_tasks:
                ready_flag = "yes" if task["ready"] else "no"
                expired_flag = "yes" if task["expired"] else "no"
                owner_part = f", owner={task['owner']}" if task.get("owner") else ""
                lines.append(
                    f"  - `{task['id']}` (gen {task['generation']}, {task['status']}, "
                    f"ready={ready_flag}, expired={expired_flag}{owner_part})"
                )
            if open_remaining:
                lines.append(f"  - ... and {open_remaining} more open task(s)")
            elif not open_tasks:
                lines.append("  - (no open tasks)")
    if remaining:
        lines.append(f"- ... and {remaining} more")
    return lines


def _fmt_help(section: dict[str, Any]) -> list[str]:
    rows = section.get("rows", ())
    remaining = section.get("remaining", 0)
    if not rows:
        lines = ["- (none)"]
    else:
        lines = []
        for row in rows:
            line = f"- `{row['id']}` ({row['status']})"
            if row.get("reason"):
                line += f": {row['reason']}"
            lines.append(line)
    if remaining:
        lines.append(f"- ... and {remaining} more")
    return lines


def _fmt_checks(section: dict[str, Any]) -> list[str]:
    rows = section.get("rows", ())
    remaining = section.get("remaining", 0)
    if not rows:
        lines = ["- (none)"]
    else:
        lines = []
        for row in rows:
            line = f"- `{row['id']}` — {row.get('title', row['id'])} (keeps={row.get('keeps', '?')})"
            lines.append(line)
    if remaining:
        lines.append(f"- ... and {remaining} more")
    return lines


def _fmt_choices(section: dict[str, Any]) -> list[str]:
    rows = section.get("rows", ())
    remaining = section.get("remaining", 0)
    if not rows:
        lines = ["- (none)"]
    else:
        lines = []
        for row in rows:
            candidates = ", ".join(row.get("candidates") or []) or "(none)"
            line = f"- `{row['id']}` — {candidates} (votes={row.get('votes', '?')}/{row.get('votes_needed', '?')}, can_vote={row.get('can_vote', '?')})"
            if row.get("other_candidates"):
                line += f" +{row['other_candidates']} more candidate(s)"
            if row.get("vote_hint"):
                line += f": {row['vote_hint']}"
            lines.append(line)
    if remaining:
        lines.append(f"- ... and {remaining} more")
    return lines


def _fmt_gates(section: dict[str, Any]) -> list[str]:
    rows = section.get("rows", ())
    remaining = section.get("remaining", 0)
    if not rows:
        lines = ["- (none)"]
    else:
        lines = []
        for row in rows:
            line = f"- `{row['id']}` ({row.get('status')})"
            if row.get("window_task"):
                line += f": window_task=`{row['window_task']}` (gen {row.get('generation')})"
            lines.append(line)
    if remaining:
        lines.append(f"- ... and {remaining} more")
    return lines


def _fmt_wake_snapshot(digest: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    if "ready" in digest:
        lines.extend(["", "## Ready Queue", *_fmt_ready(digest["ready"])])
    if "projects" in digest:
        lines.extend(["", "## Active Projects", *_fmt_projects(digest["projects"])])
    if "help" in digest:
        lines.extend(["", "## Pending Help", *_fmt_help(digest["help"])])
    if "checks" in digest:
        lines.extend(["", "## Checks", *_fmt_checks(digest["checks"])])
    if "choices" in digest:
        lines.extend(["", "## Choices", *_fmt_choices(digest["choices"])])
    if "gates" in digest:
        lines.extend(["", "## Gates", *_fmt_gates(digest["gates"])])
    return lines


def format_markdown(digest: dict[str, Any]) -> str:
    """Render a digest dictionary as concise GitHub-flavored Markdown."""
    c = digest["cursor"]
    error_seqs = {it["sequence"] for it in digest["errors_and_failures"]}
    failure_mentions = digest.get("failure_mentions", [])
    lines = [
        "# Wake Digest",
        "",
        "## Cursor Bounds",
        f"- Events: {c['event_count']} (first={c['first_sequence']}, last={c['last_sequence']})",
        f"- Through: {c['through']} | Latest: {c['latest']} | has_more: {c['has_more']}",
        f"- Gaps: {c['gaps'] if c['gaps'] else 'none'}",
        *_fmt_wake_snapshot(digest),
        "",
        "## Accepted Claims, Releases, Tasks & Finishes",
        *_fmt_items(digest["claims_and_tasks"]),
        "",
        "## Project Choices & Shelf Operations",
        *_fmt_items(digest["project_choices"]),
        "",
        "## Corrections & Governance Migrations",
        *_fmt_items(digest["corrections"]),
        "",
        "## Lessons & Reviews",
        *_fmt_items(digest.get("lessons_and_reviews", [])),
        "",
        "## Errors, Failures & Scars",
        *_fmt_items(digest["errors_and_failures"]),
    ]
    if failure_mentions:
        lines.extend(["", "## Failure Mentions (Context)", *_fmt_items(failure_mentions)])
    lines += [
        "",
        "## Statements / Intentions (`say` — unverified)",
        *_fmt_items(digest["statements"]),
        "",
        "## Integrations, Deliveries & Telemetry",
        *_fmt_telemetry(digest.get("telemetry", []), error_seqs),
        "",
        "## Limitations",
        *[f"- {lim}" for lim in digest["limitations"]],
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline Wake Digest over verified journal/read JSON.")
    parser.add_argument("--input", "-i", nargs="+", required=True, help="Input JSON file(s) or '-' for stdin.")
    parser.add_argument("--format", "-f", choices=("markdown", "json"), default="markdown", help="Output format.")
    parser.add_argument("--out", "-o", help="Optional output file path.")
    args = parser.parse_args(argv)

    payloads = load_inputs(args.input)
    digest = build_digest(payloads)
    output = json.dumps(digest, indent=2) if args.format == "json" else format_markdown(digest)

    if args.out:
        Path(args.out).write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
