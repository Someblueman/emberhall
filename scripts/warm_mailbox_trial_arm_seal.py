"""Seal one normalized disposable mailbox trial arm for a trusted host collector.

The adapter must establish provenance before calling seal_arm. This module
checks coverage and binding consistency and does not authenticate its caller.
"""

from dataclasses import dataclass
import hashlib
import json
import re

from house.service_trace import MAX_BYTES, MAX_SPANS, SLOTS
from scripts.mailbox_installed_workload_observer import Schedule
from scripts.warm_mailbox_installed_pair_report import (
    FORMAT, assess_capture, plan_fields, unique_object,
)

EXPORT_FORMAT = "house-mailbox-trace-export-v1"
SCOPE = "controlled-archived-runtime"
BINDING = "executing-archive"
NS_PER_MS = 1_000_000
MAX_REQUESTS = 128
MAX_BATCH_BYTES = 1024 * 1024
MAX_COUNT = (1 << 63) - 1


@dataclass(frozen=True)
class SealedArm:
    projection: bytes
    sha256: str


class Unavailable(ValueError):
    """A stable refusal label suitable for a fixed-channel response."""


def _require(condition, label):
    if not condition:
        raise Unavailable(label)


def _object(value, fields, label):
    _require(type(value) is dict and value.keys() == set(fields.split()), label)
    return value


def _reject_constant(value):
    raise ValueError(value)


def _parse(raw, label):
    _require(type(raw) is bytes and len(raw) <= MAX_BATCH_BYTES, label)
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                          parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        raise Unavailable(label) from None


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _digest(value, label):
    _require(type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value), label)
    return value


def _integer(value, label, minimum=0, maximum=MAX_COUNT):
    _require(type(value) is int and minimum <= value <= maximum, label)
    return value


def _alias(value, label):
    _require(type(value) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}", value), label)
    return value


def _indexed(rows, ids, fields, label):
    _require(type(rows) is list and len(rows) == len(ids), label)
    by_id = {}
    for row in rows:
        _object(row, fields, label)
        key = _alias(row["id"], label)
        _require(key in ids and key not in by_id, label)
        by_id[key] = row
    return {key: by_id[key] for key in ids}


def _plan(raw, phase):
    plan = _object(_parse(raw, "invalid-plan"),
                   "format runtime_sha256 traffic_sha256 requests ticks max_tick_lateness_ms "
                   "max_tick_duration_ms arms schedule", "invalid-plan")
    _require(phase in ("before", "after"), "invalid-plan")
    try:
        requests, ticks = plan_fields(plan)
    except (TypeError, AttributeError, ValueError, KeyError):
        raise Unavailable("invalid-plan") from None
    _require(len(requests) <= MAX_REQUESTS and len(ticks) <= SLOTS, "invalid-plan")
    for key, row in requests.items():
        _alias(key, "invalid-plan")
        _object(row, "id case input_sha256 expected_reply_sha256", "invalid-plan")
    for key, row in ticks.items():
        _alias(key, "invalid-plan")
        _object(row, "id due_ms", "invalid-plan")
        _integer(row["due_ms"], "invalid-plan", maximum=MAX_COUNT // NS_PER_MS)
    _object(plan["runtime_sha256"], "before after", "invalid-plan")
    arms = _object(plan["arms"], "before after", "invalid-plan")
    for arm in arms.values():
        _object(arm, "install_sequence archive_sha256", "invalid-plan")
        _integer(arm["install_sequence"], "invalid-plan", 1)
        _digest(arm["archive_sha256"], "invalid-plan")
    _require(arms["before"]["archive_sha256"] != arms["after"]["archive_sha256"],
             "invalid-plan")
    for bound in ("max_tick_duration_ms", "max_tick_lateness_ms"):
        _integer(plan[bound], "invalid-plan", 1, MAX_COUNT // NS_PER_MS)
    config = _object(plan["schedule"], "classes window_ns horizon_ns load_offset_ms", "invalid-plan")
    classes = config["classes"]
    _require(type(classes) is list and 0 < len(classes) <= MAX_REQUESTS, "invalid-plan")
    for name in classes:
        _alias(name, "invalid-plan")
    width = _integer(config["window_ns"], "invalid-plan", 1)
    horizon = _integer(config["horizon_ns"], "invalid-plan", 1)
    offsets = tuple(row["due_ms"] * NS_PER_MS for row in ticks.values())
    _integer(config["load_offset_ms"], "invalid-plan", 1, offsets[0] // NS_PER_MS)
    _require(offsets[-1] + width <= horizon, "invalid-plan")
    try:
        schedule = Schedule(tuple(classes), offsets, width, _hash(raw))
    except ValueError:
        raise Unavailable("invalid-plan") from None
    return plan, requests, ticks, schedule


def _identity(mark, launch):
    _object(mark, "archive_sha256 runtime_binding process clock", "process-mismatch")
    _require(mark["archive_sha256"] == launch["archive_sha256"]
             and mark["runtime_binding"] == BINDING, "archive-mismatch")
    _require(mark["process"] == launch["process"], "process-mismatch")
    _require(mark["clock"] == launch["clock"], "clock-unbound")


def _request_rows(observed, planned, launch, load_origin, end):
    observed = _indexed(observed, planned,
                        "id identity occurrence_sha256 input_sha256 reply_sha256 "
                        "enqueued_ns dispatch_ns done_ns read_calls replay_applies head_delta",
                        "request-coverage")
    result = []
    occurrences = set()
    previous_queue = launch["origin_ns"]
    previous_serial_done = previous_queue
    for key, expected in planned.items():
        row = observed[key]
        _identity(row["identity"], launch)
        occurrence = _digest(row["occurrence_sha256"], "request-coverage")
        _require(occurrence not in occurrences, "request-coverage")
        occurrences.add(occurrence)
        _require(row["input_sha256"] == expected["input_sha256"], "request-coverage")
        origin = launch["origin_ns"]
        queued = _integer(row["enqueued_ns"], "clock-unbound", origin, end - 1)
        dispatch = _integer(row["dispatch_ns"], "clock-unbound", queued, end - 1)
        done = _integer(row["done_ns"], "clock-unbound", dispatch, end - 1)
        delta = _integer(row["head_delta"], "request-coverage")
        _require(queued >= previous_queue, "request-coverage")
        previous_queue = queued
        if expected["case"] == "load":
            _require(queued >= load_origin, "request-coverage")
        else:
            _require(previous_serial_done <= queued <= done < load_origin, "request-coverage")
            previous_serial_done = done
        _require(delta == int(expected["case"] == "external-append"), "request-coverage")
        result.append({
            "id": key, "input_sha256": expected["input_sha256"],
            "reply_sha256": _digest(row["reply_sha256"], "request-coverage"),
            "read_calls": _integer(row["read_calls"], "request-coverage"),
            "replay_applies": _integer(row["replay_applies"], "request-coverage"),
            "head_delta": delta, "enqueued_ms": (queued - origin) // NS_PER_MS,
            "dispatch_ms": (dispatch - origin) // NS_PER_MS, "done_ms": (done - origin) // NS_PER_MS,
        })
    return result, observed


def _tick_rows(observed, planned, launch, schedule, end):
    observed = _indexed(observed, planned, "id before after began_ns ended_ns counts tick miss_sha256",
                        "incomplete-window")
    capture, pending, missed = [], [], []
    next_ring_tick = launch["first_tick"]
    origin = launch["origin_ns"]
    previous_end = origin
    for key, offset in zip(planned, schedule.offsets_ns):
        row = observed[key]
        _identity(row["before"], launch)
        _identity(row["after"], launch)
        due = origin + offset
        deadline = due + schedule.window_ns
        began = _integer(row["began_ns"], "incomplete-window", due, deadline - 1)
        _integer(row["ended_ns"], "incomplete-window", began, deadline - 1)
        counts = row["counts"]
        _require(type(counts) is list and len(counts) == len(schedule.classes), "incomplete-window")
        pending.append({"id": key, "counts": [_integer(n, "incomplete-window") for n in counts]})
        tick = row["tick"]
        if tick is None:
            _digest(row["miss_sha256"], "incomplete-window")
            missed.append(key)
            continue
        _require(row["miss_sha256"] is None, "incomplete-window")
        _object(tick, "identity ring_tick slot raw_sha256 stable bytes spans dropped "
                      "faulted start_ns end_ns serviced", "incomplete-window")
        _identity(tick["identity"], launch)
        _require(_integer(tick["ring_tick"], "incomplete-window", 1) == next_ring_tick
                 and _integer(tick["slot"], "incomplete-window", maximum=SLOTS - 1)
                 == (next_ring_tick - 1) % SLOTS, "incomplete-window")
        next_ring_tick += 1
        _digest(tick["raw_sha256"], "incomplete-window")
        _integer(tick["bytes"], "incomplete-window", 1, MAX_BYTES)
        _integer(tick["spans"], "incomplete-window", 1, MAX_SPANS)
        _require(tick["stable"] is True and tick["faulted"] is False
                 and _integer(tick["dropped"], "incomplete-window") == 0
                 and type(tick["serviced"]) is bool, "incomplete-window")
        start = _integer(tick["start_ns"], "incomplete-window", max(due, previous_end), deadline - 1)
        previous_end = _integer(tick["end_ns"], "incomplete-window", start, end - 1)
        capture.append({"id": key, "start_ms": (start - origin) // NS_PER_MS,
                        "end_ms": (previous_end - origin) // NS_PER_MS, "serviced": tick["serviced"]})
    _require(next_ring_tick - 1 == launch["last_tick"], "incomplete-window")
    return capture, pending, missed, observed


def _check_quantization(plan, requests, ticks, actual_requests, actual_ticks,
                        private_requests, private_samples, origin):
    # Run the report's same checks in both units. A rounded boundary must not
    # change a timing classification, especially a failed bound into a pass.
    bounds_ns = {key: plan[key] * NS_PER_MS
                 for key in ("max_tick_lateness_ms", "max_tick_duration_ms")}
    due_ns = {key: {"due_ms": row["due_ms"] * NS_PER_MS} for key, row in ticks.items()}
    request_ms = {row["id"]: row for row in actual_requests}
    tick_ms = {row["id"]: row for row in actual_ticks}
    request_ns = {
        key: dict(row, **{f"{name}_ms": private_requests[key][f"{name}_ns"] - origin
                          for name in ("enqueued", "dispatch", "done")})
        for key, row in request_ms.items()
    }
    tick_ns = {
        key: dict(row, **{f"{name}_ms": private_samples[key]["tick"][f"{name}_ns"] - origin
                          for name in ("start", "end")})
        for key, row in tick_ms.items()
    }
    _require(assess_capture(plan, requests, ticks, request_ms, tick_ms)
             == assess_capture(bounds_ns, requests, due_ns, request_ns, tick_ns),
             "timing-quantization")


def seal_arm(plan_bytes, phase, launch, batch_bytes):
    """Validate one arm and return its canonical projection and content digest.

    Launch fields are pinned independently from the observation batch. A batch
    cannot choose its own origin, ring range, archive, clock or process.
    """
    plan, requests, ticks, schedule = _plan(plan_bytes, phase)
    launch = _object(launch, "archive_sha256 install_sequence runtime_sha256 traffic_sha256 "
                     "process clock origin_ns first_tick last_tick", "invalid-launch")
    expected = plan["arms"][phase]
    _require(launch["archive_sha256"] == expected["archive_sha256"]
             and _integer(launch["install_sequence"], "archive-mismatch", 1)
             == expected["install_sequence"], "archive-mismatch")
    _require(launch["runtime_sha256"] == plan["runtime_sha256"][phase], "archive-mismatch")
    _require(launch["traffic_sha256"] == plan["traffic_sha256"], "request-coverage")
    _digest(launch["process"], "process-mismatch")
    _digest(launch["clock"], "clock-unbound")
    origin = _integer(launch["origin_ns"], "clock-unbound")
    end = _integer(origin + plan["schedule"]["horizon_ns"], "clock-unbound")
    first = _integer(launch["first_tick"], "incomplete-window", 1)
    last = _integer(launch["last_tick"], "incomplete-window", first - 1, first + SLOTS - 1)
    batch = _object(_parse(batch_bytes, "invalid-batch"), "before after origin_ns covered_through_ns "
                    "horizon_sha256 requests samples", "invalid-batch")
    _identity(batch["before"], launch)
    _identity(batch["after"], launch)
    _require(_integer(batch["origin_ns"], "clock-unbound") == origin, "clock-unbound")
    _integer(batch["covered_through_ns"], "incomplete-window", end)
    _digest(batch["horizon_sha256"], "incomplete-window")
    load_origin = origin + plan["schedule"]["load_offset_ms"] * NS_PER_MS
    actual_requests, private_requests = _request_rows(batch["requests"], requests, launch, load_origin, end)
    actual_ticks, pending, missed, private_samples = _tick_rows(
        batch["samples"], ticks, launch, schedule, end)

    _check_quantization(plan, requests, ticks, actual_requests, actual_ticks,
                        private_requests, private_samples, origin)

    # Commit to typed inputs in frozen order without copying private rows.
    witness = [
        ["launch", _hash(_canonical(launch))],
        ["horizon", _hash(_canonical({k: v for k, v in batch.items() if k not in {"requests", "samples"}}))],
        *[["request", _hash(_canonical(row))] for row in private_requests.values()],
        *[["sample", _hash(_canonical(row))] for row in private_samples.values()],
    ]
    projection = _canonical({
        "format": EXPORT_FORMAT, "scope": SCOPE, "install_sequence": expected["install_sequence"],
        "archive_sha256": expected["archive_sha256"], "runtime_binding": BINDING,
        "window": {"first_tick": first, "last_tick": last, "schedule_sha256": schedule.digest(),
                   "pending": pending, "missed_tick_ids": missed},
        "capture": {
            "format": FORMAT, "phase": phase, "plan_sha256": schedule.plan_sha256,
            "runtime_sha256": launch["runtime_sha256"], "traffic_sha256": launch["traffic_sha256"],
            "raw_trace_sha256": _hash(_canonical(witness)), "dropped_rows": 0,
            "requests": actual_requests, "ticks": actual_ticks,
        },
    })
    _require(len(projection) <= MAX_BYTES, "result-too-large")
    return SealedArm(projection, _hash(projection))
