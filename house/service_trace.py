"""Best-effort, payload-free coordinator timing; never a journal writer.

Only completed ticks are persisted. Sixteen rotating files bound retention;
no per-span filesystem writes and no worker threads or service calls here.
"""
from contextlib import contextmanager
from functools import wraps
import json
import os
import stat
import time
from . import record_work

MAX_SPANS = 128
SLOTS = 16
MAX_BYTES = 65_536


class Batch:
    def __init__(self):
        self.wall_start = time.time()
        self.origin = time.monotonic()
        self.spans = []
        self.stack = []
        self.dropped = 0
        self.tick = 0
        self.faulted = False

    def begin(self, name, run=None):
        if len(self.spans) >= MAX_SPANS:
            self.dropped += 1
            return None
        item = {"id": len(self.spans), "parent": self.stack[-1] if self.stack else None,
                "phase": name, "start": time.monotonic() - self.origin,
                "wall_start": time.time()}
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
                owner._service_trace = Batch()
                owner._service_trace.tick = owner._service_trace_tick
            except Exception:
                owner._service_trace = None
            try:
                return call(owner, name, function, owner, *args, **kwargs)
            finally:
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
