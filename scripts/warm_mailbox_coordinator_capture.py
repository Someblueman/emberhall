#!/usr/bin/env python3
"""Read-only adapter joining coordinator traces, queued requests, and worker deltas.

Consumes installed service-trace batches (``house-coordinator-phase-v1``),
mailbox receipt timing metadata, and worker counter sidecars
(``house-worker-record-work-v1``) either from a sanitized JSON bundle or from a
private coordinator directory opened read-only without following symlinks.

Never opens a canonical journal, never invokes ``.house-client``, never spawns
processes, and never emits raw request arguments, response/error payloads,
resident identities, or host filesystem paths.

Fails closed whenever tick coverage, worker coverage, trace integrity, or
matched-workload provenance is incomplete, and preserves exact observation
fields absent at the installed source.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import statistics

LIMIT = 4_000_000
MAX_SPANS = 512
WORKER_OBSERVATION_LIMIT = 4096
COUNTER_LIMIT = (1 << 63) - 1
TOLERANCE = 0.001

HEX64 = re.compile(r"[0-9a-f]{64}\Z")
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
RUN_RE = re.compile(r"[0-9a-f]{32}\Z")
PHASE_FILE_RE = re.compile(r"coordinator-phases-(?:[0-9]|1[0-5])\.json\Z")

COUNTERS = ("read_calls", "ref_checks", "replay_apply_attempts", "append_apply_attempts")
COUNTER_SET = frozenset(COUNTERS)
READ_PAGE_NUMBERS = ("after", "limit", "events", "through", "latest")
OBSERVATION_FIELDS = frozenset(
    ("format", "job", "pid", "started_at", "runtime_sha256", "runtime_verified", "action_ok", "record_work")
)

MAILBOX_PHASES = frozenset(("mailbox.service", "service_mailboxes", "service_mailboxes.cheap",
                           "service_mailboxes.full", "service_mailboxes.light"))
# Complete coordinator phase vocabulary from house/home.py.
PHASES = frozenset(
    (
        "tick",
        "reap",
        "help",
        "admission",
        "admission.start",
        "action_workers",
        "renovation",
        "allowance",
        "source_review",
        "poll_and_publication_target",
        "source_delivery",
        "inbox",
        "publication",
        "housekeeping",
    )
) | MAILBOX_PHASES

CONTAINER_PHASES = frozenset(("tick", "reap", "admission", "poll_and_publication_target"))
LEAF_WORK_PHASES = PHASES - CONTAINER_PHASES - MAILBOX_PHASES

ACTIONS = frozenset(
    (
        "council",
        "integrate",
        "runtime-test",
        "runtime-refresh",
        "checkpoint",
        "review-complete",
        "view",
        "read-site",
        "reedbank",
    )
)

SAFE_COMMANDS = ACTIONS | frozenset(
    (
        "arrive",
        "claim",
        "digest",
        "finish",
        "learn",
        "lens",
        "lesson",
        "life",
        "read",
        "ready",
        "receipt",
        "release",
        "rename",
        "renew",
        "review",
        "rules",
        "say",
        "shelf",
        "sleep",
        "status",
        "supersede",
        "task",
        "verify",
        "wait",
        "wake",
    )
)

SOURCE_GAPS = (
    {
        "field": "tick_schedule_deadline",
        "source_modules": ["house/home.py", "house/service_trace.py"],
        "status": "absent_at_source",
        "detail": (
            "house/home.py sleeps 1s after each tick finishes without a scheduled tick "
            "deadline; house-coordinator-phase-v1 records actual wall/monotonic start "
            "and end only, with no scheduled_at or deadline_delay_seconds field."
        ),
        "renovation_needed": True,
    },
    {
        "field": "all_room_pending_queue_depth",
        "source_modules": ["house/service_trace.py", "house/mailbox.py"],
        "status": "absent_at_source",
        "detail": (
            "house-coordinator-phase-v1 does not snapshot pending request counts across "
            "active rooms at tick or phase boundaries; pending_at_tick_start reflects "
            "supplied receipts only."
        ),
        "renovation_needed": True,
    },
    {
        "field": "resident_trace_export_channel",
        "source_modules": ["house/mailbox.py", "house/resident_actions.py"],
        "status": "absent_at_source",
        "detail": (
            "coordinator-phases-*.json and jobs/*/record-work.json live inside 0700 "
            "house-home outside resident sandboxes; no read-only redacted mailbox export "
            "command exposes them to sandboxed residents."
        ),
        "renovation_needed": True,
    },
    {
        "field": "worker_process_all_record_and_refusal_counters",
        "source_modules": ["house/mailbox_jobs.py"],
        "status": "partial_at_source",
        "detail": (
            "house/mailbox_jobs.py:worker_work() returns None for failed/refused actions "
            "(action_ok=False), record-work.json omits worker finished_at, and counters "
            "cover only the primary worker Record rather than all Record instances in "
            "the worker process."
        ),
        "renovation_needed": True,
    },
    {
        "field": "receipt_journal_head_and_authority_parity",
        "source_modules": ["house/mailbox.py"],
        "status": "absent_at_source",
        "detail": (
            "Saved mailbox receipts omit journal_head_before/journal_head_after and "
            "structured authority-parity markers; ref_checks >= 1 alone does not prove "
            "authority refusal parity or unchanged canonical history."
        ),
        "renovation_needed": True,
    },
)


def require(condition: object, message: str) -> None:
    if not condition:
        raise ValueError(message)


def is_number(value: object) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def is_hex64(value: object) -> bool:
    return isinstance(value, str) and HEX64.fullmatch(value) is not None


def is_git_oid(value: object) -> bool:
    return isinstance(value, str) and (HEX40.fullmatch(value) is not None or HEX64.fullmatch(value) is not None)


def is_run(value: object) -> bool:
    return isinstance(value, str) and RUN_RE.fullmatch(value) is not None


def canonical_digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, item in pairs:
        require(name not in result, "duplicate JSON field")
        result[name] = item
    return result


def _reject_constant(value: str) -> None:
    raise ValueError("nonfinite JSON constant")


def read_regular_json(path: Path, limit: int = LIMIT) -> tuple[object, str]:
    """Read one bounded regular file without following symlinks and check stability."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        raise ValueError("input must be a bounded regular file") from None
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_size <= limit, "input must be a bounded regular file")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(limit + 1)
        after = os.fstat(fd)
        ident = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
        require(ident(before) == ident(after) and len(raw) <= limit, "input changed or exceeds bound")
    finally:
        os.close(fd)
    parsed = json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=_reject_constant)
    return parsed, hashlib.sha256(raw).hexdigest()


def validate_counters(value: object) -> dict[str, int]:
    require(isinstance(value, dict) and set(value) == COUNTER_SET, "missing or invalid counter observation")
    for field in COUNTERS:
        item = value[field]
        require(type(item) is int and 0 <= item <= COUNTER_LIMIT, "invalid counter integer")
    return {field: int(value[field]) for field in COUNTERS}


def validate_span_clocks(span: dict, batch_wall_start: float, batch_elapsed: float) -> None:
    values = [span.get(k) for k in ("start", "end", "wall_start", "wall_end", "elapsed")]
    require(all(is_number(v) for v in values), "missing finite span clocks")
    start, end, ws, we, elapsed = values
    require(0 <= start <= end and ws <= we and elapsed >= 0, "reversed span clocks")
    require(end <= batch_elapsed + TOLERANCE, "span outside batch")
    require(
        max(
            abs((end - start) - elapsed),
            abs((we - ws) - elapsed),
            abs((ws - batch_wall_start) - start),
            abs((we - batch_wall_start) - end),
        )
        <= TOLERANCE,
        "span clock discontinuity",
    )


def validate_installation(installation: object) -> dict:
    require(isinstance(installation, dict), "missing installation identity")
    runtime = installation.get("runtime_sha256")
    require(is_hex64(runtime), "invalid runtime_sha256")
    modules = installation.get("modules")
    require(
        isinstance(modules, dict)
        and bool(modules)
        and all(
            isinstance(k, str) and k.startswith("house/") and is_hex64(v)
            for k, v in modules.items()
        ),
        "invalid module hashes",
    )
    sequence = installation.get("sequence")
    require(type(sequence) is int and sequence > 0, "invalid installation sequence")
    out = {
        "runtime_sha256": runtime,
        "sequence": sequence,
        "modules": dict(sorted(modules.items())),
        "journal_head": None,
        "events_sha256": None,
        "limits": "Supplied installation identity requires independent canonical verification.",
    }
    if installation.get("journal_head") is not None:
        require(is_git_oid(installation["journal_head"]), "invalid journal_head")
        out["journal_head"] = installation["journal_head"]
    if installation.get("events_sha256") is not None:
        require(is_hex64(installation["events_sha256"]), "invalid events_sha256")
        out["events_sha256"] = installation["events_sha256"]
    return out


def validate_batches(batches: object):
    require(isinstance(batches, list) and 1 <= len(batches) <= 16, "require one to sixteen trace batches")
    seen_ids = set()
    parsed = []
    for batch in batches:
        require(isinstance(batch, dict) and batch.get("format") == "house-coordinator-phase-v1", "invalid trace format")
        pid, tick = batch.get("pid"), batch.get("tick")
        require(type(pid) is int and pid > 0 and type(tick) is int and tick > 0, "invalid pid or tick")
        require((pid, tick) not in seen_ids, "duplicate tick batch")
        seen_ids.add((pid, tick))
        require(
            type(batch.get("dropped")) is int and batch["dropped"] == 0 and batch.get("trace_faulted") is False,
            "incomplete or faulted trace batch",
        )
        ws, we, origin, elapsed = (
            batch.get(k) for k in ("wall_start", "wall_end", "monotonic_start", "elapsed")
        )
        require(
            all(is_number(v) for v in (ws, we, origin, elapsed))
            and 0 <= ws <= we
            and origin >= 0
            and elapsed >= 0
            and abs((we - ws) - elapsed) <= TOLERANCE,
            "invalid batch clocks",
        )
        rows = batch.get("spans")
        require(isinstance(rows, list) and 1 <= len(rows) <= MAX_SPANS, "missing or oversized spans")
        parsed.append(batch)

    ordered = sorted(parsed, key=lambda b: (b["wall_start"], b["tick"]))
    pids = {b["pid"] for b in ordered}
    require(len(pids) == 1, "coordinator process changed across batches")
    for left, right in zip(ordered, ordered[1:]):
        require(left["tick"] < right["tick"] and left["wall_end"] <= right["wall_start"], "overlapping or reversed ticks")
        require(
            abs((right["wall_start"] - left["wall_start"]) - (right["monotonic_start"] - left["monotonic_start"]))
            <= TOLERANCE,
            "clock discontinuity between ticks",
        )

    intervals = []
    services = []
    failures = []
    leaf_work_spans = []
    tick_summaries = []
    missing_ticks = []

    for idx, batch in enumerate(ordered):
        pid, tick = batch["pid"], batch["tick"]
        ws, we, origin, elapsed = (
            batch["wall_start"],
            batch["wall_end"],
            batch["monotonic_start"],
            batch["elapsed"],
        )
        rows = batch["spans"]
        depths: list[int] = []
        tainted: list[bool] = []
        tick_failed_phases: list[str] = []
        serviced_runs: set[str] = set()
        service_span_count = 0
        action_worker_spans = 0

        for index, span in enumerate(rows):
            require(
                isinstance(span, dict)
                and type(span.get("id")) is int
                and span["id"] == index
                and type(span.get("failed")) is bool,
                "invalid span identity",
            )
            validate_span_clocks(span, ws, elapsed)
            work = validate_counters(span.get("record_work"))
            phase = span.get("phase")
            require(phase in PHASES, "unknown coordinator phase")
            parent = span.get("parent")
            if index == 0:
                require(parent is None and phase == "tick", "missing root tick span")
                depth, is_failed = 0, span["failed"]
            else:
                require(type(parent) is int and 0 <= parent < index, "invalid span parent")
                p = rows[parent]
                require(p["start"] <= span["start"] <= span["end"] <= p["end"], "span outside parent bounds")
                require(all(work[k] <= p["record_work"][k] for k in COUNTERS), "span counter exceeds parent")
                depth = depths[parent] + 1
                is_failed = tainted[parent] or span["failed"]
            depths.append(depth)
            tainted.append(is_failed)
            if span["failed"]:
                failures.append({"pid": pid, "tick": tick, "span": index, "phase": phase})
                tick_failed_phases.append(phase)
            effective_phase = "failed" if is_failed else phase
            s_start = ws + span["start"]
            s_end = ws + span["end"]
            intervals.append((s_start, s_end, depth, effective_phase))
            if phase == "mailbox.service":
                service_span_count += 1
                span_run = span.get("run")
                if span_run is not None:
                    require(is_run(span_run), "invalid span run id")
                    serviced_runs.add(span_run)
                services.append((pid, tick, span, is_failed))
            elif phase == "action_workers":
                action_worker_spans += 1
            if phase in LEAF_WORK_PHASES:
                leaf_work_spans.append((s_start, s_end, phase, tick, index))

        for i, left in enumerate(rows):
            for right in rows[i + 1 :]:
                if left["parent"] == right["parent"]:
                    require(
                        min(left["end"], right["end"]) <= max(left["start"], right["start"]),
                        "overlapping sibling spans",
                    )
            children = [s for s in rows if s["parent"] == i]
            require(
                all(sum(s["record_work"][k] for s in children) <= left["record_work"][k] for k in COUNTERS),
                "child counter totals exceed parent",
            )

        if idx == 0:
            inter_gap = None
            start_interval = None
            consecutive = True
        else:
            prev = ordered[idx - 1]
            consecutive = tick == prev["tick"] + 1
            if not consecutive:
                missing_ticks.extend(range(prev["tick"] + 1, tick))
            inter_gap = ws - prev["wall_end"]
            start_interval = ws - prev["wall_start"]

        tick_summaries.append(
            {
                "pid": pid,
                "tick": tick,
                "wall_start": ws,
                "wall_end": we,
                "monotonic_start": origin,
                "elapsed": elapsed,
                "inter_tick_gap_seconds": inter_gap,
                "tick_start_interval_seconds": start_interval,
                "consecutive_from_previous": consecutive,
                "failed_phases": tick_failed_phases,
                "service_span_count": service_span_count,
                "serviced_runs": sorted(serviced_runs),
                "action_worker_spans": action_worker_spans,
                "record_work": validate_counters(rows[0]["record_work"]),
                "scheduled_at": None,
                "deadline_delay_seconds": None,
            }
        )

    return ordered, tick_summaries, intervals, services, failures, leaf_work_spans, missing_ticks


def partition_interval(start: float, end: float, intervals: list[tuple[float, float, int, str]]) -> dict:
    require(is_number(start) and is_number(end) and start <= end, "invalid occupancy interval")
    points = sorted(
        {start, end}
        | {max(start, min(end, bound)) for left, right, _, _ in intervals for bound in (left, right) if right > start and left < end}
    )
    totals: dict[str, float] = {}
    for a, b in zip(points, points[1:]):
        if b <= a:
            continue
        active = [(depth, phase) for left, right, depth, phase in intervals if left <= a and b <= right]
        if active:
            deepest = max(d for d, _ in active)
            names = [p for d, p in active if d == deepest]
            require(len(names) == 1, "ambiguous deepest span occupancy")
            phase = names[0]
        else:
            phase = "uncovered"
        totals[phase] = totals.get(phase, 0.0) + (b - a)
    require(abs(sum(totals.values()) - (end - start)) <= 1e-6, "invalid occupancy partition")
    return {
        "seconds": end - start,
        "by_phase_seconds": totals,
        "coverage_complete": totals.get("uncovered", 0.0) == 0.0 and totals.get("failed", 0.0) == 0.0,
    }


def _served_before_next_work_phase(
    queued_at: float,
    first_seen: float,
    leaf_work_spans: list[tuple[float, float, str, int, int]],
    served_in_tick: int | None,
) -> bool | None:
    if served_in_tick is None:
        return None
    # If queued during an active leaf work phase, allow that indivisible phase to finish.
    enclosing_ends = [end for start, end, _, _, _ in leaf_work_spans if start <= queued_at <= end]
    boundary = max(enclosing_ends) if enclosing_ends else queued_at
    # Any distinct leaf work phase starting strictly after boundary and strictly before first_seen
    # means the coordinator moved on to another work phase without servicing the queued request first.
    for start, _, _, _, _ in leaf_work_spans:
        if start > boundary + TOLERANCE and start < first_seen - TOLERANCE:
            return False
    return True


def sanitize_raw_receipt(raw: object, *, run: str) -> dict:
    """Extract only redacted timing/protocol metadata from a private mailbox receipt."""
    require(isinstance(raw, dict), "invalid private receipt")
    req = raw.get("request")
    resp = raw.get("response")
    require(
        isinstance(req, dict)
        and set(req) == {"version", "id", "argv"}
        and type(req["version"]) is int
        and req["version"] == 1
        and is_hex64(req["id"]),
        "invalid receipt request envelope",
    )
    argv = req["argv"]
    require(isinstance(argv, list) and 1 <= len(argv) <= 128 and all(isinstance(a, str) for a in argv), "invalid receipt argv")
    command = argv[0]
    require(command in SAFE_COMMANDS, "unknown mailbox command")
    sig = hashlib.sha256(json.dumps(argv, separators=(",", ":")).encode()).hexdigest()
    require(raw.get("sha256") == sig, "receipt argv signature mismatch")
    require(isinstance(resp, dict) and resp.get("id") == req["id"] and type(resp.get("ok")) is bool, "invalid receipt response")
    if "sha256" in resp:
        require(resp["sha256"] == sig, "response signature mismatch")

    first = raw.get("first_seen")
    ready = raw.get("response_ready_at")
    queued = raw.get("queued_at", first)
    require(all(is_number(v) for v in (queued, first, ready)) and 0 <= queued <= first <= ready, "invalid receipt clocks")

    out: dict[str, object] = {
        "request_key": req["id"],
        "run": run,
        "command": command,
        "argv_sha256": sig,
        "ok": resp["ok"],
        "queued_at": queued,
        "first_seen": first,
        "response_ready_at": ready,
    }
    if command == "read" and resp["ok"] is True:
        result = resp.get("result")
        require(isinstance(result, dict), "invalid read result")
        events = result.get("events")
        require(isinstance(events, list), "invalid read events list")
        # The response resolves the saved cursor when --after is omitted.
        through = result.get("through")
        require(type(through) is int and through >= len(events), "invalid read result cursor")
        limit = _flag_int(argv, "--limit")
        out.update(
            after=through - len(events),
            limit=limit if limit is not None else 50,
            events=len(events),
            through=through,
            latest=result.get("latest"),
            has_more=result.get("has_more"),
        )
    return out


def _flag_int(argv: list[str], flag: str) -> int | None:
    value = None
    for index, arg in enumerate(argv):
        name, equals, inline_value = arg.partition("=")
        if name.startswith("--") and len(name) > 2 and flag.startswith(name):
            if equals:
                value = inline_value
            else:
                require(index + 1 < len(argv), "missing read limit")
                value = argv[index + 1]
    if value is not None:
        return int(value)
    return None


def _worker_observation_reason(obs: object, job: dict, result: dict, runtime_sha256: str) -> tuple[str | None, bool]:
    """Return (reason_or_none, is_failed_action_observation)."""
    if obs is None:
        return "missing observation", False
    if not isinstance(obs, dict) or set(obs) != OBSERVATION_FIELDS:
        return "invalid observation schema", False
    if len(json.dumps(obs, allow_nan=False).encode()) > WORKER_OBSERVATION_LIMIT:
        return "oversized observation", False
    if obs["format"] != "house-worker-record-work-v1":
        return "unknown observation format", False
    if (
        obs["job"] != job["id"]
        or type(obs["pid"]) is not int
        or obs["pid"] <= 0
        or type(job.get("pgid")) is not int
        or obs["pid"] != job.get("pgid")
        or not is_number(obs["started_at"])
        or obs["started_at"] < 0
        or not is_number(job.get("started_at"))
        or obs["started_at"] != job["started_at"]
    ):
        return "stale or mismatched worker attempt", False
    if (
        obs["runtime_sha256"] != runtime_sha256
        or obs["runtime_sha256"] != job.get("runtime_sha256")
        or obs["runtime_verified"] is not True
    ):
        return "unverified or mismatched worker runtime", False
    counts = obs["record_work"]
    if counts is None:
        return "unavailable counters", False
    try:
        validate_counters(counts)
    except ValueError:
        return "invalid counters", False
    if obs["action_ok"] is False and result.get("ok") is False:
        return "failed or refused worker action", True
    if obs["action_ok"] is not True or result.get("ok") is not True:
        return "unsuccessful worker observation", False
    return None, False


def analyze_workers(
    workers: object,
    *,
    run: str,
    runtime_sha256: str,
    ticks: list[dict],
) -> tuple[list[dict], list[str]]:
    require(isinstance(workers, list) and len(workers) <= 64, "workers must be a bounded list")
    rows: list[dict] = []
    gaps: list[str] = []
    seen_requests: set[str] = set()
    seen_processes: set[tuple[int, float]] = set()

    if not workers:
        gaps.append("missing worker coverage: no verified worker counter observations supplied")
        return rows, gaps

    for item in workers:
        require(
            isinstance(item, dict)
            and set(item) == {"request", "response", "job", "result", "observation"},
            "invalid worker attempt envelope",
        )
        req, resp, job, result, obs = (item[k] for k in ("request", "response", "job", "result", "observation"))
        require(
            isinstance(req, dict)
            and set(req) == {"version", "id", "argv"}
            and type(req["version"]) is int
            and req["version"] == 1
            and is_hex64(req["id"]),
            "invalid worker request",
        )
        req_key, argv = req["id"], req["argv"]
        require(req_key not in seen_requests, "duplicate worker request")
        seen_requests.add(req_key)
        require(
            isinstance(argv, list)
            and 1 <= len(argv) <= 128
            and all(isinstance(a, str) and len(a) <= 100_000 for a in argv)
            and argv[0] in ACTIONS,
            "not a bounded worker action",
        )
        command = argv[0]
        fingerprint = hashlib.sha256(json.dumps(argv, separators=(",", ":")).encode()).hexdigest()
        requestid = f"mailbox-{run}-{req_key}"
        job_id = hashlib.sha256(requestid.encode()).hexdigest()
        require(
            isinstance(job, dict)
            and job.get("id") == job_id
            and job.get("run") == run
            and job.get("requestid") == requestid
            and job.get("argv") == argv,
            "worker job does not match request",
        )
        require(
            is_hex64(job.get("runtime_sha256")) and job["runtime_sha256"] == runtime_sha256,
            "worker job runtime differs from installation",
        )

        started_at = job.get("started_at")
        finished_at = job.get("finished_at")
        overlapping_ticks: list[int] = []
        if is_number(started_at) and started_at >= 0:
            end_at = finished_at if is_number(finished_at) and finished_at >= started_at else started_at
            overlapping_ticks = [
                t["tick"] for t in ticks if not (end_at < t["wall_start"] or started_at > t["wall_end"])
            ]

        row: dict[str, object] = {
            "request_key": req_key,
            "job": job_id,
            "command": command,
            "argv_sha256": fingerprint,
            "status": "unavailable",
            "overlapping_ticks": overlapping_ticks,
            "finished_at_in_sidecar": False,
        }
        if is_number(started_at) and started_at >= 0:
            row["started_at"] = started_at
        if is_number(finished_at) and finished_at >= 0:
            row["finished_at"] = finished_at

        if job.get("status") != "done":
            require(job.get("status") in {"queued", "running"}, "invalid worker job status")
            row["reason"] = "worker not complete"
            gaps.append(f"worker coverage incomplete for job {job_id[:12]}: worker not complete")
        elif not isinstance(result, dict) or type(result.get("ok")) is not bool:
            row["reason"] = "missing or malformed worker result"
            gaps.append(f"worker coverage incomplete for job {job_id[:12]}: missing or malformed worker result")
        elif job.get("duplicate_of") is not None or (
            isinstance(result.get("result"), dict) and result["result"].get("status") == "in-progress"
        ):
            row["reason"] = "duplicate response did not execute a worker"
            gaps.append(f"worker coverage incomplete for job {job_id[:12]}: duplicate response")
        else:
            reason, is_failed_action = _worker_observation_reason(obs, job, result, runtime_sha256)
            if is_failed_action:
                proc_id = (obs["pid"], obs["started_at"])
                require(proc_id not in seen_processes, "worker attempt counted twice")
                seen_processes.add(proc_id)
                row.update(
                    status="observed_failed_action",
                    reason=reason,
                    pid=obs["pid"],
                    started_at=obs["started_at"],
                    record_work=validate_counters(obs["record_work"]),
                )
                gaps.append(f"worker action failed or refused for job {job_id[:12]} (excluded from official worker_work)")
            elif reason is not None:
                row["reason"] = reason
                gaps.append(f"worker coverage incomplete for job {job_id[:12]}: {reason}")
            else:
                require(set(result) == {"ok", "result"}, "invalid successful worker result")
                require(
                    isinstance(resp, dict)
                    and set(resp) == {"id", "sha256", "ok", "result"}
                    and resp["id"] == req_key
                    and resp["sha256"] == fingerprint
                    and resp["ok"] is True
                    and canonical_digest(resp["result"]) == canonical_digest(result["result"]),
                    "worker receipt does not match result",
                )
                proc_id = (obs["pid"], obs["started_at"])
                require(proc_id not in seen_processes, "worker attempt counted twice")
                seen_processes.add(proc_id)
                row.update(
                    status="observed",
                    pid=obs["pid"],
                    started_at=obs["started_at"],
                    record_work=validate_counters(obs["record_work"]),
                )
        rows.append(row)

    return rows, gaps


def _normalize_bundle(data: object) -> dict:
    """Accept native capture bundles or retained installed counter trial JSON."""
    require(isinstance(data, dict), "capture bundle must be a JSON object")
    if "projection" in data and isinstance(data["projection"], dict):
        proj = data["projection"]
        return {
            "version": proj.get("version"),
            "installation": data.get("installation"),
            "run": proj.get("run"),
            "after": proj.get("after"),
            "batches": proj.get("batches"),
            "receipts": proj.get("receipts"),
            "workers": data.get("workers", []),
        }
    return data


def analyze_bundle(data: object) -> dict:
    """Join tick traces, queued requests, and worker deltas into compact redacted evidence."""
    try:
        encoded = json.dumps(data, allow_nan=False).encode()
        require(len(encoded) <= LIMIT, "capture bundle exceeds size limit")
    except (TypeError, OverflowError, RecursionError):
        raise ValueError("invalid JSON bundle") from None

    bundle = _normalize_bundle(data)
    require(type(bundle.get("version")) is int and bundle["version"] == 1, "invalid bundle version")
    installation = validate_installation(bundle.get("installation"))
    run = bundle.get("run")
    after = bundle.get("after")
    require(is_run(run), "invalid run identity")
    require(type(after) is int and after >= 0, "invalid after cursor")

    ordered_batches, tick_summaries, intervals, services, failures, leaf_work_spans, missing_ticks = validate_batches(
        bundle.get("batches")
    )

    receipts = bundle.get("receipts")
    require(isinstance(receipts, list) and 1 <= len(receipts) <= 64, "require one to sixty-four receipts")

    coverage_gaps: list[str] = []
    if missing_ticks:
        coverage_gaps.append(f"missing tick numbers between captured batches: {missing_ticks}")
    if failures:
        coverage_gaps.append(f"failed coordinator spans observed: {len(failures)}")

    requests_out: list[dict] = []
    groups: dict[str, dict] = {}
    seen_keys: set[str] = set()
    command_counts: dict[str, int] = {}
    read_limits: set[int] = set()
    read_workload: list[tuple[float, dict]] = []
    action_request_keys: set[str] = set()

    for receipt in receipts:
        require(isinstance(receipt, dict), "invalid receipt")
        key = receipt.get("request_key")
        require(is_hex64(key) and key not in seen_keys, "duplicate or invalid request_key")
        seen_keys.add(key)

        rec_run = receipt.get("run", run)
        require(is_run(rec_run) and rec_run == run, "receipt run mismatch")

        command = receipt.get("command")
        require(isinstance(command, str) and command in SAFE_COMMANDS, "invalid or unsafe receipt command")
        command_counts[command] = command_counts.get(command, 0) + 1
        if command in ACTIONS:
            action_request_keys.add(key)

        ok = receipt.get("ok")
        require(type(ok) is bool, "invalid receipt ok flag")

        q, first, ready = (receipt.get(k) for k in ("queued_at", "first_seen", "response_ready_at"))
        require(all(is_number(v) for v in (q, first, ready)) and 0 <= q <= first <= ready, "invalid receipt clocks")
        wall = receipt.get("wall_seconds")
        if wall is not None:
            require(is_number(wall) and wall > 0 and (ready - q) <= wall + TOLERANCE, "invalid wall_seconds")

        unchanged_read = None
        if command == "read":
            read = {"ok": ok}
            if ok:
                require(
                    all(type(receipt.get(field)) is int for field in READ_PAGE_NUMBERS)
                    and type(receipt.get("has_more")) is bool,
                    "invalid read receipt metadata",
                )
                read.update({field: receipt[field] for field in (*READ_PAGE_NUMBERS, "has_more")})
                read_limits.add(read["limit"])
                unchanged_read = (
                    read["after"] == after
                    and read["events"] == 0
                    and read["through"] == after
                    and read["latest"] == after
                    and read["has_more"] is False
                )
            read_workload.append((q, read))

        matches = [
            (pid, tick, span, is_failed)
            for pid, tick, span, is_failed in services
            if span.get("run") == run and span["wall_start"] <= first <= ready <= span["wall_end"]
        ]

        queued_tick = next(
            (t["tick"] for t in tick_summaries if t["wall_start"] <= q <= t["wall_end"]),
            None,
        )
        ticks_crossed = sum(1 for t in tick_summaries if q < t["wall_start"] <= first)
        q_occ = partition_interval(q, first, intervals)
        s_occ = partition_interval(first, ready, intervals)

        row: dict[str, object] = {
            "request_key": key,
            "command": command,
            "ok": ok,
            "queued_at": q,
            "first_seen": first,
            "response_ready_at": ready,
            "queue_seconds": first - q,
            "service_seconds": ready - first,
            "receipt_seconds": ready - q,
            "wall_seconds": wall,
            "queued_during_tick": queued_tick,
            "served_in_tick": None,
            "ticks_crossed": ticks_crossed,
            "queue_occupancy": q_occ,
            "service_occupancy": s_occ,
            "containing_span": None,
            "counter_status": "unavailable",
            "served_before_next_work_phase": None,
        }
        if command == "read":
            row["unchanged_read"] = unchanged_read
        if command in ACTIONS:
            row["expected_job_id"] = hashlib.sha256(f"mailbox-{run}-{key}".encode()).hexdigest()

        if len(matches) == 1:
            pid, tick, span, is_failed = matches[0]
            group_key = f"{pid}:{tick}:{span['id']}"
            group = groups.setdefault(
                group_key,
                {
                    "pid": pid,
                    "tick": tick,
                    "span": span["id"],
                    "record_work": validate_counters(span["record_work"]),
                    "failed": is_failed,
                    "request_keys": [],
                    "read_request_keys": [],
                },
            )
            group["request_keys"].append(key)
            if command == "read":
                group["read_request_keys"].append(key)
            row["served_in_tick"] = tick
            row["containing_span"] = group_key
        else:
            coverage_gaps.append(f"request {key[:12]} has no unique containing mailbox.service span")

        row["served_before_next_work_phase"] = _served_before_next_work_phase(
            q, first, leaf_work_spans, row["served_in_tick"]
        )
        if not q_occ["coverage_complete"]:
            coverage_gaps.append(f"request {key[:12]} has uncovered or failed queue wait")
        if not s_occ["coverage_complete"]:
            coverage_gaps.append(f"request {key[:12]} has uncovered or failed service interval")

        requests_out.append(row)

    # Evaluate service span attribution and unaccounted reads.
    matched_span_ids = set()
    for name, group in groups.items():
        c = group["record_work"]
        n_reads = len(group["read_request_keys"])
        n_all = len(group["request_keys"])
        if n_reads > 0:
            require(c["read_calls"] >= n_reads, "fewer coordinator reads than matched read replies")
        valid = (not group["failed"]) and c["ref_checks"] >= 1
        if valid and n_all == 1 and (n_reads == 0 or c["read_calls"] == 1):
            group["attribution"] = "exclusive"
        elif valid:
            group["attribution"] = "shared"
        else:
            group["attribution"] = "unavailable"
        group["zero_apply_bound"] = (
            c["replay_apply_attempts"] == 0 and c["append_apply_attempts"] == 0
        ) if valid else None
        matched_span_ids.add((group["pid"], group["tick"], group["span"]))
        for row in requests_out:
            if row["containing_span"] == name:
                row["counter_status"] = group["attribution"]

    unaccounted_service_spans = [
        f"{pid}:{tick}:{span['id']}"
        for pid, tick, span, _ in services
        if span.get("run") == run
        and span["record_work"]["read_calls"] > 0
        and (pid, tick, span["id"]) not in matched_span_ids
    ]
    if unaccounted_service_spans:
        coverage_gaps.append(f"unaccounted own-room service reads in spans: {unaccounted_service_spans}")

    # Annotate pending supplied requests at each captured tick boundary.
    pending_at_tick_offsets: list[int] = []
    for t in tick_summaries:
        pending_keys = [
            r["request_key"]
            for r in requests_out
            if r["queued_at"] <= t["wall_start"] < r["first_seen"]
        ]
        t["pending_supplied_requests_at_start"] = len(pending_keys)
        t["pending_supplied_request_keys"] = pending_keys
        pending_at_tick_offsets.append(len(pending_keys))

    # Window coverage across all supplied requests.
    window_start = min(r["queued_at"] for r in requests_out)
    window_end = max(r["response_ready_at"] for r in requests_out)
    window_occ = partition_interval(window_start, window_end, intervals)
    if not window_occ["coverage_complete"]:
        coverage_gaps.append("request window has uncovered or failed coordinator intervals")

    # Worker analysis and cross-check with queued action receipts.
    worker_rows, worker_gaps = analyze_workers(
        bundle.get("workers", []),
        run=run,
        runtime_sha256=installation["runtime_sha256"],
        ticks=tick_summaries,
    )
    coverage_gaps.extend(worker_gaps)

    worker_req_keys = {w["request_key"] for w in worker_rows}
    missing_action_workers = sorted(action_request_keys - worker_req_keys)
    for missing_key in missing_action_workers:
        coverage_gaps.append(f"missing worker observation for queued action request {missing_key[:12]}")

    worker_command_counts: dict[str, int] = {}
    for w in worker_rows:
        cmd = w["command"]
        worker_command_counts[cmd] = worker_command_counts.get(cmd, 0) + 1

    observed_workers = [w for w in worker_rows if w["status"] == "observed"]
    worker_coverage_complete = (
        len(worker_rows) > 0
        and len(observed_workers) == len(worker_rows)
        and not missing_action_workers
    )

    tick_coverage_complete = (
        not missing_ticks
        and not failures
        and not unaccounted_service_spans
        and window_occ["coverage_complete"]
        and all(r["served_in_tick"] is not None and r["counter_status"] != "unavailable" for r in requests_out)
    )

    coverage_pass = tick_coverage_complete and worker_coverage_complete and not coverage_gaps

    unchanged_read_rows = [r for r in requests_out if r.get("unchanged_read") is True]
    if unchanged_read_rows and all(r["counter_status"] != "unavailable" for r in unchanged_read_rows):
        unchanged_spans = {r["containing_span"] for r in unchanged_read_rows}
        coord_zero_apply: bool | None = all(
            groups[s]["zero_apply_bound"] is True for s in unchanged_spans if s is not None
        )
    else:
        coord_zero_apply = None

    all_workers_zero_apply: bool | None = (
        all(
            w["record_work"]["replay_apply_attempts"] == 0 and w["record_work"]["append_apply_attempts"] == 0
            for w in observed_workers
        )
        if worker_coverage_complete
        else None
    )

    wall_samples = [r["wall_seconds"] for r in requests_out if r["wall_seconds"] is not None]
    workload_signature = {
        "after": after,
        "request_count": len(requests_out),
        "command_counts": dict(sorted(command_counts.items())),
        "read_limits": sorted(read_limits),
        "reads": [read for _, read in sorted(read_workload, key=lambda entry: entry[0])],
        "worker_count": len(worker_rows),
        "worker_command_counts": dict(sorted(worker_command_counts.items())),
        "pending_at_tick_offsets": pending_at_tick_offsets,
    }

    served_before_next_count = sum(1 for r in requests_out if r["served_before_next_work_phase"] is True)
    missed_next_work_count = sum(1 for r in requests_out if r["served_before_next_work_phase"] is False)
    worker_tick_overlap_count = sum(1 for w in observed_workers if w["overlapping_ticks"])

    return {
        "version": 1,
        "kind": "redacted coordinator tick and worker counter capture",
        "installation": installation,
        "run": run,
        "after": after,
        "coverage_pass": coverage_pass,
        "tick_coverage_complete": tick_coverage_complete,
        "worker_coverage_complete": worker_coverage_complete,
        "coverage_gaps": sorted(set(coverage_gaps)),
        "missing_tick_numbers": missing_ticks,
        "failed_spans": failures,
        "unaccounted_service_spans": unaccounted_service_spans,
        "cadence": {
            "ticks_observed": len(tick_summaries),
            "served_before_next_work_phase_count": served_before_next_count,
            "missed_next_work_phase_count": missed_next_work_count,
            "worker_tick_overlap_count": worker_tick_overlap_count,
            "max_ticks_crossed": max(r["ticks_crossed"] for r in requests_out),
            "deadline_delay_source_absent": True,
        },
        "ticks": tick_summaries,
        "requests": requests_out,
        "window_occupancy": window_occ,
        "process_deltas": {
            "coordinator": {
                "pid": ordered_batches[0]["pid"],
                "ticks": [
                    {"tick": t["tick"], "record_work": t["record_work"]}
                    for t in tick_summaries
                ],
                "service_spans": [
                    {
                        "span_key": name,
                        "pid": g["pid"],
                        "tick": g["tick"],
                        "span": g["span"],
                        "attribution": g["attribution"],
                        "zero_apply_bound": g["zero_apply_bound"],
                        "request_keys": g["request_keys"],
                        "record_work": g["record_work"],
                    }
                    for name, g in sorted(groups.items())
                ],
                "unchanged_read_spans_zero_apply": coord_zero_apply,
            },
            "workers": worker_rows,
            "all_observed_workers_zero_apply": all_workers_zero_apply,
            "do_not_sum_note": (
                "Coordinator tick spans, nested service spans, and worker processes represent "
                "distinct or inclusive Record lifetimes and must never be summed."
            ),
        },
        "medians": {
            "queue_seconds": statistics.median(r["queue_seconds"] for r in requests_out),
            "service_seconds": statistics.median(r["service_seconds"] for r in requests_out),
            "receipt_seconds": statistics.median(r["receipt_seconds"] for r in requests_out),
            "wall_seconds": statistics.median(wall_samples) if len(wall_samples) == len(requests_out) else None,
        },
        "workload_signature": workload_signature,
        "source_gaps": list(SOURCE_GAPS),
        "whole_system_zero_replay": None,
        "live_acceptance": False,
        "milestone_acceptance": False,
        "limits": (
            "Read-only redacted join of supplied service-trace, receipt, and worker files. "
            "Validates consistency and coverage only; installation identity and private capture "
            "provenance require independent canonical verification. Absent source fields remain "
            "explicit gaps rather than inferred values."
        ),
    }


def compare_captures(baseline: dict, current: dict) -> dict:
    """Compare two analyzed captures using matched-workload checks; fail closed on gaps."""
    require(isinstance(baseline, dict) and isinstance(current, dict), "invalid capture reports")
    reasons: list[str] = []

    if baseline.get("coverage_pass") is not True:
        reasons.append("baseline failed coverage gate")
    if current.get("coverage_pass") is not True:
        reasons.append("current failed coverage gate")

    b_inst = baseline.get("installation", {})
    c_inst = current.get("installation", {})
    b_head, c_head = b_inst.get("journal_head"), c_inst.get("journal_head")
    b_ev, c_ev = b_inst.get("events_sha256"), c_inst.get("events_sha256")
    if b_head is None or c_head is None:
        reasons.append("journal_head absent in installed capture")
    elif b_head != c_head:
        reasons.append("journal_head differs")
    if b_ev is None or c_ev is None:
        reasons.append("events_sha256 absent in installed capture")
    elif b_ev != c_ev:
        reasons.append("events_sha256 differs")

    b_sig = baseline.get("workload_signature", {})
    c_sig = current.get("workload_signature", {})
    matched_workload = True
    for field in ("after", "request_count", "command_counts", "read_limits", "reads",
                  "worker_count", "worker_command_counts", "pending_at_tick_offsets"):
        if b_sig.get(field) != c_sig.get(field):
            matched_workload = False
            reasons.append(f"workload_signature.{field} differs")

    for label, signature in (("baseline", b_sig), ("current", c_sig)):
        reads = signature.get("reads")
        if not isinstance(reads, list) or len(reads) != signature.get("command_counts", {}).get("read", 0):
            matched_workload = False
            reasons.append(f"{label} missing per-read workload")
        elif any(read.get("ok") is not True for read in reads):
            matched_workload = False
            reasons.append(f"{label} contains a failed read")

    comparable = matched_workload and not reasons

    def safe_ratio(base_val: object, curr_val: object) -> float | None:
        if not comparable or not is_number(base_val) or not is_number(curr_val) or curr_val <= 0:
            return None
        ratio = base_val / curr_val
        return ratio if is_number(ratio) else None

    b_med = baseline.get("medians", {})
    c_med = current.get("medians", {})
    c_cad = current.get("cadence", {})
    current_overlap_observed = bool(
        c_cad.get("served_before_next_work_phase_count", 0) > 0
        or c_cad.get("worker_tick_overlap_count", 0) > 0
    )
    return {
        "version": 1,
        "comparable": comparable,
        "matched_workload": matched_workload,
        "reasons": reasons,
        "baseline_runtime_sha256": b_inst.get("runtime_sha256"),
        "current_runtime_sha256": c_inst.get("runtime_sha256"),
        "current_overlap_observed": current_overlap_observed,
        "descriptive_medians": {
            "baseline": b_med,
            "current": c_med,
        },
        "wall_median_ratio": safe_ratio(b_med.get("wall_seconds"), c_med.get("wall_seconds")),
        "queue_median_ratio": safe_ratio(b_med.get("queue_seconds"), c_med.get("queue_seconds")),
        "service_median_ratio": safe_ratio(b_med.get("service_seconds"), c_med.get("service_seconds")),
        "live_acceptance": False,
        "milestone_acceptance": False,
        "limits": (
            "Matched pending workload at tick boundaries requires identical verified journal history "
            "and complete tick/worker coverage. Baseline need not overlap execution; current overlap "
            "is measured separately. Ratios are withheld whenever any gate or source field is absent."
        ),
    }


def load_private_capture(
    private_dir: Path,
    *,
    run: str,
    runtime_sha256: str,
    after: int,
    installation: dict,
) -> dict:
    """Read coordinator traces, room receipts, and worker sidecars read-only with redaction."""
    require(is_run(run), "invalid run identity")
    require(is_hex64(runtime_sha256), "invalid runtime_sha256")
    require(type(after) is int and after >= 0, "invalid after cursor")
    require(private_dir.is_dir() and not private_dir.is_symlink(), "private directory must be a real directory")

    batches = []
    for entry in sorted(private_dir.iterdir(), key=lambda p: p.name):
        if PHASE_FILE_RE.fullmatch(entry.name):
            parsed, _ = read_regular_json(entry, LIMIT)
            batches.append(parsed)

    receipts = []
    raw_receipts_by_key: dict[str, dict] = {}
    mailbox_dir = private_dir / run / "mailbox"
    if mailbox_dir.exists():
        require(mailbox_dir.is_dir() and not mailbox_dir.is_symlink(), "mailbox directory must not be a symlink")
        for entry in sorted(mailbox_dir.iterdir(), key=lambda p: p.name):
            if entry.name.endswith(".json") and HEX64.fullmatch(entry.name[:-5]):
                raw_rec, _ = read_regular_json(entry, LIMIT)
                sanitized = sanitize_raw_receipt(raw_rec, run=run)
                receipts.append(sanitized)
                raw_receipts_by_key[sanitized["request_key"]] = raw_rec

    workers = []
    jobs_dir = private_dir / "jobs"
    if jobs_dir.exists():
        require(jobs_dir.is_dir() and not jobs_dir.is_symlink(), "jobs directory must not be a symlink")
        for entry in sorted(jobs_dir.iterdir(), key=lambda p: p.name):
            if not HEX64.fullmatch(entry.name):
                continue
            require(not entry.is_symlink() and entry.is_dir(), "job entry must be a real directory")
            job_path = entry / "job.json"
            if not job_path.exists():
                continue
            job_obj, _ = read_regular_json(job_path, LIMIT)
            if not isinstance(job_obj, dict) or job_obj.get("run") != run:
                continue
            result_path = entry / "result.json"
            obs_path = entry / "record-work.json"
            result_obj = read_regular_json(result_path, LIMIT)[0] if result_path.exists() else None
            obs_obj = read_regular_json(obs_path, WORKER_OBSERVATION_LIMIT)[0] if obs_path.exists() else None
            req_id = job_obj.get("requestid", "")
            prefix = f"mailbox-{run}-"
            req_key = req_id[len(prefix) :] if isinstance(req_id, str) and req_id.startswith(prefix) else ""
            argv = job_obj.get("argv", [])
            sig = hashlib.sha256(json.dumps(argv, separators=(",", ":")).encode()).hexdigest() if isinstance(argv, list) else ""
            if req_key in raw_receipts_by_key:
                resp_obj = raw_receipts_by_key[req_key].get("response")
            elif isinstance(result_obj, dict) and result_obj.get("ok") is True and "result" in result_obj:
                resp_obj = {"id": req_key, "sha256": sig, "ok": True, "result": result_obj["result"]}
            elif isinstance(result_obj, dict) and result_obj.get("ok") is False:
                resp_obj = {"id": req_key, "sha256": sig, "ok": False, "error": "redacted"}
            else:
                resp_obj = None
            workers.append(
                {
                    "request": {"version": 1, "id": req_key, "argv": argv},
                    "response": resp_obj,
                    "job": job_obj,
                    "result": result_obj,
                    "observation": obs_obj,
                }
            )

    return {
        "version": 1,
        "installation": installation,
        "run": run,
        "after": after,
        "batches": batches,
        "receipts": receipts,
        "workers": workers,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--bundle", type=Path, help="sanitized JSON capture bundle or retained trial")
    source.add_argument("--private-dir", type=Path, help="read-only coordinator private directory")
    parser.add_argument("--run", help="32-hex run identity (required with --private-dir)")
    parser.add_argument("--runtime-sha256", help="64-hex pinned runtime digest (required with --private-dir)")
    parser.add_argument("--after", type=int, help="expected read cursor (required with --private-dir)")
    parser.add_argument("--installation", type=Path, help="installation metadata JSON (required with --private-dir)")
    parser.add_argument("--baseline", type=Path, help="optional baseline capture bundle for matched-workload comparison")
    parser.add_argument("--output", type=Path, required=True, help="new output JSON path; existing files refused")
    args = parser.parse_args(argv)
    try:
        if args.output.exists() or args.output.is_symlink() or not args.output.parent.is_dir():
            raise ValueError("output must be a new file inside an existing directory")
        input_sha256 = None
        if args.bundle is not None:
            bundle, input_sha256 = read_regular_json(args.bundle, LIMIT)
        else:
            require(
                args.run is not None
                and args.runtime_sha256 is not None
                and args.after is not None
                and args.installation is not None,
                "private directory mode requires --run, --runtime-sha256, --after, and --installation",
            )
            inst_obj, _ = read_regular_json(args.installation, LIMIT)
            bundle = load_private_capture(
                args.private_dir,
                run=args.run,
                runtime_sha256=args.runtime_sha256,
                after=args.after,
                installation=inst_obj,
            )

        report = analyze_bundle(bundle)
        if input_sha256 is not None:
            report["input_sha256"] = input_sha256

        if args.baseline is not None:
            base_bundle, base_sha = read_regular_json(args.baseline, LIMIT)
            base_report = analyze_bundle(base_bundle)
            comparison = compare_captures(base_report, report)
            comparison["baseline_input_sha256"] = base_sha
            report["comparison"] = comparison

        with args.output.open("x") as stream:
            json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")

        summary = {
            "coverage_pass": report["coverage_pass"],
            "tick_coverage_complete": report["tick_coverage_complete"],
            "worker_coverage_complete": report["worker_coverage_complete"],
            "ticks": len(report["ticks"]),
            "requests": len(report["requests"]),
            "workers": len(report["process_deltas"]["workers"]),
            "coverage_gaps": len(report["coverage_gaps"]),
            "live_acceptance": report["live_acceptance"],
            "milestone_acceptance": report["milestone_acceptance"],
        }
        if "comparison" in report:
            summary["comparable"] = report["comparison"]["comparable"]
            summary["matched_workload"] = report["comparison"]["matched_workload"]
        print(json.dumps(summary))

        if not report["coverage_pass"]:
            return 1
        if "comparison" in report and not report["comparison"]["comparable"]:
            return 1
        return 0
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        # Never echo untrusted payloads, file paths, or decoder excerpts.
        parser.exit(2, "coordinator capture: invalid input or unavailable new output; no acceptance claimed\n")


if __name__ == "__main__":
    raise SystemExit(main())
