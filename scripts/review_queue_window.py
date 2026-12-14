"""Assemble one review-queue comparison arm on the trusted host.

Pass verified Capture objects from the installed-process collector or its
retained chunks. Put the returned capture under `capture` in the existing
comparison manifest for the same window. Keep the witness with the private
inputs so missing evidence can be distinguished from observed violations.
"""

from bisect import bisect_left, bisect_right

from scripts.review_queue_live_comparison import number, phase_samples, require
from scripts.review_queue_pickup_runtime import pickup_runtime_witness
from scripts.review_queue_pickup_window import export_pickup_window
from scripts.review_queue_safety_window import _JournalSnapshot, export_safety_window


def _phase_window(captures, first_at, last_at, pickup_start, pickup_end):
    processes = {(capture.process.pid, capture.process.started_at) for capture in captures}
    if len(processes) != 1:
        return [], {"complete": False, "reason": "expected one captured coordinator process"}

    phases = sorted((phase for capture in captures for phase in capture.review_phases or ()),
                    key=lambda phase: phase.tick)
    times = [phase.source_review_wall_start for phase in phases]
    require(all(a.tick < b.tick for a, b in zip(phases, phases[1:])), "repeated review phase tick")
    _, process_start = processes.pop()
    if (any(not number(at) or at < process_start for at in times)
            or any(a >= b for a, b in zip(times, times[1:]))):
        return [], {"complete": False, "reason": "review phase wall clock did not advance within the process"}

    # The bracketing ticks prove continuity through the finish window and any
    # earlier work whose archived pickup times are included. Only phase starts
    # inside the journal window enter its timing sample.
    start = bisect_right(times, pickup_start) - 1
    stop = bisect_right(times, pickup_end)
    bracketed = start >= 0 and stop < len(times)
    contiguous = bracketed and phases[stop].tick - phases[start].tick == stop - start
    selected = phases[bisect_left(times, first_at):bisect_right(times, last_at)]
    ticks = [{"tick": row.tick, "waiting_reviews": row.waiting_reviews,
              "source_review_seconds": row.source_review_seconds, "admission_seconds": row.admission_seconds}
             for row in selected if row.waiting_reviews is not None]
    phase_samples({"ticks": ticks})
    return ticks, {
        "complete": contiguous and bool(ticks) and len(ticks) == len(selected),
        "wall_bounds_bracketed": bracketed,
        "ticks_contiguous": contiguous,
        "missing_depth_count": len(selected) - len(ticks),
        "sampled_ticks": len(ticks),
    }


def assemble_window(record, private, window, captures, *, runtime_sha256, source):
    """Return a comparison manifest's capture and its separate audit witness."""
    first, last = window
    require(type(first) is int and type(last) is int and 1 <= first <= last,
            "expected inclusive journal sequence bounds")
    require(isinstance(source, str) and source.strip(), "expected a trusted capture reference")
    captures = tuple(captures)
    state, events, head = record.read()
    require(head and len(events) == state["sequence"] and last <= len(events),
            "verified journal does not cover the requested window")
    first_at, last_at = events[first - 1]["at"], events[last - 1]["at"]
    require(number(first_at) and number(last_at) and first_at <= last_at, "invalid journal window clocks")

    # Let the safety auditor verify archive bindings even when phases or
    # pickup receipts are incomplete. A known violation survives those gaps.
    safety = export_safety_window(_JournalSnapshot((state, events, head)), first, last,
                                  captures, runtime_sha256=runtime_sha256)
    pickup = export_pickup_window(record, private, (first, last))
    _, commits, _ = record._verified_state()
    require(len(commits) >= len(events) and commits[len(events) - 1] == head
            and pickup["window"] == [first, last] and pickup["verified_through"] == last
            and pickup["verified_head"] == commits[last - 1], "pickup and safety journal windows disagree")

    runs = state["life"]["runs"]
    pickup_start, pickup_end = first_at, last_at
    for run in pickup["pickup"]:
        item = runs.get(run, {})
        require(first <= item.get("ended_sequence", 0) <= last,
                "archived pickup belongs to a run outside the finish window")
        started, elapsed = item.get("started_at"), item.get("elapsed_seconds")
        require(number(started) and number(elapsed) and number(started + elapsed), "invalid pickup run clocks")
        pickup_start = min(pickup_start, started)
        pickup_end = max(pickup_end, started + elapsed)

    ticks, phase = _phase_window(captures, first_at, last_at, pickup_start, pickup_end)
    pickup_runtime, runtime_error = None, None
    try:
        pickup_runtime = pickup_runtime_witness(runs, pickup, captures, runtime_sha256)
    except ValueError as error:
        # Keep incomplete windows exportable so the safety findings survive.
        runtime_error = str(error)
    capture = {"source": source, "runtime_sha256": runtime_sha256,
               "complete": phase["complete"] and pickup_runtime is not None and pickup_runtime["complete"],
               "ticks": ticks, "pickup": pickup["pickup"], "pickup_runtime": pickup_runtime,
               "safety": safety["safety"]}
    witness = {
        "window": [first, last], "verified_window_head": pickup["verified_head"],
        "phase_window_at": [first_at, last_at], "required_coverage_at": [pickup_start, pickup_end],
        "phase": phase, "pickup_complete": pickup["pickup_complete"],
        "missing_pickup": pickup["missing_pickup"], "pickup_runtime_error": runtime_error,
        "safety": safety,
    }
    return capture, witness
