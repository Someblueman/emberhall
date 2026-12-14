"""Join process-bound review timings retained before the trace ring rotates."""

from dataclasses import replace
import re

from scripts.review_queue_live_comparison import number, require


def _bound_captures(captures, runtime_sha256):
    require(isinstance(runtime_sha256, str) and re.fullmatch(r"[0-9a-f]{64}", runtime_sha256),
            "expected installed archive digest")
    process = None
    for capture in captures:
        require(capture.runtime_sha256 == capture.process.runtime_sha256 == runtime_sha256
                and capture.runtime_embedded and capture.runtime_binding == "executing-archive",
                "review phase evidence is not bound to the installed archive")
        if process is None:
            process = capture.process
        require(capture.process == process, "coordinator instance changed during the review phase window")
        yield capture


def export_phase_window(captures, first_tick, last_tick, *, runtime_sha256, depth_at=None):
    """Return comparison tick rows for an exact inclusive tick interval.

    The trusted host collects ordered chunks with mailbox_installed_capture.capture
    before their slots rotate and pins the executing archive independently.
    This export checks tick coverage and process identity across those chunks.
    """
    require(type(first_tick) is int and type(last_tick) is int and 0 < first_tick <= last_tick,
            "expected inclusive tick bounds")

    rows = []
    next_tick = first_tick
    for capture in _bound_captures(captures, runtime_sha256):
        chunk = capture.review_tick_rows(depth_at)
        require(chunk, "empty review phase capture")
        for row in chunk:
            require(row["tick"] == next_tick <= last_tick, f"expected review phase tick {next_tick}")
            rows.append(row)
            next_tick += 1

    require(next_tick == last_tick + 1, f"missing review phase tick {next_tick}")
    return rows


def export_journal_phase_window(record, window, captures, *, runtime_sha256, depth_at=None):
    """Bracket a verified journal window with contiguous, process-bound phase starts.

    A tick belongs to the interval when its source-review phase starts within
    the inclusive journal wall-clock bounds. Guard ticks prove both ends were
    reached. The caller retains the full captures for the admission audit.
    """
    first, last = window
    require(type(first) is int and type(last) is int and 1 <= first <= last,
            "expected inclusive journal sequence bounds")
    _, commits, _ = record._verified_state()
    require(last <= len(commits), "verified journal does not cover the requested window")
    journal_clocks = [event["at"] for _, event in record._read_verified_commit_stream(commits, first - 1, last)]
    require(len(journal_clocks) == last - first + 1 and all(map(number, journal_clocks))
            and all(left <= right for left, right in zip(journal_clocks, journal_clocks[1:])),
            "journal wall clocks are missing or out of order")
    start, end = journal_clocks[0], journal_clocks[-1]

    selected = []
    left_guard = right_guard = None
    previous = None
    for capture in _bound_captures(captures, runtime_sha256):
        require(capture.review_phases, "incomplete review and admission phase pairs")
        phases = []
        for phase in capture.review_phases:
            clock = phase.source_review_wall_start
            require(number(clock) and clock >= capture.process.started_at
                    and (previous is None or previous.source_review_wall_start < clock),
                    "review phase wall clocks are missing or out of order")
            require(type(phase.tick) is int and (phase.tick > 0 if previous is None
                    else phase.tick == previous.tick + 1), "review phase ticks are not consecutive")
            previous = phase
            if clock < start:
                left_guard = phase.tick
            elif clock <= end:
                phases.append(phase)
            elif right_guard is None:
                right_guard = phase.tick
        if phases:
            selected.append(replace(capture, review_phases=tuple(phases)))

    require(left_guard is not None and right_guard is not None,
            "review phase captures do not bracket the journal window")
    require(selected, "no source-review phase starts within the journal window")
    return {
        "window": [first, last],
        "verified_head": commits[last - 1],
        "runtime_sha256": runtime_sha256,
        "guard_ticks": [left_guard, right_guard],
        "ticks": export_phase_window(selected, left_guard + 1, right_guard - 1,
                                     runtime_sha256=runtime_sha256, depth_at=depth_at),
    }
