"""Read completed coordinator ticks from a trusted host context.

The caller must supply an observer backed by the host's running-process identity,
and an independently pinned archive digest for this arm of the trial. There is
deliberately no command accepting a directory of exported rows as live evidence.

Trace batches may carry runtime provenance stamped by the coordinator at startup
(see house.service_trace.runtime_identity); the capture verifies it against the
observed archive and reports which binding produced the timings, so a source-tree
disposable coordinator is never mistaken for the executing archive.

Private mailbox receipts are joined to mailbox.service spans and exported as
bounded timing aggregates. Receipts outside the captured tick window are only
counted. Review admission observations retain the run and journal sequence for
the trusted host's journal join.
"""
from dataclasses import dataclass
import hashlib
import json
import os
import re
import statistics
import stat

from house.service_trace import MAX_BYTES, MAX_SPANS, RUNTIME_BINDINGS, SLOTS
from scripts.mailbox_attributable_comparison import counter, require, validate_batches

TOLERANCE = 0.001
# Matches the house.mailbox receipt bound: MAX_REQUEST + MAX_RESPONSE.
MAX_RECEIPT_BYTES = 256_000 + 12_000_000
MAX_RUNS = 256
MAX_RECEIPTS = 4096
RUN_NAME = re.compile(r"[0-9a-f]{32}\Z")
RECEIPT_NAME = re.compile(r"([0-9a-f]{64})\.json\Z")
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
MULTI_TICK_COMMANDS = frozenset((
    "wait", "council", "integrate", "runtime-test", "runtime-refresh",
    "checkpoint", "review-complete", "view", "read-site", "reedbank",
))


@dataclass(frozen=True)
class Process:
    pid: int
    started_at: float
    runtime_sha256: str
    private: object


@dataclass(frozen=True)
class Workload:
    """Trusted frozen schedule and scheduled-tick pending counts, in tick order."""
    schedule_sha256: str
    pending: tuple[tuple[int, ...], ...]


@dataclass(frozen=True)
class ReceiptTiming:
    """Bounded aggregate timing of receipts joined to mailbox.service spans.

    Per-receipt queue/service/wall seconds in (queued, first-seen, ready) order.
    No request key, run identifier, command argument or path is retained.
    read_spans counts joined spans that served only successful read commands;
    zero_apply_on_reads is their zero-replay/append verdict, or None when no
    such span was observed (never a claim about untraced work).
    """
    joined: int
    outside_window: int
    queue_seconds: tuple[float, ...]
    service_seconds: tuple[float, ...]
    wall_seconds: tuple[float, ...]
    read_spans: int = 0
    zero_apply_on_reads: bool | None = None


@dataclass(frozen=True)
class ReviewPhases:
    tick: int
    source_review_wall_start: float
    source_review_seconds: float
    admission_seconds: float
    waiting_reviews: int | None = None


@dataclass(frozen=True)
class ReviewAdmission:
    sequence: int
    run: str
    readable: bool


@dataclass(frozen=True)
class Capture:
    process: Process
    elapsed: tuple[float, ...]
    replay_attempts: tuple[int, ...]
    workload: Workload | None
    runtime_sha256: str
    runtime_binding: str | None
    runtime_embedded: bool
    receipts: ReceiptTiming
    review_phases: tuple[ReviewPhases, ...] | None = None
    review_admissions: tuple[ReviewAdmission, ...] | None = None

    def review_tick_rows(self, depth_at=None):
        """Use the verified queue depth at the entry to each review phase.

        For an older trace, depth_at(process, tick, wall_start) supplies a
        separate observation of open source reviews, or None if unavailable.
        """
        require(self.review_phases is not None, "incomplete review and admission phase pairs")
        rows = []
        for phase in self.review_phases:
            depth = phase.waiting_reviews
            if depth is None and depth_at is not None:
                depth = depth_at(self.process, phase.tick, phase.source_review_wall_start)
            require(type(depth) is int and depth >= 0,
                    f"missing verified review queue depth at tick {phase.tick}")
            rows.append({"tick": phase.tick, "waiting_reviews": depth,
                         "source_review_seconds": phase.source_review_seconds,
                         "admission_seconds": phase.admission_seconds})
        return rows


def _review_phases(batches):
    samples = []
    names = ("source_review", "admission")
    for batch in batches:
        phases = [span for span in batch["spans"] if span["phase"] in names]
        if (tuple(span["phase"] for span in phases) != names
                or any(span["parent"] != 0 for span in phases)):
            return None
        review, admission = phases
        if review["end"] > admission["start"]:
            return None
        depth = review.get("waiting_reviews")
        if "waiting_reviews" in review and (type(depth) is not int or depth < 0):
            return None
        samples.append(ReviewPhases(batch["tick"], review["wall_start"],
                                    review["elapsed"], admission["elapsed"], depth))
    return tuple(samples)


def _review_admissions(batches):
    rows = []
    observed = False
    for batch in batches:
        admission_phases = [span for span in batch["spans"]
                            if span["phase"] == "admission" and span["parent"] == 0]
        for span in batch["spans"]:
            if "review_admissions" not in span:
                continue
            require(len(admission_phases) == 1 and span is admission_phases[0],
                    "review admissions must belong to the tick's admission phase")
            entries = span["review_admissions"]
            require(isinstance(entries, list) and len(entries) <= MAX_SPANS,
                    "invalid review admission observations")
            observed = True
            for entry in entries:
                require(isinstance(entry, dict) and entry.keys() == {"sequence", "run", "readable"}
                        and type(entry["sequence"]) is int and entry["sequence"] > 0
                        and isinstance(entry["run"], str) and RUN_NAME.fullmatch(entry["run"])
                        and type(entry["readable"]) is bool, "invalid review admission observation")
                rows.append(ReviewAdmission(**entry))
    return tuple(rows) if observed else None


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


def _read_receipt(box, name):
    fd = os.open(name, FILE_FLAGS, dir_fd=box)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                and not info.st_mode & 0o077, "mailbox receipt is not private")
        data = stream.read(MAX_RECEIPT_BYTES + 1)
    require(len(data) <= MAX_RECEIPT_BYTES, "mailbox receipt exceeds its byte limit")
    return data


def _fingerprint(argv):
    # Identical to house.mailbox.fingerprint; the script must stay independent
    # of the house package (no journal or authority imports here).
    return hashlib.sha256(json.dumps(argv, separators=(",", ":")).encode()).hexdigest()


def _service_spans(ordered):
    """Joinable mailbox.service spans grouped by run, in trace order."""
    by_run = {}
    order = 0
    for row in ordered:
        for span in row["spans"]:
            if span.get("phase") != "mailbox.service":
                continue
            run = span.get("run")
            if run is not None:
                require(isinstance(run, str) and RUN_NAME.fullmatch(run) is not None,
                        "invalid mailbox.service span run")
            if not isinstance(run, str):
                continue
            entry = dict(key=(row["pid"], row["tick"], span["id"]), order=order,
                         wall_start=span["wall_start"], wall_end=span["wall_end"],
                         failed=span["failed"], record_work=span["record_work"])
            order += 1
            by_run.setdefault(run, []).append(entry)
    return by_run


def _match_span(run_spans, when):
    # Prefer exact containment so adjacent fast service passes (<1 ms apart) do
    # not falsely collide under clock tolerance.
    exact = [span for span in run_spans if span["wall_start"] <= when <= span["wall_end"]]
    if exact:
        return exact
    return [span for span in run_spans
            if span["wall_start"] - TOLERANCE <= when <= span["wall_end"] + TOLERANCE]


def _receipt_timing(directory, ordered):
    window_start = ordered[0]["wall_start"]
    window_end = ordered[-1]["wall_end"]
    spans_by_run = _service_spans(ordered)
    traced_runs = set(spans_by_run)
    samples = []
    outside = 0
    span_commands = {}
    span_work = {}
    scanned = []
    with os.scandir(directory) as entries:
        for entry in entries:
            if RUN_NAME.fullmatch(entry.name) is None:
                continue
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if stat.S_ISLNK(info.st_mode):
                require(entry.name not in traced_runs,
                        "missing clock join: symlinked run directory")
                continue
            if not stat.S_ISDIR(info.st_mode):
                continue
            scanned.append(entry.name)
    require(len(scanned) <= MAX_RUNS, "too many run directories in private directory")
    for traced in sorted(traced_runs):
        require(traced in scanned, "missing clock join: traced run missing from private directory")
    for run in sorted(scanned):
        try:
            run_dir = os.open(run, DIR_FLAGS, dir_fd=directory)
        except FileNotFoundError:
            require(run not in traced_runs,
                    "missing clock join: missing mailbox directory for traced run")
            continue
        box = None
        try:
            try:
                box = os.open("mailbox", DIR_FLAGS, dir_fd=run_dir)
            except FileNotFoundError:
                require(run not in traced_runs,
                        "missing clock join: missing mailbox directory for traced run")
                continue
            except OSError as error:
                raise ValueError("missing clock join: invalid mailbox directory") from error
            names = sorted(name for name in os.listdir(box)
                           if RECEIPT_NAME.fullmatch(name) is not None)
            require(len(names) <= MAX_RECEIPTS, "mailbox receipt count exceeds its bound")
            run_spans = spans_by_run.get(run, [])
            for name in names:
                key = RECEIPT_NAME.fullmatch(name).group(1)
                item = json.loads(_read_receipt(box, name))
                require(isinstance(item, dict), "invalid mailbox receipt schema")
                request = item.get("request")
                require(isinstance(item.get("sha256"), str)
                        and counter.KEY.fullmatch(item["sha256"]) is not None
                        and isinstance(request, dict) and request.get("version") == 1
                        and request.get("id") == key
                        and isinstance(request.get("argv"), list) and request["argv"]
                        and all(isinstance(arg, str) for arg in request["argv"]),
                        "invalid mailbox receipt request metadata")
                require(item["sha256"] == _fingerprint(request["argv"]),
                        "invalid mailbox receipt signature")
                response = item.get("response")
                if isinstance(response, dict):
                    require(response.get("id") == key
                            and response.get("sha256") == item["sha256"]
                            and type(response.get("ok")) is bool,
                            "invalid mailbox response identity")
                    ok = response["ok"]
                else:
                    ok = None
                queued = item.get("queued_at")
                first = item.get("first_seen")
                ready = item.get("response_ready_at")
                clocks_valid = (all(counter.number(value) for value in (queued, first, ready))
                                and 0 <= queued <= first <= ready and ok is not None)
                if not clocks_valid:
                    finite = [value for value in (queued, first, ready)
                              if counter.number(value) and value >= 0]
                    touches = any(window_start - TOLERANCE <= value <= window_end + TOLERANCE
                                  for value in finite)
                    require(not touches and (finite or run not in traced_runs),
                            "missing clock join: incomplete or invalid receipt clocks in window")
                    outside += 1
                    continue
                if ready < window_start - TOLERANCE or queued > window_end + TOLERANCE:
                    outside += 1
                    continue
                require(first <= window_end + TOLERANCE and ready <= window_end + TOLERANCE,
                        "missing clock join: receipt service falls outside observed trace window")
                first_spans = _match_span(run_spans, first)
                ready_spans = _match_span(run_spans, ready)
                require(len(first_spans) == 1 and len(ready_spans) == 1,
                        "missing clock join: receipt does not match a unique mailbox.service span")
                command = request["argv"][0]
                if command not in MULTI_TICK_COMMANDS:
                    require(first_spans[0]["key"] == ready_spans[0]["key"],
                            "missing clock join: synchronous receipt split across service spans")
                else:
                    require(first_spans[0]["order"] <= ready_spans[0]["order"],
                            "missing clock join: multi-tick receipt spans reversed")
                for span in (first_spans[0], ready_spans[0]):
                    if not span["failed"]:
                        require(span["record_work"]["ref_checks"] >= 1,
                                "missing clock join: matched service span recorded no reference check")
                        if command == "read" and ok:
                            require(span["record_work"]["read_calls"] >= 1,
                                    "missing clock join: matched read service span recorded no journal read")
                for key in {first_spans[0]["key"], ready_spans[0]["key"]}:
                    span_commands.setdefault(key, []).append((command, bool(ok)))
                    span_work[key] = dict(first_spans[0]["record_work"]) \
                        if key == first_spans[0]["key"] else dict(ready_spans[0]["record_work"])
                samples.append((queued, first, ready))
        finally:
            if box is not None:
                os.close(box)
            os.close(run_dir)
    samples.sort()
    read_only = [work for key, commands in span_commands.items()
                 if commands and all(cmd == "read" and ok for cmd, ok in commands)
                 for work in (span_work[key],)]
    zero_apply = None if not read_only else all(
        work["replay_apply_attempts"] == 0 and work["append_apply_attempts"] == 0
        for work in read_only)
    return ReceiptTiming(
        joined=len(samples), outside_window=outside,
        queue_seconds=tuple(first - queued for queued, first, _ in samples),
        service_seconds=tuple(ready - first for _, first, ready in samples),
        wall_seconds=tuple(ready - queued for queued, _, ready in samples),
        read_spans=len(read_only), zero_apply_on_reads=zero_apply)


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

    rows = [json.loads(data) for data in raw]
    for tick, row in zip(ticks, rows):
        require(isinstance(row, dict) and type(row.get("tick")) is int
                and row["tick"] == tick, "requested tick missing or rotated")
        require(type(row.get("pid")) is int and row["pid"] == before.pid and counter.number(row.get("wall_start"))
                and row["wall_start"] >= before.started_at, "trace belongs to another process")
    ordered, _, _, failures = validate_batches(rows)
    require([row["tick"] for row in ordered] == list(ticks) and not failures,
            "trace contains failed or out-of-order ticks")
    bindings = set()
    embedded = True
    for row in ordered:
        if "runtime_sha256" not in row and "runtime_binding" not in row:
            embedded = False
            continue
        require(row.get("runtime_sha256") == expected_archive,
                "trace batch archive identity mismatch")
        require(row.get("runtime_binding") in RUNTIME_BINDINGS,
                "trace batch runtime binding mismatch")
        bindings.add(row["runtime_binding"])
    require(len(bindings) <= 1, "trace batch runtime binding changed during capture")
    runtime_binding = bindings.pop() if bindings else None
    if workload is not None:
        require(isinstance(workload, Workload) and isinstance(workload.schedule_sha256, str)
                and counter.KEY.fullmatch(workload.schedule_sha256)
                and type(workload.pending) is tuple and len(workload.pending) == len(ticks)
                and all(type(row) is tuple and row and len(row) == len(workload.pending[0])
                        and all(type(n) is int and n >= 0 for n in row)
                        for row in workload.pending), "incomplete scheduled workload")
    directory = os.open(before.private, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        require(info.st_uid == os.geteuid() and not info.st_mode & 0o077,
                "trace directory is not private")
        timing = _receipt_timing(directory, ordered)
    finally:
        os.close(directory)
    require(observe_process() == before, "running coordinator changed during capture")
    return Capture(before, tuple(row["spans"][0]["elapsed"] for row in ordered),
                   tuple(row["spans"][0]["record_work"]["replay_apply_attempts"]
                         for row in ordered), workload, before.runtime_sha256,
                   runtime_binding, embedded, timing, _review_phases(ordered), _review_admissions(ordered))


def compare(baseline, candidate):
    """Allow comparison only for an identically scheduled, matched workload."""
    require(baseline.workload is not None and baseline.workload == candidate.workload,
            "scheduled pending workloads are missing or unmatched")

    def timing(value):
        return {
            "joined": value.receipts.joined,
            "outside_window": value.receipts.outside_window,
            "median_queue_seconds": (statistics.median(value.receipts.queue_seconds)
                                     if value.receipts.queue_seconds else None),
            "median_service_seconds": (statistics.median(value.receipts.service_seconds)
                                       if value.receipts.service_seconds else None),
            "median_wall_seconds": (statistics.median(value.receipts.wall_seconds)
                                    if value.receipts.wall_seconds else None),
            "read_spans": value.receipts.read_spans,
            "zero_apply_on_reads": value.receipts.zero_apply_on_reads,
        }

    return {
        "ticks": len(baseline.elapsed),
        "baseline_tick_seconds": baseline.elapsed,
        "candidate_tick_seconds": candidate.elapsed,
        "baseline_tick_replay_attempts": baseline.replay_attempts,
        "candidate_tick_replay_attempts": candidate.replay_attempts,
        "baseline_runtime_sha256": baseline.runtime_sha256,
        "candidate_runtime_sha256": candidate.runtime_sha256,
        "baseline_runtime_binding": baseline.runtime_binding,
        "candidate_runtime_binding": candidate.runtime_binding,
        "baseline_receipts": timing(baseline),
        "candidate_receipts": timing(candidate),
    }
