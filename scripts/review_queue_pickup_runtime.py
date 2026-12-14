"""Bind the pickup cohort to the executing coordinator used for phase timing."""

from scripts.review_queue_live_comparison import number, require


def _process_bounds(phase_captures, runtime_sha256):
    process = None
    last_observed = None
    for chunk in phase_captures:
        require(chunk.runtime_sha256 == chunk.process.runtime_sha256 == runtime_sha256
                and chunk.runtime_embedded and chunk.runtime_binding == "executing-archive",
                "pickup phase evidence is not bound to the executing archive")
        require(process is None or process == chunk.process,
                "coordinator instance changed during the pickup witness")
        process = chunk.process
        require(number(process.started_at) and process.started_at > 0, "invalid coordinator start clock")
        for phase in chunk.review_phases or ():
            observed = phase.source_review_wall_start
            require(number(observed) and observed >= process.started_at
                    and (last_observed is None or observed >= last_observed),
                    "invalid or reversed coordinator observation clock")
            last_observed = observed
    return process.started_at if process is not None else None, last_observed


def pickup_runtime_witness(runs, pickup_export, phase_captures, runtime_sha256):
    """Check pickup runs against the ordered captures and their verified journal prefix."""
    first, last = pickup_export["window"]
    pickup = pickup_export["pickup"]
    process_start, last_observed = _process_bounds(phase_captures, runtime_sha256)
    outside = {}
    if last_observed is not None:
        for run in sorted(pickup):
            item = runs.get(run, {})
            require(first <= item.get("ended_sequence", 0) <= last,
                    "pickup run did not finish in the verified window")
            start, elapsed, end = item["started_at"], item["elapsed_seconds"], item["ended_at"]
            require(number(start) and number(elapsed) and number(end) and number(start + elapsed)
                    and start <= end, "invalid verified pickup run clocks")
            if start < process_start:
                outside[run] = "run began before coordinator start"
            elif max(end, start + elapsed) > last_observed:
                outside[run] = "run extends beyond last coordinator observation"

    complete = (pickup_export["pickup_complete"] is True and bool(pickup)
                and last_observed is not None and not outside)
    return {"complete": complete, "process_started_at": process_start,
            "last_observed_at": last_observed, "outside_process": outside,
            "verified_through": last, "verified_head": pickup_export["verified_head"]}


def bind_pickup_runtime(record, arm, pickup_export, phase_captures):
    """Attach coverage to a comparison arm before passing it to compare().

    Supply the same ordered, trusted capture chunks used for that arm's
    journal-bound phase timings, including the closing guard. An install can
    leave resident processes running while replacing their coordinator. A run
    measured across that boundary makes the arm incomplete.
    """
    capture, samples, summary = arm
    first, last = pickup_export["window"]
    require(type(first) is int and type(last) is int and 1 <= first <= last
            and (first, last) == tuple(summary["window"])
            and last == pickup_export["verified_through"],
            "pickup witness does not cover the comparison window")
    pickup = pickup_export["pickup"]
    require(pickup == capture["pickup"] and pickup.keys() <= samples.keys(),
            "pickup witness does not match the comparison cohort")
    state, commits, _ = record._verified_state()
    require(last <= len(commits) and commits[last - 1] == pickup_export["verified_head"],
            "pickup witness does not match the verified journal prefix")

    witness = pickup_runtime_witness(state["life"]["runs"], pickup_export, phase_captures,
                                     capture["runtime_sha256"])
    return {**capture, "complete": capture["complete"] is True and witness["complete"],
            "pickup_runtime": witness}, samples, summary
