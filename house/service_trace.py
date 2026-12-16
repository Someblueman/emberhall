"""Best-effort, payload-free coordinator timing; never a journal writer.

Only completed ticks are persisted. Sixteen rotating files bound retention;
no per-span filesystem writes and no worker threads or service calls here.
"""
from contextlib import contextmanager
from functools import wraps
import hashlib
import json
import os
import stat
import time
from . import record_work

MAX_SPANS = 512
SLOTS = 16
MAX_BYTES = 262_144
RUNTIME_MAX_BYTES = 64 * 1024 * 1024
RUNTIME_BINDINGS = ("executing-archive", "configured-runtime")


def _valid_sha256(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def runtime_identity(configured, executing):
    """Hash the coordinator's pinned runtime once at startup; never stamp a mismatch."""
    try:
        target = configured.resolve()
        if executing is not None:
            if executing.resolve() != target:
                return None, None
            binding = "executing-archive"
        else:
            binding = "configured-runtime"
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or before.st_size > RUNTIME_MAX_BYTES:
                return None, None
            with os.fdopen(fd, "rb", closefd=False) as stream:
                raw = stream.read(RUNTIME_MAX_BYTES + 1)
            after = os.fstat(fd)
            if len(raw) > RUNTIME_MAX_BYTES or (
                before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns
            ) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
                return None, None
            return hashlib.sha256(raw).hexdigest(), binding
        finally:
            os.close(fd)
    except (OSError, AttributeError, ValueError):
        return None, None


class Batch:
    def __init__(self, runtime_sha256=None, runtime_binding=None):
        self.wall_start = time.time()
        self.origin = time.monotonic()
        self.spans = []
        self.stack = []
        self.dropped = 0
        self.tick = 0
        self.faulted = False
        if _valid_sha256(runtime_sha256) and runtime_binding in RUNTIME_BINDINGS:
            self.runtime_sha256 = runtime_sha256
            self.runtime_binding = runtime_binding
        else:
            self.runtime_sha256 = None
            self.runtime_binding = None

    def begin(self, name, run=None):
        if len(self.spans) >= MAX_SPANS:
            self.dropped += 1
            return None
        item = {"id": len(self.spans), "parent": self.stack[-1] if self.stack else None,
                "phase": name, "start": time.monotonic() - self.origin,
                "wall_start": time.time()}
        if name == 'admission' and item['parent'] == 0 and self.spans[0]['phase'] == 'tick':
            item['review_admissions'] = []
        # Real room IDs only. Never serialize an argument, result or exception.
        if isinstance(run, str) and len(run) == 32 and all(c in '0123456789abcdef' for c in run):
            item['run'] = run
        self.spans.append(item)
        self.stack.append(item['id'])
        return item

    def end(self, item, failed):
        if item is None:
            return
        item.update(end=time.monotonic() - self.origin, wall_end=time.time(), failed=failed)
        item['elapsed'] = item['end'] - item['start']
        self.stack.pop()

    def save(self, private, slot):
        data = {"format": "house-coordinator-phase-v1", "pid": os.getpid(), "tick": self.tick,
                "wall_start": self.wall_start, "wall_end": time.time(),
                "monotonic_start": self.origin,
                "elapsed": time.monotonic() - self.origin, "dropped": self.dropped,
                "trace_faulted": self.faulted,
                "spans": self.spans}
        if self.runtime_sha256 is not None and self.runtime_binding is not None:
            data["runtime_sha256"] = self.runtime_sha256
            data["runtime_binding"] = self.runtime_binding
        # Fixed schema and cap bound encoding work as well as retained bytes.
        encoded = json.dumps(data, separators=(',', ':'), allow_nan=False).encode()
        if len(encoded) > MAX_BYTES:
            return
        path = private / ('coordinator-phases-%d.json' % slot)
        # No temporary-file accumulation on failures. Private directory is 0700.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_NONBLOCK | os.O_NOFOLLOW, 0o600)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return
            os.fchmod(fd, 0o600)
            os.ftruncate(fd, 0)
            with os.fdopen(fd, 'wb', closefd=False) as stream:
                stream.write(encoded)
        finally:
            os.close(fd)


def _fault(batch):
    try:
        if batch is not None:
            batch.faulted = True
    except Exception:
        pass


def review_queue_depth(owner, state):
    """Attach the open source-review count from the phase's first verified read."""
    batch = getattr(owner, '_service_trace', None)
    try:
        if batch is None or not batch.stack:
            return
        span = batch.spans[batch.stack[-1]]
        if span['phase'] != 'source_review':
            return
        requests = state.get('life', {}).get('requests')
        if requests is not None:
            span['waiting_reviews'] = sum(
                'review_run' in request and request['status'] in ('pending', 'assigned')
                for request in requests.values()
            )
    except Exception:
        _fault(batch)


def review_admission(owner, receipt, run, readable):
    """Record an accepted source-review start on its enclosing admission phase."""
    batch = getattr(owner, '_service_trace', None)
    try:
        if batch is None or len(batch.stack) < 2 or receipt.get('replayed'):
            return
        observations = batch.spans[batch.stack[1]].get('review_admissions')
        if observations is None:
            return
        if len(observations) >= MAX_SPANS:
            _fault(batch)
            return
        observations.append({'sequence': receipt['sequence'], 'run': run, 'readable': readable})
    except Exception:
        _fault(batch)


@contextmanager
def phase(owner, name, run=None):
    batch = getattr(owner, '_service_trace', None)
    item = None
    record = None
    before = None
    try:
        if batch is not None:
            item = batch.begin(name, run)
            if item is not None:
                record = getattr(owner, 'record', None)
                if record is not None:
                    before = record_work.snapshot(record)
    except Exception:
        _fault(batch)
    failed = True
    try:
        yield
        failed = False
    finally:
        try:
            if item is not None and record is not None:
                item['record_work'] = record_work.difference(
                    before, record_work.snapshot(record))
                if item['record_work'] is None:
                    _fault(batch)
        except Exception:
            _fault(batch)
        try:
            if batch is not None:
                batch.end(item, failed)
        except Exception:
            _fault(batch)


def call(owner, name, function, *args, trace_run=None, **kwargs):
    with phase(owner, name, trace_run):
        return function(*args, **kwargs)


def traced(name, *, batch=False):
    def decorate(function):
        @wraps(function)
        def run(owner, *args, **kwargs):
            if not batch:
                return call(owner, name, function, owner, *args, **kwargs)
            previous = getattr(owner, '_service_trace', None)
            try:
                owner._service_trace_tick = getattr(owner, "_service_trace_tick", 0) + 1
                owner._service_trace = Batch(
                    runtime_sha256=getattr(owner, "_service_trace_runtime_sha256", None),
                    runtime_binding=getattr(owner, "_service_trace_runtime_binding", None),
                )
                owner._service_trace.tick = owner._service_trace_tick
            except Exception:
                owner._service_trace = None
            try:
                return call(owner, name, function, owner, *args, **kwargs)
            finally:
                try:
                    trace = owner._service_trace
                    timing = getattr(owner, '_coordinator_timing', None)
                    if trace is not None and timing is not None:
                        timing.observe(trace)
                except Exception:
                    pass
                try:
                    trace = owner._service_trace
                    slot = getattr(owner, '_service_trace_slot', 0)
                    owner._service_trace_slot = (slot + 1) % SLOTS
                    if trace is not None:
                        trace.save(owner.private, slot)
                except Exception:
                    pass
                finally:
                    owner._service_trace = previous
        return run
    return decorate
