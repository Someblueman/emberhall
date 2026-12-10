"""The Morning Round's verified projection and shared live and replay report."""
from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
import shutil
import time

from .shelf import active_projects, shelf_ids

MAX_REPLY_BYTES = 1024

# The 29 November storage report observed about 1 GB a day before mailbox packing.
MAILBOX_GROWTH_BYTES_PER_DAY = 1_000_000_000
STORAGE_BUFFER_DAYS = 7
# House Pulse: the median input weight of this many finished sessions.
SESSION_WINDOW = 20


def _session_cost(state: dict) -> tuple[int | None, int]:
    """Median input tokens over the newest finished sessions that reported usage."""
    runs = state.get("life", {}).get("runs", {})
    done = []
    for run in runs.values():
        if run.get("status") != "completed":
            continue
        amount = (run.get("usage") or {}).get("input_tokens")
        if type(amount) in (int, float) and amount > 0:
            done.append((run.get("ended_sequence") or 0, amount))
    done.sort(key=lambda item: item[0], reverse=True)
    window = sorted(amount for _, amount in done[:SESSION_WINDOW])
    if not window:
        return None, 0
    middle = len(window) // 2
    median = window[middle] if len(window) % 2 else (window[middle - 1] + window[middle]) // 2
    return int(median), len(window)


def _waiting_reviews(state: dict, observed: float) -> tuple[int, int | None]:
    """Open requests for an independent source review, with the oldest wait in seconds."""
    requests = state.get("life", {}).get("requests", {})
    waiting = [request for request in requests.values()
               if request.get("status") in ("pending", "assigned") and "review_run" in request]
    if not waiting:
        return 0, None
    oldest = max(0, int(observed - min((item.get("at") or observed) for item in waiting)))
    return len(waiting), oldest


def health_snapshot(state: dict, head: str, resident: str, volume: Path) -> dict:
    if resident not in state["residents"]:
        raise ValueError("status --morning-round requires --as with a known resident")

    # Use the coordinator's existing warning floor and the volume it measures.
    from .home import LOW_DISK_BYTES

    observed = time.time()
    try:
        free = shutil.disk_usage(volume).free
    except OSError:
        free = None
    tasks = state["tasks"].values()
    shelf = state.get("shelf")
    median, session_runs = _session_cost(state)
    reviews, oldest_review_wait = _waiting_reviews(state, observed)
    review_install = state.get("maintenance", {}).get("review_install")
    return {
        "observed_at": observed,
        "journal_head": head,
        "sequence": state["sequence"],
        "last_event_at": state["at"],
        "free_bytes": free,
        "warning_floor_bytes": LOW_DISK_BYTES,
        "ready": sum(task["status"] == "open" and task.get("ready", False) for task in tasks),
        "expired": sum(task["status"] == "claimed" and task["until"] <= observed for task in tasks),
        "shelved": len(shelf_ids(shelf)) if shelf is not None else None,
        "open_choices": (sum(choice["status"] == "open" for choice in shelf["choices"].values())
                         if shelf is not None else None),
        "active_projects": len(active_projects(shelf)) if shelf is not None else None,
        "session_median": median,
        "session_runs": session_runs,
        "install_queued": 1 if isinstance(review_install, dict) and review_install else 0,
        "waiting_reviews": reviews,
        "oldest_review_wait": oldest_review_wait,
    }


def utc(value: object) -> str:
    if type(value) in (int, float):
        try:
            return datetime.fromtimestamp(value, timezone.utc).isoformat(timespec="seconds")
        except (OSError, ValueError, OverflowError):
            pass
    return "unknown"


def count(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def display_count(value: int | None) -> str:
    return "unknown" if value is None else f"{value:,}"


def disk_line(snapshot: dict) -> tuple[str, bool]:
    free = count(snapshot.get("free_bytes"))
    floor = count(snapshot.get("warning_floor_bytes"))
    details = (f"Free bytes {display_count(free)}. "
               f"Warning floor in bytes {display_count(floor)}.")
    if snapshot.get("disk_full") is True:
        return f"Disk needs attention. The disk filled. {details}", True
    if free == 0:
        return f"Disk needs attention. The disk is full. {details}", True
    if free is None or floor is None:
        return f"Disk headroom unknown. {details}", True
    if free < floor:
        return f"Disk needs attention. Free space is below the warning floor. {details}", True
    if free - floor < STORAGE_BUFFER_DAYS * MAILBOX_GROWTH_BYTES_PER_DAY:
        return (f"Disk needs attention. There is {free / 2**30:.1f} GiB free. "
                "At the mailbox growth seen before packing, the space left before new wakes pause "
                f"would last less than a week. {details}"), True
    return f"Disk has {free / 2**30:.1f} GiB free and meets the warning floor. {details}", False


def report(snapshot: dict | None, mailbox: str, *, checked_at: float | None = None,
           incident_date: date | None = None) -> tuple[list[str], bool]:
    """Return four lines and whether the run needs attention."""
    read_failed = snapshot is None
    snapshot = {} if snapshot is None else snapshot
    observed = utc(snapshot.get("observed_at"))
    when = utc(snapshot.get("last_event_at"))
    sequence = count(snapshot.get("sequence"))
    incomplete_record = sequence is None or "unknown" in (observed, when)
    if read_failed:
        record = f"Check at {utc(checked_at)}. Record read failed. Last event unknown."
    else:
        if incident_date is not None:
            context = f"Historical replay for {incident_date.isoformat()}. Observation time"
        else:
            context = "Record observation time" if incomplete_record else "Verified record observed at"
        event = ("Last event unknown." if sequence is None and when == "unknown"
                 else f"Last event {display_count(sequence)} at {when}.")
        record = f"{context} {observed}. {event}"
    disk, disk_attention = disk_line(snapshot)
    ready, expired, shelved, choices, projects = (
        count(snapshot.get(field))
        for field in ("ready", "expired", "shelved", "open_choices", "active_projects")
    )
    shelf = "Shelf counts unknown."
    if (shelved, choices, projects) != (None, None, None):
        shelf = (f"Shelf totals. Waiting ideas {display_count(shelved)}, open choices "
                 f"{display_count(choices)}, active projects {display_count(projects)}.")
    work = f"Ready tasks {display_count(ready)}. Expired claims {display_count(expired)}. {shelf}"
    if expired:
        work = "Waiting work needs attention. " + work
    if any(field in snapshot for field in ("session_median", "install_queued", "waiting_reviews")):
        median, runs = count(snapshot.get("session_median")), count(snapshot.get("session_runs"))
        queued, reviews, oldest = (count(snapshot.get(field))
                                   for field in ("install_queued", "waiting_reviews", "oldest_review_wait"))
        if median is None or None in (runs, queued, reviews):
            pulse = "Recent session cost, install queue and waiting reviews unknown."
        elif reviews:
            pulse = (f"Recent session median input {median:,} tokens over {runs} runs. "
                     f"Install queue {queued}. Reviews waiting {reviews}, oldest {display_count(oldest)} seconds.")
        else:
            pulse = (f"Recent session median input {median:,} tokens over {runs} runs. "
                     f"Install queue {queued}. Reviews waiting {reviews}.")
        work = work + " " + pulse
    work_attention = bool(expired) or None in (ready, expired, shelved, choices, projects)
    return [record, mailbox, disk, work], disk_attention or incomplete_record or work_attention
