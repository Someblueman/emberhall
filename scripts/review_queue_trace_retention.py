"""Retain verified review traces on the coordinator host before rotation."""

from contextlib import contextmanager
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile
import time

from house.service_trace import SLOTS
from scripts.mailbox_attributable_comparison import validate_batches
from scripts.mailbox_installed_capture import (
    Capture, DIR_FLAGS, Process, ReviewAdmission, ReviewPhases,
    _review_admissions, _review_phases, read_slot,
)
from scripts.warm_mailbox_coordinator_capture import is_number, read_regular_json, require

FORMAT = "house-retained-review-trace-v1"
MAX_CHUNK_BYTES = 1_048_576
MAX_CHUNKS = 256


@dataclass(frozen=True)
class RetainedChunk:
    path: Path
    sha256: str


@dataclass(frozen=True)
class ReviewTrace(Capture):
    """The phase and admission portion of an installed capture."""

    workload: None
    receipts: None


def _interval(first, last):
    require(type(first) is int and type(last) is int and 0 < first <= last,
            "expected inclusive positive tick bounds")


def _observe_archive(observe_process, archive):
    process = observe_process()
    require(isinstance(process, Process) and type(process.pid) is int and process.pid > 0
            and is_number(process.started_at) and process.started_at > 0
            and isinstance(archive, str) and re.fullmatch(r"[0-9a-f]{64}", archive)
            and process.runtime_sha256 == archive, "running archive identity mismatch")
    return process


@contextmanager
def _trace_directory(process):
    directory = os.open(process.private, DIR_FLAGS)
    try:
        info = os.fstat(directory)
        require(info.st_uid == os.geteuid() and not info.st_mode & 0o077,
                "trace directory is not private")
        yield directory
    finally:
        os.close(directory)


def _capture_trace(observe_process, archive, first, last):
    require(last - first < SLOTS, "requested ticks exceed ring capacity")
    process = _observe_archive(observe_process, archive)
    ticks = range(first, last + 1)
    with _trace_directory(process) as directory:
        raw = tuple(read_slot(directory, tick) for tick in ticks)
        require(raw == tuple(read_slot(directory, tick) for tick in ticks),
                "trace changed during capture")
    require(observe_process() == process, "running coordinator changed during capture")

    batches = [json.loads(data) for data in raw]
    ordered, _, _, failures = validate_batches(batches)
    require([batch["tick"] for batch in ordered] == list(ticks) and not failures,
            "trace contains missing, failed or out-of-order ticks")
    for batch in ordered:
        require(batch["pid"] == process.pid and batch["wall_start"] >= process.started_at,
                "trace belongs to another process")
        require(batch.get("runtime_sha256") == archive
                and batch.get("runtime_binding") == "executing-archive",
                "review trace is not bound to the executing archive")
    return ReviewTrace(
        process, tuple(batch["spans"][0]["elapsed"] for batch in ordered),
        tuple(batch["spans"][0]["record_work"]["replay_apply_attempts"] for batch in ordered),
        None, archive, "executing-archive", True, None,
        _review_phases(ordered), _review_admissions(ordered),
    )


def _verify(sample, archive, first, last):
    require(sample.runtime_embedded is True and sample.runtime_binding == "executing-archive"
            and sample.runtime_sha256 == sample.process.runtime_sha256 == archive,
            "review trace is not bound to the executing archive")
    require(sample.review_phases is not None
            and tuple(phase.tick for phase in sample.review_phases) == tuple(range(first, last + 1))
            and len(sample.elapsed) == len(sample.replay_attempts) == last - first + 1,
            "retained review phases do not cover the requested ticks")


def _publish(destination, name, data):
    info = destination.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and not info.st_mode & 0o077, "retention directory is not private")
    path = destination / name
    digest = hashlib.sha256(data).hexdigest()
    # Publish all bytes atomically and preserve any earlier observation.
    with NamedTemporaryFile(dir=destination) as pending:
        pending.write(data)
        pending.flush()
        os.fsync(pending.fileno())
        try:
            os.link(pending.name, path)
        except FileExistsError:
            _, prior = read_regular_json(path, MAX_CHUNK_BYTES)
            require(prior == digest, "retention path already holds different evidence")
    return RetainedChunk(path, digest)


def retain_chunk(destination, observe_process, archive, first_tick, last_tick):
    """Capture up to a ring of completed ticks and keep the result off-ring.

    The host supplies the same live process observer and independently pinned
    archive used by the installed capture. Record the returned hash alongside
    the selected tick interval. Retain several adjacent chunks during the run.
    """
    _interval(first_tick, last_tick)
    sample = _capture_trace(observe_process, archive, first_tick, last_tick)
    _verify(sample, archive, first_tick, last_tick)
    retained = asdict(sample)
    del retained["process"]["private"]
    body = {"format": FORMAT, "capture": retained}
    data = json.dumps(body, separators=(",", ":"), allow_nan=False).encode()
    require(len(data) <= MAX_CHUNK_BYTES, "retained trace chunk exceeds its byte limit")
    return _publish(Path(destination), f"review-ticks-{first_tick}-{last_tick}.json", data)


def _slot_tick(directory, tick, process):
    try:
        row = json.loads(read_slot(directory, tick))
    except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError):
        # The coordinator may still be writing this slot.
        return 0
    if (isinstance(row, dict) and row.get("pid") == process.pid
            and is_number(row.get("wall_start")) and row["wall_start"] >= process.started_at
            and type(row.get("tick")) is int):
        return row["tick"]
    return 0


def collect_chunks(destination, observe_process, archive, first_tick, last_tick, *,
                   timeout, poll_seconds=1, clock=time.monotonic, sleep=time.sleep):
    """Follow one live coordinator and yield each saved chunk in tick order.

    The host pins the executing archive and selects the tick interval. Consume
    this iterator as ticks finish. An interrupted collection leaves each chunk
    already yielded available by its original path and digest.
    """
    _interval(first_tick, last_tick)
    chunk_size = SLOTS // 2  # Leave half the ring for progress during capture.
    require(last_tick - first_tick + 1 <= chunk_size * MAX_CHUNKS,
            "requested interval exceeds the retained chunk limit")
    require(is_number(timeout) and timeout > 0 and is_number(poll_seconds) and poll_seconds > 0,
            "expected positive collection timeout and polling interval")
    process = _observe_archive(observe_process, archive)
    deadline = clock() + timeout

    def observe_pinned():
        require(observe_process() == process, "running coordinator changed during collection")
        return process

    for first in range(first_tick, last_tick + 1, chunk_size):
        last = min(last_tick, first + chunk_size - 1)
        while True:
            observe_pinned()
            require(clock() < deadline, f"timed out waiting for review ticks {first}–{last}")
            with _trace_directory(process) as directory:
                seen_last = _slot_tick(directory, last, process)
                seen_first = _slot_tick(directory, first, process) if first != last else seen_last
            require(seen_first <= first and seen_last <= last,
                    f"review trace rotated before ticks {first}–{last} could be retained")
            if seen_last == last:
                break
            sleep(max(0, min(poll_seconds, deadline - clock())))
        yield retain_chunk(destination, observe_pinned, archive, first, last)


def _load(chunk):
    body, actual_sha256 = read_regular_json(chunk.path, MAX_CHUNK_BYTES)
    require(actual_sha256 == chunk.sha256, "retained trace chunk digest mismatch")
    require(isinstance(body, dict) and body.get("format") == FORMAT,
            "invalid retained trace format")
    saved = body["capture"]
    process = Process(**saved["process"], private=None)
    admissions = saved["review_admissions"]
    return ReviewTrace(
        process, tuple(saved["elapsed"]), tuple(saved["replay_attempts"]), None,
        saved["runtime_sha256"], saved["runtime_binding"], saved["runtime_embedded"],
        None, tuple(ReviewPhases(**row) for row in saved["review_phases"]),
        None if admissions is None else tuple(ReviewAdmission(**row) for row in admissions),
    )


def load_chunks(chunks, archive, first_tick, last_tick):
    """Reopen an ordered, complete tick interval for a single observed process."""
    _interval(first_tick, last_tick)
    require(0 < len(chunks) <= MAX_CHUNKS, "too many or no retained trace chunks")
    next_tick = first_tick
    process = None
    previous_wall = None
    samples = []
    for chunk in chunks:
        sample = _load(chunk)
        phases = sample.review_phases
        require(0 < len(phases) <= SLOTS and next_tick + len(phases) - 1 <= last_tick,
                "retained trace chunk falls outside the requested ticks")
        _verify(sample, archive, next_tick, next_tick + len(phases) - 1)
        require(process is None or process == sample.process,
                "running coordinator changed across retained chunks")
        process = sample.process
        for phase in phases:
            wall = phase.source_review_wall_start
            require(is_number(wall) and wall >= process.started_at
                    and (previous_wall is None or wall > previous_wall),
                    "retained review phase clocks are out of order")
            previous_wall = wall
        samples.append(sample)
        next_tick += len(phases)
    require(next_tick == last_tick + 1, "retained review trace ends before the requested ticks")
    return tuple(samples)
