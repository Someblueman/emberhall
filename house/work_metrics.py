"""Assignment opportunities and measured mailbox intervals, never inferred effort."""
from __future__ import annotations

import json
import math
import os
import re

from . import mailbox
from .life import CONTROLLER
from .staffing import helper

WINDOW = 32
ASSIGNMENT_PREFIX = "house-assignment-v1 "
WAIT_PREFIX = "house-mailbox-time-v1 "
LANES = {"work", "review", "explore"}
REASONS = {"balanced", "requested-provider", "preferred-unavailable", "direct"}


def lane(run: dict, requests: dict) -> str:
    if "explore_generation" in run:
        return "explore"
    if helper(run):
        return run["mode"]
    request = requests.get(run.get("help_request"), {})
    return "review" if "review_run" in request else "work"


def counts(state: dict, selected_lane: str, kinds: tuple) -> dict:
    life = state.get("life", {})
    recent = sorted((r for r in life.get("runs", {}).values()
                     if not helper(r) and lane(r, life.get("requests", {})) == selected_lane),
                    key=lambda r: r["started_sequence"])[-WINDOW:]
    return {kind: sum(r["agent"] == kind for r in recent) for kind in kinds}


def seconds(intervals: list[tuple[float, float]]) -> float:
    """Union overlapping requests so parallel calls cannot double-count a run."""
    total, end = 0.0, float("-inf")
    for start, stop in sorted(intervals):
        total += max(0, stop - max(start, end))
        end = max(end, stop)
    return total


def finite(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def is_rejection(argv) -> bool:
    """True for an explicit rejection request, without reading its reason or target.

    A rejection request is ``integrate TARGET --reject REASON``. Only the
    command and the flag select it; the target and reason never enter any
    returned aggregate.
    """
    if not isinstance(argv, list) or not argv or argv[0] != "integrate":
        return False
    return any(isinstance(arg, str) and (arg == "--reject" or arg.startswith("--reject="))
               for arg in argv[1:])


def waiting(private, run: str, start: float, end: float, *, explorer: bool = False) -> dict:
    """Count completed, timestamped receipts from the live mailbox or its verified archive.

    Alongside the whole-run counters, a bounded aggregate times explicit
    rejection requests (``integrate TARGET --reject REASON``). ``rejection_seconds``
    is the union wait of all measured rejection replies (successful or not);
    the counts split them into successful replies (``ok`` is true), other
    replies (a reply that errored), unfinished requests (queued but never
    answered), and unmeasurable ones (answered without usable timestamps, or
    answered with an unreadable target flag). No reason, target, raw
    argument or reply text is returned.

    Explorer read pickups group successful timed read receipts by their
    originating request. A batch can prepare several replies in one pickup.
    The grouping is omitted when a counted reply lacks origin metadata.
    """
    intervals, voluntary, rejection_intervals = [], [], []
    measured = unknown = 0
    rejection_ok = rejection_failed = rejection_unfinished = rejection_unmeasured = 0
    journal_reads = 0
    journal_result_bytes = 0
    journal_pickups = set()
    pickup_provenance_complete = True
    try:
        with mailbox.directory(private, run, "mailbox") as directory:
            for name in os.listdir(directory):
                if not name.endswith(".json") or not mailbox.ID.fullmatch(name[:-5]):
                    continue
                try:
                    item = mailbox.read_json(directory, name, mailbox.MAX_REQUEST + mailbox.MAX_RESPONSE)
                    if not isinstance(item, dict):
                        raise ValueError("invalid saved mailbox receipt")
                    begin, stop = item.get("queued_at"), item.get("response_ready_at")
                    request = item.get("request", {})
                    argv = request.get("argv") if isinstance(request, dict) else None
                    rejection = is_rejection(argv)
                    if "response" not in item:
                        unknown += 1
                        if rejection:
                            rejection_unfinished += 1
                        continue
                    if (not finite(begin) or not finite(stop) or stop < begin):
                        unknown += 1
                        if rejection:
                            rejection_unmeasured += 1
                        continue
                    measured += 1
                    interval = (max(start, begin), min(end, stop))
                    in_window = interval[1] >= interval[0]
                    if in_window:
                        intervals.append(interval)
                        if isinstance(argv, list) and argv[:1] == ["wait"]:
                            voluntary.append(interval)
                        if rejection:
                            rejection_intervals.append(interval)
                        if (explorer and isinstance(argv, list) and argv
                                and isinstance(argv[0], str) and argv[0] in mailbox.LIGHT_COMMANDS):
                            reply = item["response"]
                            if isinstance(reply, dict) and reply.get("ok") is True:
                                size = reply.get("result_bytes") if reply.get("omitted_read_body") is True else None
                                if "result" in reply:
                                    size = len(json.dumps(reply["result"]).encode())
                                if type(size) is int and 0 <= size <= mailbox.MAX_RESPONSE:
                                    journal_reads += 1
                                    journal_result_bytes += size
                                    batch_id = item.get("read_batch", "")
                                    if batch_id is None:
                                        journal_pickups.add(("direct", name))
                                    elif isinstance(batch_id, str) and mailbox.ID.fullmatch(batch_id):
                                        journal_pickups.add(("batch", batch_id))
                                    else:
                                        pickup_provenance_complete = False
                    if rejection:
                        response = item.get("response")
                        if isinstance(response, dict) and response.get("ok") is True:
                            rejection_ok += 1
                        else:
                            rejection_failed += 1
                except mailbox.ERRORS:
                    unknown += 1
            # A sweep may have renamed the directory and removed files while
            # this descriptor was open. Replace any partial scan with the archive.
            read_archive = not mailbox.mailbox_directory_is_current(private, run, directory)
    except FileNotFoundError:
        read_archive = True
    except OSError:
        return {"run": run, "unavailable": True}
    if read_archive:
        archive_dir = mailbox.archive_dir_for_closed_run(private, run)
        if archive_dir is not None:
            from . import mailbox_archive
            return mailbox_archive.waiting_from_archive(archive_dir, run, start, end)
    reading = {"journal_read_replies": journal_reads, "journal_read_result_bytes": journal_result_bytes}
    if pickup_provenance_complete:
        reading["journal_read_pickups"] = len(journal_pickups)
    return {"run": run, "mailbox_seconds": seconds(intervals),
            "voluntary_seconds": seconds(voluntary), "measured_requests": measured,
            "unmeasured_requests": unknown, "rejection_seconds": seconds(rejection_intervals),
            "rejection_successful_requests": rejection_ok,
            "rejection_failed_requests": rejection_failed,
            "rejection_unfinished_requests": rejection_unfinished,
            "rejection_unmeasured_requests": rejection_unmeasured,
            **(reading if explorer and not read_archive else {})}


def observe_wait(record, private, run: str, item: dict, elapsed: float) -> None:
    request = f"home-{run}-mailbox-time"
    if request in record.read_state()["receipts"]:
        return
    observation = waiting(private, run, item["started_at"], item["started_at"] + elapsed,
                          explorer="explore_generation" in item)
    record.append("say", CONTROLLER, {"text": WAIT_PREFIX + json.dumps(observation, sort_keys=True)}, request)


def public_observation(event: dict, runs: dict) -> None:
    """Whitelist controller metrics only; arbitrary messages never enter the page."""
    if event["op"] != "say" or event["actor"] != CONTROLLER:
        return
    text = event["data"].get("text", "")
    prefix = next((p for p in (ASSIGNMENT_PREFIX, WAIT_PREFIX) if text.startswith(p)), None)
    if prefix is None:
        return
    try:
        value = json.loads(text[len(prefix):])
        if not isinstance(value, dict) or not isinstance(value.get("run"), str):
            return
        run = runs.get(value["run"])
        if run is None:
            return
        if prefix == ASSIGNMENT_PREFIX:
            if value.get("lane") in LANES and value.get("reason") in REASONS:
                run["assignment"] = {k: value[k] for k in ("lane", "reason")}
                if value.get("requested_agent") in {"codex", "opencode", "muse", "agy"}:
                    run["assignment"]["requested_agent"] = value["requested_agent"]
                request = value.get("help_request")
                if isinstance(request, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}", request):
                    run["assignment"]["help_request"] = request
        else:
            keys = ("mailbox_seconds", "voluntary_seconds", "measured_requests", "unmeasured_requests")
            rejection_keys = ("rejection_seconds", "rejection_successful_requests",
                              "rejection_failed_requests", "rejection_unfinished_requests",
                              "rejection_unmeasured_requests")
            if (all(finite(value.get(k)) for k in keys) and
                    value["voluntary_seconds"] <= value["mailbox_seconds"] and
                    all(type(value[k]) is int for k in keys[2:])):
                waiting = {k: value[k] for k in keys}
                # Old observations predate the rejection aggregate; default
                # the new counters to zero instead of dropping the record.
                rejection = {k: value.get(k, 0) for k in rejection_keys}
                if (finite(rejection["rejection_seconds"]) and
                        all(type(rejection[k]) is int and rejection[k] >= 0
                            for k in rejection_keys[1:]) and
                        rejection["rejection_seconds"] <= value["mailbox_seconds"] and
                        (rejection["rejection_successful_requests"] +
                         rejection["rejection_failed_requests"]) <= value["measured_requests"] and
                        (rejection["rejection_unfinished_requests"] +
                         rejection["rejection_unmeasured_requests"]) <= value["unmeasured_requests"]):
                    waiting.update(rejection)
                    run["waiting"] = waiting
    except (ValueError, TypeError):
        return
