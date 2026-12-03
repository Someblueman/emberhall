"""Collect scheduled workload through approved, read-only host callbacks.

Keep this observer in the same trusted host context as the capture validator.
The snapshot callback must report coherent pending counts in the frozen class
order. A directory scan after the window cannot reconstruct those counts.
"""
from dataclasses import dataclass
import hashlib
import json
import re
import time

from house.service_trace import SLOTS
from scripts.mailbox_installed_capture import Process, Workload


@dataclass(frozen=True)
class Schedule:
    classes: tuple[str, ...]
    offsets_ns: tuple[int, ...]
    window_ns: int
    plan_sha256: str

    def __post_init__(self):
        if not isinstance(self.plan_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", self.plan_sha256):
            raise ValueError("expected the digest of the frozen workload plan")
        if (type(self.classes) is not tuple or not self.classes
                or any(type(name) is not str or not name for name in self.classes)
                or len(set(self.classes)) != len(self.classes)):
            raise ValueError("expected a frozen order of distinct work classes")
        if (type(self.window_ns) is not int or self.window_ns <= 0
                or type(self.offsets_ns) is not tuple
                or not 0 < len(self.offsets_ns) <= SLOTS
                or any(type(offset) is not int or offset < 0 for offset in self.offsets_ns)
                or any(right - left < self.window_ns
                       for left, right in zip(self.offsets_ns, self.offsets_ns[1:]))):
            raise ValueError("expected bounded, ordered, nonoverlapping sample windows")

    def digest(self):
        # Relative offsets let independent arms use the same schedule.
        data = json.dumps(["mailbox-scheduled-workload-v1", self.classes,
                           self.offsets_ns, self.window_ns, self.plan_sha256], separators=(",", ":"))
        return hashlib.sha256(data.encode()).hexdigest()


@dataclass(frozen=True)
class Sample:
    tick: int
    scheduled_ns: int
    began_ns: int
    ended_ns: int
    before: Process | None
    after: Process | None
    pending: tuple[int, ...] | None
    status: str


@dataclass(frozen=True)
class Observation:
    schedule: Schedule
    process: Process
    samples: tuple[Sample, ...]

    def workload(self, process, ticks):
        """Callback for capture(..., observe_workload=observation.workload)."""
        if process != self.process or tuple(ticks) != tuple(row.tick for row in self.samples):
            raise ValueError("observation does not cover this process and tick range")
        if any(row.status != "scheduled" for row in self.samples):
            raise ValueError("scheduled workload is incomplete")
        return Workload(self.schedule.digest(), tuple(row.pending for row in self.samples))


def observe(schedule, expected_process, first_tick, origin_ns, observe_process,
            snapshot_pending, *, clock=time.monotonic_ns, sleep=time.sleep):
    """Observe a prearranged run without advancing or controlling it.

    Each half-open window starts at origin + offset. Both identity reads and
    the entire snapshot must fit inside the window. A missed window still gets
    a diagnostic row. The observer never calls its snapshot reader to backfill.
    The host binds first_tick and origin_ns to the trial before observation.
    """
    if type(first_tick) is not int or first_tick <= 0 or type(origin_ns) is not int:
        raise ValueError("expected a positive first tick and a monotonic origin")
    rows = []
    for tick, offset in enumerate(schedule.offsets_ns, first_tick):
        scheduled = origin_ns + offset
        deadline = scheduled + schedule.window_ns
        began = clock()
        while began < scheduled:
            sleep((scheduled - began) / 1_000_000_000)
            began = clock()

        if began >= deadline:
            rows.append(Sample(tick, scheduled, began, began, None, None, None, "late"))
            continue

        before = after = None
        counts = None
        try:
            before = observe_process()
            if before == expected_process:
                try:
                    counts = snapshot_pending(schedule.classes)
                finally:
                    after = observe_process()
        except (OSError, ValueError):
            pass
        ended = clock()
        if not began <= ended < deadline:
            status = "late"
        elif before != expected_process or after != expected_process:
            status = "identity unavailable or changed"
        elif (type(counts) is not tuple or len(counts) != len(schedule.classes)
              or any(type(count) is not int or count < 0 for count in counts)):
            status = "pending counts unavailable"
        else:
            status = "scheduled"
        rows.append(Sample(tick, scheduled, began, ended, before, after,
                           counts if status == "scheduled" else None, status))
    return Observation(schedule, expected_process, tuple(rows))
