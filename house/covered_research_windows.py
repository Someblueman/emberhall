"""Measure matched active-project before/after windows for the covered-work delay.

Project: house-choice-20261213-covered-research-or-leaf-row
(Wait Briefly When Research Finds the Work Already Covered).

Compares two non-overlapping closed sequence windows against verified
journal state and reports whether the covered-work delay displaced repeat
Explorer launches. The before window must be free of covered-work releases
and carry-in delays. The after window must contain a covered-work release and
must last at least as long as the before window in verified wall-clock
duration; otherwise the report exposes both durations and withholds the
passing verdict.
Full history also allows a sample of blocked demand at an event timestamp
or reservation expiry. A sample reflects the demand policy, before staffing.
The script CLI in
``scripts/covered_research_before_after.py`` and the coordinator read-only
``status --covered-research`` mode both feed this core.
"""
from __future__ import annotations

import math
from typing import Any

from . import covered_research, life, shelf as shelf_model
from . import record as record_mod

REPORT_FORMAT = "covered-research-before-after-v1"
MIN_TOKEN_REDUCTION_PCT = 25.0
BENCH_TARGET = 2
BACKSTOP_SECONDS = covered_research.DELAY_SECONDS
MAX_COVERED_WINDOW = 1000
MAX_COVERED_SPAN = 2000


def _finite_number(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _positive_int(value: Any) -> bool:
    return type(value) is int and value >= 1


def _validate_window(window: tuple[int, int], label: str) -> tuple[int, int]:
    if (
        not isinstance(window, (tuple, list))
        or len(window) != 2
        or not _positive_int(window[0])
        or not _positive_int(window[1])
        or window[0] > window[1]
    ):
        raise ValueError(f"{label} window must be (start_seq, end_seq) with 1 <= start <= end")
    start, end = int(window[0]), int(window[1])
    if end - start + 1 > MAX_COVERED_WINDOW:
        raise ValueError(
            f"{label} window exceeds {MAX_COVERED_WINDOW} sequences; use narrower windows")
    return start, end


def _event_index(events: list[dict] | None) -> dict[int, dict] | None:
    if events is None:
        return None
    if not isinstance(events, list):
        raise ValueError("events must be a list of verified journal events")
    if events and isinstance(events[0], dict) and events[0].get("op") == "found" and "sequence" not in events[0]:
        by_seq: dict[int, dict] = {}
        for seq, event in enumerate(events, start=1):
            if not isinstance(event, dict):
                raise ValueError("every event must be an object")
            by_seq[seq] = event
        return by_seq
    by_seq = {}
    for event in events:
        if not isinstance(event, dict) or not _positive_int(event.get("sequence")):
            raise ValueError("every event must be an object with a positive integer sequence")
        seq = event["sequence"]
        if seq in by_seq:
            raise ValueError(f"duplicate event sequence {seq}")
        by_seq[seq] = event
    return by_seq


def _window_times(
    by_seq: dict[int, dict] | None, start_seq: int, end_seq: int
) -> tuple[float | None, float | None, float | None]:
    """Verified wall-clock bounds for a closed sequence window, or Nones when unknown."""
    if by_seq is None:
        return None, None, None
    start_event = by_seq.get(start_seq)
    end_event = by_seq.get(end_seq)
    start_at = float(start_event["at"]) if (
        isinstance(start_event, dict) and _finite_number(start_event.get("at"))
    ) else None
    end_at = float(end_event["at"]) if (
        isinstance(end_event, dict) and _finite_number(end_event.get("at"))
    ) else None
    if start_at is None or end_at is None or end_at < start_at:
        return start_at, end_at, None
    return start_at, end_at, round(end_at - start_at, 3)


def _is_full_journal_events(by_seq: dict[int, dict] | None, upto: int) -> bool:
    if not by_seq or upto < 1:
        return False
    first = by_seq.get(1)
    if first is None or first.get("op") != "found":
        return False
    return len(by_seq) >= upto and all(seq in by_seq for seq in range(1, upto + 1))


def _effective_expiry(state: dict, project: dict) -> float:
    expiry = float(shelf_model.project_expiry(state, project))
    due = shelf_model.project_due(state, project)
    if due is not None and _finite_number(due):
        return min(expiry, float(due))
    return expiry


def _idea_expiry_between(
    state: dict | None, start_at: float, end_at: float, *, candidates: list[str] | None = None
) -> list[str]:
    """Find unfrozen shelf ideas whose deadlines fall in the interval."""
    if not isinstance(state, dict) or end_at <= start_at:
        return []
    shelf = state.get("shelf")
    if not isinstance(shelf, dict):
        return []
    frozen = {
        idea_key
        for choice in shelf.get("choices", {}).values()
        if isinstance(choice, dict) and choice.get("status") == "open"
        for idea_key in choice.get("candidates", ())
    }
    ideas = shelf.get("ideas", {})
    keys = ideas if candidates is None else candidates
    expired = []
    for key in keys:
        idea = ideas[key]
        if not isinstance(idea, dict) or idea.get("status") != "shelved" or key in frozen:
            continue
        due = shelf_model.brief_due(state, idea)
        if _finite_number(due) and start_at < float(due) <= end_at:
            expired.append(key)
    return sorted(expired)


class _Bench:
    def __init__(self) -> None:
        self.at: float | None = None
        self.kept: list[str] = []
        self.total = 0.0
        self.continuous = 0.0
        self.longest = 0.0
        self.uncertainty: list[str] = []

    def advance(self, state: dict | None, at: float | None, seq: int) -> None:
        if at is None or (self.at is not None and at < self.at):
            self.uncertainty.append(f"invalid journal timestamp at sequence {seq}")
            return
        if self.at is None or state is None:
            return

        shortfall_at = self.at
        if len(self.kept) >= BENCH_TARGET:
            self.continuous = 0.0
            expired = _idea_expiry_between(state, self.at, at, candidates=self.kept)
            allowed_expiries = len(self.kept) - BENCH_TARGET
            if len(expired) <= allowed_expiries:
                return
            # The bench crosses the threshold only once before the next event.
            ideas = state["shelf"]["ideas"]
            deadlines = sorted(shelf_model.brief_due(state, ideas[key]) for key in expired)
            shortfall_at = deadlines[allowed_expiries]

        seconds = at - shortfall_at
        self.total += seconds
        self.continuous += seconds
        self.longest = max(self.longest, self.continuous)

    def observe(self, state: dict, at: float) -> None:
        self.at = at
        self.kept = covered_research.kept_house_candidates(state, state.get("shelf", {}), at)

    def report(self) -> dict:
        return {
            "observed": True,
            "complete": not self.uncertainty,
            "uncertainty": self.uncertainty,
            "seconds_below_two": round(self.total, 3),
            "max_continuous_seconds_below_two": round(self.longest, 3),
            "exceeded_backstop": self.longest > BACKSTOP_SECONDS if not self.uncertainty else None,
        }


def _demand_sample(state: dict, at: float, seq: int, after_start: int) -> dict | None:
    delay = covered_research.admission_delay(state, at)
    if delay is None or delay["released_sequence"] < after_start:
        return None
    if life.explorer_demand_without_covered_work_delay(state, at) is None:
        return None
    return {
        "after_sequence": seq,
        "at": at,
        "release_sequence": delay["released_sequence"],
        "covered_by": delay["covered_by"],
    }


def _replay_windows_single_pass(
    by_seq: dict[int, dict],
    project_id: str,
    windows: dict[str, tuple[int, int]],
    *,
    admission_evidence: dict | None = None,
    replay_base: dict | None = None,
) -> tuple[dict[str, dict], dict[str, dict]]:
    """Replay project activity, bench metrics, and optional admission evidence."""
    max_seq = max(end for _, end in windows.values())
    activity: dict[str, dict | None] = {name: None for name in windows}
    act_meta: dict[str, dict] = {
        name: {"started": None, "closed": None, "end_at": None, "expiry": None}
        for name in windows
    }
    benches = {name: _Bench() for name in windows}
    baseline_window = windows.get("before") if admission_evidence is not None else None
    demand_window = windows.get("after") if admission_evidence is not None else None
    last_release_at = None
    previous_at = replay_base["at"] if replay_base is not None else None
    demand_sample = None

    state = replay_base
    base_sequence = state["sequence"] if state is not None else 0
    prior = [by_seq[seq] for seq in range(1, base_sequence + 1)]
    for seq in range(base_sequence + 1, max_seq + 1):
        event = by_seq[seq]
        at_raw = event.get("at")
        at_ok = _finite_number(at_raw)
        at = float(at_raw) if at_ok else None

        observe_demand = (
            demand_window is not None and demand_sample is None
            and demand_window[0] <= seq <= demand_window[1] and at is not None
        )
        if (
            observe_demand and last_release_at is not None and previous_at is not None
            and last_release_at <= previous_at < last_release_at + covered_research.DELAY_SECONDS
        ):
            # The journal state is constant between these events, but a reservation
            # can expire there. Use the previous state and keep the next event out.
            reservation_expiry = max(
                (run["started_at"] + life.EXPLORER_ADMISSION_SECONDS
                 for run in state.get("life", {}).get("runs", {}).values()
                 if life.explorer_reserved(run, previous_at)),
                default=None,
            )
            if reservation_expiry is not None and previous_at < reservation_expiry < at:
                demand_sample = _demand_sample(state, reservation_expiry, seq - 1, demand_window[0])

        # The previous shelf state supplies the deadlines up to this event.
        for name, (start_seq, end_seq) in windows.items():
            if start_seq <= seq <= end_seq:
                benches[name].advance(state, at, seq)

        state = record_mod.apply_event(state, event, prior_events=prior)
        prior.append(event)
        shelf = state.get("shelf", {})

        if baseline_window is not None and seq == baseline_window[0] and at is not None:
            delay = covered_research.admission_delay(state, at)
            if delay is not None:
                admission_evidence["opening_delay_release_sequence"] = delay["released_sequence"]

        if observe_demand and demand_sample is None:
            data = event["data"] if event["op"] == "shelf" else {}
            if data.get("kind") == "explore-release" and isinstance(data.get("covered_by"), str):
                last_release_at = at
            if (last_release_at is not None
                    and last_release_at <= at < last_release_at + covered_research.DELAY_SECONDS):
                demand_sample = _demand_sample(state, at, seq, demand_window[0])
        previous_at = at

        for name, (start_seq, end_seq) in windows.items():
            if not (start_seq <= seq <= end_seq):
                continue
            if at is not None:
                benches[name].observe(state, at)

            if activity[name] is not None:
                continue
            meta = act_meta[name]
            if not at_ok:
                activity[name] = {
                    "status": "indeterminate",
                    "reason": f"event {seq} missing finite timestamp",
                    "project": project_id,
                    "window": [start_seq, end_seq],
                    "started_sequence": meta["started"],
                    "closed_sequence": meta["closed"],
                    "window_end_at": None,
                    "project_expiry": None,
                }
                continue
            project = shelf.get("projects", {}).get(project_id)
            if not isinstance(project, dict):
                activity[name] = {
                    "status": "inactive",
                    "reason": f"project not active at sequence {seq}",
                    "project": project_id,
                    "window": [start_seq, end_seq],
                    "started_sequence": None,
                    "closed_sequence": None,
                    "window_end_at": float(by_seq[end_seq]["at"]) if _finite_number(by_seq[end_seq].get("at")) else None,
                    "project_expiry": None,
                }
                continue
            meta["started"] = project.get("started_sequence")
            meta["closed"] = project.get("closed_sequence")
            if not covered_research.is_house_project(shelf, project):
                activity[name] = {
                    "status": "inactive",
                    "reason": "project is not a house project",
                    "project": project_id,
                    "window": [start_seq, end_seq],
                    "started_sequence": meta["started"],
                    "closed_sequence": meta["closed"],
                    "window_end_at": float(by_seq[end_seq]["at"]) if _finite_number(by_seq[end_seq].get("at")) else None,
                    "project_expiry": None,
                }
                continue
            if project.get("status") != "active":
                activity[name] = {
                    "status": "inactive",
                    "reason": f"project {project.get('status')} at sequence {seq} during window",
                    "project": project_id,
                    "window": [start_seq, end_seq],
                    "started_sequence": meta["started"],
                    "closed_sequence": meta["closed"],
                    "window_end_at": float(by_seq[end_seq]["at"]) if _finite_number(by_seq[end_seq].get("at")) else None,
                    "project_expiry": None,
                }
                continue
            if not _finite_number(project.get("deadline")):
                activity[name] = {
                    "status": "indeterminate",
                    "reason": f"project missing finite deadline at sequence {seq}",
                    "project": project_id,
                    "window": [start_seq, end_seq],
                    "started_sequence": meta["started"],
                    "closed_sequence": meta["closed"],
                    "window_end_at": None,
                    "project_expiry": None,
                }
                continue
            expiry = _effective_expiry(state, project)
            if at >= expiry:
                activity[name] = {
                    "status": "inactive",
                    "reason": f"project expired by sequence {seq}",
                    "project": project_id,
                    "window": [start_seq, end_seq],
                    "started_sequence": meta["started"],
                    "closed_sequence": meta["closed"],
                    "window_end_at": at,
                    "project_expiry": expiry,
                }
                continue
            if seq == end_seq:
                meta["end_at"] = at
                meta["expiry"] = expiry

    final_activity: dict[str, dict] = {}
    final_bench: dict[str, dict] = {}
    for name, (start_seq, end_seq) in windows.items():
        if activity[name] is not None:
            final_activity[name] = activity[name]
        else:
            meta = act_meta[name]
            final_activity[name] = {
                "status": "active",
                "reason": "verified active and unexpired across entire window by full event replay",
                "project": project_id,
                "window": [start_seq, end_seq],
                "started_sequence": meta["started"],
                "closed_sequence": meta["closed"],
                "window_end_at": meta["end_at"],
                "project_expiry": meta["expiry"],
            }
        start_at, _end_at, duration_seconds = _window_times(by_seq, start_seq, end_seq)
        final_activity[name]["window_start_at"] = start_at
        final_activity[name]["duration_seconds"] = duration_seconds
        final_bench[name] = benches[name].report()
    if demand_window is not None:
        admission_evidence["after_demand"].update(
            status="observed" if demand_sample is not None else "not_observed",
            sample=demand_sample,
        )
    return final_activity, final_bench


def _project_active_in_replayed_window(
    by_seq: dict[int, dict], project_id: str, start_seq: int, end_seq: int
) -> dict:
    """Exact verification across [start_seq, end_seq] by replaying full journal events."""
    activity, _ = _replay_windows_single_pass(by_seq, project_id, {"w": (start_seq, end_seq)})
    return activity["w"]


def project_active_in_window(
    state: dict,
    project_id: str,
    start_seq: int,
    end_seq: int,
    *,
    events: list[dict] | None = None,
) -> dict:
    """Prove whether ``project_id`` was an active house project across [start_seq, end_seq]."""
    start_seq, end_seq = _validate_window((start_seq, end_seq), "activity")
    by_seq = _event_index(events)
    if _is_full_journal_events(by_seq, end_seq):
        return _project_active_in_replayed_window(by_seq, project_id, start_seq, end_seq)

    snapshot_seq = state.get("sequence")
    if not _positive_int(snapshot_seq) or end_seq > snapshot_seq:
        return {
            "status": "indeterminate",
            "reason": "window extends past journal snapshot sequence",
            "project": project_id,
            "window": [start_seq, end_seq],
            "started_sequence": None,
            "closed_sequence": None,
            "window_end_at": None,
            "project_expiry": None,
        }

    shelf = state.get("shelf")
    if not isinstance(shelf, dict) or not isinstance(shelf.get("projects"), dict):
        return {
            "status": "indeterminate",
            "reason": "journal state missing shelf projects",
            "project": project_id,
            "window": [start_seq, end_seq],
            "started_sequence": None,
            "closed_sequence": None,
            "window_end_at": None,
            "project_expiry": None,
        }

    project = shelf["projects"].get(project_id)
    if not isinstance(project, dict):
        return {
            "status": "inactive",
            "reason": "project not found in journal state",
            "project": project_id,
            "window": [start_seq, end_seq],
            "started_sequence": None,
            "closed_sequence": None,
            "window_end_at": None,
            "project_expiry": None,
        }

    started_seq = project.get("started_sequence")
    closed_seq = project.get("closed_sequence")
    if not covered_research.is_house_project(shelf, project):
        return {
            "status": "inactive",
            "reason": "project is not a house project",
            "project": project_id,
            "window": [start_seq, end_seq],
            "started_sequence": started_seq if _positive_int(started_seq) else None,
            "closed_sequence": closed_seq if _positive_int(closed_seq) else None,
            "window_end_at": None,
            "project_expiry": None,
        }

    if not _positive_int(started_seq):
        return {
            "status": "indeterminate",
            "reason": "project missing started_sequence in journal state",
            "project": project_id,
            "window": [start_seq, end_seq],
            "started_sequence": None,
            "closed_sequence": closed_seq if _positive_int(closed_seq) else None,
            "window_end_at": None,
            "project_expiry": None,
        }

    if started_seq > start_seq:
        return {
            "status": "inactive",
            "reason": f"project activated at sequence {started_seq} after window start {start_seq}",
            "project": project_id,
            "window": [start_seq, end_seq],
            "started_sequence": started_seq,
            "closed_sequence": closed_seq if _positive_int(closed_seq) else None,
            "window_end_at": None,
            "project_expiry": None,
        }

    status = project.get("status")
    if status != "active":
        if not _positive_int(closed_seq):
            return {
                "status": "indeterminate",
                "reason": "closed project missing closed_sequence in journal state",
                "project": project_id,
                "window": [start_seq, end_seq],
                "started_sequence": started_seq,
                "closed_sequence": None,
                "window_end_at": None,
                "project_expiry": None,
            }
        if closed_seq <= end_seq:
            return {
                "status": "inactive",
                "reason": f"project {status} at sequence {closed_seq} before or during window",
                "project": project_id,
                "window": [start_seq, end_seq],
                "started_sequence": started_seq,
                "closed_sequence": closed_seq,
                "window_end_at": None,
                "project_expiry": None,
            }

    deadline = project.get("deadline")
    if not _finite_number(deadline):
        return {
            "status": "indeterminate",
            "reason": "project missing finite deadline in journal state",
            "project": project_id,
            "window": [start_seq, end_seq],
            "started_sequence": started_seq,
            "closed_sequence": closed_seq if _positive_int(closed_seq) else None,
            "window_end_at": None,
            "project_expiry": None,
        }
    expiry = _effective_expiry(state, project)

    # If the project was extended after window start, snapshot deadline alone cannot
    # establish whether the pre-extension deadline had already passed during the window.
    if project.get("extended"):
        ext_seq = project.get("extended_sequence")
        if not _positive_int(ext_seq) or ext_seq > start_seq:
            return {
                "status": "indeterminate",
                "reason": "project deadline was extended after window start; full event replay required",
                "project": project_id,
                "window": [start_seq, end_seq],
                "started_sequence": started_seq,
                "closed_sequence": closed_seq if _positive_int(closed_seq) else None,
                "window_end_at": None,
                "project_expiry": expiry,
            }

    # Check exact window-end timestamp if supplied in partial events.
    if by_seq is not None and end_seq in by_seq and _finite_number(by_seq[end_seq].get("at")):
        end_at = float(by_seq[end_seq]["at"])
        if end_at >= expiry:
            return {
                "status": "inactive",
                "reason": "project expired by window end",
                "project": project_id,
                "window": [start_seq, end_seq],
                "started_sequence": started_seq,
                "closed_sequence": closed_seq if _positive_int(closed_seq) else None,
                "window_end_at": end_at,
                "project_expiry": expiry,
            }
        return {
            "status": "active",
            "reason": "verified active across window from lifecycle bounds and window-end event time",
            "project": project_id,
            "window": [start_seq, end_seq],
            "started_sequence": started_seq,
            "closed_sequence": closed_seq if _positive_int(closed_seq) else None,
            "window_end_at": end_at,
            "project_expiry": expiry,
        }

    # Snapshot-only upper-bound check: journal timestamps are monotonic, so an upper bound
    # strictly below project_expiry proves the project did not expire during [start_seq, end_seq].
    if status == "active":
        snap_at = state.get("at")
        if not _finite_number(snap_at):
            return {
                "status": "indeterminate",
                "reason": "journal snapshot missing finite timestamp",
                "project": project_id,
                "window": [start_seq, end_seq],
                "started_sequence": started_seq,
                "closed_sequence": None,
                "window_end_at": None,
                "project_expiry": expiry,
            }
        snap_at = float(snap_at)
        if snap_at < expiry:
            return {
                "status": "active",
                "reason": "verified active across window from lifecycle bounds and snapshot expiry check",
                "project": project_id,
                "window": [start_seq, end_seq],
                "started_sequence": started_seq,
                "closed_sequence": None,
                "window_end_at": snap_at if end_seq == snapshot_seq else None,
                "project_expiry": expiry,
            }
        if end_seq == snapshot_seq:
            return {
                "status": "inactive",
                "reason": "project expired by window end",
                "project": project_id,
                "window": [start_seq, end_seq],
                "started_sequence": started_seq,
                "closed_sequence": None,
                "window_end_at": snap_at,
                "project_expiry": expiry,
            }
        return {
            "status": "indeterminate",
            "reason": "project expired by snapshot time and window end time is unavailable",
            "project": project_id,
            "window": [start_seq, end_seq],
            "started_sequence": started_seq,
            "closed_sequence": None,
            "window_end_at": None,
            "project_expiry": expiry,
        }

    # Closed AFTER end_seq: closed_at is a valid upper bound on window_end_at.
    closed_at = project.get("closed_at")
    if _finite_number(closed_at) and float(closed_at) < expiry:
        return {
            "status": "active",
            "reason": "verified active across window before later project closure",
            "project": project_id,
            "window": [start_seq, end_seq],
            "started_sequence": started_seq,
            "closed_sequence": closed_seq,
            "window_end_at": None,
            "project_expiry": expiry,
        }
    return {
        "status": "indeterminate",
        "reason": "cannot confirm project had not expired before window end without event timestamps",
        "project": project_id,
        "window": [start_seq, end_seq],
        "started_sequence": started_seq,
        "closed_sequence": closed_seq,
        "window_end_at": None,
        "project_expiry": expiry,
    }


def _idea_qualifying_keep_sequence(state: dict, idea: dict) -> int | None:
    """Return the sequence at which a house idea reached kept status on its current brief."""
    if any(
        isinstance(entry, dict) and (entry.get("seconded_out") or entry.get("steward_dropped"))
        for entry in idea.get("history", [])
    ):
        return None
    brief = idea.get("brief")
    if not isinstance(brief, dict) or "asked" not in brief:
        return None
    brief_seq = brief.get("sequence")
    if not _positive_int(brief_seq):
        return None
    if shelf_model.higher_since(state) is None:
        second = idea.get("second", {})
        if second.get("brief") == brief_seq and _positive_int(second.get("sequence")):
            return second["sequence"]
        return None
    kept = sorted(
        [entry for entry in idea.get("seconds", [])
         if entry.get("brief") == brief_seq and _positive_int(entry.get("sequence"))],
        key=lambda entry: entry["sequence"],
    )
    alone = idea.get("alone") == brief_seq
    seen_kinds: set[str] = set()
    for idx, entry in enumerate(kept, start=1):
        kind = entry.get("kind")
        if isinstance(kind, str):
            seen_kinds.add(kind)
        if idx >= shelf_model.KEEPS and (len(seen_kinds) >= shelf_model.KEEP_KINDS or alone):
            return entry["sequence"]
    return None


def _measure_bench_from_events(
    by_seq: dict[int, dict], start_seq: int, end_seq: int
) -> dict:
    """Replay full journal events to measure exact time below the two-idea house bench."""
    state: dict | None = None
    prior: list[dict] = []
    bench = _Bench()

    for seq in range(1, end_seq + 1):
        event = by_seq[seq]
        at_raw = event.get("at")
        at = float(at_raw) if _finite_number(at_raw) else None
        if seq >= start_seq:
            bench.advance(state, at, seq)
        state = record_mod.apply_event(state, event, prior_events=prior)
        prior.append(event)
        if seq >= start_seq and at is not None:
            bench.observe(state, at)

    return bench.report()


def measure_window(
    state: dict,
    start_seq: int,
    end_seq: int,
    *,
    project_id: str | None = None,
    events: list[dict] | None = None,
    _bench_override: dict | None = None,
) -> dict:
    """Measure Explorer runs by recorded launch, plus kept ideas and bench in the window."""
    start_seq, end_seq = _validate_window((start_seq, end_seq), "measurement")
    by_seq = _event_index(events)

    runs = state.get("life", {}).get("runs", {})
    explorer_run_ids: list[str] = []
    active_runs = 0
    input_tokens = 0
    output_tokens = 0
    cached_input_tokens = 0
    runs_with_io_usage = 0
    runs_with_cached_usage = 0
    missing_usage_run_ids: list[str] = []
    run_seconds = 0.0
    missing_elapsed_runs = 0

    for run_id, run in sorted(runs.items()):
        if not isinstance(run, dict):
            continue
        if "explore_generation" not in run:
            continue
        launched_seq = run.get("launched_sequence")
        if not _positive_int(launched_seq) or not (start_seq <= launched_seq <= end_seq):
            continue
        explorer_run_ids.append(run_id)
        if run.get("status") != "completed":
            active_runs += 1
            missing_usage_run_ids.append(run_id)
            missing_elapsed_runs += 1
            continue
        elapsed = run.get("elapsed_seconds")
        if _finite_number(elapsed) and elapsed >= 0:
            run_seconds += float(elapsed)
        else:
            missing_elapsed_runs += 1
        usage = run.get("usage")
        if (
            isinstance(usage, dict)
            and _finite_number(usage.get("input_tokens"))
            and _finite_number(usage.get("output_tokens"))
            and usage["input_tokens"] >= 0
            and usage["output_tokens"] >= 0
        ):
            input_tokens += int(usage["input_tokens"])
            output_tokens += int(usage["output_tokens"])
            runs_with_io_usage += 1
        else:
            missing_usage_run_ids.append(run_id)
        if (
            isinstance(usage, dict)
            and _finite_number(usage.get("cached_input_tokens"))
            and usage["cached_input_tokens"] >= 0
        ):
            cached_input_tokens += int(usage["cached_input_tokens"])
            runs_with_cached_usage += 1

    shelf = state.get("shelf", {})
    releases = 0
    covered_releases = 0
    covered_releases_for_project = 0
    published_rounds = 0
    for expedition in shelf.get("rounds", {}).values():
        if not isinstance(expedition, dict):
            continue
        closed_seq = expedition.get("closed_sequence")
        if not _positive_int(closed_seq) or not (start_seq <= closed_seq <= end_seq):
            continue
        if expedition.get("status") == "released":
            releases += 1
            covered_by = expedition.get("covered_by")
            if isinstance(covered_by, str):
                covered_releases += 1
                if project_id is not None and covered_by == project_id:
                    covered_releases_for_project += 1
        elif expedition.get("status") == "published":
            published_rounds += 1

    kept_idea_ids: list[str] = []
    reaching_kept_ids: list[str] = []
    for idea_id, idea in sorted(shelf.get("ideas", {}).items()):
        if not isinstance(idea, dict) or shelf_model.scale(idea) != "house":
            continue
        keep_seq = _idea_qualifying_keep_sequence(state, idea)
        shelved_seq = idea.get("shelved_sequence")
        if keep_seq is not None and _positive_int(shelved_seq) and start_seq <= shelved_seq <= end_seq:
            kept_idea_ids.append(idea_id)
        if keep_seq is not None and start_seq <= keep_seq <= end_seq:
            reaching_kept_ids.append(idea_id)

    if _bench_override is not None:
        bench = _bench_override
    elif _is_full_journal_events(by_seq, end_seq):
        bench = _measure_bench_from_events(by_seq, start_seq, end_seq)
    else:
        snap_at = state.get("at")
        snap_kept = (
            len(covered_research.kept_house_candidates(state, shelf, float(snap_at)))
            if isinstance(shelf, dict) and _finite_number(snap_at)
            else None
        )
        bench = {
            "observed": False,
            "complete": False,
            "uncertainty": ["full event history is required to measure the backstop"],
            "seconds_below_two": None,
            "max_continuous_seconds_below_two": None,
            "exceeded_backstop": None,
            "snapshot_kept_house_candidates": snap_kept,
        }

    _start_at, _end_at, _duration_seconds = _window_times(by_seq, start_seq, end_seq)

    return {
        "window": [start_seq, end_seq],
        "window_start_at": _start_at,
        "window_end_at": _end_at,
        "duration_seconds": _duration_seconds,
        "explorer_launches": len(explorer_run_ids),
        "explorer_run_ids": explorer_run_ids,
        "active_explorer_runs": active_runs,
        "releases": releases,
        "covered_releases": covered_releases,
        "covered_releases_for_project": covered_releases_for_project,
        "published_rounds": published_rounds,
        "tokens": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "reported_io_tokens": input_tokens + output_tokens,
            "cached_input_tokens": cached_input_tokens,
            "runs_with_io_usage": runs_with_io_usage,
            "runs_with_cached_usage": runs_with_cached_usage,
            "missing_usage_runs": len(missing_usage_run_ids),
            "missing_usage_run_ids": missing_usage_run_ids,
        },
        "explorer_run_seconds": round(run_seconds, 3),
        "explorer_run_minutes": round(run_seconds / 60.0, 4),
        "missing_elapsed_runs": missing_elapsed_runs,
        "kept_ideas_produced": len(kept_idea_ids),
        "kept_idea_ids": kept_idea_ids,
        "ideas_reaching_kept_in_window": len(reaching_kept_ids),
        "bench": bench,
    }


def build_report(
    state: dict,
    *,
    project_id: str,
    before: tuple[int, int],
    after: tuple[int, int],
    events: list[dict] | None = None,
    _replay_base: dict | None = None,
) -> dict:
    """Compare matched active-project before and after sequence windows.

    The status reader may supply its disposable verified state immediately
    before the older window. The replay consumes that state in place.
    """
    if not isinstance(state, dict):
        raise ValueError("journal state must be a JSON object")
    if not isinstance(project_id, str) or not project_id.strip():
        raise ValueError("project_id must be a non-empty string")
    before_start, before_end = _validate_window(before, "before")
    after_start, after_end = _validate_window(after, "after")
    if before_end >= after_start:
        raise ValueError("before window must strictly precede after window without overlap")
    if after_end - before_start + 1 > MAX_COVERED_SPAN:
        raise ValueError(
            f"covered-research windows span more than {MAX_COVERED_SPAN} sequences; use narrower windows")

    by_seq = _event_index(events)
    after_demand = {"status": "unavailable", "sample": None}
    admission_evidence = {"opening_delay_release_sequence": None, "after_demand": after_demand}
    if _is_full_journal_events(by_seq, after_end):
        replayed_act, replayed_bench = _replay_windows_single_pass(
            by_seq, project_id, {"before": (before_start, before_end), "after": (after_start, after_end)},
            admission_evidence=admission_evidence, replay_base=_replay_base,
        )
        before_act, after_act = replayed_act["before"], replayed_act["after"]
        before_bench_override, after_bench_override = replayed_bench["before"], replayed_bench["after"]
    else:
        before_act = project_active_in_window(state, project_id, before_start, before_end, events=events)
        after_act = project_active_in_window(state, project_id, after_start, after_end, events=events)
        before_bench_override = None
        after_bench_override = None

    for act, (win_start, win_end) in (
        (before_act, (before_start, before_end)),
        (after_act, (after_start, after_end)),
    ):
        act_start_at, _act_end_at, act_duration = _window_times(by_seq, win_start, win_end)
        if "window_start_at" not in act:
            act["window_start_at"] = act_start_at
        if "duration_seconds" not in act:
            act["duration_seconds"] = act_duration

    statuses = {before_act["status"], after_act["status"]}
    if statuses == {"active"}:
        match_status = "matched"
        matched = True
    elif "inactive" in statuses:
        match_status = "not_matched"
        matched = False
    else:
        match_status = "indeterminate"
        matched = False

    before_metrics = measure_window(
        state, before_start, before_end, project_id=project_id,
        events=None if before_bench_override is not None else events,
        _bench_override=before_bench_override,
    )
    after_metrics = measure_window(
        state, after_start, after_end, project_id=project_id,
        events=None if after_bench_override is not None else events,
        _bench_override=after_bench_override,
    )
    before_metrics["opening_delay_release_sequence"] = admission_evidence["opening_delay_release_sequence"]
    after_metrics["replayed_demand_block"] = after_demand
    if before_metrics.get("duration_seconds") is None:
        before_metrics["duration_seconds"] = before_act.get("duration_seconds")
        before_metrics["window_start_at"] = before_act.get("window_start_at")
    if after_metrics.get("duration_seconds") is None:
        after_metrics["duration_seconds"] = after_act.get("duration_seconds")
        after_metrics["window_start_at"] = after_act.get("window_start_at")
    before_duration = before_metrics.get("duration_seconds")
    after_duration = after_metrics.get("duration_seconds")

    before_io = before_metrics["tokens"]["reported_io_tokens"]
    after_io = after_metrics["tokens"]["reported_io_tokens"]
    io_reduction_pct = (
        (before_io - after_io) / before_io * 100.0 if before_io > 0 else None
    )
    # Use integer arithmetic for the verdict so display rounding can never admit a
    # result just below the 25% boundary (for example, 100000 -> 75001).
    meets_token_reduction = before_io > 0 and (before_io - after_io) * 4 >= before_io
    usage_complete = (
        before_metrics["tokens"]["missing_usage_runs"] == 0
        and after_metrics["tokens"]["missing_usage_runs"] == 0
    )
    fewer_launches = after_metrics["explorer_launches"] < before_metrics["explorer_launches"]

    reasons: list[str] = []
    if match_status == "indeterminate":
        gate_status = "indeterminate"
        if before_act["status"] != "active":
            reasons.append(f"before window: {before_act['reason']}")
        if after_act["status"] != "active":
            reasons.append(f"after window: {after_act['reason']}")
    elif match_status == "not_matched":
        gate_status = "not_matched"
        if before_act["status"] != "active":
            reasons.append(f"before window: {before_act['reason']}")
        if after_act["status"] != "active":
            reasons.append(f"after window: {after_act['reason']}")
    elif not usage_complete:
        gate_status = "indeterminate"
        reasons.append("incomplete Explorer token usage in one or both windows")
    elif before_io <= 0:
        gate_status = "indeterminate"
        reasons.append("before window has zero reported Explorer input+output tokens")
    elif before_metrics["covered_releases"] > 0:
        gate_status = "indeterminate"
        reasons.append("before window contains a covered-work release")
    elif before_metrics["opening_delay_release_sequence"] is not None:
        gate_status = "indeterminate"
        reasons.append("before window starts during a covered-work delay")
    elif (
        not after_metrics["bench"].get("observed")
        or not after_metrics["bench"].get("complete")
        or after_metrics["bench"].get("exceeded_backstop") is None
    ):
        gate_status = "indeterminate"
        reasons.append("after-window bench/backstop evidence is incomplete or uncertain")
    elif after_metrics["covered_releases"] == 0:
        gate_status = "indeterminate"
        reasons.append("after window has no covered-work release")
    elif before_duration is None or after_duration is None:
        gate_status = "indeterminate"
        reasons.append("verified wall-clock duration is unavailable for one or both windows")
    elif after_duration < before_duration:
        gate_status = "indeterminate"
        reasons.append(
            f"after window duration {after_duration}s is shorter than before window duration {before_duration}s"
        )
    else:
        if not fewer_launches:
            reasons.append(
                f"repeat Explorer launches did not decrease ({before_metrics['explorer_launches']} -> {after_metrics['explorer_launches']})"
            )
        if not meets_token_reduction:
            reasons.append(
                f"reported input+output token reduction {io_reduction_pct}% is below {MIN_TOKEN_REDUCTION_PCT}%"
            )
        if after_metrics["bench"]["exceeded_backstop"] is True:
            reasons.append(
                f"bench stayed below {BENCH_TARGET} kept ideas for {after_metrics['bench']['max_continuous_seconds_below_two']}s (> {BACKSTOP_SECONDS}s backstop)"
            )
        if reasons:
            gate_status = "not_met"
        elif after_demand["status"] != "observed":
            gate_status = "indeterminate"
            reasons.append("after window has no observed covered-work demand block")
        else:
            gate_status = "met"

    return {
        "format": REPORT_FORMAT,
        "project": project_id,
        "snapshot_sequence": state.get("sequence"),
        "matched_active_project": matched,
        "project_match": {
            "status": match_status,
            "before": before_act,
            "after": after_act,
        },
        "before": before_metrics,
        "after": after_metrics,
        "comparison": {
            "launch_delta": after_metrics["explorer_launches"] - before_metrics["explorer_launches"],
            "fewer_launches": fewer_launches,
            "io_token_delta": after_io - before_io,
            "io_token_reduction_pct": io_reduction_pct,
            "cached_token_delta": (
                after_metrics["tokens"]["cached_input_tokens"]
                - before_metrics["tokens"]["cached_input_tokens"]
            ),
            "run_minutes_delta": round(
                after_metrics["explorer_run_minutes"] - before_metrics["explorer_run_minutes"], 4
            ),
            "before_duration_seconds": before_duration,
            "after_duration_seconds": after_duration,
            "usage_complete": usage_complete,
        },
        "gate": {
            "status": gate_status,
            "met": gate_status == "met",
            "min_token_reduction_pct": MIN_TOKEN_REDUCTION_PCT,
            "reasons": reasons,
        },
    }
