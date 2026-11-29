"""Bounded, payload-free observation; never a condition for journal authority."""

from threading import get_ident

FIELDS = ("read_calls", "ref_checks", "replay_apply_attempts", "append_apply_attempts")
LIMIT = (1 << 63) - 1


def _fault(record):
    try:
        record._record_work_faulted = True
    except Exception:
        pass


def initialize(record):
    try:
        record._record_work = (0, 0, 0, 0)
        record._record_work_thread = get_ident()
        record._record_work_faulted = False
    except Exception:
        _fault(record)


def snapshot(record):
    """None means unavailable, never an observed zero."""
    try:
        values = record._record_work
        if (record._record_work_faulted or record._record_work_thread != get_ident()
                or type(values) is not tuple
                or len(values) != len(FIELDS)
                or any(type(v) is not int or not 0 <= v <= LIMIT for v in values)):
            return None
        return values
    except Exception:
        return None


def bump(record, index):
    try:
        values = snapshot(record)
        if values is None or values[index] == LIMIT:
            _fault(record)
            return
        record._record_work = values[:index] + (values[index] + 1,) + values[index + 1:]
    except Exception:
        _fault(record)


def difference(before, after):
    if before is None or after is None:
        return None
    values = tuple(b - a for a, b in zip(before, after))
    if any(value < 0 for value in values):
        return None
    return dict(zip(FIELDS, values))
