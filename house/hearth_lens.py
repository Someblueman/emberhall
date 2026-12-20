#!/usr/bin/env python3
"""Bounded lifecycle views over the house's existing verified Git reader."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
from heapq import nlargest
import json
import math
import sys

from house.record import Record


REPORT_PREFIXES = (
    "house-home-result-v1 ", "house-integration-v1 ",
    "house-assignment-v1 ", "house-mailbox-time-v1 ",
)
FIELDS = (
    "kind", "task", "project", "run", "resident", "request", "help_request",
    "review_run", "agent", "model", "outcome", "exit_code", "status", "ready",
    "through", "expect", "target_resident",
)
LINK_FIELDS = (("run", "run"), ("request", "request"),
               ("help_request", "request"), ("review_run", "run"))


def event_data(event: dict) -> dict:
    """Recognize typed supervisor reports; ordinary speech stays ordinary speech."""
    op = event["op"]
    data = event["data"]
    if op != "say":
        return data
    text = data.get("text", "")
    # Fast reject: most say events are ordinary speech, not supervisor reports.
    # Supervisor reports all start with "house-" (see REPORT_PREFIXES).
    if not text.startswith("house-"):
        return data
    for prefix in REPORT_PREFIXES:
        if text.startswith(prefix):
            try:
                report = json.loads(text[len(prefix):])
            except ValueError:
                break
            if isinstance(report, dict):
                return report
            break
    return data


def matching_events(events: list[dict], *, task: str | None, resident: str | None) -> dict:
    """Index explicit links and infer claim expiries in one pass over verified events."""
    matches: dict = {}
    entries_by_link: dict = {}
    edges: dict = {}
    pending: list = []
    leases: dict = {}
    run_residents: dict = {}
    last_run_finish: dict = {}

    # Local bindings for the hot loop.
    task_local = task
    resident_local = resident
    link_fields = LINK_FIELDS
    # Use dict.setdefault-style indexing to avoid defaultdict function-call overhead.
    for sequence, event in enumerate(events, 1):
        op = event["op"]
        actor = event["actor"]
        data = event_data(event)
        # Quick direct check without extra dict.get for resident path.
        if task_local is not None:
            direct = data.get("task") == task_local or (resident_local is not None and actor == resident_local)
        else:
            direct = resident_local is not None and actor == resident_local
        expiry = None

        if op == "claim":
            prior = leases.get(data["task"])
            if prior is not None:
                owner, lease_sequence, until = prior
                if lease_sequence > last_run_finish.get(owner, 0) and until <= event["at"]:
                    expiry = {"kind": "expired lease before reclaim", "generation": int(data["expect"]),
                              "lease_until": until, "compared_at": event["at"],
                              "basis": "clock inference, not a recorded expiry event or process observation"}
        if op in ("claim", "renew"):
            leases[data["task"]] = (actor, sequence, event["at"] + data["seconds"])
        elif op in ("release", "finish"):
            leases.pop(data["task"], None)
        elif op == "life":
            kind = data.get("kind")
            if kind == "help":
                request = ("request", data["request"])
                if direct:
                    pending.append(request)
                review_run = data.get("review_run")
                if review_run:
                    key = ("run", review_run)
                    lst = edges.get(key)
                    if lst is None:
                        edges[key] = [request]
                    else:
                        lst.append(request)
            elif kind == "run-start":
                run = ("run", data["run"])
                run_residents[data["run"]] = data["resident"]
                if ((task_local is not None and data.get("task") == task_local)
                        or (resident_local is not None and data["resident"] == resident_local)):
                    pending.append(run)
                help_request = data.get("help_request")
                if help_request:
                    request = ("request", help_request)
                    lst = edges.get(request)
                    if lst is None:
                        edges[request] = [run]
                    else:
                        lst.append(run)
                    lst = edges.get(run)
                    if lst is None:
                        edges[run] = [request]
                    else:
                        lst.append(request)
            elif kind == "run-finish":
                # A supervised exit releases all of this resident's claims at once.
                owner = run_residents.pop(data["run"])
                last_run_finish[owner] = sequence

        entry = (event, data, expiry)
        if direct:
            matches[sequence] = entry
        # Index explicit links only when present; fastest path skips
        # most events which carry no link fields.
        for field, kind in link_fields:
            # `field in data` is faster than `data.get` for missing keys
            # and avoids creating None entries.
            if field not in data:
                continue
            value = data[field]
            if type(value) is str:
                key = (kind, value)
                lst = entries_by_link.get(key)
                if lst is None:
                    entries_by_link[key] = [(sequence, entry)]
                else:
                    lst.append((sequence, entry))

    # A later run can connect earlier rows, including on pages before that run.
    visited = set()
    while pending:
        link = pending.pop()
        if link not in visited:
            visited.add(link)
            matches.update(entries_by_link.get(link, ()))
            pending.extend(edges.get(link, ()))
    return matches


def utc(at: float) -> str:
    try:
        return datetime.fromtimestamp(at, timezone.utc).isoformat(timespec="seconds")
    except (ValueError, OverflowError, OSError):
        return "outside datetime range"


def row(event: dict, sequence: int, data: dict) -> dict:
    result = {"sequence": sequence, "id": event["id"], "at": event["at"],
              "time_utc": utc(event["at"]), "op": event["op"], "actor": event["actor"]}
    # Do not expose artifact contents, fencing tokens, paths or arbitrary report keys.
    result["fields"] = {}
    for key in FIELDS:
        value = data.get(key)
        if isinstance(value, str):
            result["fields"][key] = value[:180]
            if len(value) > 180:
                result.setdefault("fields_truncated", []).append(key)
        elif value is None or type(value) in (bool, int) or (type(value) is float and math.isfinite(value)):
            if key in data:
                result["fields"][key] = value
    if event["op"] in ("claim", "ready", "withdraw"):
        result["fields"]["generation"] = data["expect"] + 1
    if event["op"] in ("claim", "renew"):
        result["fields"]["lease_until"] = event["at"] + data["seconds"]
    for key in ("title", "text", "note", "result", "reason"):
        if isinstance(data.get(key), str):
            text = data[key]
            result["detail"] = text[:180]
            result["detail_truncated"] = len(text) > 180
            break
    return result


def _assemble_trace(state: dict, head: str, verified_events: int, shown: list[dict], *,
                    matching_total: int, matching_before: int,
                    task: str | None = None, resident: str | None = None) -> dict:
    omitted = matching_before - len(shown)
    summary = None
    if task is not None and task in state["tasks"]:
        item = state["tasks"][task]
        status = item["status"]
        if status == "claimed":
            status = ("lease expired; fate unconfirmed" if item["until"] <= state["at"]
                      else "recorded claim")
        summary = {"title": item["title"], "status": status, "owner": item["owner"],
                   "generation": item["generation"], "lease_until": item["until"]}
        if "ready" in item:
            summary["declared_ready"] = item["ready"]
    if resident is not None and resident in state["residents"]:
        item = state["residents"][resident]
        summary = {"name": item["name"], "recorded_awake": item["awake"],
                   "saved_cursor": item["cursor"]}
    return {
        "selector": {"task" if task is not None else "resident": task or resident},
        "source": {"journal_head": head, "house_id": state["house_id"],
                   "verified_events": verified_events, "observation_at": state["at"],
                   "observation_utc": utc(state["at"])},
        "summary_at_head": summary,
        "page": {"matching_total": matching_total, "matching_before": matching_before,
                 "shown": len(shown), "omitted_earlier": omitted,
                 "excluded_at_or_after_before": matching_total - matching_before,
                 "next_before": shown[0]["sequence"] if omitted else None},
        "events": shown,
        "limitations": [
            "Snapshot of recorded events, not live process or task availability proof.",
            "Summary and lease expiry use the full verified head time, even on older pages.",
            "Explicit task/help/run links only; prose mentions and implicit relationships are excluded.",
            "Speech is a report, not an accepted operation. Details may be shortened; use raw event IDs.",
            "A filtered view does not acknowledge omitted or unseen events or change a saved cursor.",
        ],
    }


def build_trace(state: dict, events: list[dict] | None, head: str, *, task: str | None = None,
                resident: str | None = None, limit: int = 40, before: int | None = None,
                indexed: dict | None = None) -> dict:
    """Format verified events (or pre-indexed page events); before pages rows, not state."""
    if (task is None) == (resident is None):
        raise ValueError("select exactly one task or resident")
    if not 1 <= limit <= 200 or (before is not None and before < 1):
        raise ValueError("limit must be 1..200 and before must be positive")
    if indexed is not None:
        shown = []
        expiries = indexed["expiries"]
        page_events = indexed["page_events"]
        for sequence in indexed["page_sequences"]:
            event = page_events[sequence]
            item = row(event, sequence, event_data(event))
            expiry = expiries.get(str(sequence))
            if expiry is not None:
                item["inference"] = dict(expiry)
            shown.append(item)
        return _assemble_trace(state, head, indexed["verified_events"], shown,
                               matching_total=indexed["matching_total"],
                               matching_before=indexed["matching_before"],
                               task=task, resident=resident)
    assert events is not None
    matches = matching_events(events, task=task, resident=resident)
    eligible = [sequence for sequence in matches if before is None or sequence < before]
    shown = []
    for sequence in reversed(nlargest(limit, eligible)):
        event, data, expiry = matches[sequence]
        item = row(event, sequence, data)
        if expiry is not None:
            item["inference"] = expiry
        shown.append(item)
    return _assemble_trace(state, head, len(events), shown,
                           matching_total=len(matches), matching_before=len(eligible),
                           task=task, resident=resident)


def format_text(trace: dict) -> str:
    source, page = trace["source"], trace["page"]
    lines = ["Hearth Lens " + json.dumps(trace["selector"]),
             f"Verified head {source['journal_head']} through {source['verified_events']} "
             f"at {source['observation_utc']}",
             "Summary at that head: " + json.dumps(trace["summary_at_head"], ensure_ascii=True),
             f"Showing {page['shown']} of {page['matching_before']} matching rows before this bound; "
             f"{page['omitted_earlier']} earlier omitted; "
             f"{page['excluded_at_or_after_before']} excluded by --before."]
    if page["next_before"] is not None:
        lines.append(f"Older matching rows: --before {page['next_before']}")
    for item in trace["events"]:
        lines.append(json.dumps(item, ensure_ascii=True, separators=(",", ":")))
    lines.extend("Note: " + note for note in trace["limitations"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".", help="existing house repository; never restores or founds one")
    selector = parser.add_mutually_exclusive_group(required=True)
    selector.add_argument("--task")
    selector.add_argument("--resident")
    parser.add_argument("--limit", type=int, default=40, help="newest matching rows, 1..200")
    parser.add_argument("--before", type=int, help="exclusive sequence bound for older matching rows")
    parser.add_argument("--json", action="store_true", help="structured bounded output")
    args = parser.parse_args(argv)
    try:
        if not 1 <= args.limit <= 200 or (args.before is not None and args.before < 1):
            raise ValueError("limit must be 1..200 and before must be positive")
        if args.task == "" or args.resident == "":
            raise ValueError("selector must not be empty")
        trace = Record(args.repo).read_lens_trace(task=args.task, resident=args.resident,
                                                  limit=args.limit, before=args.before)
        print(json.dumps(trace, ensure_ascii=True) if args.json else format_text(trace))
    except (ValueError, OSError, KeyError) as error:
        print("Hearth Lens: " + str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
