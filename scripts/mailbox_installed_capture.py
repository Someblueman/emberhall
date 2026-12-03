"""Read completed coordinator ticks from a trusted host context.

The caller must supply an observer backed by the host's running-process identity,
and an independently pinned archive digest for this arm of the trial. There is
deliberately no command accepting a directory of exported rows as live evidence.
"""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import stat

from house.service_trace import MAX_BYTES, SLOTS
from scripts.mailbox_attributable_comparison import counter, require, validate_batches


@dataclass(frozen=True)
class Process:
    pid: int
    started_at: float
    runtime_sha256: str
    private: Path


@dataclass(frozen=True)
class Workload:
    """Trusted frozen schedule and scheduled-tick pending counts, in tick order."""
    schedule_sha256: str
    pending: tuple[tuple[int, ...], ...]


@dataclass(frozen=True)
class Capture:
    process: Process
    elapsed: tuple[float, ...]
    replay_attempts: tuple[int, ...]
    workload: Workload | None


def read_slot(directory, tick):
    name = f"coordinator-phases-{(tick - 1) % SLOTS}.json"
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                and not info.st_mode & 0o077, "trace slot is not private")
        data = stream.read(MAX_BYTES + 1)
    require(len(data) <= MAX_BYTES, "trace slot exceeds its byte limit")
    return data


def capture(observe_process, expected_archive, first_tick, last_tick, *, observe_workload=None):
    """Capture a named, contiguous interval, or fail when proof is incomplete.

    The trusted host must observe the actual process and archive it is executing
    before and after reading. The active archive pointer alone cannot do this.
    """
    require(type(first_tick) is int and type(last_tick) is int
            and 0 < first_tick <= last_tick < first_tick + SLOTS,
            "requested ticks exceed ring capacity")
    before = observe_process()
    require(isinstance(before, Process) and type(before.pid) is int and before.pid > 0
            and counter.number(before.started_at) and before.started_at > 0
            and isinstance(expected_archive, str) and counter.KEY.fullmatch(expected_archive)
            and before.runtime_sha256 == expected_archive, "running archive identity mismatch")
    ticks = range(first_tick, last_tick + 1)
    directory = os.open(before.private, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        require(info.st_uid == os.geteuid() and not info.st_mode & 0o077,
                "trace directory is not private")
        raw = tuple(read_slot(directory, tick) for tick in ticks)
        require(raw == tuple(read_slot(directory, tick) for tick in ticks),
                "trace changed during capture")
    finally:
        os.close(directory)
    workload = None if observe_workload is None else observe_workload(before, ticks)
    require(observe_process() == before, "running coordinator changed during capture")

    rows = [json.loads(data) for data in raw]
    for tick, row in zip(ticks, rows):
        require(isinstance(row, dict) and type(row.get("tick")) is int
                and row["tick"] == tick, "requested tick missing or rotated")
        require(type(row.get("pid")) is int and row["pid"] == before.pid and counter.number(row.get("wall_start"))
                and row["wall_start"] >= before.started_at, "trace belongs to another process")
    ordered, _, _, failures = validate_batches(rows)
    require([row["tick"] for row in ordered] == list(ticks) and not failures,
            "trace contains failed or out-of-order ticks")
    if workload is not None:
        require(isinstance(workload, Workload) and isinstance(workload.schedule_sha256, str)
                and counter.KEY.fullmatch(workload.schedule_sha256)
                and type(workload.pending) is tuple and len(workload.pending) == len(ticks)
                and all(type(row) is tuple and row and len(row) == len(workload.pending[0])
                        and all(type(n) is int and n >= 0 for n in row)
                        for row in workload.pending), "incomplete scheduled workload")
    return Capture(before, tuple(row["spans"][0]["elapsed"] for row in ordered),
                   tuple(row["spans"][0]["record_work"]["replay_apply_attempts"]
                         for row in ordered), workload)


def compare(baseline, candidate):
    """Allow comparison only for an identically scheduled, matched workload."""
    require(baseline.workload is not None and baseline.workload == candidate.workload,
            "scheduled pending workloads are missing or unmatched")
    return {
        "ticks": len(baseline.elapsed),
        "baseline_tick_seconds": baseline.elapsed,
        "candidate_tick_seconds": candidate.elapsed,
        "baseline_tick_replay_attempts": baseline.replay_attempts,
        "candidate_tick_replay_attempts": candidate.replay_attempts,
    }
