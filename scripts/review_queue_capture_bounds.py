"""Find a finish window inside one retained review trace before opening receipts."""

from bisect import bisect_left, bisect_right

from scripts.review_queue_live_comparison import MIN_RUNS, journal_runs, number, require
from scripts.review_queue_phase_window import _bound_captures
from scripts.review_queue_pickup_window import _window_events
from scripts.review_queue_run_depth import MAX_RUNS


def _retained_phases(captures, runtime_sha256):
    phases = []
    for capture in _bound_captures(captures, runtime_sha256):
        require(capture.review_phases, "retained capture has no review phase pairs")
        for phase in capture.review_phases:
            at = phase.source_review_wall_start
            require(number(at) and at >= capture.process.started_at and
                    (not phases or at > phases[-1].source_review_wall_start),
                    "retained review phase clocks must strictly advance")
            require(type(phase.tick) is int and phase.tick > 0 and
                    (not phases or phase.tick == phases[-1].tick + 1),
                    "retained review phase ticks must be consecutive")
            phases.append(phase)
    return phases


def _run_lifetime(item):
    started, ended, elapsed = item["started_at"], item["ended_at"], item["elapsed_seconds"]
    require(all(map(number, (started, ended, elapsed))) and started <= ended
            and number(started + elapsed), "invalid verified pickup run clocks")
    return started, max(ended, started + elapsed)


def preflight_window(record, window, captures, *, runtime_sha256):
    """Suggest inclusive bounds for export_manifest from one archive-side interval.

    Use ordered, trusted phase captures from one executing process. Inside the
    available guards, keep the full contiguous finish interval after carryover
    runs and before the first finish whose lifetime still lacks coverage. Timing
    values never rank runs. Pickup receipts, matched queue depths, the actual
    archive transition and safety coverage still need the existing comparison.
    """
    first, last = window
    require(type(first) is int and type(last) is int and 1 <= first <= last,
            "expected inclusive journal sequence bounds")
    state, commits, _ = record._verified_state()
    require(last <= len(commits), "verified journal does not cover the requested window")
    phases = _retained_phases(captures, runtime_sha256)
    # One phase must fall within the window, with one retained guard on each side.
    if len(phases) < 3:
        return {"window": None, "reason": "need a phase bracketed by retained ticks"}

    clocks = []
    for _, event in record._read_verified_commit_stream(commits, first - 1, last):
        require(number(event["at"]) and (not clocks or clocks[-1] <= event["at"]),
                "verified journal clocks must be ordered")
        if event["op"] in {"renovation-install", "owner-migrate"}:
            data = event["data"]
            require(data["previous_runtime_sha256"] == data["runtime_sha256"],
                    "the requested journal interval contains an archive transition")
        clocks.append(event["at"])
    require(len(clocks) == last - first + 1, "verified journal window is incomplete")

    phase_clocks = [phase.source_review_wall_start for phase in phases]
    left_guard, right_guard = phase_clocks[0], phase_clocks[-1]
    guarded_first = first + bisect_right(clocks, left_guard)
    guarded_last = first + bisect_left(clocks, right_guard) - 1
    if guarded_first > guarded_last:
        return {"window": None, "reason": "no journal interval between retained phase guards"}

    finished = {run: item for run, item in state["life"]["runs"].items()
                if guarded_first <= item.get("ended_sequence", 0) <= guarded_last}
    require(len(finished) <= MAX_RUNS, f"at most {MAX_RUNS} finished runs are supported per window")
    page = {"events": list(_window_events(record, commits, finished, guarded_last))}
    samples, _ = journal_runs([page], (guarded_first, guarded_last))
    lifetimes = {run: _run_lifetime(finished[run]) for run in samples}
    carryover = [finished[run]["ended_sequence"] for run, (start, _) in lifetimes.items()
                 if start < left_guard]
    candidate_first = max(carryover, default=guarded_first - 1) + 1
    pending = [finished[run]["ended_sequence"] for run, (_, end) in lifetimes.items()
               if end > right_guard and finished[run]["ended_sequence"] >= candidate_first]
    candidate_last = min(pending, default=guarded_last + 1) - 1
    if candidate_first > candidate_last:
        return {"window": None, "reason": "no interval covers the sampled run lifetimes"}

    start_at, end_at = clocks[candidate_first - first], clocks[candidate_last - first]
    selected = phases[bisect_left(phase_clocks, start_at):bisect_right(phase_clocks, end_at)]
    if not selected:
        return {"window": None, "reason": "no retained phase starts inside the candidate interval"}

    _, summary = journal_runs([page], (candidate_first, candidate_last))
    return {
        "window": [candidate_first, candidate_last],
        "verified_window_head": commits[candidate_last - 1],
        "phase_ticks": len(selected),
        "missing_phase_depth": sum(phase.waiting_reviews is None for phase in selected),
        "measured_non_review_runs": summary["mailbox_runs"],
        "additional_measured_runs_needed": max(0, MIN_RUNS - summary["mailbox_runs"]),
        "non_review_runs_without_measurements": summary["non_review_runs"] - summary["mailbox_runs"],
        "unknown_lane_runs": summary["unknown_lane_runs"],
        "carryover_finishes": len(carryover),
        "finishes_needing_later_guard": len(pending),
    }
