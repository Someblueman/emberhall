"""Join process-bound review timings retained before the trace ring rotates."""

import re

from scripts.review_queue_live_comparison import require


def export_phase_window(captures, first_tick, last_tick, *, runtime_sha256, depth_at=None):
    """Return comparison tick rows for an exact inclusive tick interval.

    The trusted host collects ordered chunks with mailbox_installed_capture.capture
    before their slots rotate. The host selects the interval for its journal
    window and pins the executing archive independently. This export checks
    tick coverage and process identity across those chunks.
    """
    require(type(first_tick) is int and type(last_tick) is int and 0 < first_tick <= last_tick,
            "expected inclusive tick bounds")
    require(isinstance(runtime_sha256, str) and re.fullmatch(r"[0-9a-f]{64}", runtime_sha256),
            "expected installed archive digest")

    rows = []
    process = None
    next_tick = first_tick
    for capture in captures:
        require(capture.runtime_sha256 == capture.process.runtime_sha256 == runtime_sha256
                and capture.runtime_embedded and capture.runtime_binding == "executing-archive",
                "review phase evidence is not bound to the installed archive")
        if process is None:
            process = capture.process
        require(capture.process == process, "coordinator instance changed during the review phase window")

        chunk = capture.review_tick_rows(depth_at)
        require(chunk, "empty review phase capture")
        for row in chunk:
            require(row["tick"] == next_tick <= last_tick, f"expected review phase tick {next_tick}")
            rows.append(row)
            next_tick += 1

    require(next_tick == last_tick + 1, f"missing review phase tick {next_tick}")
    return rows
