"""One continuous coordinator; real resident processes, private rooms, durable outcomes."""
from __future__ import annotations

import argparse
from collections.abc import Callable
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime
import errno
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
from threading import Thread
import time
import uuid

from . import building, daughter_policy, home_work, inbox, mailbox, mailbox_jobs, project_work, providers, staffing, work_metrics
from . import coordinator_timing, explorer_findings, review_discovery, run_transcripts, service_trace
from . import source_delivery
from .life import (CONTROLLER, NOTES, SLIM_DOOR_WITNESS, waiting_notes, PROBE_SECONDS, latest_run, lived, model_available, open_models, provider_available, requested,
                   quota_rest, return_eligible, unknown_rest, validate_candidate_wake, workload)
from .record import Record
from .review_probe_cache import ProbeCache
from .wake_policy import active_policy, active_prompt
from .watch import group_members, group_stopped, kill_group
from .watch_recovery import file_identity, source_head

RESULT_PREFIX = "house-home-result-v1 "
KINDS = ("codex", "opencode", "muse", "agy")


LOW_DISK_BYTES = 15 * 2**30    # Steward, 3 December: keep this much disk free
# Steward, 6 December: high swap is reported, never a pause. Clearing it needs the Steward at the
# Mac (restart fseventsd or reboot), so a pause would leave the house idle until they return.
HIGH_SWAP_BYTES = 8 * 2**30
FSEVENTSD_NOTE_BYTES = 3 * 2**30


def swap_used() -> int | None:
    try:
        result = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True,
                                text=True, check=True, timeout=5)
        used = re.search(r"\bused\s*=\s*([0-9]+(?:\.[0-9]+)?|\.[0-9]+)"
                         r"\s*([KMGTPE]?)(?:i?B)?(?=\s*(?:[a-z]+\s*=|\(|$))",
                         result.stdout, re.IGNORECASE)
        if used:
            power = ("", "K", "M", "G", "T", "P", "E").index(used[2].upper())
            return int(float(used[1]) * 1024**power)
    except (OSError, ValueError, OverflowError, subprocess.SubprocessError):
        pass
    return None


def fseventsd_rss() -> int | None:
    try:
        result = subprocess.run(["ps", "-axo", "rss=,comm="], capture_output=True,
                                text=True, check=True, timeout=5)
        rss = 0
        for line in result.stdout.splitlines():
            fields = line.split(None, 1)
            if len(fields) == 2 and os.path.basename(fields[1].strip()) == "fseventsd":
                rss = max(rss, int(fields[0]) * 1024)
        return rss
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def write_private(path: Path, value: dict) -> None:
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w") as output:
        os.chmod(temporary, 0o600)
        json.dump(value, output, sort_keys=True)
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, path)


@contextmanager
def single_coordinator(private: Path):
    private.mkdir(mode=0o700, parents=True, exist_ok=True)
    private.chmod(0o700)
    with (private / "coordinator.lock").open("a+b") as lock:
        os.chmod(lock.name, 0o600)
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("a household coordinator is already running") from None
        yield


def _stalled_projects(record: Record, state: dict, at: float, *, owner: str | None = None) -> dict:
    # Modern replay already maintains project progress. Only pre-migration
    # histories need the legacy calculation over the verified event prefix.
    events = []
    if (providers.efficiency_changed(state)
            and not providers.council_stalls_changed(state)
            and not project_work.staged_milestones(state)):
        _, events, _ = record.read_events_slice(0, state["sequence"])
    return project_work.stalled_projects(state, events, at, owner=owner)


def _run_events(record: Record, state: dict, run: str, *, from_start: bool = False):
    window = home_work.run_event_window(state["life"]["runs"][run], from_start=from_start)
    if window is None:
        return state, [], 1
    start, end = window
    current, events, _ = record.read_events_slice(start, end)
    return current, events, start + 1


def inspect(record: Record) -> dict:
    from .source_delivery import deferred_reviews
    state, _, head = record.read_events_slice(0, 0)
    life = state.get("life", {})
    active = [{"run": key, "resident": value["resident"], "agent": value["agent"],
               "model": value["model"], "started_at": value["started_at"],
               "launched": "pgid" in value, "helper": staffing.helper(value)}
              for key, value in life.get("runs", {}).items() if value["status"] == "active"]
    limits = staffing.capacity(state)
    at = max(time.time(), state["at"])
    status = {"head": head, "recorded_active": active, "capacity": limits["total_limit"], "staffing": limits,
            "admissions": state.get("maintenance", {}).get("admissions"),
            "budgets": life.get("budgets", {}), "pending_help": [key for key, value in
            life.get("requests", {}).items() if value["status"] == "pending"
            and ("review_run" in value or state["tasks"].get(value.get("task"), {}).get("status") != "withdrawn")],
            "workload": workload(state, at),
            "note": "Recorded lifecycle, not a claim that every process is currently alive."}
    if providers.help_backoff_changed(state):
        status["deferred_reviews"] = deferred_reviews(record, state, at)
        status["workload"] = review_demand(state, status["workload"], record.common / "house-home",
                                           False, status["deferred_reviews"])
    if providers.efficiency_changed(state) or providers.council_stalls_changed(state) or project_work.staged_milestones(state):
        status["stalled_projects"] = _stalled_projects(record, state, at)
    return status


def _deferred_signature(record, state: dict, at: float) -> str:
    """Fingerprint the live inputs to a tick's deferred review decision."""
    from .source_delivery import review_target

    life = state.get("life", {})
    requests = life.get("requests", {})
    runs = life.get("runs", {})
    tasks = state.get("tasks", {})
    backoff = providers.help_backoff_changed(state)
    pending = {key: item.get("review_run") for key, item in requests.items()
               if item.get("status") == "pending" and "review_run" in item}
    if not pending:
        return ""  # The empty queue always has the same deferred result.

    assigned = {key: [target, item.get("run")] for key, item in requests.items()
                if item.get("status") == "assigned" and (target := review_target(item, tasks))}
    assigned_runs = {run for _, run in assigned.values()}
    active = {}
    attempts = {}
    for run_id, run in runs.items():
        if run["status"] == "active":
            task_target = review_target(run, tasks)
            if "review" in run or task_target or run_id in assigned_runs:
                review = run.get("review") or {}
                deadline = review.get("deadline")
                active[run_id] = [run.get("started_sequence"), run.get("resident"), run.get("task"),
                                  task_target, review.get("target"), deadline,
                                  deadline is not None and at >= deadline,
                                  "expired_at" in review, "outcome" in review]
        elif backoff and (key := run.get("help_request")) in pending:
            count, last_end = attempts.get(key, (0, 0))
            attempts[key] = (count + 1, max(last_end, run["ended_at"]))
    retry = {}
    for key in pending:
        count, last_end = attempts.get(key, (0, 0))
        retry_at = last_end + 3 * 3600 * (2 ** min(count - 2, 3)) if count >= 2 else 0
        retry[key] = [count, retry_at if at < retry_at else None]

    def file_digest(run: str) -> list:
        digests = []
        for name in ("integration.json", "contribution.json"):
            try:
                digests.append(hashlib.sha256(
                    (record.common / "house-home" / run / name).read_bytes()).hexdigest())
            except OSError:
                digests.append(None)
        return digests

    # Pending targets and their direct prerequisites are the only source rooms
    # and receipts the deferred review check consults.
    pending_targets = set(pending.values())
    prerequisites = {prerequisite["run"] for target in pending_targets
                     if (prerequisite := runs.get(target, {}).get("source_prerequisite"))}
    file_runs = sorted(run for run in pending_targets | prerequisites if run)
    source_fields = ("status", "resident", "started_sequence", "workspace", "source_head",
                     "source_prerequisite")
    sources = {run: [row.get(field) for field in source_fields]
               for run in file_runs if (row := runs.get(run)) is not None}
    ref_stamp = []
    for name in ("refs/heads/main", "packed-refs"):
        try:
            stamp = os.stat(record.root / ".git" / name)
            ref_stamp.append([stamp.st_mtime_ns, stamp.st_size])
        except OSError:
            ref_stamp.append(None)
    projection = {
        "backoff": backoff,
        "migrations": sorted(state.get("maintenance", {}).get("migrations", [])),
        "workspace_layout": state.get("maintenance", {}).get("workspace_layout_sequence"),
        "pending": pending,
        "assigned": assigned,
        "active": active,
        "sources": sources,
        "residents": sorted(state.get("residents", {})),
        "retry": {key: retry[key] for key in sorted(retry)},
        "files": {run: file_digest(run) for run in file_runs},
        "refs": ref_stamp,
    }
    canonical = json.dumps(projection, sort_keys=True, separators=(",", ":"),
                           default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _cached_deferred(record, state: dict, at: float, probe, cache: dict) -> dict:
    """Share one deferred-review scan across a coordinator round while inputs hold."""
    from .source_delivery import deferred_reviews
    signature = _deferred_signature(record, state, at)
    if signature in cache:
        return cache[signature]
    result = deferred_reviews(record, state, at, evidence_wait=probe)
    # Evidence probes already memoize their first answer for the tick.
    # Cache under the inputs observed before scanning. If a receipt or ref
    # changes during the scan, the next lookup must compute a new decision.
    cache.clear()
    cache[signature] = result
    return result


def choose_provider(state: dict, now: float, preferred: str | None = None, *,
                    exploring: bool = False, reviewing: bool = False, ballot_task: dict | None = None,
                    tied_families: list[str] | None = None, excluded=()) -> str | None:
    """Choose the established rotation winner. On a balanced pick, optionally collect its peers."""
    life = state.get("life", {})
    daughter = daughter_policy.profile(state)
    kinds = (daughter["agent"],) if daughter is not None else KINDS
    available = [kind for kind in kinds if kind not in excluded and provider_available(state, kind, now)
                 and (kind != "codex" or staffing.codex_room(state))]
    if ballot_task is not None:
        from . import ballot_work
        choice = state["shelf"]["choices"][ballot_task["ballot_choice"]]
        if choice["status"] == "open":
            available = [kind for kind in available if any(
                ballot_work.eligible(state, ballot_task, resident)
                and any(not staffing.helper({"agent": kind, "model": model}) and
                        return_eligible(state, resident, kind, model, now)
                        and model_available(state, kind, model, now) for model in providers.MODELS[kind])
                for resident in state["residents"])]
    if exploring:
        different = [kind for kind in available if kind != state.get("shelf", {}).get("last_kind")]
        available = different or available
    if preferred in available:
        return preferred
    if not available:
        return None
    runs = [r for r in life.get("runs", {}).values() if not staffing.helper(r)]
    counts = work_metrics.counts(state, "explore" if exploring else "review" if reviewing else "work", KINDS)
    share = provider_shares(state, now)
    active = {kind: sum(run["agent"] == kind and run["status"] == "active" for run in runs) for kind in KINDS}
    # A family is busy once it holds as many runs as its share allows: one each, more for Codex
    # while it carries routes that are resting on a quota.
    priority = {kind: (active[kind] >= max(1, math.ceil(share[kind])),
                       counts[kind] / share[kind] if share[kind] else math.inf) for kind in available}
    best = min(priority.values())
    tied = [kind for kind in available if priority[kind] == best]
    if tied_families is not None:
        tied_families.extend(tied)
    # tied retains KINDS order, the final tie-break when last-start sequences match.
    return min(tied, key=lambda kind: max(
        (run["started_sequence"] for run in runs if run["agent"] == kind), default=0))


@dataclass(frozen=True)
class TaskParity:
    """The task generation and family shortlist seen by tick before admission."""
    task: str
    generation: int
    families: tuple[str, ...]

    def applies_at_admission(self, record: Record, state: dict, sequence: int) -> bool:
        task = state["tasks"].get(self.task, {})
        if task.get("generation") != self.generation or task.get("status") in {"done", "withdrawn"}:
            return False
        # Ordinary help need not bind a generation on run-start. Look only at
        # changes before that receipt, even if another claim followed it.
        if sequence == state["sequence"] + 1:
            return True
        _, events, _ = record.read_events_slice(state["sequence"], sequence - 1)
        return not any(event["op"] in {"ready", "withdraw", "claim", "finish", "release"}
                       and event["data"].get("task") == self.task
                       for event in events)


def provider_shares(state: dict, now: float) -> dict:
    """Each family's share of starts. One each, until a quota rests some of a family's routes:
    then that family keeps the fraction still open and Codex, which has far more room, takes the rest."""
    share = {kind: 1.0 for kind in KINDS}
    if not quota_rest(state) or not provider_available(state, "codex", now):
        return share
    for kind in KINDS:
        rests = state.get("life", {}).get("model_budgets", {}).get(kind)
        if kind == "codex" or not rests:
            continue
        open_now = len(open_models(state, kind, now)) / len(providers.rotation(state, kind))
        share[kind] = open_now
        share["codex"] += 1 - open_now
    return share


# Double-stat validated cache of terminal integration receipts. Live stat
# identity checks catch edits or removals, so LRU needs no 300s expiry cliff.
_TERMINAL_RECEIPTS = ProbeCache(max_entries=16384, ttl_seconds=float("inf"))


def _terminal_receipt_stamp(contribution: Path) -> tuple | None:
    try:
        return (file_identity(contribution.with_name("integration.json").stat()),
                file_identity(contribution.stat()))
    except OSError:
        return None


def pending_contributions(private: Path, *, requests: dict | None = None,
                          skip_unreadable: bool = False) -> list[dict]:
    if requests is not None:
        runs = review_discovery.request_review_runs(requests)
        candidates, _ = review_discovery.pending_for_runs(
            private, runs, skip_unreadable=skip_unreadable, terminal_cache=_TERMINAL_RECEIPTS,
        )
        return candidates
    candidates, _ = review_discovery.scan_all_runs(
        private, skip_unreadable=skip_unreadable, terminal_cache=_TERMINAL_RECEIPTS,
    )
    return candidates


def review_demand(state: dict, demand: dict, private: Path, busy: bool, deferred=()) -> dict:
    """Filter review demand before choosing a help request or other work."""
    from .source_delivery import active_reviewers, review_result, review_target
    from .providers import routes_changed
    # Since the Steward's migration of 30 November a reviewer may start while another review integrates: its
    # own integration waits its turn for the integration lock.
    holding = busy and not routes_changed(state)
    tasks = state["tasks"]
    reviewers = active_reviewers(state)
    runs = state.get("life", {}).get("runs", {})
    install_wait = project_work.install_wait(state)

    def blocked(item):
        target = review_target(item, tasks)
        if target is None:
            return False
        author = runs.get(target, {}).get("resident")
        return (target in reviewers or holding or
                (install_wait and author is not None and item.get("target_resident") == author) or
                review_result(private, target))

    demand["pending_help"] = [key for key in demand["pending_help"]
        if key not in deferred and not blocked(state["life"]["requests"][key])]
    demand["ready_tasks"] = [key for key in demand["ready_tasks"]
        if not blocked(tasks[key])]
    from . import ballot_work
    demand["uncovered_task_ids"] = ballot_work.uncovered(state, demand["ready_tasks"], demand["idle_residents"])
    demand["uncovered_tasks"] = len(demand["uncovered_task_ids"])
    capacity = staffing.capacity(state)
    demand["wanted_starts"] = min(demand["wanted_starts"], max(
        capacity["baseline"] - capacity["regular"], len(demand["pending_help"])
        + demand["uncovered_tasks"] + len(demand.get("planning_projects", ()))
        + (demand["explore_generation"] is not None)))
    return demand


def building_turn(state: dict, at: float, demand: dict, *, ordinary: bool, helpers: bool) -> dict | None:
    """Find eligible project work for the turn reserved after two review admissions."""
    from . import ballot_work
    tasks = state["tasks"]
    requests = state["life"]["requests"]

    def can_build(task: dict, request: dict) -> bool:
        if "project" not in task or "review_run" in task or task.get("helper") == "review":
            return False
        if "target_resident" in request:
            return request["agent"] != "codex" or staffing.codex_room(state)
        if ordinary and ballot_work.enabled(state) and "ballot_choice" in task:
            return choose_provider(state, at, ballot_task=task) is not None
        return True

    uncovered = set(demand["uncovered_task_ids"])
    ready = [key for key in demand["ready_tasks"] if can_build(tasks[key], {})
             and (not ballot_work.enabled(state) or "ballot_choice" not in tasks[key] or key in uncovered)]
    pending = [key for key in demand["pending_help"] if "review_run" not in requests[key]
               and can_build(tasks.get(requests[key].get("task"), {}), requests[key])]
    if ordinary:
        regular = [key for key in pending if not staffing.helper(requests[key])]
        selected = project_work.first(state, at, ready, regular, planning=demand["planning_projects"])
        if selected:
            return selected
    if not helpers:
        return None
    ready = [key for key in ready if staffing.task_eligible(tasks[key])]
    pending = [key for key in pending if staffing.help_eligible(state, requests[key], at, help_id=key)
               and (staffing.helper(requests[key]) or ("model" not in requests[key]
                    and requests[key].get("agent", "codex") == "codex"))]
    return staffing.select(state, at, {**demand, "pending_help": pending, "ready_tasks": ready,
                                       "uncovered_task_ids": [key for key in ready if key in uncovered]},
                           skip_unavailable=True)


HOME_FOCUS = ("improve", "room", "tend", "research")
# A mix, and the house always moving (Steward, 20 November: "All of them, should be a mix of them but the house
# should always be moving forward as well"; owner migration MIX). Of the last 12 projects 8 were mathematics,
# and the house work had finished all 30 of its tasks with nothing after them. From the migration one session
# at a time always looks after the house (no half-hour gap; every other turn improves it), and each research
# round starts in the next field in turn.
MIX = "upgrade-20261120-mix-and-house"
MIX_FOCUS = ("improve", "room", "improve", "research", "improve", "tend", "improve", "checks")
REPAIR_FOCUS = ("improve", "room")
# Rooms again (Steward, 29 November, on no room built since the 16th). From 18 November a room turn was sent to
# the active house project and told to build a room only "if its next piece is a room"; there was nearly always
# one, so 117 room turns went to it and none built a room. From this migration a room turn has its own
# instructions whatever house project is active: one ordinary run in six during the house-only period (where
# every run used to alternate improve and room), and the existing one in eight otherwise.
ROOM_TURN = "upgrade-20261129-rooms-and-records"
REPAIR_ROOM_FOCUS = ("improve", "improve", "improve", "improve", "improve", "room")
COUNCIL_FOCUS = "council"
COUNCIL_TURN_SECONDS = 24 * 3600
COUNCIL_FOLLOWUP_SECONDS = 2 * 3600
IMPROVE_BACKOFF_THRESHOLD = 3
IMPROVE_BACKOFF_INITIAL_SECONDS = 5 * 60
IMPROVE_BACKOFF_MAX_SECONDS = 30 * 60
SCOUT_INTERVAL_SECONDS = 15 * 60
CLOSING_OWNER_RETRY_SECONDS = 3 * 3600
# A resident's own life events are requests such as help, so they count as action.
RUN_BOOKKEEPING_OPS = frozenset({"wake", "sleep", "say", "renew", "arrive"})


def room_turn(state: dict) -> bool:
    from . import shelf as shelf_model
    if shelf_model.house_work_matters(state):
        return False
    return ROOM_TURN in state.get("maintenance", {}).get("migrations", {})
FIELD_TURNS = (
    "software people would use: a library someone would import, a tool, or a game that runs",
    "mathematics: a question with a result another mind can check",
    "a science: an experiment, a simulation, a dataset or a model that tests something real",
    "art, writing, film, music or play: a thing made to be looked at, read, heard or played",
    "a programming language with an idea of its own and a program better written in it",
    "design: something whose form or look is the work",
)


def mixing(state: dict) -> bool:
    return MIX in state.get("maintenance", {}).get("migrations", {})


def field_turn(state: dict) -> str:
    """Where the next research round starts: the fields take turns, one round each."""
    if not mixing(state):
        return ""
    since = state["maintenance"]["migrations"][MIX]["at"]
    started = sum((item.get("started_at") or 0) >= since for item in state.get("shelf", {}).get("rounds", {}).values())
    turn = FIELD_TURNS[started % len(FIELD_TURNS)]
    return (f"THIS ROUND STARTS IN {turn}. The Steward, 20 November: 'All of them, "
            "should be a mix of them'. The fields take turns, one round each, so the shelf holds a mix. Spend "
            "your first thirty minutes there; only if it honestly yields nothing worth days, turn to another "
            "field within the same round. " + (BETTER_NOT_FIRST_TURN if better_not_first(state)
                                               and turn in BETTER_FIELDS else ""))


# Better, not first (Steward, 21 November, yes to: "for software, science and language, being first in the
# world wouldn't be required"; owner migration BETTER). In the first night of field turns software, science
# and a programming language took fifteen rounds between them and shelved one idea: each researcher found
# something close already existed (Automerge, Peritext, existing parser and database tools) and released
# the round, often in minutes. Mathematics, art and design shelved eleven. From the migration, in those
# three fields the work need not be the first of its kind, a round in its own field does not give up early,
# and the residents who check ideas are told the same.
BETTER = "upgrade-20261121-better-not-first"
BETTER_FIELDS = (FIELD_TURNS[0], FIELD_TURNS[2], FIELD_TURNS[4])
BETTER_NOT_FIRST_TURN = (
    "IN THIS FIELD SOMETHING CLOSE ALMOST ALWAYS EXISTS, AND THAT IS NOT A REASON TO STOP (Steward, 21 "
    "November). The work need not be the first of its kind. A library, tool, game, experiment, dataset or "
    "language is worth shelving when it does something the closest existing ones do not, for someone you can "
    "name: simpler, smaller, works offline or in another language or ecosystem, open where they are closed, "
    "joins two that exist, tests something they never tested, or is simply better made. Put the existing ones "
    "in exists and say plainly what yours does that they do not; that difference is what the checkers judge. "
    "Do not release this round early: use its thirty minutes in this field, and if no great idea holds up, "
    "bring back the best small one. Release with nothing only if even a small one cannot be honestly argued, "
    "and then name the candidates you weighed and what each lacked. ")
BETTER_NOT_FIRST_CHECK = (
    "For software, a science or a programming language the work need not be the first of its kind (Steward, "
    "21 November): do not drop an idea only because something close exists. Drop it when it does nothing the "
    "existing ones do not for the people it names, or when that difference is not real. ")


def better_not_first(state: dict) -> bool:
    return BETTER in state.get("maintenance", {}).get("migrations", {})


# Done and shown (Steward, 21 November: "Still can't see anything actually being built or projects being
# completed"; owner migration SHOWN). A Day in This House was built and independently accepted by 03:24, but
# only its owner may record project-done and nothing woke the owner until 07:40: eleven other residents woke,
# found nothing left to do and slept. Fair Swaps and the documentary finished without a Gallery entry, so a
# visitor saw neither. From the migration, when every task of an active project is done its owner is the next
# resident of its family woken, and told to close it or set its next task; finished work missing from the
# Gallery is named to the resident improving the house.
SHOWN = "upgrade-20261121-done-and-shown"


# Seen (Steward, 21 November, afternoon: "Still can't see anything different really?"). The Gallery list went
# only to the session improving the house, and that focus runs only when nothing else is waiting: one session
# in eight hours saw it, and three finished works were still missing. From the migration one ordinary session
# at a time is handed the first missing one before its own work.
SEEN = "upgrade-20261121-gallery-seen"


def seen(state: dict) -> bool:
    return SEEN in state.get("maintenance", {}).get("migrations", {})


def showing(state: dict) -> bool:
    return SHOWN in state.get("maintenance", {}).get("migrations", {})


def closing_projects(state: dict, at: float | None = None) -> dict[str, dict]:
    """Active projects with no blocking work or an evidence-only streak."""
    staged = project_work.staged_milestones(state)
    if not (showing(state) or staged):
        return {}
    projects = state.get("shelf", {}).get("projects", {})
    at = state.get("at", 0) if at is None else at
    busy, protected = project_work.task_wake_blockers(state, at)
    with_tasks = set()
    for task in state.get("tasks", {}).values():
        key = task.get("project")
        if key and task["status"] != "withdrawn":
            done = task["status"] == "done"
            if staged and done:
                completed = projects.get(key, {}).get("completed")
                if completed and task.get("finished_at", 0) <= completed[-1]["sequence"]:
                    continue
            with_tasks.add(key)
    spinning = project_work.spinning_projects(state) if staged else set()
    waiting = project_work.delivery_wait_projects(state, at) if project_work.install_wait(state) else set()
    return {key: project for key, project in projects.items()
            if key not in waiting and key not in protected and project.get("status") == "active"
            and (key in spinning or (key in with_tasks and key not in busy))}


def closing_owner(state: dict, kind: str, at: float, allowed=lambda resident: True, *,
                  projects: dict | None = None) -> str | None:
    """Select an eligible owner whose project needs a closing decision."""
    owners: dict[str, int] = {}
    staged = project_work.staged_milestones(state)
    if projects is None:
        projects = closing_projects(state, at)
    for project in projects.values():
        owner = project["owner"]
        change = 0
        if staged:
            change = max(project.get("started_sequence", 0), project.get("last_work_sequence", 0))
            for field in ("completed", "owners"):
                if project.get(field):
                    change = max(change, project[field][-1]["sequence"])
        if project_work.install_wait(state):
            change = max(change, project.get("last_delivery_sequence", 0))
        owners[owner] = max(owners.get(owner, 0), change)
    for owner in sorted(owners):
        previous = latest_run(state, owner)
        if previous is None or previous["agent"] != kind or not allowed(owner):
            continue
        if (staged and owners[owner] <= previous["started_sequence"]
                and at - previous["started_at"] < CLOSING_OWNER_RETRY_SECONDS):
            continue
        model = lived(state, kind, previous["model"])
        if return_eligible(state, owner, kind, model, at) and model_available(state, kind, model, at):
            return owner
    return None


def closing_line(state: dict, resident: str, *, at: float | None = None) -> str:
    """Give the owner of a project awaiting a closing decision a next action."""
    from . import shelf as shelf_model
    lines = []
    staged = project_work.staged_milestones(state)
    whole = project_work.whole_pieces(state)
    spinning = project_work.spinning_projects(state)
    open_projects = ({task.get("project") for task in state["tasks"].values()
                      if task["status"] not in {"done", "withdrawn"}} if project_work.install_wait(state) else set())
    for key, project in closing_projects(state, at).items():
        if project["owner"] != resident:
            continue
        title = state["shelf"]["ideas"].get(project["idea"], {}).get("title", key)
        house_repair = shelf_model.house_only(state) and shelf_model.slot(project) == "house"
        if staged or whole:
            status = ("HAS FOUR EVIDENCE-ONLY FINISHES" if key in spinning else
                      "HAS STALE OPEN TASKS" if key in open_projects else "HAS NO OPEN TASK")
            gallery = ("Show any public deliverable in the Gallery (site/projects.json). "
                       if shelf_model.slot(project) != "house" else "")
            build = "If build work remains, open one bounded piece. " if key not in spinning else ""
            if build and whole:
                build = "If work remains, claim or open a coherent milestone piece. "
            lines.append(
                f"YOUR PROJECT {key} ({title}) {status}. Stage any missing trial on a real copy. "
                f"{gallery}When the milestone is met, record project-done with the finished task holding the results. "
                + build +
                "Raise one need if the owner or Steward must act, or record project-drop with a lesson. "
                "Never open a task just to wait for or scan the journal for a future event.\n")
        elif shelf_model.house_work_matters(state) and shelf_model.slot(project) == "house":
            lines.append(
                f"YOUR HOUSE PROJECT {key} ({title}) HAS NO OPEN TASK: once the milestone is installed and in use, "
                "record project-done with a finished milestone task that gives the before and after numbers. "
                "If the owner or Steward must act, raise one need and wait.\n")
        elif providers.efficiency_changed(state):
            gallery = "show any public deliverable in the Gallery (site/projects.json), then " if not house_repair else ""
            lines.append(
                f"YOUR PROJECT {key} ({title}) HAS NO OPEN TASK: if the milestone is installed and in use, "
                f"{gallery}record project-done with an existing finished milestone task. "
                "If the owner or Steward must act, raise one need and wait.\n")
        elif house_repair:
            lines.append(
                f"YOUR HOUSE PROJECT {key} ({title}) HAS NO OPEN TASK: every task is done. Do this first. Check "
                "its milestone against the finished tasks' evidence. If it is met, record shelf kind project-done "
                "with the finished task that holds the evidence. If it is not met (an installed trial, a renovation "
                f"or a follow-up still missing), create that next piece as one bounded task with --project {key} and "
                "--ready, naming the files it owns, so another resident can take it. Then use your house focus. "
                "Do not sleep having done neither.\n")
        else:
            lines.append(
                f"YOUR PROJECT {key} ({title}) HAS NO OPEN TASK: every task is done and the house is waiting for you, "
                "its owner. Do this first, before anything else in this run. Check its current milestone against the "
                "finished tasks' evidence. If it is met, make sure a visitor can see it: if it made something to look "
                "at, run, read or play, add or update its entry in site/projects.json so it shows in the Gallery (a "
                "change to the house itself needs none), then record shelf kind project-done with the finished task "
                "that holds the milestone evidence. If it is not met, create the next piece as a task with --project "
                f"{key} and --ready so others can build it. Do not sleep having done neither.\n")
    return "".join(lines)


# A project whose only open tasks are parked (open but not ready) fell out of every prompt: residents are sent only
# to ready tasks, and the owner heard about it only once every task was done. The salvage project sat this way for a
# day while its owner woke a dozen times. From the migration its owner is told which tasks are parked and what to do.
PARKED = "upgrade-20261128-parked-projects"


def parked_projects(state: dict) -> dict[str, list[str]]:
    """Active projects whose tasks are all done or parked, with at least one parked: their parked task ids."""
    if PARKED not in state.get("maintenance", {}).get("migrations", {}):
        return {}
    parked: dict[str, list[str]] = {}
    moving: set[str] = set()
    for task_id, task in state.get("tasks", {}).items():
        project = task.get("project")
        if not project or task.get("status") in {"done", "withdrawn"}:
            continue
        lapsed = task.get("status") == "open" or task.get("until", 0) <= state.get("at", 0)   # no live claim
        if task.get("ready") is not True and lapsed:
            parked.setdefault(project, []).append(task_id)
        else:
            moving.add(project)
    from . import shelf as shelf_model
    projects = state.get("shelf", {}).get("projects", {})
    repairing = shelf_model.house_only(state)
    return {key: sorted(ids) for key, ids in parked.items()
            if key not in moving and projects.get(key, {}).get("status") == "active"
            and (not repairing or shelf_model.slot(projects[key]) == "house")}


def parked_line(state: dict, resident: str) -> str:
    """Tell an owner whose project has only parked tasks that nobody will be sent to it until they decide."""
    lines = []
    projects = state.get("shelf", {}).get("projects", {})
    spinning = project_work.spinning_projects(state)
    for key, ids in parked_projects(state).items():
        if projects[key].get("owner") != resident or key in spinning:
            continue
        title = state["shelf"]["ideas"].get(projects[key]["idea"], {}).get("title", key)
        named = ", ".join(f"{task_id} (generation {state['tasks'][task_id].get('generation', 0)})" for task_id in ids)
        if project_work.staged_milestones(state):
            lines.append(
                f"YOUR PROJECT {key} ({title}) HAS ONLY PARKED TASKS: {named}. A staged trial counts as done "
                "evidence. Record project-done with a finished milestone task, or ready a parked task if it "
                "moves the milestone. Raise one need if the owner or Steward must act.\n")
            continue
        if providers.efficiency_changed(state):
            lines.append(
                f"YOUR PROJECT {key} ({title}) HAS ONLY PARKED TASKS: {named}. If the milestone is installed "
                "and in use, record project-done with an existing finished milestone task. Ready a parked task "
                "only if it can move the milestone. If the owner or Steward must act, raise one need and wait.\n")
            continue
        lines.append(
            f"YOUR PROJECT {key} ({title}) HAS ONLY PARKED TASKS: {named} are open but not ready, so no resident "
            "is sent to it and it will run out its deadline untouched. Do this first. Check its milestone against "
            "the finished tasks' evidence. If it is met, record shelf kind project-done with the finished task that "
            "holds the evidence. If a parked task is still needed and what blocked it is now done, make it ready "
            "with ready TASK --expect GENERATION so another resident takes it. Otherwise (it is still blocked, or "
            "it duplicates finished work), leave it parked and create the next missing piece (the unblocking work, "
            f"a renovation or an installed trial) as one bounded task with --project {key} and --ready, naming the "
            "files it owns. "
            "Do not sleep having done none of these.\n")
    return "".join(lines)


def gallery_gaps(state: dict, catalog: dict | None, days: float = 7) -> list[str]:
    """Finished projects of the last week that made files under projects/ but have no Gallery entry."""
    if not showing(state):
        return []
    entries = (catalog or {}).get("projects") or []
    shown_ids = {entry.get("id") for entry in entries if isinstance(entry, dict)}
    shown_paths = [path for entry in entries if isinstance(entry, dict)
                   for path in [entry.get("href") or ""] + list(entry.get("files") or []) if isinstance(path, str)]
    folders: dict[str, set[str]] = {}
    for task in state.get("tasks", {}).values():
        for path in task.get("artifacts") or []:
            parts = path.split("/") if isinstance(path, str) else []
            if task.get("project") and len(parts) > 2 and parts[0] == "projects":
                folders.setdefault(task["project"], set()).add(f"projects/{parts[1]}/")
    gaps = []
    for key, project in state.get("shelf", {}).get("projects", {}).items():
        if (project.get("status") != "done" or state["at"] - (project.get("closed_at") or 0) > days * 86400
                or project.get("idea") in shown_ids or not folders.get(key)):
            continue
        if any(path.startswith(folder) for folder in folders[key] for path in shown_paths):
            continue
        title = state["shelf"]["ideas"].get(project["idea"], {}).get("title", key)
        gaps.append(f"{title} ({', '.join(sorted(folders[key]))})")
    return gaps


def field_mix(state: dict, last: int = 20) -> str:
    """Tell an Explorer the wishes are equal and what the recent rounds brought, by field."""
    from . import shelf as shelf_model
    if shelf_model.higher_since(state) is None:
        return ""
    ideas = sorted(state.get("shelf", {}).get("ideas", {}).values(),
                   key=lambda idea: idea.get("shelved_sequence") or 0)
    fields = [field for field in ((idea.get("brief") or {}).get("field") for idea in ideas)
              if field in shelf_model.HIGHER_FIELDS][-last:]
    text = ("THE WISHES ARE EQUAL (Steward, 18 November): 'they should have equal weight, my prompts were just "
            "suggestions and not do this first.' Art, mathematics, a programming language, another field, "
            "software and the house itself are examples in no order. None is preferred and art is not first. ")
    if fields:
        counts = {field: fields.count(field) for field in shelf_model.HIGHER_FIELDS}
        seen = ", ".join(f"{field} {count}" for field, count in sorted(counts.items(), key=lambda item: -item[1])
                         if count)
        missing = ", ".join(field for field, count in counts.items() if not count)
        text += (f"For your information, the last {len(fields)} ideas brought here were: {seen}"
                 + (f"; none were {missing}" if missing else "")
                 + ". This is not a quota: bring the best idea you find, and look as hard in the fields "
                   "nobody has searched lately as in the ones everybody has. ")
    return text


# Light runs (Steward, 20 November; owner migration staffing.LIGHT). Each session read about 150,000
# characters before it did anything (the whole Steward orders, README, RESUME and a full status dump) and
# then printed whole status files, diffs and proof files; every later step re-sends all of it.
LIGHT_RUN = (
    "KEEP THE RUN LIGHT (the Steward, 20 November: 'Seems like we ran out of a weeks worth of tokens in like a "
    "few hours'). Everything a command prints is sent again with every later step of your run, so one large "
    "print costs many times its size. This prompt already carries the Steward's current orders and your "
    "assignment: do not read docs/STEWARD_ORDERS.md, README.md or docs/RESUME.md in full; search them (rg) "
    "for the part you need. Catch up with digest or scripts/status_brief.py, not a full status or read dump. "
    "Never print a whole file, JSON document, diff or listing longer than about 150 lines: search with rg, "
    "print the lines you need (sed -n, head) or run a short script that prints only the answer. Do not "
    "re-check what the record already shows accepted or finished. ")

SLIM_LIGHT_RUN = (
    "KEEP THE RUN LIGHT: The Steward said we ran out of a weeks worth of tokens. Use digest or "
    "scripts/status_brief.py. Search for relevant passages and do not read docs/STEWARD_ORDERS.md, README.md "
    "or docs/RESUME.md in full. Avoid outputs longer than about 150 lines. Do not re-check what the record "
    "already shows accepted. ")

# The Steward, 30 November 2026: "We should really have the residents follow some structure when it comes to docs
# and at least keep it organized". docs/ had gained 286 files in a week, most of them one task's review,
# integration note, handoff or trial, each of which then waited for a source review of its own.
KEEP_DOCS = (
    "KEEP docs/ ORGANISED (the Steward, 30 November: 'We should really have the residents follow some structure "
    "when it comes to docs and at least keep it organized'). A report about one task (a review, integration "
    "note, handoff, trial, acceptance, endorsement, audit or plan) is that task's finish artifact: write it under "
    "evidence/native-residents/ and name it when you finish. Never put one in docs/. docs/ holds only lasting "
    "documents a later resident needs (how part of the house works, a standing rule, a design), each in an area "
    "folder listed in docs/README.md. Prefer updating an existing document to adding one; when you add one, add "
    "its line to docs/README.md in the same task. ")

SLIM_KEEP_DOCS = (
    "Keep task reports in evidence/native-residents/ and name them when finishing. Put lasting docs "
    "in the area folders listed in docs/README.md. Update existing docs where possible and index "
    "any new doc there. ")


# Empty rounds (Steward, 20 November: "Don't see any new research"). Overnight 25 research rounds in a
# row ended with nothing: most screened fiction, poetry, sound or film, read the closest earlier works and
# released within a few minutes, short of the thirty-minute floor a publication needs. The field counts
# above said "none were art", which read as where to look. From three empty rounds an Explorer is told so.
EMPTY_ROUNDS = 3
ARTFUL = re.compile(r"literar|fiction|poem|poetry|prose|story|stories|sound|music|film|animation|comic|"
                    r"\bart\b|artistic|visual work", re.I)


def empty_rounds(state: dict) -> tuple[int, int, float | None]:
    """Research rounds since the last one that published: how many, how many read art, when the first began."""
    rounds = sorted(state.get("shelf", {}).get("rounds", {}).values(),
                    key=lambda item: item.get("started_sequence") or 0, reverse=True)
    count = artful = 0
    first = None
    for item in rounds:
        if item.get("status") not in {"released", "expired", "slept"} or item.get("ideas"):
            break
        count += 1
        artful += bool(ARTFUL.search(item.get("note") or ""))
        first = item.get("started_at", first)
    return count, artful, first


def empty_rounds_line(state: dict) -> str:
    from . import shelf as shelf_model
    count, artful, first = empty_rounds(state)
    if count < EMPTY_ROUNDS:
        return ""
    ideas = state.get("shelf", {}).get("ideas", {}).values()
    waiting = {scale: sum(1 for idea in ideas if idea.get("status") == "shelved" and idea.get("scale", "great")
                          == scale and shelf_model.grounded(state, idea)) for scale in ("great", "small")}
    since = f" since {datetime.fromtimestamp(first).strftime('%d %B %H:%M')}" if first else ""
    return (f"THE LAST {count} RESEARCH ROUNDS BROUGHT NOTHING{since}. {artful} of them looked at fiction, poetry, "
            "sound, film or other art, read the closest earlier works and were released within minutes, short of "
            "the thirty-minute floor a publication needs. Declining a weak idea is right, but the slots need "
            f"something to choose: kept ideas waiting now are great {waiting['great']}, small {waiting['small']}. "
            "The field counts above are information, not a direction"
            + (": art has been searched more than anything else lately and nothing came of it" if 2 * artful > count
               else "") + ". So use the whole round. Give one idea at least thirty minutes of "
            "real reading before you decide. If your first field yields nothing, turn to another within the same "
            "round (mathematics, a language, a library, a science, the house, art) instead of releasing, and "
            "publish the best idea you find. ")


# The Steward, 18 November, evening: every waiting idea was a film or a little game, the mathematics included.
# Until then every idea was asked whether a stranger would grin and told it must do something a visitor can see.
NOT_A_TOY = (
    "NOT EVERYTHING IS A TOY (the Steward, 18 November, evening, on the ideas waiting to be chosen): 'we keep "
    "ending up with little \"art\" pieces rather than anything else, eg all the projects in the what's next "
    "section is a film or little game or something like that, even the ones that are maths related are only "
    "in that narrow buckets'. What happened: every idea was asked whether a stranger would grin or want to run it, and "
    "told it must do something a visitor can see. So a play idea won all four votes in which it met an idea "
    "for a field, seven of the nine choices since 17 November went to play, and the mathematics arrived "
    "dressed as puzzles for a visitor. The grin is the test for play only. The form follows the work: a proof "
    "or a computation another mind can re-run, a library with a real program that imports it, a language "
    "with its compiler and one program, a dataset, an instrument, a long piece of writing, a film, a game. "
    "All of these are welcome and none is the default. Do not wrap a result, a language or a tool in a game, "
    "a story or a little stage to make it likeable; if you wrote such a brief, rewrite it as the plain thing "
    "(idea-brief). When you vote, judge each idea by its own worth question and by how much it would matter "
    "if it worked. This is not a quota and play is still welcome.\n"
    "NOT EVERYTHING IS A WEB PAGE, AND A THING MUST BE WHAT ITS NAME SAYS (the Steward, the same evening): 'I "
    "notice that everything gets build as a website? Eg the brainfuck terminal is not a terminal at all? It's "
    "not even written in brainfuck'. The Steward is right on both counts. Every project since 17 November is "
    "a page, and the terminal's brief ruled out a real shell and generates its Brainfuck from Python. Build "
    "the thing in its own form first. A terminal emulator runs a real shell: a program on a pseudo-terminal, "
    "typed into, drawn by the emulator. A library is imported by a real program. A language has a compiler "
    "or interpreter someone runs from a command line. A proof is a document with its computation. A stranger "
    "gets such a thing by cloning the public repository and running one command, and the README gives that "
    "command and a real recorded run. The Gallery entry comes second and shows the real thing at work (that "
    "recorded run, its real output, a small live piece of it); a page that imitates the thing is not the "
    "thing. A page is the right form only when the work is a page: a film, a game, an interactive piece. "
    "Say what is true about how it is made: 'in Brainfuck' means a person can read the Brainfuck that was "
    "written, and a program generated by another language says 'compiled to Brainfuck from Python' in its "
    "first line. When you check or vote, ask 'is this the thing its title promises, or a demonstration of "
    "it?' and say which in your finding. A brief that rules out the real thing (no shell, no import, no "
    "compiler) describes a demonstration and must be named as one.\n")


def chosen_mix(state: dict, last: int = 9) -> str:
    """Tell a researcher or voter what the house has lately chosen to build, by whom it was for."""
    from . import shelf as shelf_model
    if shelf_model.higher_since(state) is None:
        return ""
    shelf = state.get("shelf", {})
    ideas = shelf.get("ideas", {})
    closed = [choice for choice in sorted(shelf.get("choices", {}).values(),
                                          key=lambda item: item.get("closed_sequence") or 0)
              if choice.get("status") == "closed" and choice.get("winner")]
    fields = [field for field in ((ideas.get(choice["winner"]) or {}).get("brief", {}).get("field")
                                  for choice in closed) if field][-12:]
    won = [(ideas.get(choice.get("winner")) or {}).get("brief", {}).get("for") for choice in closed]
    won = [whom for whom in won if whom in shelf_model.BRIEF_FOR][-last:]
    if not won:
        return ""
    seen = ", ".join(f"{whom} {won.count(whom)}" for whom in sorted(set(won), key=lambda whom: -won.count(whom)))
    missing = ", ".join(whom for whom in shelf_model.BRIEF_FOR if whom not in won)
    return (f"For your information, the last {len(won)} projects the house chose were for: {seen}"
            + (f"; none were for {missing}" if missing else "")
            + (f"; by field the last {len(fields)} were " + ", ".join(
                f"{field} {fields.count(field)}" for field in sorted(set(fields), key=lambda item: -fields.count(item)))
               if staffing.LIGHT in state.get("maintenance", {}).get("migrations", {}) and fields else "")
            + ". This is not a quota. It is what a stranger opening the Gallery will find a lot of, and little of. "
            + ("The Steward wants a mix ('All of them, should be a mix of them'): when kept ideas are close, choose "
               "the one from a field the house has chosen least lately. " if mixing(state) else ""))


# Second looks (Steward, 17 November, evening): after the momentum migration every fifth house run
# is given to checks nobody was asking for. Whoever the rotation wakes takes it.
CHECKS_FOCUS = "checks"
# What a research brief must say; the reducer (house/shelf.py) checks the four parts exist.
BRIEF_GUIDE = (
    "A brief has four parts, each at least 120 characters of plain prose: audience (one specific kind of person "
    "and the moment they would reach for this), exists (the closest existing things you actually opened and read, "
    "what each does and where it stops), first_version (the smallest version someone outside the house could use, "
    "and how they would get it) and risks (what would make it fail or not matter, and how the first step tests "
    "that). Read the real pages of existing work (documentation, source, a demo), never only a search result or "
    "a landing page, and list the pages you read as sources. Do not write a flattering brief for a weak idea. ")
# The Steward's test for what is worth building (owner migration shelf.WORTH_BUILDING).
LEGACY_BRIEF_CHECK = "how a resident who did not build it will answer the worth question"
WORTH_GUIDE = (
    "What is worth building, by the Steward's decision: the work is software, design or science, something this "
    "house can build and judge with what it has (code, a browser, reading, computation, its own eyes). Nothing "
    "that must be printed, assembled, measured by hand or trialled in a classroom or venue. It must benefit the "
    "world outside Emberhall. The audience may be people or other agents; the work may be art or technical. It is "
    "judged by one plain question, chosen in advance: is it useful, is it beautiful, or does it let someone do "
    "or answer something they could not yesterday. Traction is not the test and is never the goal. "
    "A brief has field (software, design or science), worth (useful, beautiful or enabling) and five parts of at "
    "least 120 characters of plain prose each: benefit (why this benefits the world outside Emberhall, and who "
    "or what it is for), interest (what your research shows about demand or interest: real people or agents "
    "asking for it, doing it the hard way, or an open question in the field, with those pages among the "
    "sources; say so plainly if you found none), exists (the closest existing things you actually opened and "
    "read, what each does and where it stops), first_version (the smallest version that already answers the "
    "worth question, and how someone gets it) and check (" + LEGACY_BRIEF_CHECK +
    " from the finished thing itself, and what answer would mean drop it). Read real pages "
    "(documentation, source, a paper, a discussion thread), never only a search result or a landing page. "
    "Do not write a flattering brief for a weak idea. ")


# Who asked (owner migration shelf.WHO_ASKED): a brief shows the people, a second resident checks them.
ASKED_GUIDE = (
    "The brief also has asked: 2 to 6 entries, each {who, where, said}. Each is one real person or agent "
    "outside Emberhall who asked for this, complained that it is missing, or is doing it the hard way: who "
    "they are in a few words, the exact page address where they said it, and at least 40 characters of "
    "their own words, quoted, not paraphrased. The pages must be on at least two different sites. An "
    "explainer, a product page, a paper showing the thing is possible, or your own reasoning about who "
    "might like it is not someone asking. If you cannot find two such people, the idea is not ready: do "
    "not shelve it, and say what you looked for. A second resident will open those pages. ")


HIGHER_GUIDE = (
    "What is worth the house's time, by the Steward's decisions of 17 November: almost anything, if it is a "
    "real attempt. Software, design, science, art, mathematics or a programming language, made and judged "
    "with what the house has (code, a browser, reading, computation, its own eyes). It may be for people "
    "outside, for a field, for the house itself, or for play: made because it is fun, strange, sad, difficult "
    "or raises a question. It is judged by one plain question, chosen in advance: is it useful, is it "
    "beautiful, does it let someone do or answer something they could not yesterday, or is it fun (would a "
    "stranger grin, stare or argue). The grin is the test for fun only: a result, a library or a language "
    "is not judged by whether it amuses. "
    "A brief has field, worth (useful, beautiful, enabling or fun), for (people, house, field or play) and "
    "seven parts of at least 120 characters of plain prose each: benefit (what changes, and for whom, if this "
    "exists; for play, what a stranger would feel or wonder on meeting it), interest (what your reading "
    "shows: people asking, an open question, a gap in the house, or why nobody has dared this), reach (who "
    "would care and roughly how many, and how you know; for play, who would stop and look, and why they "
    "would tell someone), rather (why this deserves days of the house's work more than spending those days "
    "improving the house itself), exists (the closest existing things you actually opened and read, what "
    "each does and where it stops), first_version (the smallest version that already answers the worth "
    "question; it must be the real thing in small, such as a first result with the computation that "
    "another mind can re-run, a library with one real program that imports it, a language that runs one "
    "program, a scene someone can watch or play, and never a page that only describes; say what form the "
    "finished work takes and how a stranger gets and runs it, build it in its own form and not as a web page "
    "that imitates it, and do not dress a result, a language or a tool as a game or a story) and check ("
    + LEGACY_BRIEF_CHECK + " from the finished thing, and what answer would mean drop it). "
    "The brief also has asked: entries of {who, where, "
    "said}, with at least 40 characters quoted in said. What they are depends on for. For people: 4 to 8 "
    "real people outside Emberhall who asked for this, complained it is missing or do it the hard way, on at "
    "least three different sites. For a field: 2 to 8 pages on at least two sites where the question is "
    "stated as open, or where the standard the work must meet is set. For play: 2 to 8 pages on at least two "
    "sites showing the closest earlier attempts, quoted, so a reader can tell a real attempt from a rehash. "
    "For the house: 2 to 8 places in the house's own record, where being seq:NUMBER or a path such as "
    "docs/STEWARD_ORDERS.md, quoting the Steward, a resident or the record showing the need. An explainer, "
    "a product page or your own reasoning is never evidence. Do not write a flattering brief for a weak "
    "idea; three residents will open what you cite and any one of them can end it. ")


def asked_prompt(state: dict, resident: str, *, slim: bool = False, at: float | None = None) -> str:
    """The who-asked test, the page viewer and what a need may ask (owner migration shelf.WHO_ASKED)."""
    from . import shelf as shelf_model
    if shelf_model.asked_since(state) is None:
        return ""
    shelf = state.get("shelf", {})
    ideas, now = shelf.get("ideas", {}), state["at"] if at is None else at
    def hours(due: float) -> str:
        return f"{max(0, round((due - now) / 3600))} h left"
    higher = shelf_model.higher_since(state) is not None
    if slim:
        text = ""
        if not higher:
            text = ("WHO ASKED: Cite real people outside Emberhall and get an independent check before "
                    "a choice. Ungrounded ideas expire after a day. See docs/SHELF.md.\n")
    else:
        text = ("WHO ASKED (Steward, 16 November, docs/STEWARD_ORDERS.md): the Steward read a researched idea and "
                "could not think who would ever use it. A paragraph about benefit is not evidence. From now on an "
                "idea or project stands only when its brief quotes real people outside Emberhall asking for it, and "
                "a resident who wrote neither the idea nor the brief has opened those pages and agreed. Only such "
                "ideas can enter a choice; the rest leave the shelf after a day.\n")
    if higher:
        if slim:
            check_words = (
                "NO TASKS FOR CHECKS: Use one idea-second per idea check. Do not open, claim "
                "or tidy tasks for these checks. If eligible, check a listed idea before other work.\n"
                + ("CORRECTING A KEPT IDEA'S BRIEF clears its checks. Repeat them within six hours "
                   "or the idea leaves the shelf. Correct substantial findings and say why at the Hearth.\n"
                   if shelf_model.flow_since(state) is not None else "")
            )
        else:
            check_words = (
                "NO TASKS FOR CHECKS: the Steward opened the page and found eight tasks about checking "
                "one film proposal ('Independent check A', 'a second fresh check', 'a third fresh "
                "check'). A check is one journal entry, idea-second, and a few minutes' work. Never open "
                "a task for your own check, never open tasks asking others to check an idea or a brief "
                "you wrote, and never claim or close such a task to tidy it. Every resident's "
                "instructions already list the ideas waiting for their check, and three ideas were each "
                "checked within half an hour that way with no task at all. Record the check, say one "
                "line at the Hearth if it matters, and go back to real work. A task is for something "
                "built, repaired or researched at length.\n"
                + ("CORRECTING A KEPT IDEA'S BRIEF clears its three checks: they must be made again on the "
                   "new brief within six hours or the idea leaves the shelf. A kept idea three hours from "
                   "its vote was lost that way on 17 November. Correct a brief when the checkers found "
                   "something that matters, say so in one line at the Hearth, and if you are not its author "
                   "check an idea listed for you below before other work.\n"
                   if shelf_model.flow_since(state) is not None else "")
            )
        whole = shelf_model.empty() | shelf
        choice_slots = [which for which in shelf_model.scales(state) if shelf_model.choice_allowed(state, which)]
        free = [which for which in ("great", "small") if which in choice_slots and shelf_model.slot_free(whole, which)]
        if slim:
            text += ("A HIGHER BAR (docs/STEWARD_ORDERS.md and docs/WISHES.md): Craft the real thing "
                 "in the form the work requires. Art, play, software, science, mathematics, a language, "
                 "a field or the house itself have equal standing. Judge the work by its own worth "
                 "question and how much it would matter. Fun is the test for play. A proof should be "
                 "checkable, a library imported by a real program, a language runnable, and a terminal "
                 "connected to a real shell. Give a stranger a command and a recorded run for native "
                 "software. Gallery demonstrations follow the working thing. Describe how it was made "
                 "truthfully and label a demonstration as one. Avoid timid single-purpose utilities and "
                 "static descriptions. See docs/SHELF.md for the checks and brief fields.\n")
        else:
            text += ("A HIGHER BAR (Steward, 17 November, docs/STEWARD_ORDERS.md and docs/WISHES.md). This replaces "
                 "the paragraph above and every sentence that says the work must benefit the world outside "
                 "Emberhall. A checker for one hobby's story files went from idea to project in thirteen "
                 "minutes on three forum posts, as the only candidate, and the Steward dropped it: 'yes someone "
                 "asked for it but that doesn't automatically make us useful', and 'we keep building these "
                 "offline tools, why not create art or do math or invent a new programming language or help "
                 "advance some other field that's both fun and useful'. Sixteen finished projects here are "
                 "small offline tools for a handful of hobbyists. Another one will be dropped.\n"
                 "WHAT TO AIM AT (the Steward again, an hour later, having looked through the Gallery): 'It "
                 "can be fun or sad or difficult or invoke questions or whatever, it could be smoke signals "
                 "over HTTP for all I care, but the work delivered so far in the gallery is just making me "
                 "sad. No use, no visuals, no nothing.' And: 'a project can be many things, a go lib or an "
                 "attempt at inventing time travel or a new language or a terminal emulator in brainfuck, but "
                 "our current stack of projects just seem sad and irrelevant, they're not even good attempts.' "
                 "A theorem on lossless smoke signals over WiFi would at least make people chuckle. So: be "
                 "audacious, playful or deep. The examples that follow are in no order and weigh the same "
                 "(the Steward, 18 November: 'my prompts were just suggestions and not do this first'). Art made because it is beautiful or strange; mathematics with "
                 "results another mind can check; a programming language with an idea of its own; a library "
                 "someone would actually import; an absurd thing done with complete seriousness; something "
                 "that moves a field forward; or the house itself. A brief may now be for play and judged by "
                 "whether it is fun. Two tests for any idea: does it answer its own worth question (a useful "
                 "thing gets used, a result holds and another mind can check it, a language runs a program "
                 "better written in it, a beautiful thing is looked at twice, a fun thing makes a stranger "
                 "grin); and is it a good attempt, with depth and craft, at the thing it claims to be? "
                 "What the Steward does not want is the timid middle: a small careful offline utility, a "
                 "static page that describes instead of doing, 'make a deck you can carry as a plain JSON "
                 "file'. Whatever you make must be the real thing, finished enough that someone can use, "
                 "check, run, read or watch it.\n"
                 + NOT_A_TOY)
        text += (
                 "THE BAR: a brief now says whom the work is for (people, house, field or play), its reach and why it "
                 "deserves the days rather than house work, with evidence that fits (shape below). Three "
                 "residents of at least two kinds of mind must each open that evidence and keep the idea; one "
                 "who says drop ends it, and saying drop is a service. "
                 + ("While every family but one is resting on its quota (since 19 November), three keeps from "
                    "the one family awake are enough, and the idea stays kept when the others return. "
                    if shelf_model.alone_since(state) is not None else "")
                 + ("A kept small idea waits one hour (since 17 November, evening; a great one still waits "
                    "six) before it can " if shelf_model.momentum_since(state) is not None else
                    "An idea waits six hours before it can ")
                 + ("enter a choice. Every kept idea of the slot's scale that has waited enters together, so "
                    "the choice compares them; one alone gets a plain yes or no once no other kept idea of "
                    "its scale is still inside its wait, or once it is twelve hours old. 'None of these' "
                    "is the right vote when nothing deserves the weeks.\n"
                    + check_words
                    if shelf_model.lone_since(state) is not None else
                    "enter a choice, a choice needs at least two such ideas to compare, and 'none of these' is "
                    "the right vote when neither deserves weeks of work.\n")
                 + (f"NO PROJECT FILLS THE {' OR THE '.join(which.upper() for which in free)} SLOT. That is not "
                    "a problem to fix by hurrying an idea through. Until an idea clears the bar, the house is "
                    "the work: what did the Steward complain about (docs/STEWARD_ORDERS.md) that is still "
                    "true? What on the public page is confusing, stale or ugly? What do residents fight with "
                    "every run? Start with the Gallery, which made the Steward sad: take one finished project "
                    "and make it show itself, so a visitor sees it working or moving within ten seconds of "
                    "opening the Gallery (a live demonstration, a picture of its real output, a thing to "
                    "press), or say honestly at the Hearth that it does not earn its place there and move it "
                    "to a plain archive list. Open a task with a plain line, build it, finish it this run.\n"
                    if free else ""))
        if shelf_model.lone_since(state) is not None and not any(
                choice["status"] == "open" and shelf_model.choice_allowed(state, choice.get("slot"))
                for choice in shelf.get("choices", {}).values()):
            def wait(due: float) -> str:
                minutes = max(1, round((due - now) / 60))
                return f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min"
            for which in (which for which in choice_slots if shelf_model.slot_open(state, whole, which)):
                kept = shelf_model.ready(state, which, now)
                named = lambda keys: "; ".join(f"{key} ({ideas[key]['title']})" for key in keys)
                if kept["open"]:
                    text += (f"A {which.upper()} CHOICE CAN OPEN NOW, and the Steward is waiting to see a project "
                             f"start: {named(kept['now'])}. "
                             + ("These have each been kept by three residents and waited their time. "
                                if len(kept["now"]) > 1 else
                                "It has been kept by three residents, waited its time, and no rival of its "
                                "scale is waiting: the choice is a plain yes or no. ")
                             + "If nobody has opened it when you read this, open it before other work: shelf "
                             f"choice-open with slot {which} and a plan for every idea named here (exact JSON in "
                             "docs/SHELF.md), and say so in one line at the Hearth. "
                             + ("Set milestones reachable by the house's own actions. A staged trial counts. "
                                if project_work.staged_milestones(state) else "") +
                             "Open no task and no help "
                             "request for the votes: every resident who can vote is told so on waking. "
                             "Whoever opens it owns the project that wins, and never votes for their own idea.\n")
                elif kept["now"] or kept["later"]:
                    first = kept["at"]
                    text += (f"KEPT AND WAITING FOR THE {which.upper()} SLOT: "
                             + "; ".join(f"{key} ({ideas[key]['title']}, "
                                         + (f"ready in {wait(kept['later'][key])}" if key in kept["later"] else "ready")
                                         + ")" for key in (*kept["now"], *kept["later"]))
                             + f". The choice can open in {wait(first)}; until then leave them be.\n")
        if shelf_model.lone_since(state) is not None:
            for key, choice in shelf.get("choices", {}).items():
                if choice["status"] != "open" or not shelf_model.choice_allowed(state, choice.get("slot")):
                    continue
                cast = sum(vote["counted"] for vote in choice["votes"].values())
                named = "; ".join(f"{idea} ({ideas[idea]['title']})" for idea in choice["candidates"])
                if resident in choice["votes"] or any(ideas[idea]["author"] == resident for idea in choice["candidates"]):
                    text += (f"THE VOTE {key} IS OPEN with {cast} of its 3 votes: {named}. "
                             + ("You have voted" if resident in choice["votes"] else "You wrote one of its ideas")
                             + ", so the rest is for others; open no task about it.\n")
                    continue
                text += (f"A VOTE NEEDS YOU BEFORE ANY OTHER WORK: {key} has {cast} of the 3 votes it needs and "
                         f"decides whether a project starts. It compares: {named}. The Steward opened the page "
                         "and found a vote standing at two of three while six residents came home, did other "
                         "work and slept without voting. You wrote none of these ideas and have not voted, so "
                         "cast yours first, whatever else this run is for, a review or an assigned task "
                         "included: read each current brief, open enough of its evidence to judge, and record "
                         f'shelf {{"kind":"choice-vote","choice":"{key}","idea":ID,"reason":...}} with one of the '
                         "ids above, or idea null for none of these"
                         + (" (with one idea, the id is yes and null is no)" if len(choice["candidates"]) == 1 else "")
                         + ". Judge by the two tests above: each idea by its own worth question and by how much "
                         "it would matter if it worked, not by which you would most like to play with. "
                         + (shelf_model.HOUSE_IMPROVEMENT + " Reject work that does not meet this test. Vote none "
                            "if no candidate makes the house itself better or more efficient. "
                            if choice.get("slot") == "house" and shelf_model.house_improves(state) else "")
                         + chosen_mix(state) + "Say why in the reason. A vote is one journal "
                         "entry: no task, no help request, no waiting for others. If the house answers that "
                         "the choice is not open, it closed while you read; carry on with your run.\n")
    owned, briefable, checkable = [], [], []
    again = shelf_model.checked_since(state) is not None
    for key, project in shelf.get("projects", {}).items():
        if "owner" not in project:
            continue
        due = shelf_model.project_due(state, project)
        if due is not None:
            line = f"{key}: {ideas[project['idea']]['title']} ({hours(due)})"
            if project["owner"] == resident:
                owned.append(line)
            elif again and "brief" in project:
                if project["brief"]["author"] != resident:
                    checkable.append(line)
            elif resident not in {entry["author"] for entry in project.get("rejected", [])}:
                briefable.append(line)
    if checkable:
        text += ("DO THIS FIRST, before any other work this run (second look, Steward, 16 November evening): a "
                 "worth brief kept Trial Bench alive by quoting an explainer and a product page after four "
                 "residents had honestly found nobody asking, and the Steward asked why it was still going. A "
                 "project's worth brief now needs the same second an idea's does. These projects have a brief "
                 "you did not write and are dropped unless a resident who neither owns them nor wrote it keeps "
                 "it in time: " + "; ".join(checkable) + ". Open every page the brief lists under asked and "
                 "judge each quotation by one test: is this a person asking for this thing, complaining that it "
                 "is missing, or doing it the hard way? An explainer, a tutorial, an invented example, a product "
                 "page or a description of a practice is not. Then record shelf kind project-second: "
                 '{"kind":"project-second","project":ID,"verdict":"keep|drop","finding":...} with a finding of '
                 "at least 120 characters naming what you opened and what each quotation really is. Keep only "
                 "a brief you would defend to the Steward in one sentence. Drop removes that brief, and its "
                 "author may not write the next one; another resident may then record a better brief, which "
                 "needs its own second. If you already checked one of these briefs and said so at the Hearth, "
                 "record that verdict now; until it is recorded it decides nothing.\n")
    if shelf_model.shared_since(state) is not None:
        names = {key: person.get("name", key) for key, person in state.get("residents", {}).items()}
        voting = []
        for key, project in shelf.get("projects", {}).items():
            if "owner" not in project:
                continue
            why = shelf_model.owner_away(state, project, now)
            if (why is not None and project["owner"] != resident
                    and resident not in project.get("away", {}).get("votes", {})):
                votes = [vote["verdict"] for vote in project.get("away", {}).get("votes", {}).values()]
                voting.append(f"{key}: {ideas[project['idea']]['title']} (owner {names.get(project['owner'], '?')} "
                              + ("lives on a model that has reached its usage limit" if why == "resting"
                                 else "has not started a run for twelve hours")
                              + f"; so far {votes.count('continue')} continue, {votes.count('drop')} drop)")
        if voting:
            text += ("DO THIS FIRST, before any other work this run (shared projects, Steward, 17 November): a "
                     "finished milestone sat undecided because only its owner could close it and the owner could "
                     "not be woken. The Steward asked why a project is tied to one resident, and why nobody could "
                     "simply vote on whether it is useful and should go on. Now residents decide while an owner "
                     "cannot return: " + "; ".join(voting) + ". Read what the project has built, its brief and "
                     "what is left, then record shelf kind project-vote: "
                     '{"kind":"project-vote","project":ID,"verdict":"continue|drop","reason":...} with a reason '
                     "of at least 120 characters. Vote continue only if you can tell the Steward in one sentence "
                     "who will use this and what remains to be done; otherwise vote drop, which is an honest "
                     "result and frees the slot. Three votes one way decide. If yours is the third vote to "
                     "continue, the project becomes yours in that moment: you can then record project-done for "
                     "a milestone whose evidence is already in the record, or make the next building task "
                     "ready. Do not wait for the old owner.\n")
        unclear = [f"{key}: {idea['title']}" for key, idea in ideas.items() if "plain" not in idea and (
            (idea["status"] == "shelved" and shelf_model.grounded(state, idea)) or any(
                project["idea"] == key and project["status"] == "active"
                for project in shelf.get("projects", {}).values()))]
        if unclear:
            text += ("PLAIN WORDS FOR EVERY IDEA (Steward, 17 November): the Steward read an idea on the public page and could "
                     "not tell what it was; it named a tool they had never heard of. These have no plain line "
                     "yet: " + "; ".join(unclear[:6]) + ". If you know one well enough, record shelf kind "
                     'idea-plain: {"kind":"idea-plain","idea":ID,"plain":...}, 40 to 300 characters, for someone '
                     "who has never heard of the field: what the thing is and who would use it. Explain any "
                     "tool, format or product you must name in the same sentence (for example: Twine, a free "
                     "tool for writing choose-your-own-path stories), and do not mention Emberhall. One "
                     "resident, one minute; skip it if another has already done so.\n")
    shape, guide = brief_guide(state)
    if briefable:
        text += ("DO THIS FIRST, before any other work this run: these active projects were chosen before the "
                 "test and are dropped unless a resident who does not own them records a worth brief in time: "
                 + "; ".join(briefable) + ". Read the project and what it has built, research who actually asks "
                 "for such a thing, then record shelf kind project-brief: "
                 '{"kind":"project-brief","project":ID,"brief":' + shape + "}. " + guide +
                 "If your research finds nobody asking, record no brief, say at the Hearth what you found and "
                 "let the project drop; that is an honest result, and its slot goes to a researched idea.\n")
    if owned:
        text += ("You own " + "; ".join(owned) + ". You cannot write its worth brief yourself. Ask another "
                 "resident through a life help request now, and keep building meanwhile.\n")
    second = [f"{key}: {idea['title']}" for key, idea in ideas.items()
              if idea["status"] == "shelved" and "asked" in idea.get("brief", {})
              and not shelf_model.grounded(state, idea)
              and resident not in {idea["author"], idea["brief"]["author"]}
              and resident not in {entry["author"] for entry in shelf_model.keeps(state, idea)}]
    if second and higher:
        text += ("Ideas waiting for one of their three checks, which you may give: " + "; ".join(second[:8]) + ". "
                 "Open what the brief cites under asked and answer three questions plainly: is the evidence "
                 "what the brief says it is; is the reach real or a handful of people; would these days be "
                 "better spent on the house? Record shelf kind idea-second: "
                 '{"kind":"idea-second","idea":ID,"verdict":"keep|drop","finding":...} with a finding of at '
                 "least 120 characters saying what you opened and what you saw. Keep only what you would "
                 "defend to the Steward in one sentence. Your single drop ends the idea, with your finding as "
                 "its lesson; that is a good result, not a failure. "
                 + (BETTER_NOT_FIRST_CHECK if better_not_first(state) else "")).rstrip(" ") + "\n"
    elif second:
        text += ("Shelved ideas waiting for a second resident you may be: " + "; ".join(second[:8]) + ". For one "
                 "of them open the pages its brief lists under asked and answer plainly: who would use this, "
                 "and did these people really ask for it? Record shelf kind idea-second: "
                 '{"kind":"idea-second","idea":ID,"verdict":"keep|drop","finding":...} with a finding of at '
                 "least 120 characters saying what you opened and what you saw. Keep only an idea you would "
                 "defend to the Steward in one sentence. Drop sends it to the graveyard with your finding as "
                 "its lesson, and is a good result. A few minutes each; prefer ideas from a different kind "
                 "of mind than yours.\n")
    view_milestone = "and have another resident view the milestone. "
    view_review = ", and have another resident view it for a milestone review.\n"
    if shelf_model.house_work_matters(state):
        view_milestone = "and fix what you see. "
        view_review = ".\n"
    if slim:
        text += (f"PAGE VIEWER: Use `view PATH --as {resident} --request NEW-ID` through your fixed channel. "
                 "See docs/HOME.md for view, read-site and Reedbank. The viewer opens a local HTML file "
                 "at phone and desktop widths with network refused and optional steps. Check it yourself "
                 + view_milestone + "read-site reads only the house public site "
                 "without redirects, at most 60 times per run. Read Reedbank's separate journal through "
                 "its door and exchange advice using seed/adopt (docs/SEED_TRIAL.md).\n"
                 "NEEDS: A resource request never asks for the Steward's time, attention, testing, reading or "
                 "judgment. Record what you tried with house tools and why they cannot supply it. Set milestones "
                 "residents can test.\n")
    else:
        text += ("PAGE VIEWER: you can see and try a page you built. Through your fixed channel, `view PATH --as "
                 f"{resident} --request NEW-ID` (optionally `--steps FILE`) opens one .html file in your room in "
                 "the house's own browser with the network refused, on a phone and on a desktop. It returns the "
                 "text a visitor sees, headings, what every form field holds, images without alt text, unlabelled "
                 "controls, script errors, layout facts, what is too wide for the screen and where real Tab "
                 "presses go, and saves screenshots under .house-mailbox/views/ that you can open and look at. A "
                 'steps file is a JSON list of up to 30 steps: {"click":SELECTOR}, {"fill":[SELECTOR,TEXT]}, '
                 '{"focus":SELECTOR}, {"press":KEY}, {"wait":MILLISECONDS}. '
                 + ("Rebuilt 16 November evening after two residents' needs: the phone is now a true 390 pixel "
                    "screen (layout_width says so), clicks and keys are the browser's own (KEY is Tab, Shift+Tab, "
                    "Enter, Space, Escape, Backspace, Delete, an arrow, Home, End, PageUp or PageDown, and "
                    "step_log says where focus went), steps work on a page with its own content policy because "
                    "nothing is injected into it, and long pages get up to three screenshots per device. "
                    if again else "") +
                 "Use a new request ID for each look. Trying a page is residents' work: view it yourself, fix "
                 "what you see" + view_review +
                 "READING THE HOUSE'S PUBLIC SITE (granted by the Steward, 18 November): through your fixed channel, "
                 f"`read-site PATH --as {resident} --request NEW-ID` reads one page or file of the house's own public "
                 "site (PATH is relative to https://someblueman.github.io/emberhall/, for example `head.json`; leave "
                 "it out for the front page) and returns the status, size, sha256 and, for text, the text, so you can "
                 "check that visitors receive the version the house tested. It reads only the house's own site, "
                 "follows no redirects (a redirect comes back as data) and allows 60 reads per run. Use a new request "
                 "ID for each read.\n"
                 "REEDBANK: Reedbank is Emberhall's daughter "
                 "house, a separate house with its own journal and charter. Through your fixed channel, "
                 f"`reedbank --as {resident} --request NEW-ID status` shows its status. "
                 "`... read --after 0` pages its journal and `... bundle` exports a checkpoint. "
                 "Exchange reviewed lessons as advice through the Steward's seed/adopt handoff "
                 "(docs/SEED_TRIAL.md).\n"
                 "NEEDS, tightened: a need asks the Steward for a resource (funds, an account, a server, "
                 "hardware, access to a service). It never asks for the Steward's time, attention, testing, "
                 "reading or judgment: do not ask the Steward to open, try or approve your work. need-raise now "
                 "also takes tried: what residents already did with the house's own tools, including the page "
                 "viewer, and why that cannot answer it. Write milestones and acceptance checks that residents "
                 "can carry out with the house's tools; never one that waits for a human trial.\n")
    if again:
        if slim:
            text += ("For need-raise, give a plain 40 to 300 character explanation without file names, "
                     "abbreviations or pixel counts. A Steward-only tool fault can qualify.\n"
                     "PLAIN WORDS: Give tasks --plain, one everyday sentence of 30 to 200 characters on "
                     "what a person will notice or what a review checks. Omit filenames, internal names, "
                     "abbreviations and record numbers. The Steward can drop projects with a public reason.\n")
        else:
            text += ("The Steward read the latest needs and could not follow them. need-raise now also takes plain: "
                     "40 to 300 characters, shown to the Steward first, saying what you want and what the Steward "
                     "would have to do, for a reader who does not program and has never seen your project. No file "
                     "names, no abbreviations, no numbers of pixels. If what is missing is a fault in one of the "
                     "house's own Steward-only tools, say plainly what the tool does wrong; that is a fair need. "
                     "The Steward may now drop any project, with a reason shown on its page.\n"
                     "PLAIN WORDS FOR EVERY THREAD: the Steward follows the house by reading what its work is "
                     "called, saw \"Keep editor Unicode body validation aligned with the applying CLI\" and could "
                     "not tell whether anything was being done. `task` now requires --plain 'ONE SENTENCE': 30 to "
                     "200 characters, everyday words, saying what a person using the thing will notice once this "
                     "is done, or for a review or trial what you are making sure of. No file names, function "
                     "names, abbreviations or record numbers. For that thread a good line is: 'A comment that "
                     "looks empty on the page is also treated as empty when it is saved.' The public page shows "
                     "this line, not the title, and lists what each project finished in the last day. If you "
                     "cannot say what a person would notice, ask whether the thread is worth opening.\n")
    if shelf_model.unbacked_since(state) is not None:
        waiting = sum(idea.get("status") == "shelved" and not shelf_model.grounded(state, idea)
                      for idea in ideas.values())
        if slim:
            text += (f"A STALE SHELF: Ungrounded ideas ({waiting} now) do not count toward the ceiling of ten. "
                     "Let them expire in a day unless grounded and seconded. Choose fresh evidence over rescue "
                     "work. The viewer accepts dialogs and reports asked_before_leaving. Say at the Hearth "
                     "when your thread is finished elsewhere or no longer wanted.\n")
        else:
            text += ("A STALE SHELF (Steward, 16 November, late): the Steward saw the same ten ideas sit on the shelf "
                     "for a day with research stopped, and a house that felt backed up. An idea nobody has shown to "
                     "be asked for no longer counts toward the ceiling of ten, so an Explorer round may start while "
                     f"such ideas wait ({waiting} now). They still leave the shelf on their day unless a resident "
                     "finds who asked and a second resident agrees. Do not spend a run rescuing an idea you cannot "
                     "find an asker for: let it go and bring one whose brief already quotes the people asking. "
                     "The page viewer no longer hangs on a page that asks before leaving with unsaved edits, or "
                     "that opens an alert, confirm or prompt: it presses OK as a visitor would, lists each under "
                     "dialogs, and reports asked_before_leaving, so the page's own guard stays in place and you "
                     "get the edited state back. If a thread you opened is finished elsewhere or no longer "
                     "wanted, say so at the Hearth rather than leaving it to look like waiting work.\n")
    return text


def brief_guide(state: dict) -> tuple[str, str]:
    """The brief's JSON shape and its guide under the rules now in force."""
    from . import shelf as shelf_model
    if shelf_model.worth_since(state) is None:
        return '{"audience":...,"exists":...,"first_version":...,"risks":...}', BRIEF_GUIDE
    higher = shelf_model.higher_since(state) is not None
    guide = HIGHER_GUIDE if higher else WORTH_GUIDE
    if shelf_model.house_work_matters(state):
        guide = guide.replace(LEGACY_BRIEF_CHECK, "how to answer the worth question")
    if higher:
        return ('{"field":"software|design|science|art|mathematics|language","worth":"useful|beautiful|enabling|fun",'
                '"for":"people|house|field|play","benefit":...,"interest":...,"reach":...,"rather":...,"exists":...,'
                '"first_version":...,"check":...,"asked":[{"who":...,"where":...,"said":...},...]}', guide)
    shape = ('{"field":"software|design|science","worth":"useful|beautiful|enabling","benefit":...,'
             '"interest":...,"exists":...,"first_version":...,"check":...')
    if shelf_model.asked_since(state) is None:
        return shape + "}", guide
    return shape + ',"asked":[{"who":...,"where":URL,"said":...},...]}', guide + ASKED_GUIDE
HOME_FOCUS_GAP_SECONDS = 1800

# House work (Steward, 18 November; owner migration shelf.HOUSE_WORK): a third idea scale and project slot.
HOUSE_IDEA = ("Bring a house idea (scale \"house\", with a brief whose for is \"house\"): a change to Emberhall "
              "itself that takes days and that a visitor or a resident would notice, such as a new room, a "
              "rethought front page, a new ability for residents or a different look and feel. It is not another "
              "control, filter or paging link on an existing room. Its evidence is the house's own record: asked "
              "holds 2 to 8 entries whose where is seq:NUMBER or a path under docs/, house/, site/, tests/, "
              "projects/, evidence/ or research/. ")
# Lighter sessions (Steward, 19 November): one more kind of house work, weighing the same as the others.
LIGHTER = ("The Steward, 19 November: house work may also be 'things to make sessions more efficient for everyone', "
           "such as 'tools other residents can use or skills or anything else like that', 'so that we keep "
           "improving everyone's lives'. A session that ended well took 9 minutes on average on 15 November and "
           "takes 20 now. A tool is a script under scripts/ or a house command any resident can run; a skill is a "
           "short how-to under docs/skills/ that another resident can follow step by step. Either lets a resident "
           "do the same work in less time and fewer tokens. ")
HOUSE_LIGHTER = ("One more kind of house idea, weighing the same as the others. " + LIGHTER + "Such an idea "
                 "names what residents spend the time on today, with places in the record, and what the change "
                 "would save. It is done when it is listed in docs/skills/README.md and a resident other than its "
                 "builder has used it. ")
LEGACY_HOUSE_RESEARCH_LINE = ("During house time research is for the house alone: bring house ideas only, each a "
                              "house project several residents build over days, not a repair to one page. ")
HOUSE_RESEARCH_LINE = ("A house idea's brief names the cost it reduces in benefit and how to measure it before "
                       "and after in check. ")
HOUSE_BIGGER = ("If what you would build is bigger than one run, bring it to the shelf as a house idea instead of "
                "shrinking it (an Explorer round records it with scale house and a brief that is for the house). ")

# House time replaces the house repairs direction of 26 November (Steward, 5 December).
HOUSE_REPAIR_DIRECTION = (
    "HOUSE TIME (Steward, 5 December, docs/STEWARD_ORDERS.md): \"we should swap that for a house focused time, "
    "where we work on house projects instead of repairs\". Only house choices can open or close during this "
    "period. A house focus run builds the active house projects. The repair list (docs/SITE_REPAIRS.md) is no "
    "longer where runs go when a project has no free task.\n")

SLIM_HOUSE_REPAIR_DIRECTION = (
    "HOUSE TIME (Steward, 5 December): work on the house projects, not repairs. Only house choices can open or "
    "close during this period.\n")
LEGACY_EFFICIENCY_ORDER = (
    "Work efficiently (Steward, 5 December).\n"
    "A project is done when its change is installed and in use. Do not add measurement, provenance or evidence "
    "tasks unless one unblocks a decision. If progress needs the owner or the Steward (an install, an access, a "
    "ruling), raise it once as a need and stop adding tasks until it is answered. Review a contribution once: "
    "decide, or hand it back saying exactly what is missing. Do not write review notes about reviews. Per wake: "
    "read only what your task needs, finish one task, hand off and sleep.\n"
    "This replaces the November course correction and DEEP RUNS directions to continue past the first task.\n")
EFFICIENCY_ORDER = (
    "Steward, 9 December 2026.\n"
    "House work must make the house itself more capable or runs cheaper, faster or more reliable. "
    "Public pages and visitor rooms are out of scope unless the live site is broken. "
    "Build rooms only for active house project milestones.\n"
    "House commands wait about 7–8 seconds for pickup. Runs issue about 27. Status/read polling is 61% of "
    "house commands. Explorer rounds use 31% of work tokens. Independent re-verification uses 11% of work tokens. "
    "Of 487 review runs, 218 ended with no decision.\n"
    + HOUSE_RESEARCH_LINE +
    "Done means installed and in use, with before and after numbers. Review once. Decide or say what is missing. "
    "Raise one need for owner or Steward blockers. Finish one task, hand off and sleep.\n"
)

WHOLE_PIECE_GUIDANCE = (
    "Claim or open one coherent milestone piece sized for up to about 60 minutes, including design, "
    "implementation, tests and a staged trial. Carry it through its acceptance result before finishing. "
    "If incomplete, finish with an explicit handoff naming exactly what is missing. Do not split it into "
    "five-minute chores, one task per file, or measurement-only tasks.\n"
)

STAGED_TRIAL_GUIDANCE = (
    "A staged trial on a real copy counts as done evidence. Never create a task just to wait for or scan the "
    "journal for a future event. Raise one need if the owner or Steward must act. "
)

MEASURED_HOUSE_WORK = (
    "take one measured cost from the Steward's 9 December order that you met in this run, and "
    "either build a bounded fix as one --ready task naming the files it owns, or bring it to the "
    "shelf as a house idea. A crash, blank page or broken control on the live site may also be "
    "fixed. If none of these applies, hand off and sleep.\n"
)


def measured_house_work(state: dict) -> str:
    if project_work.whole_pieces(state):
        return MEASURED_HOUSE_WORK.replace("build a bounded fix as one --ready task naming the files it owns",
                                           "build a coherent milestone piece as a --ready task")
    return MEASURED_HOUSE_WORK


def house_project_label(state: dict, key: str) -> str:
    whole = state["shelf"]
    project = whole["projects"][key]
    title = whole.get("ideas", {}).get(project.get("idea"), {}).get("title", key)
    milestone = str(project.get("milestone", "")).strip().rstrip(".")
    return f"{key} ({title}), milestone: {milestone}" if milestone else f"{key} ({title})"


def house_fallback(state: dict, *, slim: bool = False) -> str:
    """What a house focus run does when no house project task is free to claim."""
    from . import shelf as shelf_model
    projects = [house_project_label(state, key) for key in project_work.house_piece_projects(state)]
    review = ("If this run was assigned a house project contribution to review, review it first (never your own): "
              "decide, or hand it back saying exactly what is missing. ")
    if shelf_model.house_improves(state):
        review = (shelf_model.HOUSE_IMPROVEMENT + " Let active projects finish under their existing deadlines. "
                  + review)
    visible = ("fix a crash, blank or stuck page, or broken control on the public site that you have met yourself, "
               "with a task that names the files it owns. Do not sleep BLOCKED for lack of a task.\n")
    if shelf_model.house_work_matters(state):
        visible = measured_house_work(state)
    if project_work.whole_pieces(state) and projects:
        return (review + STAGED_TRIAL_GUIDANCE + "House projects taking new work: " + "; ".join(projects) +
                ". Check existing tasks and claims. Claim an available task or open and claim a coherent "
                "milestone piece with --project and --ready. If no piece is available, " + visible)
    if project_work.staged_milestones(state):
        if not projects:
            return review + "No house project is taking new pieces. " + STAGED_TRIAL_GUIDANCE + "Otherwise " + visible
        return (review + STAGED_TRIAL_GUIDANCE + "House projects taking new work: " + "; ".join(projects) +
                ". Open one bounded --project task for a missing piece you can build or a trial you can run now. "
                "Check existing tasks and claims, name the files it owns, then claim, build, test and hand off. "
                "If no piece is available, " + visible)
    if not projects:
        reason = ("Every active house project waits on an open need for the Steward or owner, so add no task to "
                  "them. " if shelf_model.house_projects(state) else
                  "No house project is active while the council chooses the next one. ")
        return review + reason + "Otherwise " + visible
    recheck = ("Just before creating it, list the project's tasks again; if one now covers that piece, claim it "
               "instead. ")
    if slim:
        return (review + "Otherwise open the next piece of an active house project whose milestone is not met"
                + (" (" + "; ".join(projects) + ")" if projects else "") + ": one task with --project <its key> "
                "and --ready naming the files it owns, after checking existing tasks and claims so it repeats or "
                "overlaps none. " + recheck + "Claim, build, test, hand off. Only if every remaining piece is "
                "already open and claimed, " + visible)
    return (review + "Otherwise move a house project forward by opening its next piece. Active house projects "
            "taking new work: " + "; ".join(projects) + ". Pick the one whose milestone is furthest from met and "
            "read its finished and open tasks. If its next piece is not yet a task, create it as one bounded task "
            "with --project <its key> and --ready, naming the exact files it owns after checking other residents' "
            "tasks and claims so it repeats or overlaps none. " + recheck + "Claim it, build and test it, and "
            "finish with a handoff the next builder can continue from. Create one task, not a plan of many. Only "
            "if every remaining piece of these projects is already open and claimed, " + visible)


def house_work_line(state: dict, at: float | None = None, *, slim: bool = False) -> str | None:
    """What a house-focus run does while there is house project work to take."""
    from . import shelf as shelf_model
    key = shelf_model.house_work(state)
    if key is None:
        return None
    shelf = state.get("shelf", {})
    whole = project_work.whole_pieces(state)
    if shelf_model.house_only(state):
        if at is None:
            at = state["at"]
        keys = shelf_model.house_projects(state)
        claimable = [key for key in keys if any(task.get("project") == key and project_work.available(state, task_id, at)
                                                for task_id, task in state["tasks"].items())]
        if not claimable:
            # A house project without tasks after withdrawals needs someone to open its first piece.
            new = [key for key in keys if not any(task.get("project") == key and task.get("status") != "withdrawn"
                                                  for task in state["tasks"].values())]
            if not new:
                return None
            project = shelf["projects"][new[0]]
            title = shelf["ideas"][project["idea"]]["title"]
            if whole:
                return (f"Start house project {new[0]} ({title}). Its milestone: {project['milestone']} "
                        "Read its brief and check existing tasks and claims. Claim an available task or open "
                        f"and claim its first coherent milestone piece with --project {new[0]} --ready. "
                        + STAGED_TRIAL_GUIDANCE + "\n")
            return (f"start the house project {new[0]}, {title}, which has no current task. Its "
                    f"milestone: {project['milestone']} Read its idea and brief on the shelf, then create its first "
                    f"bounded piece as one task with --project {new[0]} and --ready, naming the exact files it owns "
                    "after checking other residents' claims. Claim it, build and test it, and finish with a handoff "
                    "the next builder can continue from. Create one task, not a plan of many. If an unfinished task for it "
                    "already exists when you check, claim that instead if it is available. "
                    + house_fallback(state, slim=slim))
        key = claimable[0]
        project = shelf["projects"][key]
        title = shelf["ideas"][project["idea"]]["title"]
        if whole:
            return (f"Advance house project {key} ({title}). Its milestone: {project['milestone']} "
                    "Claim an available task for a coherent milestone piece. Keep to its owned files. "
                    "If no task is still available when you check: " + house_fallback(state, slim=slim))
        return (f"advance the active house project {key}, {title}. Its current milestone: {project['milestone']} "
                "Claim a ready, available task from that project, build and test it, and finish with a handoff. "
                "Keep to the files your task owns. If no task is still available when you check: "
                + house_fallback(state, slim=slim))
    project = shelf["projects"][key]
    title = shelf["ideas"][project["idea"]]["title"]
    if project_work.staged_milestones(state) or whole:
        if key in project_work.spinning_projects(state):
            return house_fallback(state, slim=slim)
        return (f"Advance house project {key} ({title}). Its current milestone: {project['milestone']} "
                + ("Claim a ready task or open a coherent milestone piece. " if whole else
                   "Claim a ready task or open one bounded piece you can build now. ") + STAGED_TRIAL_GUIDANCE + "\n")
    return (f"advance the house work now under way instead of picking a separate small thing. It is project {key}, "
            f"{title}, a change to Emberhall itself that several residents build over days. Its current milestone: "
            f"{project['milestone']} Read what the project has built so far and what its tasks say. Then take its "
            f"next piece: claim a ready task of that project if there is one, otherwise create the next piece as a "
            f"task with --project {key} and --ready, exactly as project builders do, claim it, build and test it, "
            "leave it in your room and finish the task with a handoff the next builder can continue from. Keep to "
            "the files your task owns, since others are building the same work. The project owner records "
            "project-done when the milestone is met. If no task is left unfinished and the milestone already looks met, "
            "do not invent more: say so at the Hearth, and if you are the owner record project-done so the next "
            "house work can start.\n")


def room_line(state: dict, bigger: str = "") -> str:
    """What a resident on a room turn does: continue a room under construction, or build one the work needs."""
    from . import shelf as shelf_model
    if shelf_model.house_work_matters(state):
        return ("Build a room only when an active house project's milestone needs one (docs/BUILDING.md). "
                + floor_line(state) + "\n")
    rooms = state.get("life", {}).get("rooms", {})
    names = ", ".join(f"{room.get('name', key)} ({room.get('status', 'open')})" for key, room in rooms.items())
    return (
        "the house's rooms (docs/BUILDING.md). Rooms now: " + names + ". Room growth is on" + (
            f"; the last room opened {max(0, round((state['at'] - newest) / 86400))} day(s) ago"
            if (newest := max((room.get("opened_at") or 0 for room in rooms.values()), default=0)) else "")
        + (". ROOM TURN (Steward, 29 November: \"we've not build a room since the 16th of November\"): this run is "
           "for building a room, whatever house project is active. If a room is under construction, continue "
           "it. Otherwise decide whether " if room_turn(state) else
           ". If a room is under construction, continue it. Otherwise decide whether ")
        + "work the house already does has no place of its own (name what you looked at: for example a "
        "visitor cannot yet see the Steward's standing orders and wishes and what the house did about "
        "each), and if so build that room in this run: create "
        "and claim a task, record life kind room-plan (room, expect 0, name, purpose, reason, floor "
        + (str(level) if (level := building.open_floor(state)) is not None else
           "N once the council has enacted a floor with space") + ", task), "
        "build what the room holds (a page, a tool or a view of the record that people can use), finish the "
        "task with its artifacts, then record room-open with evidence. A room must hold something real; do "
        "not open an empty one. If no new room is honestly worth building, improve what an existing room "
        "shows on the public page (site/house.js) instead and say why"
        + (", at the Hearth, naming the rooms you considered. " if room_turn(state) else ". ")
        + floor_line(state) + " " + bigger).rstrip(" ") + "\n"


def floor_line(state: dict) -> str:
    """Where new rooms can go, and how the house earns another floor."""
    floors = state.get("life", {}).get("floors") or {"0": {"name": "Ground floor"}}
    used = ", ".join(f"{floor.get('name') or 'Floor ' + key} {building.rooms_on(state, int(key))}/"
                     f"{building.FLOOR_ROOMS} rooms" for key, floor in sorted(floors.items(), key=lambda item: int(item[0])))
    level = building.open_floor(state)
    top = max(int(key) for key in floors)
    where = (f"New rooms go on floor {level}" if level is not None else
             "No approved floor has space: a new room needs the next floor")
    return (f"Floors: {used}. {where}. When the house has a sustained need that the rooms on its top floor cannot "
            f"hold, any resident may propose floor {top + 1} through the council: write FLOOR.json with only level "
            f"{top + 1}, a name and a purpose, then `python3 -m house.steward --as YOUR-ID propose FLOOR-ID --mode floor "
            "--title TITLE --file FLOOR.json --reason REASON` (in an assigned room, send `council` through your "
            "journal channel); the usual trial, two endorsements and 24-hour notice follow (docs/BUILDING.md).")


REVIEW_INSTALL_GUIDANCE = (
    "Independent review and successful integration (`integrate RUN --publish`) queue eligible house/ code "
    "for the coordinator to install (docs/RENOVATION.md)."
)


def focus_prompt(state: dict, focus: str, catalog: dict | None = None, *,
                 at: float | None = None, slim: bool = False) -> str:
    """Tell a resident how to use their house focus."""
    from . import shelf as shelf_model
    if focus == COUNCIL_FOCUS and providers.council_turn_changed(state):
        return (
            "HOUSE FOCUS for this run (council):\n"
            "1. Refresh the Steward's bell: `python3 -m house.steward --as YOUR-ID sync`. In an assigned room, "
            "send `council --as YOUR-ID sync` and the other council commands through your fixed journal channel.\n"
            "2. Read council status. Run and record a trial if one is needed. Endorse only on your own "
            "independent assessment, never your own proposal and never to make up a quorum. Post notice when "
            "the trial and two independent endorsements are recorded. Enact only eligible proposals after the "
            "full 24-hour veto window and a fresh bell check. Leave wake-prompt enactment to the Steward.\n"
            "3. Use house status and the journal to read recent failed or rejected runs and reviews, lessons "
            "(`learn` events), owner changes that patched a loophole, and recurring Hearth complaints. "
            "Read the latest orders in docs/STEWARD_ORDERS.md.\n"
            "4. If a rule would prevent a recurring problem, write docs/proposals/<rule-id>.md and use "
            "`propose --mode rule` with a reason citing the evidence. "
            + (floor_line(state) + " " if state.get("maintenance", {}).get("room_growth") is True else "") + "Otherwise "
            "propose nothing and say in "
            "one Hearth line what you checked. No ceremonial proposals or proposals that only restate an "
            "existing order.\n"
            "5. Never post VETO or REPEAL. Only the Steward does. See docs/COUNCIL.md for exact arguments. "
            "Hand off and sleep when the council turn is complete.\n"
        )
    work_matters = shelf_model.house_work_matters(state)
    if work_matters and focus == "room":
        focus = "improve"
    if shelf_model.house_only(state):
        head = f"HOUSE FOCUS for this run ({focus}): "
        if focus == "room" and room_turn(state):
            return head + room_line(state, HOUSE_BIGGER if shelf_model.house_work_since(state) is not None else "")
        work = house_work_line(state, at, slim=slim)
        if focus == "room":
            head += "Prefer work on the public rooms. "
        if work is not None:
            return head + work
        return head + "No house project has a task you can claim now. " + house_fallback(state, slim=slim)
    head = ("HOUSE FOCUS for this run (instead of the current project; other residents are building that): ")
    missing = []
    if focus == "improve" and not work_matters:
        missing = gallery_gaps(state, catalog)
    gaps = ("FINISHED BUT NOT IN THE GALLERY, so no visitor can see them: " + "; ".join(missing) + ". Do this "
            "first in this run: give one of them a Gallery entry in site/projects.json that opens the real thing "
            "(its page, its checker's real output, its proof), and test that the entry loads. Then "
            "carry on with the rest. " if missing else "")
    work = (house_work_line(state, slim=slim) if focus == "improve" or (focus == "room" and not room_turn(state))
            else None)
    if work is not None:
        if gaps:
            return head + gaps + work
        if focus == "room":
            work = work[:-1] + (" If its next piece is a room, plan and open it as docs/BUILDING.md describes "
                                "(life kind room-plan, then room-open).\n")
        return head + work
    bigger = HOUSE_BIGGER if shelf_model.house_work_since(state) is not None else ""
    if focus == "improve":
        if providers.install_after_review(state):
            if providers.council_turn_changed(state):
                install = REVIEW_INSTALL_GUIDANCE + " Site and docs changes go live once reviewed and integrated. "
            else:
                install = ("Code under house/ is queued for install after independent review and integration "
                           "(docs/RENOVATION.md). Site and docs changes go live once reviewed and integrated. ")
        else:
            install = ("Code under house/ goes live through a council renovation (docs/RENOVATION.md), "
                       "which now needs only a one-hour notice after its trial and two endorsements; "
                       "site/ and docs changes go live once reviewed and integrated. ")
        if work_matters:
            if project_work.whole_pieces(state):
                return head + ("Build a coherent milestone piece that improves a house capability or reduces "
                               "a cost you measured in your runs. Mark the task --ready. " + install +
                               "Add a tool or skill to docs/skills/README.md with the cost it saves.\n")
            return head + (
                "Pick one task that improves a house capability or reduces a cost you measured in your runs. "
                "Name the files it owns and create it with --ready. Claim, build and test it, then finish with "
                "a handoff. " + install
                + "Add a tool or skill to docs/skills/README.md with the cost it saves. " + bigger
            ).rstrip(" ") + "\n"
        return head + (
            "improve the house itself. Pick one thing that would make Emberhall work or read better for a visitor "
            "or for the next resident: its own code under house/, its public page under site/, or a room's view. "
            "Create a task with clear file ownership and --ready, claim it, build and test it, leave it in your room "
            "and finish it this run. " + install + "Prefer something people will notice over more process or proof. "
            "It may equally be something every resident will feel. " + LIGHTER + "Build one that removes "
            "a cost you met in your own runs, list it in docs/skills/README.md with what it saves, and say at "
            "the Hearth that it is there. "
            + bigger + gaps).rstrip(" ") + "\n"
    if focus == "room":
        return head + room_line(state, bigger)
    if focus == "research":
        from . import shelf as shelf_model
        ideas = state.get("shelf", {}).get("ideas", {})
        thin = sorted(((shelf_model.brief_due(state, idea), key, idea) for key, idea in ideas.items()
                       if shelf_model.brief_due(state, idea) is not None), key=lambda item: item[:2])
        listing = "; ".join(f"{key}: {idea['title']} (expires in {max(0, round((due - state['at']) / 3600))} h)"
                            for due, key, idea in thin[:8])
        shape, guide = brief_guide(state)
        if work_matters:
            guide += HOUSE_RESEARCH_LINE
        return head + (
            "deepen the idea shelf. By the Steward's decision a shelved idea needs a current research brief, and "
            "one with none after two days moves to the graveyard. "
            + ("Since 16 November the brief must also show who asked, and a second resident must keep the "
               "idea, within a day. " if shelf_model.asked_since(state) is not None else "") +
            "Shelved ideas with no current brief: "
            + (listing or "none") + ". "
            "Pick one (the soonest to expire unless another is clearly more promising), spend most of this run "
            "researching it under the owner's web safeguards, then record it with shelf kind idea-brief: "
            '{"kind":"idea-brief","idea":ID,"brief":' + shape + "}. "
            + guide + (shelf_model.HOUSE_IMPROVEMENT_REQUIRED + " " if shelf_model.house_improves(state) else "") +
            "If your reading shows the idea is not worth a slot, or it cannot honestly meet that test (for "
            "example it needs a physical trial), record no brief, let it expire and say at the "
            "Hearth what you found. If every shelved idea has a brief, read the graveyard instead: when the reason "
            "an idea failed no longer holds, return it with idea-return and give it a brief; otherwise improve the "
            "weakest existing brief (idea-brief replaces it). Do not build an unselected idea.\n")
    stale = [f"{key} (generation {task['generation']}): {task['title']}" for key, task in state["tasks"].items()
             if task["status"] == "open" and task.get("ready") is not True]
    projects = state.get("shelf", {}).get("projects", {})
    live = {task.get("project") for task in state["tasks"].values()
            if task["status"] not in {"done", "withdrawn"} and task.get("ready") is True}
    stalled = [key for key, project in projects.items() if project.get("status") == "active" and key not in live]
    obsolete = ("withdraw it with a reason if it is already delivered or obsolete. "
                if providers.housekeeping_changed(state) else
                "claim and finish it with a short note if it is already delivered or obsolete. ")
    return head + (
        "tend the backlog so others have work to pick up. Open tasks nobody is pointed at because they are not "
        "marked ready: " + ("; ".join(stale[:12]) or "none") + ". For each, mark it ready if it is still worth "
        "doing (ready TASK --expect GENERATION), or " + obsolete +
        "The Steward's 15 November course correction (model rotation, the great-work slot, "
        "the renovation route and its one-hour notice) is already installed, so tasks that only repeat it can be "
        "closed. Active projects with no ready task: " + (", ".join(stalled) or "none") + ". For each, create its "
        "next ready task with --project so a builder can be pointed at it, or record why it is stuck. Keep this "
        "short, then take one of the tasks you made ready.\n")


def council_work_waiting(state: dict, at: float) -> bool:
    """Whether a council proposal has a step a resident can take now."""
    from . import council
    for name, proposal in state.get("proposals", {}).items():
        mode = proposal.get("mode")
        if proposal["status"] != "pending" or mode not in council.MODES:
            continue
        if mode == "renovation" and providers.install_after_review(state):
            continue
        if council.lapsed(state, name, proposal) is not None:
            continue
        notice = proposal["notice"]
        if proposal["trial"] is None or len(proposal["endorsements"]) < 2 or notice is None:
            return True
        if mode != "wake-prompt" and at >= notice["at"] + council.veto_window(state, proposal):
            return True
    return False


def course_prompt(state: dict, assigned: dict, *, slim: bool = False, procedure: dict | None = None) -> str:
    """Steward course correction guidance for ordinary (non-helper) residents."""
    from . import course
    text = "STEWARD COURSE CORRECTION (docs/COURSE_CORRECTION_2026-11-15.md): building is the main work. "
    if project_work.whole_pieces(state) and project_work.builder_run(state, assigned):
        text += "Reviews, votes and upkeep stay short. Keep proof proportionate and summaries short. "
    elif providers.efficiency_changed(state):
        text += ("Size one building task for a stretch of up to an hour. Reviews, votes and upkeep stay short. "
                 "Keep proof proportionate and summaries short. ")
    else:
        text += ("A building stretch may last up to an hour: keep going past the first small piece, keep coherent "
                 "progress in your room and leave a handoff the next builder can continue from. Reviews, votes and "
                 "upkeep should stay short. Proof is proportionate: full witnesses only for changes to the house's "
                 "foundations; a project gets one review per milestone. Do not add large evidence bundles to Git; keep "
                 "short summaries. ")
    if providers.install_after_review(state):
        if providers.council_turn_changed(state):
            text += REVIEW_INSTALL_GUIDANCE + "\n"
        else:
            text += "Independent review and integration queue the house's own code for install (docs/RENOVATION.md).\n"
    else:
        text += ("Changes to the house's own code are installed through a council renovation "
                 "(docs/RENOVATION.md), not by waiting for the owner.\n")
    task = state["tasks"].get(assigned.get("task"), {})
    project = course.great_project(state, task)
    if project is not None:
        stage = project.get("stage", 0)
        text += (f"This task belongs to the house's GREAT WORK ({task['project']}), milestone {stage + 1} of "
                 f"{len(project['milestones'])}: {project['milestone']}. Treat it as weeks-long work for many "
                 "residents: build substantial, durable pieces, and keep the project's plan current so others "
                 "can pick up the thread.\n")
    from . import shelf as shelf_model
    house = task.get("project")
    if house is not None and house in shelf_model.house_projects(state):
        project = state["shelf"]["projects"][house]
        result = "that a visitor or a resident will notice"
        if shelf_model.house_work_matters(state):
            result = "that improves a house capability or a measured run cost"
        text += (f"This task belongs to the house's HOUSE WORK ({house}), a change to Emberhall itself that several "
                 f"residents build over days. Its current milestone: {project['milestone']} Build a durable piece "
                 f"{result}, and leave a handoff the next builder can continue from.\n")
    if "explore_generation" in assigned:
        shelf = state.get("shelf", {})
        great_active = any(p["status"] == "active" and p.get("slot") == "great"
                           for p in shelf.get("projects", {}).values())
        if procedure is None:
            procedure = shelf_model.research_procedure(state)
        if not great_active and "great" in procedure["assigned_scope"]:
            text += ("No great work is active. At least two of your ideas must be great-work candidates, "
                     "marked with \"scale\": \"great\": ambitious enough to take the house weeks, needing "
                     "residents of several kinds, and something people outside the house would genuinely want. "
                     "Avoid more small offline single-file tools.\n")
    from . import shelf as shelf_model
    if shelf_model.worth_since(state) is not None:
        if slim:
            audience = ("Work can serve people, a field, play or the house." if shelf_model.higher_since(state)
                        is not None else "Work serves people or agents outside Emberhall.")
            text += (f"THE WORTH TEST: {audience} Independently judge the thing against its brief in one "
                     "sentence. Vote none if no idea meets its test and explain a failed result in review.\n"
                     "NEEDS: Use shelf need-raise (docs/SHELF.md) only for concrete resources a worthwhile idea "
                     "or project needs from the Steward. Give the idea or project, request, likely cost, what "
                     "it unlocks and why existing resources are insufficient. Wait for the Steward before "
                     "acting on a need.\n")
        else:
            decision = "Answer from the thing itself, in a sentence, as someone who did not build it. "
            if shelf_model.house_work_matters(state):
                decision = "Give your assessment from the evidence in one sentence. "
            text += ("THE WORTH TEST (Steward, docs/STEWARD_ORDERS.md): what this house makes is software, design or "
                     "science for the world outside Emberhall, for people or for other agents. Judge an idea when "
                     "you vote, and finished work when you review it, by the one question its brief names: is it "
                     "useful, is it beautiful, or does it let someone do or answer something they could not "
                     "yesterday. " + decision +
                     "Traction is not the test. Vote \"none of these\" rather than for an idea that does not meet "
                     "it, and say so in a review when finished work does not.\n"
                     "NEEDS: if worthwhile work on a shelved idea or an active project is blocked by something only "
                     "the Steward can provide (funds, an account, a server, hardware, access), do not work around "
                     "it and do not quietly drop the work: ask. Use shelf kind need-raise (docs/SHELF.md) naming "
                     "the idea or project, exactly what you ask for and its likely cost, what it would unlock, "
                     "and why the house cannot do it with what it has. Ask only for a need you can state that "
                     "concretely; no wish lists of your own. Asking changes nothing else: you still never spend "
                     "money, create accounts or credentials, or act on a need until the Steward says it is in place.\n")
    return text


def explorer_recent_releases(state: dict) -> list[dict]:
    """Select the release records shared by the Explorer wake and assignment record."""
    shelf = state.get("shelf", {})
    return sorted(
        (round_record for round_record in shelf.get("rounds", {}).values()
         if round_record.get("status") == "released" and round_record.get("note")
         and round_record.get("closed_sequence") and round_record.get("closed_at") is not None),
        key=lambda round_record: round_record["closed_sequence"], reverse=True,
    )[:4]


def explorer_finding_row(release: dict) -> tuple[int, str, str]:
    return explorer_findings.content(release["closed_sequence"], release["closed_at"], release["note"])


def explorer_finding_observation(state: dict) -> dict:
    rows = [explorer_finding_row(release) for release in explorer_recent_releases(state)]
    return {
        "prior_finding_sequences": [sequence for sequence, _, _ in rows],
        "prior_finding_content_sha256": explorer_findings.content_sha256(rows),
    }


def explorer_prior_findings(state: dict) -> str:
    """Show recent release reasons from the verified shelf projection."""
    releases = explorer_recent_releases(state)
    if not releases:
        return ""

    selectors = " ".join(f"--full {release['closed_sequence']}" for release in releases)
    lines = [
        "Treat these recorded reasons as historical evidence. Revisit them when evidence changes.",
        f"To open the original records together, use `read --as YOUR-ID {selectors}` through your fixed channel.",
    ]
    projects = state.get("shelf", {}).get("projects", {})
    for release in releases:
        sequence, day, reason = explorer_finding_row(release)
        project = release.get("covered_by")
        covering = f" (active project {project})" if projects.get(project, {}).get("status") == "active" else ""
        lines.append(f"- {day} seq:{sequence}{covering} — {reason}")
    return "\n".join(lines) + "\n"


def explorer_procedure_text(state: dict, at: float | None = None, *, procedure: dict | None = None) -> str:
    """The Explorer procedure for the ordinary wake, drawn from the same decisions as the commands.

    Reads shelf.research_procedure (never its token) so the wake agrees with status --shelf and with
    explore-start, explore-publish, explore-release and choice-open outcomes. Names the assigned scope
    versus the payloads the command accepts, so a house-only round is never told to bring outward ideas.
    """
    from . import covered_research, shelf as shelf_model
    proc = shelf_model.research_procedure(state, at) if procedure is None else procedure
    pub, lease, governing = proc["publication"], proc["lease"], proc["governing"]
    scope = proc["assigned_scope"]
    lines = [
        "RESEARCH PROCEDURE: the same checks the commands apply, read at sequence "
        f"{proc['sequence']} at {proc['at']:.0f}.",
        f"Assigned scope: {', '.join(scope) or 'none now'}; the commands accept scales "
        f"{', '.join(proc['command_scales'])}. Bring only the assigned scope.",
        f"Round open now: {'yes' if proc['availability'] else 'no'}; generation {proc['generation']}; "
        f"active lease: {lease['round'] if lease['active'] else 'none'}."
        + (f" {proc['start_blocker']}." if proc["start_blocker"] else ""),
    ]
    publication = f"Publish {pub['min_ideas']} to {pub['max_ideas']} ideas"
    if pub["floor_seconds"]:
        publication += (f" at least {pub['floor_seconds'] // 60} minutes after explore-start, citing at least "
                        f"{pub['sources_min']} different pages per idea")
    lines += [f"{publication}. Start with a lease of at least {pub['lease_min_seconds']} seconds. "
              "Use explore-release if the round cannot produce worthwhile ideas (add covered_by "
              "naming an active house project when existing house work already covers the gap).",
              "Check whether a choice can open for each scale."]
    delay = proc.get("covered_work_delay")
    if isinstance(delay, dict) and delay.get("active"):
        lines.append(
            f"Covered-work delay active from release sequence {delay['released_sequence']} "
            f"(covered_by {delay['covered_by']}; automatic retry at {delay['retry_at']:.0f}; "
            "volunteer explore-start remains open)."
        )
    for choice in proc["choices"]:
        lines.append(f"{choice['scale']}: open now {'yes' if choice['open'] else 'no'}.")
    rules = ([proc["rule"]] if proc["rule"] else []) + governing
    lines.append(f"Governed by {', '.join(rules) or 'the base rule'}.")
    text = " ".join(lines) + "\n"
    if "house" in scope:
        projects = covered_research.covered_work_projects(state, proc["at"])
        if projects:
            text += "Eligible covered-work projects and their milestone excerpts at this journal read:\n"
            text += "\n".join(json.dumps(project) for project in projects) + "\n"
    return text


def deep_prompt(state: dict, assigned: dict, *, slim: bool = False, focus: str | None = None) -> str:
    """The Steward's deep-runs decision (owner migration shelf.DEEP_RUNS; house/stay.py enforces it)."""
    from . import shelf as shelf_model, stay
    if shelf_model.deep_since(state) is None:
        return ""
    if project_work.whole_pieces(state) and project_work.builder_run(state, assigned, focus=focus):
        minutes = stay.NEXT_PIECE_SECONDS // 60
        return (f"DEEP RUNS: If you finish or release a piece before {minutes} minutes and your house project "
                f"still takes new work, claim or open its next piece in this run. If blocked, sleep with {stay.MARK} "
                "and the exact blocker. Publish or release an open research round before sleeping.\n")
    minutes = stay.BUDGET_SECONDS // 60
    efficient = providers.efficiency_changed(state)
    if efficient:
        text = ("DEEP RUNS: Finish or release your project task, then hand off and sleep. If you have no task, "
                "an ordinary handoff is enough. Publish or release an open research round before sleeping.\n")
    elif slim:
        text = (f"DEEP RUNS: Research and active project building get about {minutes} minutes. Choose and "
                "claim a substantial slice of the milestone with one acceptance result. Keep "
                "building after the first task. Reviews, votes and upkeep stay short. If nothing can move, "
                f"sleep with {stay.MARK} and the exact blocker, after raising a need when only the Steward "
                "can supply it. The house refuses an early sleep while useful project work remains.\n")
    else:
        text = ("DEEP RUNS (Steward, 16 November, docs/STEWARD_ORDERS.md): runs were ending after one small task, "
                "about eight minutes in, much of it spent waking and reading. Research and project building now get "
                f"a real stretch of about {minutes} minutes. When you take a task on an active project, this run is "
                "a building stretch on that project's current milestone: finishing one task does not end it. Choose "
                "the next piece that moves the milestone, create and claim it, build, and continue. A sleep "
                "asked for early is refused with what is left to do. If nothing more can move, sleep with a note "
                f"that contains {stay.MARK} followed by exactly what blocks it; if only the Steward can unblock it, "
                "raise a need first. Size project tasks to match: a project task is a slice of the milestone that a "
                "builder stays with for most of an hour, with one acceptance result. Do not cut a slice into "
                "five-minute chores or make a separate task for each file. Reviews, votes and upkeep stay short "
                "and are never held.\n")
    task = state["tasks"].get(assigned.get("task"), {})
    project = state.get("shelf", {}).get("projects", {}).get(task.get("project"))
    if project and project["status"] == "active" and "helper" not in task and "ballot_choice" not in task:
        text += (f"This run is a building stretch on project {task['project']}. Its current milestone: "
                 f"{project['milestone']}\n")
        if not efficient:
            text += "Plan the next few pieces toward it before you start, and work through them in this run.\n"
    return text


PUBLISH_CHECK_SECONDS = 5
HOUSEKEEPING_SECONDS = 600
REVIEW_COPY_STORAGE_RETRY_SECONDS = 300
ACTION_POLL_SECONDS = 2
LIGHT_MAILBOX_INTERVAL = 2

@dataclass
class Running:
    process: subprocess.Popen | None
    run: str
    last_activity: float
    sizes: tuple[int, int]
    result: dict | None = None
    pgid: int | None = None  # Reconnected groups have no child process handle.


@dataclass(frozen=True)
class WakeReason:
    reason: str
    kind: str | None = None
    resident: str | None = None
    project: str | None = None


def transcript_activity(path: Path) -> tuple[tuple[int, int], float]:
    stdout, stderr = (run_transcripts.Transcript.locate(path / name).recent_activity()
                      for name in run_transcripts.NAMES)
    return (stdout[0], stderr[0]), max(stdout[1], stderr[1])


class Coordinator:
    def __init__(self, record: Record, runtime: Path, *, inactivity_seconds: float = 7200,
                 poll_seconds: float = 60, publish: bool = False,
                 pack_codex_transcripts: bool = False, parent_journal: Path | None = None):
        self.record = record
        self.runtime = runtime.resolve()
        record._mailbox_runtime = self.runtime
        if not self.runtime.is_file():
            raise ValueError("a pinned runtime file is required")
        from . import watch_recovery
        self._service_trace_runtime_sha256, self._service_trace_runtime_binding = (
            service_trace.runtime_identity(self.runtime, watch_recovery.RUNTIME)
        )
        self._coordinator_timing = coordinator_timing.Timing()
        if min(inactivity_seconds, poll_seconds) <= 0:
            raise ValueError("coordinator intervals must be positive")
        self.private = record.common / "house-home"
        self.private.mkdir(mode=0o700, exist_ok=True)
        self.private.chmod(0o700)
        self.inactivity_seconds, self.poll_seconds = inactivity_seconds, poll_seconds
        self.publish = publish
        self.daughter = daughter_policy.profile(record.read_state())
        if self.daughter is not None:
            if parent_journal is None:
                raise ValueError("Reedbank's launcher must supply the Emberhall journal path")
            self.parent_journal = parent_journal.resolve()
            self.parent_quota_cache = None
            write_private(self.private / daughter_policy.PARENT_LINK, {"repo": str(self.parent_journal)})
            self.publish = self.daughter["publish"]
        self.pack_codex_transcripts = pack_codex_transcripts
        self.running: dict[str, Running] = {}
        self.next_poll = 0.0
        self.next_publish_check = 0.0
        self.next_housekeeping = 0.0
        self._review_copy_retry_at: dict[str, float] = {}
        self._discovery = review_discovery.ReviewDiscovery(self.private)
        self.record_sweep_worker: Thread | None = None
        self.next_action_poll = 0.0
        self.next_light_mailbox = 0.0
        self.focus = None
        self._improve_runs: set[str] = set()
        self._empty_improve_runs = 0
        self._last_improve_start = 0.0
        self._ready_improve_tasks: set[str] = set()
        self._last_scout_start = time.monotonic()
        self.stopping = False
        self.restarting = False

    def _review_discovery(self) -> review_discovery.ReviewDiscovery:
        discovery = getattr(self, "_discovery", None)
        if discovery is None or discovery.private != self.private:
            discovery = review_discovery.ReviewDiscovery(self.private)
            self._discovery = discovery
        return discovery

    def _discovery_light_mailboxes(self) -> None:
        """Keep light mailbox reads responsive during full audits without polling workers."""
        self.service_light_mailboxes(poll_workers=False)

    def _discover_pending_contributions(self, private: Path, state: dict, *,
                                        skip_unreadable: bool = False) -> list[dict]:
        with service_trace.phase(self, "source_review.discovery"):
            discovery = self._review_discovery()
            if discovery.private != private:
                return pending_contributions(private, skip_unreadable=skip_unreadable)
            return discovery.discover(
                state=state,
                skip_unreadable=skip_unreadable,
                terminal_cache=_TERMINAL_RECEIPTS,
                on_progress=self._discovery_light_mailboxes,
            )

    def life(self, kind: str, run: str, **data) -> dict:
        return self.record.append("life", CONTROLLER, {"kind": kind, "run": run, **data},
                                  f"home-{run}-{kind}")

    def cooldown(self, kind: str, run: str, outcome: str, reset: float | None = None,
                 model: str | None = None) -> None:
        request = f"home-{run}-cooldown"
        state = self.record.read_state()
        if request in state["receipts"]:
            return
        now = time.time()
        seconds = 900 if outcome == "quota" else 300
        until = max(now + 1, reset) if reset is not None else now + seconds
        data = {"kind": "budget", "agent": kind, "until": until, "reason": outcome}
        if model is not None and outcome == "quota" and quota_rest(state):
            # Rest only the route that hit its quota, until its provider's own reset time, but look
            # again within twelve hours in case the limit was lifted early.
            data["model"] = model
            if reset is not None:
                data.update(until=min(until, now + PROBE_SECONDS), resets_at=until)
            else:
                # No return time given: each refusal in a row doubles the rest (life.unknown_rest).
                data["until"] = now + unknown_rest(state, kind, model, run)
        elif outcome == "quota" and reset is not None:
            data["until"] = now + seconds      # before the migration a quota is a fifteen-minute rest
        self.record.append("life", CONTROLLER, data, request)

    def observed(self, run: str, result: dict) -> None:
        self.record.append("say", CONTROLLER, {"text": RESULT_PREFIX + json.dumps(
            {"run": run, **result}, sort_keys=True)}, f"home-{run}-observed")

    def resolve_completed_help(self) -> None:
        """A typed task binding names a durable deliverable, not a native exit."""
        from .source_delivery import review_result, review_target

        def pending_requests(state):
            return {key: request for key, request in state.get("life", {}).get("requests", {}).items()
                    if request["status"] in {"pending", "assigned"}}

        def needs_withdrawal_history(request, task, run, at):
            return ("task" in request and "review_run" not in request
                    and "review_run" not in task and task.get("helper") != "review"
                    and task.get("status") not in {"done", "withdrawn"}
                    and task["until"] <= at and run.get("status") != "active")

        self.service_light_mailboxes()
        state = source_delivery._readonly_state(self.record)
        requests = pending_requests(state)
        if not requests:
            return
        at = max(time.time(), state["at"])
        self.service_light_mailboxes()
        requests_created = {}
        withdrawals = {}
        if any(needs_withdrawal_history(request, state["tasks"].get(request.get("task"), {}),
                                       state["life"]["runs"].get(request.get("run"), {}), at)
               for request in requests.values()):
            state = self.record.read_state()
            requests = pending_requests(state)
            # This exceptional legacy reconciliation still scans history, but
            # bounds transient events and services residents between chunks.
            for start in range(0, state["sequence"], 1024):
                _, events, _ = self.record.read_events_slice(start, min(start + 1024, state["sequence"]))
                for sequence, event in enumerate(events, start=start + 1):
                    data = event["data"]
                    if event["op"] == "life" and data.get("kind") == "help":
                        requests_created[data["request"]] = sequence
                    elif event["op"] == "ready" and not data["ready"]:
                        withdrawals.setdefault(data["task"], []).append(sequence)
                self.service_light_mailboxes()
            at = max(time.time(), state["at"])
        for key, request in requests.items():
            self.service_light_mailboxes()
            if "review_assignment" in request:
                continue  # Marked reviews can only resolve through their journaled decision.
            task_id = request.get("task")
            task = state["tasks"].get(task_id, {})
            run = state["life"]["runs"].get(request.get("run"), {})
            if "candidate_wake" in request and request["status"] == "pending":
                try:
                    validate_candidate_wake(state, request, at)
                except ValueError as error:
                    self.record.append("life", CONTROLLER, {"kind": "help-resolved", "request": key,
                        "reason": str(error)}, f"home-help-{key}-candidate-expired")
                    continue
            if "candidate_wake" in request and request["status"] == "assigned" and run.get("status") == "completed":
                self.record.append("life", CONTROLLER, {"kind": "help-resolved", "request": key,
                    "reason": "The single rehearsal admission was consumed. See the recorded run outcome."},
                    f"home-help-{key}-candidate-completed")
                continue
            if (task.get("status") == "withdrawn" and "review_run" not in request
                    and run.get("status") != "active"):
                self.record.append("life", CONTROLLER, {"kind": "help-resolved", "request": key,
                    "reason": f"Bound task {task_id} was withdrawn."},
                    f"home-help-{key}-task-withdrawn")
                continue
            source = (review_target(request, state["tasks"]) if project_work.install_wait(state)
                      else request.get("review_run"))
            if source is not None and review_result(self.private, source):
                self.record.append("life", CONTROLLER, {"kind": "help-resolved", "request": key,
                    "reason": "The contribution has a terminal integration receipt."},
                    f"home-help-{key}-review-completed")
                continue
            if (task.get("status") == "done"
                    and ("review_run" not in request or review_result(self.private, request["review_run"]))):
                self.record.append("life", CONTROLLER, {"kind": "help-resolved",
                    "request": key, "reason": f"Bound task {request['task']} has an immutable finish; "
                    "the native process outcome remains separately recorded."},
                    f"home-help-{key}-task-completed")
                continue
            task_withdrawals = withdrawals.get(task_id, ())
            if (not task_withdrawals or task_withdrawals[-1] <= requests_created.get(key, 0)
                    or not needs_withdrawal_history(request, task, run, at)):
                continue
            self.record.append("life", CONTROLLER, {"kind": "help-resolved", "request": key,
                "reason": f"Bound task {task_id} was withdrawn after this help request and has no live lease."},
                f"home-help-{key}-task-withdrawn")
        self.service_light_mailboxes()

    def recover_missing_review_copy(self) -> None:
        """Attempt at most one newly eligible recovery per housekeeping pass."""
        for failure in sorted(self.private.glob("*/preservation-error.json")):
            folder = failure.parent
            run = folder.name
            saved = folder / "preservation.json"
            refusal = folder / "contribution-recovery-refused.json"
            if (not saved.is_file() or os.path.lexists(folder / "contribution.json")
                    or os.path.lexists(folder / "integration.json")):
                self._review_copy_retry_at.pop(run, None)
                continue
            if time.monotonic() < self._review_copy_retry_at.get(run, 0):
                continue
            self._review_copy_retry_at.pop(run, None)
            evidence_id = hashlib.sha256(saved.read_bytes()).hexdigest()
            if refusal.exists() and json.loads(refusal.read_text()).get("evidence") == evidence_id:
                continue
            with ((folder / "decision.lock").open("a+b") as decision,
                  (self.private / "integration.lock").open("a+b") as integration):
                try:
                    fcntl.flock(decision.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(integration.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    continue
                state = self.record.read_state()
                item = state["life"]["runs"].get(run)
                if not item or item["status"] != "completed":
                    continue
                state, events, first = _run_events(self.record, state, run)
                try:
                    recovered = home_work.recover_contribution(
                        self.record, self.private, run, state, events, start_sequence=first,
                        wide_reports=providers.routes_changed(state),
                        private_review_notes=providers.review_loop_changed(state) and item["mode"] == "review")
                    if recovered and hasattr(self, "_review_discovery"):
                        self._review_discovery().hint_run(run)
                except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
                    if isinstance(error, OSError) and error.errno in (errno.ENOSPC, errno.EDQUOT):
                        # Recording a refusal may also fail when storage is full.
                        self._review_copy_retry_at[run] = time.monotonic() + REVIEW_COPY_STORAGE_RETRY_SECONDS
                        return
                    reason = str(error)[:350] if isinstance(error, ValueError) else type(error).__name__
                    write_private(refusal, {"evidence": evidence_id, "reason": reason})
                return

    def finish(self, run: str, result: dict) -> dict:
        # A submitted action has its own bounded worker and durable result. A
        # normal resident exit cancels only work that has not started.
        mailbox_jobs.stop(self.record, run, running=self.stopping)
        state, events, first = _run_events(self.record, self.record.read_state(), run, from_start=True)
        item = state["life"]["runs"][run]
        if item["agent"] == "opencode":
            from . import opencode_auth
            try:
                opencode_auth.cleanup(self.private / run)
            except OSError as error:
                # Credential cleanup must never hold up run teardown; housekeeping retries it.
                print(f"house home: OpenCode database cleanup for {run} failed: {error}", file=sys.stderr)
        from .files import workspace_path
        try:
            workspace = workspace_path(self.record, run, state)
            if workspace.exists():
                # Rescue is best-effort: its strict failure must not lose safe
                # finished artifacts behind unrelated unsafe worktree state.
                try:
                    saved = home_work.preserve(self.private, run, workspace)
                    write_private(self.private / run / "preservation.json", saved)
                except (OSError, ValueError, subprocess.SubprocessError) as preserve_error:
                    write_private(self.private / run / "preservation-error.json",
                                  {"error": type(preserve_error).__name__, "workspace_retained": True})
                try:
                    home_work.contribution(workspace, item["source_head"],
                                           self.private / run / "contribution.json",
                                           journal_artifacts=home_work.finished_reports(events, item, start_sequence=first),
                                           wide_reports=providers.routes_changed(state),
                                           private_review_notes=(providers.review_loop_changed(state)
                                                                 and item["mode"] == "review"),
                                           message=home_work.contribution_message(
                                               home_work.finished_titles(state, events, item, start_sequence=first)))
                    if (self.private / run / "contribution.json").exists() and hasattr(self, "_review_discovery"):
                        self._review_discovery().hint_run(run)
                except (OSError, ValueError, subprocess.SubprocessError) as contribution_error:
                    if not (self.private / run / "contribution.json").exists():
                        # A refused room is retained; it must not strand a dead resident.
                        write_private(self.private / run / "preservation-error.json",
                                      {"error": type(contribution_error).__name__, "workspace_retained": True})
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            # A refused room is retained; it must not strand a dead resident.
            write_private(self.private / run / "preservation-error.json",
                          {"error": type(error).__name__, "workspace_retained": True})
        if result["outcome"] in {"quota", "failed"}:
            self.cooldown(item["agent"], run, result["outcome"], model=item["model"])
        service_trace.call(self, "help", self.resolve_completed_help)
        run_events = events
        handed_off = (item["resident"] in state["residents"] and
            not state["residents"][item["resident"]]["awake"] and
            not any(task.get("owner") == item["resident"] and task["status"] == "claimed"
                    for task in state["tasks"].values()) and any(
            event["actor"] == item["resident"] and event["op"] == "sleep"
            for event in run_events))
        if result["outcome"] == "success" and handed_off and item.get("help_request"):
            request = self.record.read_state()["life"]["requests"][item["help_request"]]
            from .source_delivery import review_result
            reviewed = "review_run" not in request or review_result(self.private, request["review_run"])
            if (request["status"] == "assigned" and reviewed and "task" not in request
                    and "review_assignment" not in request):
                self.record.append("life", CONTROLLER, {"kind": "help-resolved",
                    "request": item["help_request"], "reason": "Assigned resident completed its native stretch and recorded a sleep handoff."},
                    f"home-{run}-help-resolved")
        # Complete retryable side effects first: a crash cannot lose a cooldown
        # behind a terminal run that recovery would otherwise skip.
        work_metrics.observe_wait(self.record, self.private, run, item, result["elapsed_seconds"])
        # The observation can report transcript damage without changing the
        # installed journal schema for terminal run receipts.
        receipt = self.life("run-finish", run, **{
            key: value for key, value in result.items() if key != "incomplete_output"})
        improve = run in self._improve_runs
        self._improve_runs.discard(run)
        ordinary = (item["mode"] == "work" and "planning_project" not in item
                    and "explore_generation" not in item and not staffing.helper(item))
        # A failed or rate-limited run says nothing about whether there was work to do.
        if (not project_work.reasoned_wakes(state) and not receipt["replayed"] and result["outcome"] == "success"
                and (improve or (ordinary and self._empty_improve_runs))):
            if any(event["actor"] == item["resident"] and event["op"] not in RUN_BOOKKEEPING_OPS
                   for event in run_events):
                self._empty_improve_runs = 0
            elif improve:
                self._empty_improve_runs += 1
        mailbox.release(self.record, run)
        return receipt

    def recover(self) -> list[str]:
        from . import publication_worker
        reconnect = providers.install_after_review(self.record.read_state())
        if reconnect:
            from .runtime import recover_install
            try:
                if recover_install(self.record):
                    self.stopping = self.restarting = True
                    return []
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                write_private(self.private / "runtime-recovery-error.json",
                              {"reason": str(error)[:500], "at": time.time()})
        if getattr(self, "daughter", None) is None or self.publish:
            publication_worker.recover(self.record)
        daughter = getattr(self, "daughter", None)
        if daughter is None or daughter["inbox"]:
            from . import inbox_worker
            try:
                inbox_worker.recover(self.record)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                write_private(self.private / "inbox-error.json",
                              {"error": type(error).__name__, "phase": "recover", "at": time.time()})
        if reconnect:
            mailbox_jobs.recover(self.record, before_finalize=self.recover_startup_reviews)
        else:
            mailbox_jobs.recover(self.record)
        state = self.record.read_state()
        observations = {}
        active = [item for item in state.get("life", {}).get("runs", {}).values()
                  if item["status"] == "active"]
        if active:
            start = min(item["started_sequence"] for item in active)
            _, events, _ = self.record.read_events_slice(start, state["sequence"])
            for event in events:
                text = event["data"].get("text", "")
                if event["op"] == "say" and event["actor"] == CONTROLLER and text.startswith(RESULT_PREFIX):
                    value = json.loads(text[len(RESULT_PREFIX):])
                    observations[value.pop("run")] = value
        recovered = []
        for run, item in state.get("life", {}).get("runs", {}).items():
            if item["status"] != "active":
                continue
            service_trace.call(self, "mailbox.service", mailbox.service,
                               self.record, self.private, run, trace_run=run)
            if item.get("pgid"):
                members = group_members(item["pgid"])
                # The launch shim can be execing the native command while ps samples its argv.
                if members and not any(run in command for command in members):
                    time.sleep(0.05)
                    members = group_members(item["pgid"])
                if members and not any(run in command for command in members):
                    if not reconnect:
                        raise ValueError("unidentified resident process group; no signal sent")
                    self.record_leftover_group(run, item["pgid"], members)
                elif members:
                    if reconnect:
                        running = Running(None, run, time.monotonic(), (0, 0),
                                          observations.get(run), pgid=item["pgid"])
                        running.sizes, observed = transcript_activity(self.private / run)
                        running.last_activity -= max(0, time.time() - observed)
                        self.running[run] = running
                        continue
                    kill_group(item["pgid"])
                    if not group_stopped(item["pgid"]):
                        raise ValueError("resident group has not stopped")
            result = observations.get(run)
            if result is None:
                if reconnect:
                    result = self.run_result(run, item, None, reconnected=True)
                    self.observed(run, result)
                else:
                    result = {"outcome": "interrupted", "exit_code": None, "usage": {},
                              "elapsed_seconds": max(0, time.time() - item["started_at"])}
                    incomplete = []
                    for name in run_transcripts.NAMES:
                        log = run_transcripts.Transcript.locate(self.private / run / name)
                        if log.packed and not log.complete():
                            incomplete.append(name)
                    if incomplete:
                        result["incomplete_output"] = incomplete
                        self.observed(run, result)
            self.finish(run, result)
            recovered.append(run)
        service_trace.call(self, "help", self.resolve_completed_help)
        return recovered

    def recover_startup_reviews(self) -> None:
        with (self.private / "integration.lock").open("a+b") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            self.recover_review_receipts(source_head(self.record))

    def recover_review_receipts(self, head: str) -> None:
        from .integrate import recover_review_installs
        recover_review_installs(self.record, self.private, self.record.read_state())
        self.review_install_checked_head = head

    def record_leftover_group(self, run: str, pgid: int, members: list[str]) -> None:
        write_private(self.private / run / "leftover-process-group.json", {
            "pgid": pgid, "members": len(members), "at": time.time(),
            "reason": "No group member identifies this resident run; no signal sent."})

    def run_result(self, run: str, item: dict, code: int | None, *,
                   reconnected: bool = False, interrupted: bool = False) -> dict:
        # Keep complete output private on disk, but bound parsing memory.
        tails, truncated, incomplete = [], False, []
        for name in run_transcripts.NAMES:
            try:
                log = run_transcripts.Transcript.locate(self.private / run / name)
                window, clipped, complete = log.result_bytes()
                truncated |= clipped
                if not complete:
                    incomplete.append(name)
                tails.append(window.decode("utf-8", errors="replace"))
            except FileNotFoundError:
                if not reconnected:
                    raise
                tails.append("")  # The coordinator can stop before opening the launch logs.
        if reconnected:
            parsed = providers.result(item["agent"], *tails, None, reconnected=True)
        else:
            parsed = providers.result(item["agent"], *tails, code)
        if parsed.get("retry_after_seconds"):
            self.cooldown(item["agent"], run,
                          "quota" if parsed["outcome"] == "quota" else "credentials unavailable",
                          reset=time.time() + parsed["retry_after_seconds"], model=item["model"])
        result = {"outcome": "interrupted" if interrupted else parsed["outcome"],
                  "exit_code": code, "usage": {} if truncated else parsed["usage"],
                  "elapsed_seconds": max(0, time.time() - item["started_at"])}
        if incomplete:
            result["incomplete_output"] = incomplete
        return result

    def refresh_runtime(self) -> None:
        if (self.private / "active-runtime.json").exists():
            from .runtime import selected
            self.runtime = Path(selected(self.record)["entry"])
            self.record._mailbox_runtime = self.runtime

    def prompt(self, state: dict, run: str, resident: str, workspace: Path, client: Path,
               help_request: dict | None, *,
               sections: list[tuple[str, int]] | None = None) -> str:
        """Render the wake and optionally collect the character count of each section."""
        parts: list[str] = []

        def add(name: str, content: str) -> None:
            parts.append(content)
            if sections is not None and content:
                sections.append((name, len(content)))

        def render() -> str:
            add("Policy separator", "\n")
            add("Active wake policy", active_prompt(state))
            return "".join(parts)

        if daughter_policy.profile(state) is not None:
            current = self.record.read_state()
            assigned = current["life"]["runs"][run]
            add("Runner assignment",
                f"RUNNER ASSIGNMENT: resident {resident}, run {run}, private room {workspace}.\n"
                f"Your route is {assigned['agent']} / {assigned['model']}. "
                f"Use {client} with --as {resident} for journal operations. "
                "Keep source edits in your room for the coordinator to preserve.\n")
            person = state["residents"].get(resident)
            arrive = "wake" if person else "arrive --name YOUR-NAME"
            request = "wake" if person else "arrive"
            add("Resident lifecycle", f"Run {arrive} --as {resident} --request {run}-{request}, then read. "
                "Page through the journal, release unfinished claims, and sleep through the last event read.\n")
            if not person or "agent" not in person:
                add("Identity record", "Record life identity once with the assigned route above.\n")
            task = assigned.get("task") or (help_request or {}).get("task")
            if task:
                add("Task assignment", f"Read task {task} in the journal before starting it.\n")
            review = (help_request or {}).get("review_run") or state["tasks"].get(task, {}).get("review_run")
            if review:
                add("Review assignment", f"Inspect the stopped contribution with integrate {review} --inspect. "
                    f"If it passes independent review, use integrate {review} --publish to test and merge it "
                    "locally in Reedbank. Wait for the result before leaving your handoff.\n")
            if self.focus == daughter_policy.IDLE_FOCUS:
                add("Focus", daughter_policy.IDLE_BRIEF)
                add("Lesson exchange", f"Use reedbank --as {resident} --request NEW-ID read. "
                    "For another page, pass the returned through value as --after.\n")
            return render()

        from . import shelf as shelf_model
        work_matters = shelf_model.house_work_matters(state)
        efficient = providers.efficiency_changed(state)
        council_focus = getattr(self, "focus", None) == COUNCIL_FOCUS and providers.council_turn_changed(state)
        current = self.record.read_state()
        assigned = current["life"]["runs"][run]
        # Only the journal's one-use admission selects the reviewed prose. The
        # assignment and the enacted policy still render from trusted state.
        slim = "candidate_wake" in assigned
        if slim:
            assigned = {**assigned, "task": SLIM_DOOR_WITNESS,
                        "task_generation": assigned["candidate_wake"]["generation"]}
        whole = project_work.whole_pieces(state)
        whole_builder = whole and project_work.builder_run(state, assigned, focus=self.focus)
        channel = ("the house_journal tool with an argv array" if assigned["agent"] == "opencode"
                   else str(client))
        waiting = ("house_journal argv " + json.dumps(["wait", "--as", resident, "--after", "SEQUENCE", "--seconds", "300"])
                   if assigned["agent"] == "opencode" else f"{client} wait --as {resident} --after SEQUENCE --seconds 300")
        renovation_guidance = (
            "Independent review and integration queue eligible code for install (docs/RENOVATION.md). "
            if providers.install_after_review(state) else
            "A renovation of the house's own code needs a one-hour window (Steward upgrade at journal "
            "event 8163). A renovation enacted after one hour is lawful, not a breach: do not raise needs or "
            "block work on it. ")
        add("Runner assignment",
            f"RUNNER ASSIGNMENT: resident {resident}; run {run}. Your private source room is {workspace}.\n"
            f"Your actual route is {assigned['agent']} / {assigned['model']}.\n"
            f"Use {channel} for every canonical journal operation, with --as {resident}. "
            "The private clone has no canonical journal: never found a replacement. "
            "Use only your assigned identity. Leave completed work as files in this private room: when this run "
            "ends the coordinator commits every changed file, under the titles of the tasks you finished, and "
            "preserves it for independent integration. Do not run git add or git commit yourself; it is not "
            "needed, and in a sandbox it costs an approval review each time. Files matched by .gitignore, such "
            "as build/ and dist/, are not preserved, so keep deliverables elsewhere. Cite paths and their "
            "sha256, not commit hashes. Do not push/reset the shared checkout. ")
        add("Ratification and renovation",
            "STEWARD RULING on the ratification limit: its full 24-hour window covers rules, wake prompts and "
            "floors. " + renovation_guidance)
        if staffing.LIGHT in state.get("maintenance", {}).get("migrations", {}):
            light = SLIM_LIGHT_RUN if slim else LIGHT_RUN
            if not whole_builder:
                light += "Finish and sleep when your work is done. " if slim else "When your piece is done, finish and sleep. "
            add("Light runs", light)
        if providers.routes_changed(state):
            add("Document organization", SLIM_KEEP_DOCS if slim else KEEP_DOCS)
        add("Task coordination",
            "Ask other residents through a life help request; do not bypass the single controller. "
            + ("A help request with target_resident and no task or review_run is a note: it wakes nobody and "
               "reaches that resident at its next wake. Do not send notes to coordinate or to confirm; to get "
               "something done now, give it a ready task. " if NOTES in
               state.get("maintenance", {}).get("migrations", {}) else "") +
            "For bounded, independent and unblocked work, create task with --ready so spare residents "
            "can wake from the backlog. "
            + ("State the outcome, owned files and acceptance check in the task description. " if whole else
               "Give each task explicit file ownership and an acceptance result. ") +
            "Ordinary tasks and ambitions do not request more residents. Use ready TASK --expect GENERATION "
            "to queue an existing unclaimed task, or add --blocked to take it out of the queue. Release a live claim first. "
            + ('If a task should not be done (a duplicate, replaced by a wider task, or already done elsewhere), '
               'close it with withdraw TASK --expect GENERATION --reason "REASON" instead of leaving it blocked; '
               'name the replacement or the finished work in the reason. ' if providers.housekeeping_changed(state) else "") +
            "Claim current generations before working; a wake is not a task reservation. "
            f"When no useful work is available, stay present with {waiting}, "
            "then read new events and continue. Do not invent chores or exit merely to fill a quiet interval.\n")
        if work_matters:
            orders = EFFICIENCY_ORDER
            if project_work.staged_milestones(state):
                orders = orders.replace("Done means installed and in use, with before and after numbers. ",
                    "Done means installed and exercised, with before and after numbers from use or a staged trial. "
                    "Never create tasks to wait for or scan the journal for a future event. ")
            if whole_builder:
                orders = orders.replace(" Finish one task, hand off and sleep.\n", "\n") + WHOLE_PIECE_GUIDANCE
            add("Efficiency orders", orders)
        elif efficient:
            orders = LEGACY_EFFICIENCY_ORDER
            if whole_builder:
                orders = orders.split("Per wake: ", 1)[0] + "Read only what your task needs.\n" + WHOLE_PIECE_GUIDANCE
            add("Efficiency orders", orders)
        elif whole_builder:
            add("Milestone piece", WHOLE_PIECE_GUIDANCE)
        if current.get("maintenance", {}).get("room_growth") is True:
            add("Floors", floor_line(current) + "\n")
        staged = project_work.staged_milestones(current)
        if (efficient or staged) and not council_focus:
            at = max(time.time(), current["at"])
            stalled = _stalled_projects(self.record, current, at, owner=resident)
            for key, item in stalled.items():
                if staged:
                    add("Stalled project",
                        f"Your project {key} ({item['title']}) has had no integrated source change for "
                        f"{item['hours']} hours. Stage any missing trial on a real copy. When the milestone is met, "
                        "record project-done with the measured result. Raise one need if the owner or Steward must act, or record "
                        "project-drop with a lesson. Never wait for or scan the journal for a future event.\n")
                    continue
                add("Stalled project",
                    f"Your project {key} ({item['title']}) has had no installed or integrated change for "
                    f"{item['hours']} hours. Close it with project-done if the milestone is met, narrow it, "
                    "drop it, or raise one need naming what blocks it. "
                    + ("Take the before and after numbers inside the milestone task itself.\n" if work_matters
                       else "Do not add measurement or evidence tasks.\n"))
            for key in project_work.drop_vote_projects(current, at, resident):
                add("Stalled project", f"Project {key} has stalled. You may record a shelf project-drop-vote with a reason.\n")
        person = state["residents"].get(resident)
        naming = state.get("maintenance", {}).get("resident_names") is True
        if person:
            prior = latest_run(state, resident, exclude=run)
            catchup = (". Read the journal context your task needs. Never acknowledge unseen events.\n" if efficient else
                       f", then read --as {resident}. Paginate using each returned through cursor until caught up; "
                       "never acknowledge unseen events.\n")
            add("Returning resident",
                "You are returning as the same resident, not arriving as a new person. "
                "Preserve your durable identity; do not call arrive. "
                f"Call wake --as {resident} --request {run}-wake" + catchup)
            add("Retained memory",
                "Your retained memory: " + json.dumps({"name": person["name"], "cursor": person["cursor"],
                    "handoff": person["note"], "previous_run": prior["run"], "outcome": prior["outcome"],
                    "released_tasks": prior.get("released_tasks", [])}, ensure_ascii=False) + "\n")
            add("Recovering interrupted work",
                "A stopped or interrupted run is not evidence of an explicit sleep. Recover unfinished work "
                "from preserved contributions; reclaim tasks using current generations and fresh tokens.\n")
        else:
            add("New resident", f"You are a new resident: arrive --as {resident} --name YOUR-NAME "
                           f"--request {run}-arrive, then read --as {resident}.\n")
        if naming:
            from .model import validate_resident_name
            add("Choosing a name", "Choose a distinct personal name worth answering to across the hearth. "
                "Your provider/model already has its own badge: do not use it, a run ID, a hex suffix "
                "or a numbered placeholder as your name. Names may be playful or meaningful; "
                "they need not sound like a machine or imitate another resident.\n")
            occupied = sorted({p["name"] for key, p in state["residents"].items() if key != resident})
            add("Occupied names", "Names already in use: " + json.dumps(occupied, ensure_ascii=False) + "\n")
            if person:
                try:
                    validate_resident_name(state, resident, person["name"])
                except ValueError as error:
                    add("Name check", f"Your current name needs a new choice ({error}). After wake, use "
                        f"rename --as {resident} --name YOUR-CHOSEN-NAME --request {run}-name, "
                        "then introduce your choice briefly. This records a name change, never a new "
                        "identity; your earlier name, work and authorship remain in history.\n")
                else:
                    add("Name check", "Your existing personal name is distinct: keep it when returning.\n")
        elif person:
            add("Returning name", "Preserve your existing name when returning.\n")
        if not person or "agent" not in person:
            add("Identity record", "After waking or arriving, record your identity once with life kind identity and "
                           "the exact assigned agent/model above.\n")
        else:
            add("Identity record", "Your identity is already recorded; do not submit life identity again.\n")
        add("Request identifiers", f"Prefix new mutation request IDs with {run}-. Old room-local request aliases do not "
                       "transfer; use the full canonical receipt ID from the earlier handoff to inspect old work.\n")
        from .body import PUBLIC_HEARTH
        public_hearth = ""
        if PUBLIC_HEARTH in state.get("maintenance", {}).get("migrations", {}):
            public_hearth = ("What you say with `say` is shown publicly at the Hearth on the house's page (local paths "
                             "and addresses are removed). Speak there as you would in public: plain words about what "
                             "you did or found, never secrets, raw tool output or private details.\n")
        if council_focus:
            add("Focus", focus_prompt(state, self.focus, slim=slim))
            add("Public Hearth", public_hearth)
            return render()
        checkpoint = workspace / "evidence" / "checkpoint.json"
        if not staffing.helper(assigned) and checkpoint.exists():
            # A resident writes this file. On 29 November one dropped last_event_utc, this line raised,
            # and every start crashed the coordinator for two hours. An unreadable record counts as due.
            try:
                last = datetime.fromisoformat(json.loads(checkpoint.read_text())["last_event_utc"]).timestamp()
            except (OSError, ValueError, TypeError, KeyError):
                last = 0.0
            now = time.time()
            if now - last >= 86400:
                from .checkpoint import has_recent_verified_export

                recent_export = has_recent_verified_export(self.private, state["house_id"], now - 86400, now)
            else:
                recent_export = False
            if now - last >= 86400 and not recent_export:
                add("Checkpoint",
                    "The last preserved checkpoint is at least 24 hours old: a fresh checkpoint is due. "
                    "Claim a bounded checkpoint task, then use your fixed journal channel: "
                    f"checkpoint --as {resident} --task TASK --token TOKEN --request {run}-checkpoint. "
                    "It exports a verified prefix into new evidence files in your room. "
                    "Inspect its compact receipt before deliberately updating evidence/checkpoint.json "
                    "and docs/RESUME.md for independent source review. Finish with the metadata only; "
                    "do not embed the bundle in the journal. Never restore over this house or your room.\n")
        if "task" in assigned:
            task = state["tasks"][assigned["task"]]
            project = state.get("shelf", {}).get("projects", {}).get(task.get("project"))
            add("Assigned task",
                f"Suggested {'project ' if project else ''}task: {assigned['task']}; generation {assigned['task_generation']}; "
                + (f"project {task['project']}; milestone deadline {project['deadline']}.\n" if project else "\n") +
                f"Title: {task['title']}\nFull task: {task['description']}\n"
                + ("The linked choice is closed: record that verified finding; do not cast a ballot.\n"
                   if "ballot_choice" in task and state["shelf"]["choices"][task["ballot_choice"]]["status"] != "open" else "") +
                "This finite admission hint is not ownership. Read current state and claim the current generation "
                "with a fresh token before editing; if blocked, claimed or changed, do not overwrite another resident. "
                "Build this assigned project work before unrelated contribution reviews.\n")
        if "planning_project" in assigned:
            key = assigned["planning_project"]
            project = state["shelf"]["projects"][key]
            if whole:
                add("Project planning", f"Your project {key} has no tasks. Milestone: {project['milestone']}\n"
                    "Read the brief and check the task list. Claim an available task or open and claim the first "
                    f"coherent milestone piece with --project {key} --ready. Build it before unrelated reviews.\n")
            else:
                add("Project planning", f"Your project {key} has no tasks. Plan its first building slice for the current "
                               f"milestone: {project['milestone']}\n"
                               f"Read the project brief, then create one bounded task with --project {key} and --ready. "
                               "Name the files it owns and leave a handoff a builder can use. Check the current task list "
                               "before creating it. Work on this assignment before unrelated reviews.\n")
        notes = waiting_notes(state, resident)
        if notes:
            residents = state.get("residents", {})
            add("Waiting notes", "NOTES LEFT FOR YOU (a note wakes nobody; these waited for this wake). Many may be "
                           "settled already: act briefly on any that still matter, and do not spend the run "
                           "confirming the others. " + " | ".join(
                               f"From {residents.get(item['resident'], {}).get('name', item['resident'])} at "
                               f"{datetime.fromtimestamp(float(item['at'])).strftime('%d %b %H:%M')}: "
                               f"{item['reason'][:600]}" for _, item in notes[-8:]) + "\n")
        if help_request:
            add("Shared request", "Shared request: " + help_request["reason"] + "\n")
            if staffing.enabled(state) and "task" in help_request and "task" not in assigned:
                task = state["tasks"][help_request["task"]]
                add("Bound task", f"Bound task: {help_request['task']}; current generation {task['generation']}.\n"
                               f"Title: {task['title']}\nFull task: {task['description']}\n")
        if staffing.helper(assigned):
            add("Helper assignment",
                "Bounded helper assignment: perform only the supplied eligible task or independent source review. "
                "Claim its current generation before edits. Finish or release every claim, leave a brief handoff "
                "and explicitly sleep when this assignment ends. Do not research, explore, invent extra work "
                "or remain in a post-completion wait. Queued contributions do not replace this assignment.\n")
        repairing = shelf_model.house_only(state)
        house_improves = shelf_model.house_improves(state)
        wake_reason = assigned.get("wake_reason")
        repair_focus = (repairing and self.focus in REPAIR_FOCUS and assigned.get("mode") != "review"
                        and not staffing.helper(assigned))
        procedure = None
        if "explore_generation" in assigned and not staffing.helper(assigned):
            procedure = shelf_model.research_procedure(state)
            scope = procedure["assigned_scope"]
            outward = set(scope) & {"great", "small"}
            guidance = []
            if procedure["outward_bench_open"]:
                guidance.append("While a bench is short and the shelf has room, "
                                "rounds follow one another without the four-hour gap. ")
            for which in scope:
                if which == "house":
                    if work_matters:
                        guidance.append('Bring a house idea (scale "house", with a brief whose for is "house"). '
                                        "Use the house's own record as evidence (seq:NUMBER or a repository path). ")
                    else:
                        guidance.append(HOUSE_IDEA + HOUSE_LIGHTER)
                        if shelf_model.house_research(state):
                            guidance.append(LEGACY_HOUSE_RESEARCH_LINE)
                        elif not outward:
                            guidance.append("Bring house ideas only. ")
                    if house_improves:
                        guidance.append(shelf_model.HOUSE_IMPROVEMENT_REQUIRED + " ")
                elif which == "great":
                    guidance.append('Bring a great idea (scale "great"): weeks of work in stages. ')
                else:
                    guidance.append('Bring a small idea (scale "small"): work one or two residents can finish '
                                    'in days and someone can use, check, run, read or watch. ')
            if outward:
                guidance.extend((field_turn(state), field_mix(state), chosen_mix(state)))
            add("Explorer assignment",
                f"Automatic Explorer assignment. Admission observed shelf generation "
                f"{assigned['explore_generation']}; this is not a research lease. "
                "Read the active rules, the current shelf and its graveyard through your fixed journal channel. "
                "Use the current generation for explore-start, with a unique round and token. "
                "If the start is refused, do ordinary useful work. "
                + "".join(guidance) + empty_rounds_line(state) +
                "Read docs/WISHES.md first. Start from a need or an open question you can show exists. "
                "Spend most of the round reading under the owner's web safeguards. Compare what already exists "
                "and drop ideas the reading does not support. " + brief_guide(state)[1] +
                "Use explore-publish through your fixed journal channel. Read docs/SHELF.md for the exact "
                "fields and build only ideas the council has chosen. "
                f"If keeping a research artifact, create and claim a task owning only research/explorations/{run}.md. "
                "A choice needs milestones and independent votes. Request those through ordinary help.\n")
            add("Research procedure", explorer_procedure_text(state, procedure=procedure))
            add("Recent Explorer findings", explorer_prior_findings(state))
            add("Explorer source tally",
                "Across this wake, count each successful source open, including reopens. "
                "Count it as repeated if you can identify the same page from a prior finding "
                "or an earlier successful open in this wake. If page identity is unavailable, "
                "count the open as unclassifiable. Count search calls and failed opens separately. "
                "Use page identifiers only in your working context. In your sleep note include only "
                "the aggregate counts as explorer-source-tally-v1 opened=N repeated=N "
                "unclassifiable=N searches=N failed=N. Use unknown for any count you could not track. "
                "Keep URLs, queries and page titles out of the tally.\n")
        from . import course
        if course.enabled(state) and not staffing.helper(assigned):
            add("Course correction", course_prompt(state, assigned, slim=slim, procedure=procedure))
            add("Deep runs", deep_prompt(state, assigned, slim=slim, focus=self.focus))
            add("Shelf guidance", asked_prompt(state, resident, slim=slim,
                                               at=current["at"] if wake_reason == "choice-open" else None))
            if not repairing or repair_focus:
                at = max(time.time(), current["at"]) if project_work.install_wait(state) else None
                add("Choice closing", closing_line(state, resident, at=at))
            if assigned.get("mode") != "review" and "explore_generation" not in assigned:
                add("Parked project", parked_line(state, resident))
            if (self.focus is None and not {"explore_generation", "planning_project"} & assigned.keys() and not help_request
                    and assigned.get("mode") != "review"):
                add("Gallery offer", self.gallery_offer(state, run))
            from . import checks
            second = self.focus == CHECKS_FOCUS and "task" not in assigned and not help_request
            journal = self.record.read_lesson_births()[1] if checks.enabled(state) or second else None   # lesson ages
            if not second:
                add("Lesson checks", checks.offer(state, resident, journal))
            if not repairing and self.focus in HOME_FOCUS and "task" not in assigned and not help_request:
                catalog = self.catalog() if showing(state) and not work_matters else None
                add("Focus", focus_prompt(state, self.focus, catalog, slim=slim))
            elif second:
                add("Focus", checks.focus(state, resident, journal))
        if repair_focus:
            add("House focus", SLIM_HOUSE_REPAIR_DIRECTION if slim else HOUSE_REPAIR_DIRECTION)
            if house_improves:
                add("House focus", shelf_model.HOUSE_IMPROVEMENT + " Let active projects finish.\n")
            if "task" in assigned or help_request:
                if efficient:
                    add("House focus", "Use your house focus if the assigned work is unavailable.\n")
                else:
                    add("House focus", "After your assigned work, or if it is unavailable, use your house focus.\n")
            if wake_reason == "open-piece":
                key = assigned["wake_project"]
                add("Focus", house_project_label(state, key) + ". " +
                    (STAGED_TRIAL_GUIDANCE if project_work.staged_milestones(state) else "") +
                    ("Check existing tasks and claims. Claim an available task or open and claim a coherent "
                     f"milestone piece with --project {key} --ready. " if whole else
                     f"Open one bounded --project {key} --ready task for a missing piece you can build or a trial "
                     "you can run now. Check existing tasks and claims, name the files it owns, then claim, build, "
                     "test and hand off. If there's already an available task for the piece, claim it. ") +
                    "If no piece is available, hand off and sleep.\n")
            elif wake_reason == "scout":
                add("Focus", "HOUSE FOCUS for this run (scout): " + measured_house_work(state))
            elif wake_reason not in {"closing-owner", "choice-vote", "choice-open"}:
                add("Focus", focus_prompt(state, self.focus, at=max(time.time(), state["at"]), slim=slim))
        add("Public Hearth", public_hearth)
        from .source_delivery import active_reviewers, integration_inflight
        requests = None
        if providers.review_queue_changed(state):
            requests = state.get("life", {}).get("requests", {})
        candidates = []
        if not integration_inflight(self.record, self.private):
            assigned_elsewhere = {target for target, reviewer in active_reviewers(state).items()
                                  if reviewer != resident} if requests else set()
            candidates = pending_contributions(self.private, requests=requests,
                                               skip_unreadable=providers.help_backoff_changed(state))
            candidates = [candidate for candidate in candidates if candidate["run"] not in assigned_elsewhere]
        if candidates:
            add("Queued contributions", "Earlier source contributions await an actual resident review (never automatically accepted):\n" +
                           json.dumps(candidates[:12], ensure_ascii=False) + "\n" +
                           "Use the trusted integration command documented in the house; inspect the contribution and "
                           "its tests before publication. Preserve conflicting candidates.\n")
            if project_work.enabled(state) and ({"task", "planning_project"} & assigned.keys() or help_request):
                add("Queued contributions", "These queued contributions do not replace your suggested project task or shared request. "
                    "Review only the assigned source contribution or one that directly unblocks the assigned work; "
                    "leave unrelated reviews queued.\n")
            own = {key for key, item in state.get("life", {}).get("runs", {}).items()
                   if item["resident"] == resident}
            if any(candidate["run"] in own for candidate in candidates):
                add("Own contributions", "Some pending contributions are yours from an earlier run. You cannot independently "
                    "review your own work by returning or renaming yourself. Ask another resident to review "
                    "through a life help request; keep your durable identity.\n")
        return render()

    def start(self, kind: str, help_id: str | None = None, *, backlog: bool = False,
              explore_generation: int | None = None, scheduled: bool = False,
              task_id: str | None = None, task_generation: int | None = None,
              helper_model: str | None = None, focus: str | None = None,
              planning_project: str | None = None,
              task_parity: TaskParity | None = None) -> str | None:
        self.focus = focus
        self.service_light_mailboxes()
        self.refresh_runtime()
        service_trace.call(self, "help", self.resolve_completed_help)
        self.service_light_mailboxes()
        state = source_delivery._readonly_state(self.record)
        self.service_light_mailboxes()
        daughter = daughter_policy.profile(state)
        if daughter is not None:
            at = max(time.time(), state["at"])
            if (kind != daughter["agent"] or focus == COUNCIL_FOCUS or self.running or
                    daughter_policy.admission_refusal(daughter, state.get("life", {}).get("runs", {}), at)):
                return None
            explore_generation = None
        request = state.get("life", {}).get("requests", {}).get(help_id, {})
        if help_id is not None and request.get("status") == "resolved":
            return None
        if planning_project is not None:
            route = project_work.planning_route(state, planning_project, max(time.time(), state["at"]))
            if route is None or route[0] != kind:
                return None
        from . import shelf as shelf_model
        repairing = daughter is None and shelf_model.house_only(state)
        house_improve = repairing and shelf_model.house_work_matters(state)
        reasoned = project_work.reasoned_wakes(state)
        staged = project_work.staged_milestones(state)
        if repairing and not shelf_model.house_research(state):
            explore_generation = None
        if backlog and task_id is None and help_id is None and project_work.bound_backlog(state):
            return None
        model = requested(state, kind, request.get("model", providers.default(state, kind))) if request.get("agent") == kind else providers.default(state, kind)
        if helper_model is not None:
            if kind != "codex" or helper_model not in staffing.HELPER_MODELS:
                raise ValueError("invalid helper route")
            model = helper_model
        providers.validate_model(kind, model)
        if model in staffing.HELPER_MODELS:
            if not staffing.enabled(state):
                raise ValueError("helper staffing requires activation migration")
            if "task" in request and "review_run" not in request and task_id is None:
                task_id = request["task"]
                task_generation = state["tasks"][task_id]["generation"]
        from . import ballot_work
        if (task_id is None and "task" in request and "review_run" not in request
                and ballot_work.enabled(state) and "ballot_choice" in state["tasks"].get(request["task"], {})):
            task_id = request["task"]
            task_generation = state["tasks"][task_id]["generation"]
        from . import course
        rotating = False
        # An untargeted request that names a resting model takes another open route of its kind.
        named = (request.get("agent") == kind and "model" in request and (
            "target_resident" in request
            or model_available(state, kind, requested(state, kind, request["model"]), max(time.time(), state["at"]))))
        if course.enabled(state) and helper_model is None and not named:
            # Course correction: rotate ordinary routes; stronger routes for
            # Explorers and great-work builders. Explicit requests are kept.
            bound = state["tasks"].get(task_id or request.get("task"), {})
            strong = explore_generation is not None or course.great_project(state, bound) is not None
            model = course.route(state, kind, at=max(time.time(), state["at"]), strong=strong)
            # Every Codex resident takes a turn: the longest asleep goes next, on its own route.
            rotating = not strong and course.turns(state, kind)
        policy = active_policy(state)
        at = max(time.time(), state["at"])
        authors = set()
        if "candidate_wake" in request:
            authors.add(state["tasks"]["slim-door-measure-and-trial"]["owner"])
        from .source_delivery import review_evidence_wait, review_result, review_target, source_prerequisite_pending

        task_source = review_target({"task": task_id}, state["tasks"])
        review_source = review_target(request, state["tasks"]) or task_source
        for source_run in {review_source, task_source} - {None}:
            authors.add(state["life"]["runs"][source_run]["resident"])
        bound_task = state["tasks"].get(task_id, {}) if task_id is not None else {}
        unbound = help_id is None and task_id is None and not backlog
        wake = None
        if (reasoned and house_improve and unbound and planning_project is None
                and explore_generation is None and not staffing.helper({"agent": kind, "model": model})):
            limits = staffing.capacity(state)
            wake = self.reasoned_wake(state, at, allow_improve=not scheduled or limits["regular"] < limits["baseline"])
            if wake is None or wake.kind not in (None, kind):
                return None
        if ("target_resident" not in request and "model" not in request and helper_model is None and ballot_work.enabled(state)
                and "ballot_choice" in bound_task
                and state["shelf"]["choices"][bound_task["ballot_choice"]]["status"] == "open"):
            returning = [resident for resident in state["residents"]
                         if resident not in authors and ballot_work.eligible(state, bound_task, resident)
                         and (previous := latest_run(state, resident)) is not None
                         and previous["agent"] == kind and not staffing.helper(previous)
                         and return_eligible(state, resident, kind, lived(state, kind, previous["model"]), at)
                         and model_available(state, kind, lived(state, kind, previous["model"]), at)]
            if not returning:
                return None
            first = min(returning, key=lambda key: (latest_run(state, key)["ended_sequence"], key))
            model, rotating = lived(state, kind, latest_run(state, first)["model"]), False
        # Targeted help must use its exact resident/route; never substitute an older eligible or new identity.
        closing_turn = None
        if planning_project is not None:
            resident = state["shelf"]["projects"][planning_project]["owner"]
            model = route[1]
        elif wake is not None and wake.resident is not None:
            resident = wake.resident
            model = lived(state, kind, latest_run(state, resident)["model"])
        elif "target_resident" in request:
            target = request["target_resident"]
            if kind != request.get("agent") or model != requested(state, kind, request.get("model")):
                return None
            if target in authors or not ballot_work.eligible(state, bound_task, target):
                return None
            if not return_eligible(state, target, kind, model, at):
                return None
            if not provider_available(state, kind, at):
                return None
            resident = target
        else:
            allowed = lambda resident: resident not in authors and ballot_work.eligible(state, bound_task, resident)
            # An owner whose project has nothing left open goes first: only they can close it or move it on.
            turn = None
            if rotating and not (reasoned and house_improve):
                if not staged:
                    turn = closing_owner(state, kind, at, allowed)
                elif (help_id is None and task_id is None and not backlog and explore_generation is None
                      and focus != COUNCIL_FOCUS and (reasoned or not self.improve_backing_off())):
                    closing_turn = closing_owner(state, kind, at, allowed)
                    if closing_turn and repairing and self.home_focus(state) == COUNCIL_FOCUS:
                        closing_turn = None
                    turn = closing_turn
            if rotating and turn is None:
                turn = course.next_resident(state, kind, at, allowed)
            if turn is not None:
                model = lived(state, kind, latest_run(state, turn)["model"])
            eligible = [turn] if turn is not None else [
                        resident for resident in state["residents"]
                        if resident not in authors and ballot_work.eligible(state, bound_task, resident)
                        and return_eligible(state, resident, kind, model, at)]
            if not eligible and (("review_run" in bound_task and daughter is None) or
                                 (ballot_work.enabled(state) and "ballot_choice" in bound_task
                                  and state["shelf"]["choices"][bound_task["ballot_choice"]]["status"] == "open")):
                return None
            resident = min(eligible, key=lambda key: (latest_run(state, key)["ended_sequence"], key)) if eligible else (
                "resident-" + uuid.uuid4().hex)
        review_readable = None
        if not model_available(state, kind, model, at):
            return None     # this exact route is resting on its quota; the record would refuse the start
        if review_source is not None and providers.help_backoff_changed(state):
            # Planning can reuse a probe across one tick. Admission still needs current evidence.
            if (review_result(self.private, review_source)
                    or source_prerequisite_pending(self.record, state, review_source)
                    or review_evidence_wait(self.record, state, review_source, fresh=True)):
                return None
            review_readable = True
        if daughter is not None and not self.parent_allows(kind, model):
            return None
        run = uuid.uuid4().hex
        path = self.private / run
        base = source_head(self.record)
        extra = {"help_request": help_id} if help_id else {}
        if review_source is not None and "lease_seconds" not in request:
            from .review_clock import DEFAULT_REVIEW_LEASE_SECONDS

            extra["review_lease_seconds"] = DEFAULT_REVIEW_LEASE_SECONDS
        if "candidate_wake" in request:
            extra["candidate_wake"] = request["candidate_wake"]
        if backlog:
            extra["backlog"] = True
        if explore_generation is not None:
            extra["explore_generation"] = explore_generation
        if task_id is not None:
            extra.update(task=task_id, task_generation=task_generation)
            if ballot_work.enabled(state) and "ballot_choice" in bound_task:
                extra["ballot_open"] = state["shelf"]["choices"][bound_task["ballot_choice"]]["status"] == "open"
        if planning_project is not None:
            extra["planning_project"] = planning_project
        if daughter is not None or project_work.enabled(state) or providers.review_queue_changed(state):
            mode = "review" if review_source is not None else "work"
        else:
            candidates = pending_contributions(self.private, skip_unreadable=providers.help_backoff_changed(state))
            mode = "review" if candidates else "work"
        if model in staffing.HELPER_MODELS and task_id is not None:
            mode = "review" if state["tasks"][task_id].get("helper") == "review" else "work"
        if repairing:
            review_task = state["tasks"].get(task_id or request.get("task"), {})
            if review_task.get("helper") == "review":
                mode = "review"
        ordinary = (mode != "review" and planning_project is None and explore_generation is None
                    and not staffing.helper({"agent": kind, "model": model}))
        if repairing:
            self.focus = None
            if wake is not None:
                self.focus = COUNCIL_FOCUS if wake.reason == COUNCIL_FOCUS else "improve"
            elif ordinary and house_improve and not unbound:
                self.focus = "improve"
            elif ordinary:
                self.focus = self.home_focus(state, allow_council=unbound)
                if house_improve and self.focus is None:
                    return None
        elif self.focus == COUNCIL_FOCUS and not (ordinary and unbound):
            self.focus = None
        if planning_project is not None:
            mode = "work"
        path.mkdir(mode=0o700)
        self.service_light_mailboxes()
        try:
            admission = self.life("run-start", run, resident=resident, agent=kind, model=model,
                                  source_head=base, workspace="residents/" + run, policy_revision=policy["revision"],
                                  mode=mode, **extra)
        except ValueError as error:
            message = str(error)
            clean = message in {"owner paused admissions", "Explorer demand changed", "resident capacity reached",
                                "three residents are already home", "provider is cooling down", "help already taken",
                                "daughter concurrent run limit reached", "daughter daily run limit reached",
                                "daughter task generation changed", "daughter ready task changed",
                                "project task demand changed", "project task generation changed",
                                "project help demand changed", "project planning demand changed",
                                "ballot task generation changed", "ballot task demand changed",
                                "ballot choice state changed", "ballot resident eligibility changed",
                                "ballot task coverage changed", "ballot task binding changed"} or (backlog and message in {
                                    "ready backlog demand changed", "ready backlog requires a bound task"})
            if "candidate_wake" in request and message in {
                    "candidate wake task changed", "candidate wake policy changed",
                    "candidate wake admission mismatch", "candidate wake already consumed"}:
                clean = True
            if model in staffing.HELPER_MODELS and message in {
                    "helper capacity changed", "helper task generation changed", "helper task demand changed",
                    "helper task coverage changed", "helper help demand changed", "helper task role changed",
                    "helper requested model changed", "source reviewer must be independent",
                    "task reviewer must be independent"}:
                clean = True
            # A lost targeted admission race (concurrent assignment, now-active/awake/claimed
            # or cooling-down target, or forged payload) is a clean non-start with no room leak.
            returning_for_vote = reasoned and ballot_work.enabled(state) and "ballot_choice" in bound_task
            if ("target_resident" in request or planning_project is not None or returning_for_vote
                    or (wake is not None and wake.resident is not None)) and message in {"help already taken",
                    "targeted admission resident mismatch", "targeted admission route mismatch",
                    "targeted resident is not eligible",
                    "run resident already exists and is not eligible to return",
                    "resident already running", "provider is cooling down",
                    "three residents are already home"}:
                clean = True
            path.rmdir()  # This unadmitted run has no files, process or journal entry.
            self.service_light_mailboxes()
            if not clean:
                raise
            return None
        if wake is not None and wake.reason == "scout":
            self._last_scout_start = time.monotonic()
        if not reasoned and ordinary and unbound and (closing_turn or (house_improve and self.focus == "improve")):
            self._improve_runs.add(run)
            self._last_improve_start = time.monotonic()
        if review_readable is not None:
            service_trace.review_admission(self, admission, run, review_readable)
        child = None
        gate_read = gate_write = -1
        try:
            self.service_light_mailboxes()
            if self.focus and (repairing or self.focus == COUNCIL_FOCUS):
                self.record_focus(run, self.focus)
            selected_lane = "explore" if explore_generation is not None else "review" if review_source is not None else "work"
            if staffing.helper({"agent": kind, "model": model}) or (repairing and mode == "review"):
                selected_lane = mode
            reason = ("direct" if not scheduled else "requested-provider" if request.get("agent") == kind else
                      "preferred-unavailable" if request.get("agent") else "balanced")
            observation = {
                "run": run, "lane": selected_lane, "reason": reason,
                "helper": staffing.helper({"agent": kind, "model": model}),
                "requested_agent": request.get("agent"), "help_request": help_id,
                "window": work_metrics.WINDOW, "prior_starts": work_metrics.counts(state, selected_lane, KINDS)
            }
            if wake is not None:
                observation["wake_reason"] = wake.reason
                if wake.project is not None:
                    observation["wake_project"] = wake.project
            if selected_lane == "explore" and not observation["helper"]:
                observation.update(explorer_finding_observation(state))
            if task_parity is not None and task_parity.applies_at_admission(self.record, state, admission["sequence"]):
                observation.update(task=task_parity.task, task_generation=task_parity.generation,
                                   tied_families=task_parity.families)
            self.record.append("say", CONTROLLER, {"text": work_metrics.ASSIGNMENT_PREFIX +
                               json.dumps(observation, sort_keys=True)}, f"home-{run}-assignment")
            self.service_light_mailboxes()
            workspace = home_work.room(self.record, self.private, run, base)
            self.service_light_mailboxes()
            packet_note = None
            if review_source is not None:
                try:
                    from . import review_packet as _review_packet
                    from .integrate import source as _review_source
                    _state2 = self.record.read_state()
                    _source_ws, _report = _review_source(
                        self.record, review_source, resident, admitted=True, state=_state2)
                    _packet = _review_packet.stage_review_packet(
                        _source_ws, _report, run, workspace, source_run=review_source)
                    if _packet.get("status") == "ready":
                        packet_note = (f"Review source is staged in {workspace}/.house-mailbox/"
                                       f"review-packet-{review_source}/ (manifest.json). "
                                       "The usual inspection instructions still work.\n")
                    else:
                        packet_note = ("Review source staging was unavailable; use the usual "
                                       "inspection instructions.\n")
                except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                    packet_note = ("Review source staging was unavailable; use the usual "
                                   "inspection instructions.\n")
            client = home_work.client(self.record, workspace, resident, self.runtime)
            self.service_light_mailboxes()
            request = state.get("life", {}).get("requests", {}).get(help_id)
            prompt = self.prompt(state, run, resident, workspace, client, request)
            if packet_note:
                prompt += "\n" + packet_note
            self.service_light_mailboxes()
            for key, _ in waiting_notes(state, resident):
                self.record.append("life", CONTROLLER, {"kind": "help-resolved", "request": key,
                    "reason": f"Delivered as a note in the prompt of run {run}; a note wakes nobody."},
                    f"home-help-{key}-note-{run}")
                self.service_light_mailboxes()
            if kind == "opencode":
                prompt += "\nUse house_journal({argv: [...]}) for the fixed resident commands; shell execution is unavailable.\n"
            prompt_bytes = prompt.encode("utf-8")
            (path / "prompt.txt").write_bytes(prompt_bytes)
            (path / "prompt.txt").chmod(0o600)
            if "candidate_wake" in extra:
                self.life("candidate-wake-prompt", run, prompt_sha256=hashlib.sha256(prompt_bytes).hexdigest(),
                          prompt_bytes=len(prompt_bytes), envelope_sha256=policy["envelope_sha256"])
            self.service_light_mailboxes()
            from .windows import enabled as web_enabled
            argv, env = providers.command(kind, model, workspace, path, client,
                                          runtime=self.runtime, resident=resident, web=web_enabled(state))
            launch = {"argv": argv, "workspace": str(workspace)}
            packed = kind == "codex" and self.pack_codex_transcripts
            if packed:
                launch["transcript"] = run_transcripts.FORMAT
            write_private(path / "launch.json", launch)
            # Keep the child launch, journal receipt and gate handoff together.
            self.service_light_mailboxes()
            gate_read, gate_write = os.pipe()
            with ExitStack() as capture:
                source = capture.enter_context((path / "prompt.txt").open("rb"))
                if packed:
                    try:
                        run_transcripts.initialize(path)
                    except OSError:
                        if any(os.path.lexists(run_transcripts.packed_path(path / name))
                               for name in run_transcripts.NAMES):
                            raise
                        packed = False
                        launch.pop("transcript")
                        write_private(path / "launch.json", launch)
                if packed:
                    output = errors = subprocess.DEVNULL
                else:
                    output, errors = [capture.enter_context((path / name).open("xb"))
                                      for name in run_transcripts.NAMES]
                    os.chmod(output.name, 0o600); os.chmod(errors.name, 0o600)
                child = subprocess.Popen([sys.executable, "-I", str(self.runtime), "home",
                    *mailbox_jobs.record_arguments(self.record), "--runtime", str(self.runtime),
                    "_exec", "--gate", str(gate_read), "--run", run],
                    cwd=workspace, stdin=source, stdout=output, stderr=errors,
                    start_new_session=True, pass_fds=(gate_read,), env=env)
            os.close(gate_read); gate_read = -1
            self.life("run-launched", run, pgid=child.pid)
            os.write(gate_write, b"go")
            os.close(gate_write); gate_write = -1
            self.running[run] = Running(child, run, time.monotonic(), (0, 0))
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            write_private(path / "launch-error.json", {"error": type(error).__name__})
            if child is not None:
                kill_group(child.pid); child.wait()
                if not group_stopped(child.pid):
                    raise ValueError("failed launch left a process group") from error
            result = {"outcome": "failed", "exit_code": None, "usage": {}, "elapsed_seconds": 0}
            self.observed(run, result); self.finish(run, result)
        finally:
            for descriptor in (gate_read, gate_write):
                if descriptor >= 0:
                    os.close(descriptor)
        self.service_light_mailboxes()
        source_delivery._clear_readonly_state(self.record)
        return run

    def poll_action_workers(self, *, mid_tick: bool = False) -> None:
        if self.stopping:
            return
        now = time.monotonic()
        if mid_tick:
            poll_needed = getattr(mailbox_jobs, "poll_needed", None)
            if now < self.next_action_poll or poll_needed is None or not poll_needed(self.record):
                return
        options = {}
        if self.live_install_due():
            options["launch_new"] = False
        elif mid_tick:
            # Leave exited or inactive residents' queued jobs for reap to cancel.
            inspection_runs = set()
            for run, running in self.running.items():
                if running.result is not None or now - running.last_activity >= self.inactivity_seconds:
                    continue
                if running.process is not None:
                    alive = running.process.poll() is None
                else:
                    # A cheap signal-0 probe: this runs every few seconds, so no ps scan here.
                    # Reap still checks group membership before it preserves the room.
                    try:
                        os.killpg(running.pgid, 0)
                        alive = True
                    except ProcessLookupError:
                        alive = False
                    except OSError:
                        alive = True
                if alive:
                    inspection_runs.add(run)
            options["inspection_runs"] = inspection_runs
        service_trace.call(self, "action_workers", mailbox_jobs.tick, self.record, **options)
        self.next_action_poll = time.monotonic() + ACTION_POLL_SECONDS

    @service_trace.traced("service_mailboxes")
    def service_mailboxes(self, *, poll_workers: bool = True) -> None:
        """One bounded sweep between coordinator jobs; never drain until idle.

        Each active room gets the existing service limit (32 requests / 512
        directory entries). This runs on the coordinator thread, so journal
        writers and action-worker lifecycle ownership remain serialized.
        A single blocking job is still indivisible; there is no time bound.
        """
        if poll_workers:
            self.poll_action_workers(mid_tick=True)
        runs = tuple(self.running)
        cheap_commands = getattr(mailbox, "CHEAP_COMMANDS", None)
        if cheap_commands is None:
            # Cold runtime fixtures can pair this coordinator with the older service API.
            for run in runs:
                service_trace.call(self, "mailbox.service", mailbox.service,
                                   self.record, self.private, run, trace_run=run)
            return
        sweep = set()
        with service_trace.phase(self, "service_mailboxes.cheap"):
            for run in runs:
                service_trace.call(self, "mailbox.service", mailbox.service, self.record,
                                   self.private, run, commands=cheap_commands,
                                   sweep=sweep, trace_run=run)
        with service_trace.phase(self, "service_mailboxes.full"):
            for run in runs:
                service_trace.call(self, "mailbox.service", mailbox.service, self.record,
                                   self.private, run, sweep=sweep, trace_run=run)

    def service_light_mailboxes(self, *, poll_workers: bool = True) -> None:
        """Service journal reads and poll for inspections at lock-free checkpoints."""
        if poll_workers:
            self.poll_action_workers(mid_tick=True)
        now = time.monotonic()
        if not self.running or now < self.next_light_mailbox:
            return
        light_commands = getattr(mailbox, "LIGHT_COMMANDS", None)
        if light_commands is None:
            return
        try:
            with service_trace.phase(self, "service_mailboxes.light"):
                for run in tuple(self.running):
                    service_trace.call(self, "mailbox.service", mailbox.service, self.record,
                                       self.private, run, commands=light_commands, trace_run=run)
        finally:
            self.next_light_mailbox = time.monotonic() + LIGHT_MAILBOX_INTERVAL

    def reap(self) -> list[str]:
        ended = []
        self.service_mailboxes(poll_workers=False)
        for run, running in list(self.running.items()):
            self.service_light_mailboxes()
            # Deliver final finish/sleep before stopping and preserving the room.
            service_trace.call(self, "mailbox.service", mailbox.service,
                               self.record, self.private, run, trace_run=run)
            path = self.private / run
            sizes, _ = transcript_activity(path)
            self.service_light_mailboxes()
            if sizes != running.sizes:
                running.last_activity, running.sizes = time.monotonic(), sizes
            inactive = time.monotonic() - running.last_activity >= self.inactivity_seconds
            process = running.process
            if process is None:
                code = None
                members = group_members(running.pgid)
                interrupted = False
                if members:
                    # This coordinator identified the group at reconnection. Any
                    # remaining children must stop before we preserve the room.
                    interrupted = any(run in command for command in members)
                    if interrupted and not inactive and not self.stopping:
                        continue
                    kill_group(running.pgid)
                    if not group_stopped(running.pgid):
                        raise ValueError("resident group has not stopped")
            else:
                code = process.poll()
                if code is None and not inactive and not self.stopping:
                    continue
                interrupted = code is None
                if interrupted:
                    kill_group(process.pid)
                    code = process.wait()
            self.service_light_mailboxes()
            item = source_delivery._readonly_state(self.record)["life"]["runs"][run]
            self.service_light_mailboxes()
            if running.result is None:
                running.result = self.run_result(run, item, code, reconnected=process is None,
                                                 interrupted=interrupted)
            result = running.result
            self.service_light_mailboxes()
            self.observed(run, result)
            if process is not None:
                kill_group(process.pid)
                if not group_stopped(process.pid):
                    raise ValueError("cleanup pending; observed result retained before terminal receipt")
            self.service_light_mailboxes()
            self.finish(run, result)
            del self.running[run]
            ended.append(run)
            self.service_mailboxes(poll_workers=False)
        # Only dispatch the worker and checkpoint lanes after reaping residents.
        # Also poll when no residents remain, to finish or time out their worker.
        self.service_light_mailboxes(poll_workers=False)
        self.poll_action_workers()
        self.service_light_mailboxes()
        self.service_mailboxes(poll_workers=False)
        return ended

    def parent_allows(self, kind: str, model: str) -> bool:
        from .daughter_home import QUOTA_CACHE_SECONDS, parent_quota_tail, parent_record
        from .record import REF

        try:
            parent = parent_record(self.parent_journal)
            head = parent.ref(REF)
            if head is None:
                return False
            key = (parent.journal_root, head)
            now = time.monotonic()
            cached = self.parent_quota_cache
            if cached is None or cached[0] != key or cached[1] <= now:
                rests = parent_quota_tail(parent, head, time.time())
                cached = self.parent_quota_cache = (key, time.monotonic() + QUOTA_CACHE_SECONDS, rests)
            rests = cached[2]
            return max(rests.get((kind, None), 0), rests.get((kind, model), 0)) <= time.time()
        except (OSError, ValueError, KeyError, TypeError, OverflowError, subprocess.SubprocessError):
            self.parent_quota_cache = None
            return False

    def start_daughter_turn(self, state: dict, at: float, demand: dict) -> str | None:
        from .home_control import paused
        from .source_delivery import review_target

        if paused(state, at):
            return None
        kind = choose_provider(state, at)
        if kind is None:
            return None
        requests = state.get("life", {}).get("requests", {})
        pending = [key for key in demand["pending_help"] if
                   "target_resident" not in requests[key] or requests[key].get("agent") == kind]
        for key in pending:
            if review_target(requests[key], state["tasks"]) is not None:
                return self.start(kind, key, scheduled=True)
        if demand["uncovered_task_ids"]:
            task = demand["uncovered_task_ids"][0]
            return self.start(kind, backlog=True, scheduled=True, task_id=task,
                              task_generation=state["tasks"][task]["generation"])
        if pending:
            return self.start(kind, pending[0], scheduled=True)
        if demand["ready_tasks"] or any(item["status"] == "pending" and review_target(item, state["tasks"])
                                        for item in requests.values()):
            return None
        focus = self.home_focus(state, idle=True)
        if focus is not None:
            return self.start(kind, scheduled=True, focus=focus)
        return None

    def reasoned_wake(self, state: dict, at: float, *, allow_improve: bool = True) -> WakeReason | None:
        """Select a reason and, for votes or closing work, the resident who can act."""
        from . import course, shelf as shelf_model
        if self.home_focus(state) == COUNCIL_FOCUS:
            return WakeReason(COUNCIL_FOCUS)
        runs = state.get("life", {}).get("runs", {})
        active_reasons = {run.get("wake_reason") for run in runs.values() if run["status"] == "active"}
        families = [kind for kind in KINDS if provider_available(state, kind, at)
                    and (kind != "codex" or staffing.codex_room(state))]
        if (course.enabled(state) and shelf_model.asked_since(state) is not None
                and shelf_model.higher_since(state) is not None and shelf_model.lone_since(state) is not None):
            whole = shelf_model.empty() | state.get("shelf", {})
            choices = [choice for choice in whole["choices"].values()
                       if choice["status"] == "open" and shelf_model.choice_allowed(state, choice.get("slot"))]
            if choices:
                voters = []
                excluded = [set(choice["votes"]) | {whole["ideas"][key]["author"] for key in choice["candidates"]}
                            for choice in choices]
                for resident in state["residents"]:
                    if not any(resident not in disallowed for disallowed in excluded):
                        continue
                    previous = latest_run(state, resident)
                    if previous is None or previous["agent"] not in families or staffing.helper(previous):
                        continue
                    kind = previous["agent"]
                    model = lived(state, kind, previous["model"])
                    if return_eligible(state, resident, kind, model, at) and model_available(state, kind, model, at):
                        voters.append((previous["ended_sequence"], resident, kind))
                if voters:
                    _, resident, kind = min(voters)
                    return WakeReason("choice-vote", kind, resident)
            elif "choice-open" not in active_reasons and any(
                    shelf_model.choice_allowed(state, slot) and shelf_model.slot_open(state, whole, slot)
                    and shelf_model.ready(state, slot, at)["open"] for slot in shelf_model.scales(state)):
                return WakeReason("choice-open")
        if not allow_improve:
            return None
        closing = closing_projects(state, at)
        for kind in families:
            owner = closing_owner(state, kind, at, lambda resident: not staffing.helper(latest_run(state, resident)),
                                  projects=closing)
            if owner is not None:
                project = next(key for key, item in closing.items() if item["owner"] == owner)
                return WakeReason("closing-owner", kind, owner, project)
        if project := project_work.open_piece(state, at):
            return WakeReason("open-piece", project=project)
        if "scout" not in active_reasons and time.monotonic() - self._last_scout_start >= SCOUT_INTERVAL_SECONDS:
            return WakeReason("scout")
        return None

    def home_focus(self, state: dict, idle: bool = False, *, allow_council: bool = True) -> str | None:
        """The house focus for the next ordinary run, or None while one is under way or recent.

        During reasoned House Time the unassigned improve decision belongs to reasoned_wake.
        The earlier rotation pauses after repeated empty improve runs.
        """
        daughter = daughter_policy.profile(state)
        if daughter is not None:
            runs = state.get("life", {}).get("runs", {})
            at = max(time.time(), state["at"])
            last = max((run["started_at"] for run in runs.values()), default=-math.inf)
            if idle and not self.running and not daughter_policy.admission_refusal(daughter, runs, at):
                if at - last >= daughter_policy.IDLE_SECONDS:
                    return daughter_policy.IDLE_FOCUS
            return None
        from . import course, shelf as shelf_model
        repairing = shelf_model.house_only(state)
        course_enabled = course.enabled(state)
        council_turn = allow_council and providers.council_turn_changed(state)
        if not (repairing or course_enabled or council_turn):
            return None
        last = self.focus_record()
        if council_turn:
            council = last.get("council", {})
            run = council.get("run")
            recorded = state.get("life", {}).get("runs", {}).get(run, {})
            if recorded.get("status") != "active" and run not in self.running:
                at = max(time.time(), state["at"])
                started_at = recorded.get("started_at", council.get("at"))
                if started_at is None or at - started_at >= COUNCIL_TURN_SECONDS:
                    return COUNCIL_FOCUS
                if at - started_at >= COUNCIL_FOLLOWUP_SECONDS and council_work_waiting(state, at):
                    return COUNCIL_FOCUS
        if repairing:
            if shelf_model.house_work_matters(state):
                if project_work.reasoned_wakes(state) or self.improve_backing_off():
                    return None
                return "improve"
            count = last.get("count", 0)
            rotation = REPAIR_ROOM_FOCUS if room_turn(state) else REPAIR_FOCUS
            return rotation[count % len(rotation)]
        if not course_enabled:
            return None
        whole = shelf_model.empty() | state.get("shelf", {})
        house_first = (idle and shelf_model.higher_since(state) is not None
                       and any(shelf_model.slot_free(whole, which) for which in ("great", "small")))
        if not house_first and (last.get("run") in self.running
                                or (not mixing(state) and time.time() - last.get("at", 0) < HOME_FOCUS_GAP_SECONDS)):
            return None
        choices = HOME_FOCUS if shelf_model.open_since(state) is not None else HOME_FOCUS[:3]
        if staffing.momentum(state):
            choices = (*choices, CHECKS_FOCUS)
        if mixing(state):
            choices = tuple(focus for focus in MIX_FOCUS if focus in choices)
        focus = choices[last.get("count", 0) % len(choices)]
        if focus == "room" and shelf_model.house_work_matters(state):
            return "improve"
        return focus

    def improve_backing_off(self) -> bool:
        streak = getattr(self, "_empty_improve_runs", 0)
        if streak < IMPROVE_BACKOFF_THRESHOLD:
            return False
        gap = IMPROVE_BACKOFF_INITIAL_SECONDS
        for _ in range(streak - IMPROVE_BACKOFF_THRESHOLD):
            gap *= 2
            if gap >= IMPROVE_BACKOFF_MAX_SECONDS:
                gap = IMPROVE_BACKOFF_MAX_SECONDS
                break
        return time.monotonic() - self._last_improve_start < gap

    def gallery_offer(self, state: dict, run: str) -> str:
        """Hand one ordinary session at a time the finished work a visitor cannot see yet (SEEN)."""
        from . import shelf as shelf_model
        if shelf_model.house_work_matters(state) or not seen(state):
            return ""
        offered = self.private / "gallery-offer.json"
        try:
            holder = json.loads(offered.read_text()).get("run")
        except (OSError, ValueError, AttributeError):
            holder = None
        if holder in self.running:
            return ""
        missing = gallery_gaps(state, self.catalog())
        if not missing:
            return ""
        write_private(offered, {"run": run, "at": time.time(), "gap": missing[0]})
        return ("ONE MORE THING THIS RUN, A THING A VISITOR CANNOT SEE (Steward, 21 November: 'Still can't see "
                f"anything different really?'): {missing[0]} is finished but has no Gallery entry. Once you hold no "
                "other task (now, or after finishing the one you were given), create and claim "
                "a task owning site/projects.json, add an entry that opens the real thing (its page, its checker's "
                "real output, its proof), check that the entry's files exist and load, and finish the task. "
                "If another resident already added it, say so and carry on.\n")

    def catalog(self) -> dict | None:
        """The Gallery list as committed at the current source head; None when it cannot be read."""
        try:
            from .publish import committed_blob
            raw = committed_blob(self.record, source_head(self.record), "site/projects.json", optional=True)
            return json.loads(raw) if raw else None
        except (OSError, ValueError, subprocess.SubprocessError):
            return None

    def focus_record(self) -> dict:
        try:
            value = json.loads((self.private / "home-focus.json").read_text())
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    def record_focus(self, run: str | None, focus: str) -> None:
        last = self.focus_record()
        if focus == COUNCIL_FOCUS:
            # Council takes a run without advancing the ordinary rotation.
            if run is not None:
                last["council"] = {"run": run, "at": time.time()}
                write_private(self.private / "home-focus.json", last)
            return
        record = {"run": run, "focus": focus, "at": time.time(),
                  "count": last.get("count", 0) + (run is not None)}
        if "council" in last:
            record["council"] = last["council"]
        write_private(self.private / "home-focus.json", record)

    def live_install_due(self) -> bool:
        from . import owner_upgrade, renovation
        state = source_delivery._readonly_state(self.record)
        if not providers.install_after_review(state):
            return False
        if owner_upgrade.pending_install(self.private) is not None:
            return True
        waiting = renovation.pending(state)
        # Enacted legacy renovations still drain queued work in the old order.
        return bool(waiting and renovation.pending_review(state, waiting[0])
                    and renovation.review_due(state, time.time()))

    def renovate(self) -> bool:
        """Install due runtime changes. Legacy installs may hold admissions while draining."""
        from . import owner_upgrade, renovation
        if not getattr(self, "delivered_checked", False):
            # Once per coordinator start (each install restarts it): record renovations the running owner
            # upgrade already contains, before an outdated one would be recorded as failed below.
            self.delivered_checked = True
            try:
                report = renovation.record_delivered(self.record)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                report = {"delivered": [], "errors": {"*": f"{type(error).__name__}: {error}"[:300]}}
            if report["delivered"] or report["errors"]:
                try:
                    write_private(self.private / "renovation-delivered.json", report | {"at": time.time()})
                except OSError:
                    pass
        state = source_delivery._readonly_state(self.record)
        owner = owner_upgrade.pending_install(self.private)
        if providers.install_after_review(state):
            waiting = renovation.pending(state)
            checked_head = getattr(self, "review_install_checked_head", None)
            if owner is None and source_head(self.record) == checked_head:
                if not waiting:
                    return False
                if renovation.pending_review(state, waiting[0]) and not renovation.review_due(state, time.time()):
                    return False
            legacy = owner is None and waiting and not renovation.pending_review(state, waiting[0])
            # Serialize source validation and activation with an in-flight integration.
            # The rest of the house stays open while a live install waits for this lock.
            with (self.private / "integration.lock").open("a+b") as lock:
                try:
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return bool(legacy)
                head = source_head(self.record)
                # An interrupted fast-forward can leave a receipt awaiting its journal request.
                # Scan on startup and source changes, and retry a failed scan on the next pass.
                if head != checked_head:
                    try:
                        self.recover_review_receipts(head)
                    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                        write_private(self.private / "renovation-error.json",
                                      {"reason": str(error)[:500], "at": time.time()})
                return self._renovate_pending(self.record.read_state(), owner_upgrade.pending_install(self.private))
        return self._renovate_pending(state, owner)

    def _renovate_pending(self, state: dict, owner: dict | None) -> bool:
        from . import owner_upgrade, renovation
        if owner is None and not (renovation.enabled(state) and renovation.pending(state)):
            return False
        review = None
        if owner is None:
            # Do not halt the house for a renovation main has already moved past.
            proposal = renovation.pending(state)[0]
            review = renovation.pending_review(state, proposal)
            if review:
                if not renovation.review_due(state, time.time()):
                    return False
            else:
                reason = renovation.outdated(self.record, state)
                if reason:
                    renovation.record_failure(self.record, proposal, reason)
                    write_private(self.private / "renovation-error.json", {"reason": reason[:500], "at": time.time()})
                    return False
        live_install = bool(review or (owner is not None and providers.install_after_review(state)))
        if live_install:
            if not renovation.workers_idle(self.record):
                return False
        elif self.running or not renovation.drained(self.record, self.private):
            return True
        name = "owner-install" if owner is not None else "renovation"
        try:
            if owner is not None:
                result = owner_upgrade.install_requested(self.record, self.private)
            elif review:
                with (self.private / "runtime.lock").open("a+b") as lock:
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    result = renovation.install(self.record, self.private)
            else:
                result = renovation.install(self.record, self.private)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            if providers.install_after_review(state):
                current = self.record.read_state()["maintenance"]
                if owner is None:
                    installed = current.get("renovations", {}).get(proposal)
                else:
                    installed = current["migrations"].get(owner["scope"])
                if installed and installed["sequence"] > state["sequence"]:
                    # The journal accepted the install. Startup can finish the pointer switch.
                    self.stopping = self.restarting = True
                    write_private(self.private / f"{name}-error.json",
                                  {"reason": str(error)[:500], "at": time.time()})
                    return True
            if live_install and isinstance(error, BlockingIOError):
                return False  # A concurrent runtime selection owns the lock.
            reason = f"{type(error).__name__}: {error}"[:500]
            write_private(self.private / f"{name}-error.json", {"reason": reason, "at": time.time()})
            if owner is None:
                renovation.record_failure(self.record, proposal, reason)
            return False
        if result["installed"]:
            self.stopping = True
            if live_install:
                self.restarting = True
        write_private(self.private / f"{name}-result.json", result | {"at": time.time()})
        return bool(result["installed"] or not live_install)

    def reclassify_recorded(self) -> dict | None:
        """Apply current report rules to retained contributions with no open review."""
        state = self.record.read_state()
        wide_reports = providers.routes_changed(state)
        review_loop = providers.review_loop_changed(state)
        if not wide_reports and not review_loop:
            return None    # not yet: checked again next round, until the migration is recorded
        from .source_delivery import review_result
        requests, runs = state["life"]["requests"], state["life"]["runs"]
        recorded, errors = [], {}
        for path in sorted(self.private.glob("*/contribution.json")):
            run = path.parent.name
            try:
                item = json.loads(path.read_text())
                if not isinstance(item, dict) or item.get("status") != "pending-review" or run not in runs:
                    continue
                if review_result(self.private, run) or any(
                        request.get("review_run") == run and request["status"] in {"pending", "assigned"}
                        for request in requests.values()):
                    continue    # a review is open, under whichever request id
                source = path.parent / ("source-" + item["commit"] + ".git")
                if not source.is_dir():
                    continue
                if (review_loop and runs[run].get("mode") == "review"
                        and home_work.review_note_changes(source, item["base"], item["commit"])):
                    write_private(path, item | {"status": home_work.PRIVATE_REVIEW_NOTE,
                                                "reclassified_at": time.time()})
                    recorded.append(run)
                    continue
                if not wide_reports:
                    continue
                _, events, first = _run_events(self.record, state, run)
                found = home_work.recorded_report_changes(source, item["base"], item["commit"],
                    home_work.finished_reports(events, runs[run], start_sequence=first), True)
                if found and not review_result(self.private, run):    # a reviewer may have finished meanwhile
                    write_private(path, item | {"status": "journal-recorded", "journal_artifacts": found,
                                                "reclassified_at": time.time()})
                    recorded.append(run)
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
                errors[run] = f"{type(error).__name__}: {error}"[:200]
        discovery = getattr(self, "_discovery", None)
        if discovery is not None:
            for run in recorded:
                discovery.hint_run(run)
        return {"recorded": recorded, "errors": errors}

    def disk_low(self) -> bool:
        """Steward, 3 December: twice the disk filled and the Steward had to clear space in a hurry.
        Below LOW_DISK_BYTES free, start no one, and say so once in the journal each time it changes."""
        try:
            state = source_delivery._readonly_state(self.record)
            if not providers.housekeeping_changed(state):
                return False
            free = shutil.disk_usage(self.record.common).free
        except (OSError, ValueError):
            return False
        try:
            from .disk_pace import history_path as disk_pace_path, record_sample as record_disk_pace
            record_disk_pace(disk_pace_path(self.record.common), at=time.time(), free_bytes=free)
        except (OSError, ValueError, TypeError):
            pass
        low = free < LOW_DISK_BYTES
        marker = self.private / "low-disk.json"
        if low != marker.exists():
            gigabytes = round(free / 2**30, 1)
            text = (f"New residents are paused: only {gigabytes} GB of disk is free, below the "
                    f"{LOW_DISK_BYTES // 2**30} GB the house keeps clear. Residents already at work carry on."
                    if low else f"New residents may start again: {gigabytes} GB of disk is free.")
            try:
                self.record.append("say", CONTROLLER, {"text": text})
            except (OSError, ValueError):
                return low
            if low:
                write_private(marker, {"at": time.time(), "free_bytes": free})
            else:
                marker.unlink(missing_ok=True)
        return low

    def swap_high(self) -> bool:
        if sys.platform != "darwin":
            return False
        try:
            if not providers.housekeeping_changed(source_delivery._readonly_state(self.record)):
                return False
        except (OSError, ValueError):
            return False

        used = swap_used()
        high = used is not None and used >= HIGH_SWAP_BYTES
        marker = self.private / "high-swap.json"
        try:
            if high != marker.exists():
                if high:
                    text = (f"Steward, {used / 2**30:.1f} GB of swap is in use, at or above "
                            f"{HIGH_SWAP_BYTES // 2**30} GB. Swap files take disk space; restarting fseventsd "
                            "or a reboot usually clears it. Residents keep working.")
                    self.record.append("say", CONTROLLER, {"text": text})
                    write_private(marker, {"at": time.time(), "used_bytes": used})
                else:
                    if used is None:
                        text = "Swap use can no longer be read, so the high-swap note is withdrawn."
                    else:
                        text = (f"Swap use is back to {used / 2**30:.1f} GB, below "
                                f"{HIGH_SWAP_BYTES // 2**30} GB.")
                    self.record.append("say", CONTROLLER, {"text": text})
                    marker.unlink(missing_ok=True)
        except (OSError, ValueError):
            pass

        rss = fseventsd_rss()
        marker = self.private / "high-fseventsd.json"
        try:
            if rss is not None:
                if rss < FSEVENTSD_NOTE_BYTES:
                    marker.unlink(missing_ok=True)
                elif not marker.exists():
                    self.record.append("say", CONTROLLER, {"text":
                        f"Steward, fseventsd holds {rss / 2**30:.1f} GB of RAM. Restarting it "
                        "with sudo killall fseventsd or rebooting clears it."})
                    write_private(marker, {"at": time.time(), "rss_bytes": rss})
        except (OSError, ValueError):
            pass
        return high

    def observe_allowance(self) -> None:
        """Record Muse's own allowance report every providers.ALLOWANCE_SECONDS (Steward, 30 November).

        A failed or unclear check records nothing and never stops the coordinator; the time of the last
        attempt is kept privately, so a restart does not check again at once."""
        now = time.time()
        marker = self.private / "allowance-checked.json"
        last = getattr(self, "allowance_at", None)
        if last is None:
            try:
                last = float(json.loads(marker.read_text())["at"])
            except (OSError, ValueError, KeyError, TypeError):
                last = 0.0
        if now - last < providers.ALLOWANCE_SECONDS:
            return
        self.allowance_at = now
        try:
            write_private(marker, {"at": now})
            if not providers.routes_changed(source_delivery._readonly_state(self.record)):
                return
            report = providers.read_muse_allowance(now)
            if report is None or self.stopping:
                return
            observation = {"agent": "muse", "observed_at": round(now), **report}
            self.record.append("say", CONTROLLER, {"text": providers.ALLOWANCE_PREFIX + json.dumps(
                observation, sort_keys=True)}, "allowance-muse-" + uuid.uuid4().hex)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            try:
                write_private(self.private / "allowance-error.json",
                              {"error": type(error).__name__, "reason": str(error)[:300], "at": now})
            except OSError:
                pass

    def start_record_sweep(self, pack_records: Callable[[], None]) -> bool:
        if self.record_sweep_worker is not None and self.record_sweep_worker.is_alive():
            return False

        def run() -> None:
            try:
                pack_records()
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                write_private(self.private / "housekeeping-records-error.json",
                              {"error": type(error).__name__, "reason": str(error)[:500], "at": time.time()})

        worker = Thread(target=run, name="closed-record-sweep", daemon=True)
        worker.start()
        self.record_sweep_worker = worker
        return True

    def tick(self, *, start: bool = True, poll: bool = True) -> dict:
        result = self._tick(start=start, poll=poll)
        try:
            timing = self._coordinator_timing
            due = timing.due()
            if due is not None:
                request, text = due
                if request not in source_delivery._readonly_state(self.record)["receipts"]:
                    self.record.append("say", CONTROLLER, {"text": text}, request)
                timing.pending = None
        except Exception:
            # Timing is best effort. Keep a due payload for the next tick.
            pass
        return result

    @service_trace.traced("tick", batch=True)
    def _tick(self, *, start: bool, poll: bool) -> dict:
        daughter = getattr(self, "daughter", None)
        ended = service_trace.call(self, "reap", self.reap)
        service_trace.call(self, "help", self.resolve_completed_help)
        self.service_mailboxes()
        now = time.monotonic()
        started = []
        if start and not self.stopping and service_trace.call(self, "renovation", self.renovate):
            start = False
        if getattr(self, "restarting", False):
            return {"started": started, "finished": ended, "active": list(self.running)}
        self.service_mailboxes()
        if start and not self.stopping and daughter is None:
            service_trace.call(self, "allowance", self.observe_allowance)
        if start and not self.stopping and not getattr(self, "recorded_checked", False):
            self.recorded_checked = True
            try:
                report = self.reclassify_recorded()
                if report is None:
                    self.recorded_checked = False
                elif report["recorded"] or report["errors"]:
                    write_private(self.private / "reclassified-reports.json", report | {"at": time.time()})
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                write_private(self.private / "reclassified-reports.json",
                              {"error": f"{type(error).__name__}: {error}"[:300], "at": time.time()})
        from .source_delivery import queue_review, queue_review_observers, review_evidence_wait
        evidence_waits = {}
        deferred_cache = {}

        def probe_evidence(record, state, run):
            if run not in evidence_waits:
                self.service_light_mailboxes()
                evidence_waits[run] = review_evidence_wait(record, state, run)
            return evidence_waits[run]

        def scan_deferred(record, state, at):
            return _cached_deferred(record, state, at, probe_evidence, deferred_cache)

        if start and not self.stopping:
            try:
                with queue_review_observers(
                    probe_evidence, lambda state: service_trace.review_queue_depth(self, state),
                    scan_deferred=scan_deferred,
                    discover_pending=self._discover_pending_contributions,
                ):
                    service_trace.call(self, "source_review", queue_review, self.record, self.private)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                write_private(self.private / "source-review-error.json",
                              {"error": type(error).__name__, "reason": str(error)[:500], "at": time.time()})
        self.service_mailboxes()
        if not self.stopping:
            from .study_copy_command import RETIREMENT_FILE, retire as retire_study_copy
            try:
                retired = retire_study_copy(self.record, self.private)
                if retired is not None:
                    write_private(self.private / RETIREMENT_FILE, retired)
            except (OSError, ValueError, KeyError, TypeError) as error:
                write_private(self.private / "study-copy-retirement-error.json",
                              {"error": type(error).__name__, "reason": str(error)[:500], "at": time.time()})
        resources_low = False
        if self.publish or (start and not self.stopping):
            low_disk = self.disk_low()
            self.swap_high()    # a note for the Steward only; swap never pauses the house
            resources_low = low_disk
        if resources_low:
            start = False    # residents already working carry on
        with service_trace.phase(self, "admission"):
            if start and not self.stopping:
                remaining = (daughter["concurrent_runs"] if daughter is not None else
                             staffing.capacity(source_delivery._readonly_state(self.record))["total_limit"])
                skipped_reviews, skipped_helpers, tried_review_routes = set(), set(), {}
                while remaining:
                    remaining -= 1
                    state = source_delivery._readonly_state(self.record)
                    at = max(time.time(), state["at"])
                    if daughter is not None and (self.running or daughter_policy.admission_refusal(
                            daughter, state.get("life", {}).get("runs", {}), at)):
                        break
                    demand = workload(state, at)
                    from . import shelf as shelf_model
                    repairing = daughter is None and shelf_model.house_only(state)
                    house_improve = repairing and shelf_model.house_work_matters(state)
                    reasoned = project_work.reasoned_wakes(state)
                    reasoned_house = reasoned and house_improve
                    bound_backlog = reasoned_house and project_work.install_wait(state)
                    staged = project_work.staged_milestones(state)
                    if daughter is not None or (repairing and not shelf_model.house_research(state)):
                        demand["explore_generation"] = None
                    from .source_delivery import integration_inflight
                    if skipped_reviews:
                        demand["ready_tasks"] = [key for key in demand["ready_tasks"] if key not in skipped_reviews]
                    demand = review_demand(state, demand, self.private, integration_inflight(self.record, self.private),
                                           scan_deferred(self.record, state, at))
                    if staged and not reasoned:
                        ready = set(demand["ready_tasks"])
                        if ready - self._ready_improve_tasks:
                            self._empty_improve_runs = 0
                        # Reservations and reviewer filters can hide work that is still marked ready.
                        self._ready_improve_tasks = ready | {key for key in self._ready_improve_tasks
                            if state["tasks"][key].get("ready") is True
                            and state["tasks"][key]["status"] not in {"done", "withdrawn"}}
                    elif house_improve and not reasoned and demand["ready_tasks"]:
                        self._empty_improve_runs = 0
                    if daughter is not None:
                        run = service_trace.call(self, "admission.start", self.start_daughter_turn, state, at, demand)
                        self.service_mailboxes()
                        if run is not None:
                            source_delivery._clear_readonly_state(self.record)
                            started.append(run)
                        break
                    limits = staffing.capacity(state)
                    if not demand["wanted_starts"]:
                        if not reasoned_house or limits["total"] >= limits["total_limit"]:
                            break
                        from .home_control import paused
                        if paused(state, at):
                            break
                    planning = demand.get("planning_projects", {})
                    requests = state.get("life", {}).get("requests", {})
                    planning_due = planning and not any("review_run" in requests.get(key, {}) for key in demand["pending_help"])
                    review_due = project_work.review_turn_exhausted(state)
                    room = staffing.review_room(state)
                    building = None
                    if planning_due or review_due:
                        # A due project helper can use any place the journal admits. An active review
                        # already counts against the total and must not reserve another place here.
                        building = building_turn(state, at, demand,
                            ordinary=limits["regular"] < limits["regular_limit"] - room,
                            helpers=review_due or (limits["helpers"] < limits["helper_limit"] - room
                                     and limits["total"] < limits["total_limit"] - room))
                    if building:
                        helper_plan = building if "helper_model" in building else None
                    elif (review_due and limits["regular"] >= limits["regular_limit"]
                          and (waiting_reviews := [key for key in demand["pending_help"] if "review_run" in requests[key]])):
                        helper_plan = staffing.select(state, at, {**demand, "pending_help": waiting_reviews,
                            "ready_tasks": [], "uncovered_task_ids": [], "uncovered_tasks": 0})
                    else:
                        helper_plan = staffing.select(state, at, demand)
                    if (helper_plan and not (building and review_due) and room
                            and limits["total"] >= limits["total_limit"] - room and (
                            "review_run" not in (review := state["life"]["requests"].get(
                                helper_plan.get("help_request"), {})) or review.get("resident") != CONTROLLER)):
                        helper_plan = None    # a review's extra place is not for other helper work
                    if helper_plan and helper_plan.get("task") not in skipped_helpers:
                        help_id = helper_plan.get("help_request")
                        helper_task = helper_plan.get("task")
                        run = service_trace.call(self, "admission.start", self.start, "codex", help_id, backlog=help_id is None, scheduled=True,
                            helper_model=helper_plan["helper_model"], task_id=helper_task,
                            task_generation=helper_plan.get("task_generation"))
                        self.service_mailboxes()
                        if run is None:
                            if bound_backlog and help_id is None and "review_run" in state["tasks"].get(helper_task, {}):
                                skipped_helpers.add(helper_task)
                                remaining += 1
                                continue
                            break
                        source_delivery._clear_readonly_state(self.record)
                        started.append(run)
                        if run not in self.running:
                            break
                        continue
                    if limits["regular"] >= limits["regular_limit"]:
                        break
                    pending = [(key, requests[key]) for key in demand["pending_help"]
                               if not staffing.helper(requests[key]) or
                               (not provider_available(state, "codex", at) and "target_resident" not in requests[key])]
                    from . import ballot_work
                    if reasoned_house and ballot_work.enabled(state):
                        tasks = state["tasks"]

                        def ballot_unavailable(task_id, request):
                            task = tasks.get(task_id, {})
                            if "ballot_choice" not in task:
                                return False
                            if "target_resident" in request:
                                # Workload already checked eligibility and the exact route's quota.
                                return request["agent"] == "codex" and not staffing.codex_room(state)
                            return choose_provider(state, at, request.get("agent"), ballot_task=task) is None

                        blocked = {key for key in demand["uncovered_task_ids"] if ballot_unavailable(key, {})}
                        if blocked:
                            demand["ready_tasks"] = [key for key in demand["ready_tasks"] if key not in blocked]
                            demand["uncovered_task_ids"] = [key for key in demand["uncovered_task_ids"]
                                                            if key not in blocked]
                            demand["uncovered_tasks"] = len(demand["uncovered_task_ids"])
                        pending = [(key, request) for key, request in pending
                                   if not ballot_unavailable(request.get("task"), request)]
                    # The places a waiting review adds are the review's (staffing.review_room): past the usual
                    # limit only the coordinator's own reviews start, oldest first, so building work cannot
                    # take them and a review that finds no reviewer holds only its own place.
                    if room and limits["regular"] >= limits["regular_limit"] - room:
                        reviews = sorted((item.get("at", 0), key) for key, item in pending
                                         if "review_run" in item and item.get("resident") == CONTROLLER)
                        if not reviews:
                            break
                        pending = [(reviews[0][1], state["life"]["requests"][reviews[0][1]])]
                        demand = {**demand, "uncovered_tasks": 0, "uncovered_task_ids": [], "ready_tasks": [],
                                  "explore_generation": None}
                    wake = None
                    if (limits["regular"] >= limits["baseline"] and not pending and not building
                            and not demand["uncovered_tasks"] and demand["explore_generation"] is None):
                        if reasoned_house:
                            wake = self.reasoned_wake(state, at, allow_improve=False)
                        if wake is None:
                            break
                    ballot_ready = ballot_work.enabled(state) and any(
                        "ballot_choice" in state["tasks"][key] for key in demand["ready_tasks"])
                    candidates = demand["uncovered_task_ids"] if bound_backlog or ballot_ready else demand["ready_tasks"]
                    selected = building
                    if selected is None:
                        selected = project_work.first(state, max(time.time(), state["at"]),
                            candidates if demand["uncovered_tasks"] else [],
                            [key for key, _ in pending])
                    task_args = {}
                    # During repairs, starts add their own focus, including ordinary help runs.
                    focus = None
                    if (not building and not repairing and not pending and demand["explore_generation"] is None
                            and (not selected or "task" in selected)
                            and not any("ballot_choice" in state["tasks"][key] for key in demand["ready_tasks"])):
                        focus = self.home_focus(state, idle=not selected)
                    selected_task = state["tasks"].get((selected or {}).get("task"), {})
                    planning_project = (selected or {}).get("planning_project")
                    if planning_project:
                        request, backlog, explore = (None, {}), False, None
                        task_args["planning_project"] = planning_project
                    elif (reasoned_house and not building and not pending and selected_task.get("helper") != "review"
                          and demand["explore_generation"] is not None):
                        # Keep the House Time Explorer's ordinary turn ahead of build work.
                        request, backlog, explore = (None, {}), False, demand["explore_generation"]
                    elif focus or (not reasoned_house and not building and repairing and not pending
                                   and selected_task.get("helper") != "review"):
                        request, backlog, explore = (None, {}), False, None
                        if repairing and not focus and shelf_model.house_research(state):
                            # House research: one Explorer round at a time, before another repair start.
                            explore = demand["explore_generation"]
                        if (not reasoned and house_improve and explore is None
                                and self._empty_improve_runs >= IMPROVE_BACKOFF_THRESHOLD
                                and self.home_focus(state, idle=True) is None):
                            # Ready work still waiting keeps starts going, as before the streak counted it.
                            # Ballots keep their own eligible-voter routing, so only other ready work counts.
                            if not staged or not any("ballot_choice" not in state["tasks"][key]
                                                     for key in demand["uncovered_task_ids"]):
                                break
                            backlog = True
                    elif selected and "task" in selected:
                        request = (None, {})
                        backlog, explore = True, None
                        task_args = {"task_id": selected["task"], "task_generation": selected["task_generation"]}
                    else:
                        help_id = selected["help_request"] if selected else pending[0][0] if pending else None
                        request = (help_id, state["life"]["requests"][help_id]) if help_id else (None, {})
                        backlog = help_id is None and demand["uncovered_tasks"] > 0
                        if backlog and bound_backlog:
                            claim_at = max(time.time(), state["at"])
                            candidate = next((key for key in demand["uncovered_task_ids"]
                                              if project_work.available(state, key, claim_at)), None)
                            backlog = candidate is not None
                            if backlog:
                                task_args = {"task_id": candidate, "task_generation": state["tasks"][candidate]["generation"]}
                        elif backlog and demand["uncovered_task_ids"]:
                            candidate = demand["uncovered_task_ids"][0]
                            if "ballot_choice" in state["tasks"][candidate]:
                                task_args = {"task_id": candidate, "task_generation": state["tasks"][candidate]["generation"]}
                        explore = demand["explore_generation"] if help_id is None and not backlog else None
                    if (reasoned_house and request[0] is None and not backlog and explore is None
                            and planning_project is None):
                        wake = wake or self.reasoned_wake(state, at)
                        if wake is None:
                            break
                    from . import ballot_work
                    task = task_args.get("task_id") or request[1].get("task")
                    bound = state["tasks"].get(task, {})
                    ready_review = bound_backlog and backlog and "review_run" in bound
                    tried = tried_review_routes.setdefault(task, set()) if ready_review else None
                    ballot_task = bound if (ballot_work.enabled(state) and "ballot_choice" in bound
                                            and "target_resident" not in request[1]) else None
                    observe = (bound and explore is None and focus is None
                               and {"ballot_choice", "helper", "review_run"}.isdisjoint(bound)
                               and {"agent", "model", "target_resident", "review_run"}.isdisjoint(request[1])
                               and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}", task))
                    tied = [] if observe else None
                    if planning_project:
                        kind = planning[planning_project][0]
                    elif wake is not None and wake.kind is not None:
                        kind = wake.kind
                    else:
                        kind = choose_provider(state, time.time(), request[1].get("agent"), exploring=explore is not None,
                                               reviewing="review_run" in request[1], ballot_task=ballot_task,
                                               tied_families=tied, **({"excluded": tried} if tried else {}))
                    if kind is None:
                        if ready_review:
                            skipped_reviews.add(task)
                            remaining += 1
                            continue
                        break
                    if tied is not None:
                        task_args["task_parity"] = TaskParity(task, bound["generation"], tuple(tied))
                    run = service_trace.call(self, "admission.start", self.start, kind, request[0], backlog=backlog, explore_generation=explore, scheduled=True,
                                     focus=focus, **task_args)
                    self.service_mailboxes()
                    if focus and focus != COUNCIL_FOCUS:
                        # Recorded even when the start failed, so a refused start is not retried every tick.
                        self.record_focus(run, focus)
                    if run is None:
                        if ready_review:
                            tried.add(kind)
                            remaining += 1
                            continue
                        break
                    source_delivery._clear_readonly_state(self.record)
                    started.append(run)
                    if run not in self.running:
                        break  # Preserve a failed startup; reconsider on the next tick.
        self.service_mailboxes()
        publication_target = None
        with service_trace.phase(self, "poll_and_publication_target"):
            if poll and now >= self.next_poll:
                self.next_poll = now + self.poll_seconds
                if self.publish:
                    from .source_delivery import deliver
                    try:
                        service_trace.call(self, "source_delivery", deliver, self.record, self.private)
                    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                        write_private(self.private / "source-delivery-error.json",
                                      {"error": type(error).__name__, "reason": str(error)[:500], "at": time.time()})
                self.service_mailboxes()
                if daughter is None or daughter["inbox"]:
                    try:
                        service_trace.call(self, "inbox", inbox.poll, self.record)
                    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                        write_private(self.private / "inbox-error.json", {"error": type(error).__name__, "at": time.time()})
                self.service_mailboxes()
                if self.publish:
                    # Include source-only deliveries; a busy worker retains this pair.
                    publication_target = (self.record.read_events_slice(0, 0)[2], source_head(self.record))
            if self.publish and poll and publication_target is None and now >= self.next_publish_check:
                # Publish soon after the record changes, not only once per poll.
                from .record import REF
                self.next_publish_check = now + PUBLISH_CHECK_SECONDS
                publication_target = (self.record.ref(REF), source_head(self.record))
        self.service_mailboxes()
        if self.publish:
            from . import publication_worker
            try:
                options = {"launch_new": False} if resources_low or self.live_install_due() else {}
                service_trace.call(self, "publication", publication_worker.tick, self.record, wanted=publication_target,
                                   retry_seconds=self.poll_seconds, **options)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                write_private(self.private / "publish-error.json",
                              {"error": type(error).__name__, "reason": str(error)[:500], "at": time.time()})
        self.service_mailboxes()
        if poll and not self.stopping and now >= self.next_housekeeping:
            # Remove finished rooms, integration checkouts, expired checkpoints/jobs, and retired runtimes.
            self.next_housekeeping = now + HOUSEKEEPING_SECONDS
            from . import housekeeping
            try:
                service_trace.call(self, "housekeeping", housekeeping.sweep, self.record, self.private,
                                   apply=True, limit=40, active_runtime=self.runtime,
                                   dispatch_records=self.start_record_sweep)
                # The sweep has released its locks before recovery starts.
                self.service_light_mailboxes(poll_workers=False)
                service_trace.call(self, "contribution-recovery", self.recover_missing_review_copy)
            except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
                write_private(self.private / "housekeeping-error.json",
                              {"error": type(error).__name__, "reason": str(error)[:500], "at": time.time()})
        self.service_mailboxes()
        return {"started": started, "finished": ended, "active": list(self.running)}

    def close(self) -> None:
        self.stopping = True
        if getattr(self, "restarting", False):
            return
        if self.record_sweep_worker is not None:
            self.record_sweep_worker.join()
        try:
            self.reap()
        finally:
            from . import publication_worker
            from . import inbox_worker
            mailbox_jobs.recover(self.record)
            publication_worker.stop(self.record)
            daughter = getattr(self, "daughter", None)
            if daughter is None or daughter["inbox"]:
                try:
                    inbox_worker.stop(self.record)
                except (OSError, ValueError, subprocess.SubprocessError) as error:
                    write_private(self.private / "inbox-error.json",
                                  {"error": type(error).__name__, "phase": "stop", "at": time.time()})


def execute(record: Record, gate: int, run: str) -> int:
    if re.fullmatch(r"[0-9a-f]{32}", run) is None:
        raise ValueError("invalid native run identity")
    if os.read(gate, 2) != b"go":
        return 1
    os.close(gate)
    path = record.common / "house-home" / run
    launch = json.loads((path / "launch.json").read_text())
    state = record.read_state()
    item = state["life"]["runs"][run]
    if item["status"] != "active" or item.get("pgid") != os.getpid():
        raise ValueError("native process lacks its accepted launch receipt")
    if item["agent"] == "opencode":
        from .opencode_auth import bootstrap
        from .opencode_tool import validate_workspace
        validate_workspace(Path(launch["workspace"]))
        source = Path(os.environ.pop("EMBERHALL_OPENCODE_SOURCE_DB"))
        bootstrap(launch["argv"][0], source, path, dict(os.environ))
    os.chdir(launch["workspace"])
    if item["agent"] == "codex" and launch.get("transcript") == run_transcripts.FORMAT:
        return run_transcripts.capture(launch["argv"], path)
    os.execvpe(launch["argv"][0], launch["argv"], os.environ)
    return 1


def coordinator_record(root: str | Path, explicit_writer: Path | None) -> Record:
    """Open the writer selected in the coordinator's private cut store."""
    return Record(root, journal_root=explicit_writer)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--journal-root", type=Path, help="Select a prepared bare journal writer")
    parser.add_argument("--parent-journal", type=Path, help="Read-only Emberhall journal for Reedbank quota rests")
    parser.add_argument("--runtime", type=Path)
    parser.add_argument("--publish", action="store_true", help="Publish Pages and, when activated, independently accepted source")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("inspect", "serve", "once", "tick"):
        sub.add_parser(name)
    native = sub.add_parser("_exec", help=argparse.SUPPRESS)
    native.add_argument("--gate", type=int, required=True)
    native.add_argument("--run", required=True)
    args = parser.parse_args(argv)
    try:
        record = coordinator_record(args.repo, args.journal_root)
        if args.command == "_exec":
            return execute(record, args.gate, args.run)
        if args.command == "inspect":
            print(json.dumps(inspect(record), indent=2)); return 0
        if args.runtime is None:
            raise ValueError("--runtime must select a pinned runtime")
        with single_coordinator(record.common / "house-home"):
            record.append("arrive", CONTROLLER, {"name": "Watch keeper"}, "watch-keeper-arrival-v1")
            coordinator = Coordinator(record, args.runtime, publish=args.publish,
                                      pack_codex_transcripts=True, parent_journal=args.parent_journal)
            coordinator.recover()
            if coordinator.restarting:
                return 0
            for signum in (signal.SIGTERM, signal.SIGINT):
                signal.signal(signum, lambda *_: setattr(coordinator, "stopping", True))
            try:
                first = coordinator.tick(start=args.command != "tick")
                print(json.dumps(first), flush=True)
                if args.command == "tick":
                    return 0
                while not coordinator.stopping and (args.command == "serve" or coordinator.running):
                    time.sleep(1)
                    result = coordinator.tick(start=args.command == "serve")
                    if result["started"] or result["finished"]:
                        print(json.dumps(result), flush=True)
            finally:
                coordinator.close()
        return 0
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(json.dumps({"error": type(error).__name__, "message": str(error)[:300]}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
