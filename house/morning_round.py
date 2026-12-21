"""The Morning Round's verified projection and shared live and replay report."""
from __future__ import annotations

from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import time

from .shelf import active_projects, shelf_ids

MAX_REPLY_BYTES = 1024

# Checkpoint export metadata is small; bound every read the same way the
# export path bounds it (house.checkpoint.META_LIMIT).
CHECKPOINT_META_LIMIT = 256_000
_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_META_NAME = re.compile(r"^evidence/house-checkpoint-([0-9]+)-([A-Za-z0-9-]+)\.json$")
_PRIVATE_BUNDLE = re.compile(r"^\.git/house-home/checkpoints/([0-9a-f]{64})/checkpoint\.bundle$")
_PUBLIC_BUNDLE = re.compile(r"^evidence/house-checkpoint-([0-9]+)-([A-Za-z0-9-]+)\.bundle$")

# The 29 November storage report observed about 1 GB a day before mailbox packing.
MAILBOX_GROWTH_BYTES_PER_DAY = 1_000_000_000
STORAGE_BUFFER_DAYS = 7

# A waiting source review is overdue once it has waited longer than this.
# The council ratification window is 24 hours, and anything older is stuck.
REVIEW_OVERDUE_SECONDS = 24 * 60 * 60


def session_cost(state: dict) -> tuple[int | float | None, int]:
    """Median reported total and coverage within the recent finish window."""
    from .pulse import recent_session_inputs

    usage = recent_session_inputs(state)
    return usage["median_total_tokens"], usage["total_reported_sessions"]


def _waiting_reviews(state: dict) -> list[dict] | None:
    """Open independent source reviews, or None when the history is missing."""
    requests = state.get("life", {}).get("requests")
    if requests is None:
        return None
    return [request for request in requests.values()
            if request.get("status") in ("pending", "assigned") and "review_run" in request]


def review_wait(state: dict, observed: float) -> tuple[int | None, int | None]:
    """Open independent source reviews and the oldest wait in seconds.

    This two-value shape is a contract: existing review-queue tools unpack
    exactly these two values. Overdue counts use overdue_reviews instead.
    """
    waiting = _waiting_reviews(state)
    if waiting is None:
        return None, None
    if not waiting:
        return 0, None
    oldest = max(0, int(observed - min(item["at"] for item in waiting)))
    return len(waiting), oldest


def overdue_reviews(state: dict, observed: float) -> int | None:
    """Waiting source reviews older than the overdue threshold, or None."""
    waiting = _waiting_reviews(state)
    if waiting is None:
        return None
    waits = [max(0, int(observed - item["at"])) for item in waiting]
    return sum(1 for wait in waits if wait > REVIEW_OVERDUE_SECONDS)


def expired_reviews(state: dict) -> int:
    """Count recorded assignment expiries, including reviews returned to the queue."""
    runs = state.get("life", {}).get("runs", {})
    return sum("expired_at" in run.get("review", {}) for run in runs.values())


def covered_measures(state: dict, at: float) -> dict:
    """Covered-work delay, Explorer launches, and reported Explorer tokens."""
    unknown: dict = {
        "active": None, "remaining_seconds": None, "releases": None,
        "launches": None, "tokens": None,
    }
    try:
        shelf = state.get("shelf")
        if not isinstance(shelf, dict):
            return unknown
        rounds = shelf.get("rounds", {})
        if not isinstance(rounds, dict):
            return unknown
        from .covered_research import delay_status

        delay = delay_status(state, at)
        releases = sum(1 for item in rounds.values()
                       if isinstance(item, dict) and isinstance(item.get("covered_by"), str))
        launches = len(rounds)
        runs = state.get("life", {}).get("runs", {})
        if not isinstance(runs, dict):
            return unknown
        tokens, reported = 0, 0
        for run in runs.values():
            if not isinstance(run, dict) or "explore_generation" not in run:
                continue
            if run.get("status") != "completed":
                continue
            usage = run.get("usage", {})
            total = usage.get("total_tokens") if isinstance(usage, dict) else None
            if type(total) is int and total >= 0:
                tokens += total
                reported += 1
        if delay is None:
            active, remaining = 0, 0
        else:
            active = 1 if delay.get("active") else 0
            remaining = int(delay.get("remaining_seconds", 0)) if active else 0
        return {
            "active": active, "remaining_seconds": remaining, "releases": releases,
            "launches": launches, "tokens": tokens if reported else None,
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        return unknown


def _evidence_dir(volume: Path) -> Path | None:
    """Checkout evidence directory for pinned checkpoint metadata.

    ``status --morning-round`` passes the git common dir (``.git``), so the
    checkout root is its parent; tests and room-local probes pass the root.
    """
    for base in (volume, volume.parent):
        try:
            candidate = base / "evidence"
            if candidate.is_dir():
                return candidate
        except OSError:
            return None
    return None


def _checkpoint_document(body: bytes, pinned: str, filename: str | None,
                         sequence: int, at: float, house_id: str, name: str) -> dict | None:
    """Validate one journal-pinned checkpoint export's metadata bytes.

    The pin (a finished task's artifact digest) plus internal consistency
    with this house and journal establish the claim. A filename alone or a
    self-asserting ``restored_exact_state_and_events`` flag cannot.
    """
    if not body or len(body) > CHECKPOINT_META_LIMIT:
        return None
    if hashlib.sha256(body).hexdigest() != pinned:
        return None
    try:
        document = json.loads(body)
    except ValueError:
        return None
    if not isinstance(document, dict):
        return None
    events = document.get("events")
    if type(events) is not int or not 0 < events <= sequence:
        return None
    head, anchor = document.get("head"), document.get("anchor")
    if not (isinstance(head, str) and _HEX40.match(head) and isinstance(anchor, str) and _HEX40.match(anchor)):
        return None
    if document.get("house_id") != house_id:
        return None
    if "name" in document and document["name"] != name:
        return None
    receipt = document.get("restore_receipt")
    if not isinstance(receipt, dict):
        return None
    if receipt.get("events") != events or receipt.get("head") != head or receipt.get("anchor") != anchor:
        return None
    if document.get("restored_exact_state_and_events") is not True:
        return None
    bundle_sha = document.get("bundle_sha256")
    if not (isinstance(bundle_sha, str) and _HEX64.match(bundle_sha)):
        return None
    bundle = document.get("bundle")
    if not isinstance(bundle, str):
        return None
    private, public = _PRIVATE_BUNDLE.match(bundle), _PUBLIC_BUNDLE.match(bundle)
    if filename is None:
        # The checkpoint.json pointer carries the newest export's bytes but no
        # key of its own; its bundle path must still follow the export protocol.
        if private is None and (public is None or int(public.group(1)) != events):
            return None
    else:
        match = _META_NAME.match(filename)
        if match is None or int(match.group(1)) != events:
            return None
        suffix = match.group(2)
        if _HEX64.match(suffix):
            if private is None or private.group(1) != suffix:
                return None
        elif public is None or public.group(1) != str(events) or public.group(2) != suffix:
            return None
    try:
        first = datetime.fromisoformat(str(document.get("first_event_utc")))
        last = datetime.fromisoformat(str(document.get("last_event_utc")))
    except ValueError:
        return None
    if first > last:
        return None
    last_at = last.timestamp()
    try:
        if last_at > at:
            return None
    except (OverflowError, ValueError):
        return None
    return {"events": events, "age": int(at - last_at), "head": head, "ts": last_at}


def checkpoint_measures(state: dict, volume: Path) -> dict:
    """Newest journal-verified checkpoint prefix, or unknowns.

    Candidates are done-task artifact pins naming export metadata. Each
    pinned file is read from the checkout and validated; the winner is the
    longest verified prefix, never the latest finish, so a delayed older
    export cannot displace a newer one. Any failure yields unknown.
    """
    unknown: dict = {"last_checkpoint_events": None, "last_checkpoint_age": None}
    try:
        sequence = state.get("sequence")
        at = state.get("at")
        house_id = state.get("house_id")
        name = state.get("name")
        tasks = state.get("tasks")
        if type(sequence) is not int or type(at) not in (int, float) or not isinstance(house_id, str) \
                or not isinstance(name, str) or not isinstance(tasks, dict):
            return unknown
        evidence_dir = _evidence_dir(volume)
        if evidence_dir is None:
            return unknown
        best: dict | None = None
        for task in tasks.values():
            if not isinstance(task, dict) or task.get("status") != "done":
                continue
            artifacts = task.get("artifacts")
            if not isinstance(artifacts, dict):
                continue
            for filename, pin in artifacts.items():
                if not isinstance(filename, str) or not isinstance(pin, dict):
                    continue
                pinned = pin.get("sha256")
                if not isinstance(pinned, str):
                    continue
                is_meta = _META_NAME.match(filename) is not None
                if filename != "evidence/checkpoint.json" and not is_meta:
                    continue
                try:
                    with (evidence_dir / Path(filename).name).open("rb") as source:
                        body = source.read(CHECKPOINT_META_LIMIT + 1)
                except OSError:
                    continue
                document = _checkpoint_document(body, pinned, filename if is_meta else None,
                                                sequence, float(at), house_id, name)
                if document is None:
                    continue
                if best is None or (document["events"], document["ts"], document["head"]) > \
                        (best["events"], best["ts"], best["head"]):
                    best = document
        if best is None:
            return unknown
        return {"last_checkpoint_events": best["events"], "last_checkpoint_age": best["age"]}
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return unknown


def review_clock_measures(state: dict) -> dict:
    """Last-30 Review Clock aggregates, or unknowns when the state cannot be measured."""
    unknown: dict = {
        "total": None, "decided": None, "expired": None, "pending": None,
        "share_without_decision": None, "median_hours_to_decision": None,
        "builder_wait_hours": None,
    }
    try:
        from .review_clock_status import measure

        report = measure(state)
    except (ValueError, KeyError, TypeError):
        return unknown
    return {
        "total": report["total"],
        "decided": report["decided"],
        "expired": report["expired"],
        "pending": report["pending"],
        "share_without_decision": report["share_without_decision"],
        "median_hours_to_decision": report["median_hours_to_decision"],
        "builder_wait_hours": report["builder_wait_hours"],
    }


def health_snapshot(state: dict, head: str, resident: str, volume: Path, *,
                    session_usage: dict | None = None) -> dict:
    if resident not in state["residents"]:
        raise ValueError("status --morning-round requires --as with a known resident")

    # Use the coordinator's existing warning floor and the volume it measures.
    from .disk_pace import pace_snapshot
    from .home import LOW_DISK_BYTES
    from .pulse import recent_session_inputs

    observed = time.time()
    try:
        free = shutil.disk_usage(volume).free
    except OSError:
        free = None
    disk_pace = pace_snapshot(volume, observed_at=observed, free_bytes=free, floor_bytes=LOW_DISK_BYTES)["token"]
    tasks = state["tasks"].values()
    shelf = state.get("shelf")
    inputs = recent_session_inputs(state) if session_usage is None else session_usage
    reviews, oldest_review_wait = review_wait(state, observed)
    overdue_review_count = overdue_reviews(state, observed)
    expired_review_count = expired_reviews(state)
    clock = review_clock_measures(state)
    covered = covered_measures(state, observed)
    checkpoint = checkpoint_measures(state, volume)
    review_install = state.get("maintenance", {}).get("review_install")
    return {
        "observed_at": observed,
        "sequence": state["sequence"],
        "last_event_at": state["at"],
        "free_bytes": free,
        "warning_floor_bytes": LOW_DISK_BYTES,
        "disk_pace": disk_pace,
        "ready": sum(task["status"] == "open" and task.get("ready", False) for task in tasks),
        "expired": sum(task["status"] == "claimed" and task["until"] <= observed for task in tasks),
        "shelved": len(shelf_ids(shelf)) if shelf is not None else None,
        "open_choices": (sum(choice["status"] == "open" for choice in shelf["choices"].values())
                         if shelf is not None else None),
        "active_projects": len(active_projects(shelf)) if shelf is not None else None,
        "session_median": inputs["median_input_tokens"],
        "session_runs": inputs["reported_sessions"],
        "session_finished": inputs["finished_sessions"],
        "median_session_tokens": inputs["median_total_tokens"],
        "runs_sampled": inputs["total_reported_sessions"],
        "session_bounds": ([inputs["first_finish_sequence"], inputs["last_finish_sequence"]]
                           if inputs["finished_sessions"] else None),
        "install_queued": 1 if isinstance(review_install, dict) and review_install else 0,
        "waiting_reviews": reviews,
        "oldest_review_wait": oldest_review_wait,
        "overdue_reviews": overdue_review_count,
        "expired_reviews": expired_review_count,
        "review_clock_total": clock["total"],
        "review_clock_decided": clock["decided"],
        "review_clock_pending": clock["pending"],
        "review_clock_share": clock["share_without_decision"],
        "review_clock_median_hours": clock["median_hours_to_decision"],
        "review_clock_builder_wait_hours": clock["builder_wait_hours"],
        "covered_active": covered["active"],
        "covered_remaining": covered["remaining_seconds"],
        "covered_releases": covered["releases"],
        "explorer_launches": covered["launches"],
        "explorer_tokens": covered["tokens"],
        "last_checkpoint_events": checkpoint["last_checkpoint_events"],
        "last_checkpoint_age": checkpoint["last_checkpoint_age"],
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


def display_count(value: int | float | None) -> str:
    if type(value) is float and value.is_integer():
        value = int(value)
    return "unknown" if type(value) not in (int, float) or not value >= 0 else f"{value:,}"


def _pace_note(token: object) -> str | None:
    from .disk_pace import parse_pace_token

    parsed = parse_pace_token(token)
    if parsed is None:
        return "Recent pace unknown."
    if parsed["status"] == "warn":
        return (f"At recent {parsed['span_hours']}h pace, headroom reaches floor in "
                f"~{parsed['hours_to_floor']}h (conditional on recent pace).")
    if parsed["status"] == "ok":
        return f"Recent {parsed['span_hours']}h pace steady."
    labels = {
        "none": "no history",
        "short": "short history",
        "gap": "sampling gap",
        "stale": "stale history",
        "reset": "history reset",
    }
    return f"Recent pace unknown ({labels.get(parsed['reason'], 'unavailable')})."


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
    fixed_low = free - floor < STORAGE_BUFFER_DAYS * MAILBOX_GROWTH_BYTES_PER_DAY
    if "disk_pace" not in snapshot:
        if fixed_low:
            return (f"Disk needs attention. There is {free / 2**30:.1f} GiB free. "
                    "At the mailbox growth seen before packing, the space left before new wakes pause "
                    f"would last less than a week. {details}"), True
        return f"Disk has {free / 2**30:.1f} GiB free and meets the warning floor. {details}", False

    from .disk_pace import parse_pace_token

    token = snapshot.get("disk_pace")
    parsed = parse_pace_token(token)
    pace_warn = parsed is not None and parsed["status"] == "warn"
    note = _pace_note(token)
    if fixed_low:
        return (f"Disk needs attention. There is {free / 2**30:.1f} GiB free. "
                "At the mailbox growth seen before packing, the space left before new wakes pause "
                f"would last less than a week. {note} {details}"), True
    if pace_warn:
        return (f"Disk needs attention. There is {free / 2**30:.1f} GiB free. "
                f"{note} {details}"), True
    return f"Disk has {free / 2**30:.1f} GiB free and meets the warning floor. {note} {details}", False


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
    review_read_missing = "waiting_reviews" in snapshot and count(snapshot["waiting_reviews"]) is None
    overdue = None
    if any(field in snapshot for field in ("session_median", "install_queued", "waiting_reviews",
                                             "expired_reviews", "overdue_reviews")):
        median = display_count(snapshot.get("session_median"))
        runs, finished = (count(snapshot.get(field)) for field in ("session_runs", "session_finished"))
        queued, reviews, oldest, overdue = (count(snapshot.get(field))
                                            for field in ("install_queued", "waiting_reviews", "oldest_review_wait",
                                                          "overdue_reviews"))
        coverage = f"{display_count(runs)} runs"
        if finished is not None:
            coverage = f"{display_count(runs)} of {finished} finished sessions reporting"
        work += f" Recent session median input {median} tokens ({coverage})."
        if "median_session_tokens" in snapshot:
            total = display_count(snapshot["median_session_tokens"])
            sampled = display_count(count(snapshot.get("runs_sampled")))
            denominator = f" of {finished}" if "session_bounds" in snapshot and finished is not None else ""
            work += f" Median total {total} tokens over {sampled}{denominator} reporting sessions."
        bounds = snapshot.get("session_bounds")
        if isinstance(bounds, list) and len(bounds) == 2 and all(count(n) is not None for n in bounds):
            work += f" Finish sequences {bounds[0]}–{bounds[1]}."
        age = f", oldest {display_count(oldest)} seconds, overdue {display_count(overdue)}" if reviews else ""
        work += f" Install queue {display_count(queued)}. Reviews waiting {display_count(reviews)}{age}."
        expired_review_count = count(snapshot.get("expired_reviews"))
        if expired_review_count is None:
            expired_review_count = 0
        work += f" Expired review assignments {display_count(expired_review_count)}."
        clock_total = count(snapshot.get("review_clock_total"))
        clock_decided = count(snapshot.get("review_clock_decided"))
        share = snapshot.get("review_clock_share")
        median_hours = snapshot.get("review_clock_median_hours")
        wait_hours = snapshot.get("review_clock_builder_wait_hours")
        if clock_total is not None and clock_decided is not None:
            share_text = f"{share:.0%}" if type(share) in (int, float) else "unknown"
            median_text = f"{median_hours:.2f} hours" if type(median_hours) in (int, float) else "unknown"
            wait_text = f"{wait_hours:.2f} hours" if type(wait_hours) in (int, float) else "unknown"
            work += (f" Review clock last {display_count(clock_total)}: "
                     f"{display_count(clock_decided)} decided, {share_text} without decision, "
                     f"median {median_text}, builder wait {wait_text}.")
        else:
            work += " Review clock unknown."
        covered_active = count(snapshot.get("covered_active"))
        covered_releases = count(snapshot.get("covered_releases"))
        launches = count(snapshot.get("explorer_launches"))
        if covered_active is not None and launches is not None:
            remaining = count(snapshot.get("covered_remaining"))
            hold = f"hold {display_count(remaining)} seconds" if covered_active else "no hold"
            tokens = display_count(count(snapshot.get("explorer_tokens")))
            work += (f" Covered {hold}, {display_count(covered_releases)} covered releases, "
                     f"{display_count(launches)} Explorer launches, {tokens} tokens.")
        else:
            work += " Covered unknown."
    if "last_checkpoint_events" in snapshot:
        checkpoint_events = count(snapshot["last_checkpoint_events"])
        checkpoint_age = count(snapshot.get("last_checkpoint_age"))
        if checkpoint_events is not None and checkpoint_age is not None:
            work += (f" Last verified checkpoint {display_count(checkpoint_events)}"
                     f" events, {display_count(checkpoint_age)} seconds old.")
        else:
            work += " Last verified checkpoint unknown."
    work_attention = bool(expired) or bool(overdue) or review_read_missing or None in (ready, expired, shelved, choices, projects)
    return fit_lines([record, mailbox, disk, work], attention=disk_attention or incomplete_record or work_attention), disk_attention or incomplete_record or work_attention


def _lines_bytes(lines: list[str]) -> int:
    return sum(len(line.encode("utf-8")) for line in lines) + max(0, len(lines) - 1)


def fit_lines(lines: list[str], attention: bool = False, *, limit: int = MAX_REPLY_BYTES) -> list[str]:
    """Trim reply lines to fit the byte limit, always terminating.

    Every pass strictly shortens or drops at least one line, so a failure
    marker that stays in the reply cannot keep an oversized reply looping
    forever: detail shrinks until the marker lines alone fit, and the marker
    itself is shortened as the last resort. Returns new lines; never mutates
    the input list.
    """
    out = list(lines)
    if _lines_bytes(out) <= limit:
        return out

    def marker(line: str) -> bool:
        # Lines carrying the failure signal stay until detail is gone.
        return "needs attention" in line or "unknown" in line

    while _lines_bytes(out) > limit:
        if not out:
            out = ["The run needs attention: reply trimmed to fit the size limit."]
            break
        droppable = [i for i, line in enumerate(out) if not marker(line)]
        pool = droppable or list(range(len(out)))
        if max(len(out[i]) for i in pool) <= 1:
            # No droppable progress left: trim the longest line overall
            # (a marker) so the total keeps shrinking instead of stalling.
            pool = list(range(len(out)))
        index = max(pool, key=lambda i: len(out[i]))
        line = out[index]
        if len(line) <= 1:
            out[index] = ""
        else:
            out[index] = line[: (len(line) + 1) // 2].rstrip() or line[:1]
    if _lines_bytes(out) > limit and attention:
        # The failure marker itself is still too long: keep one short marker.
        out = ["The run needs attention: reply trimmed to fit the size limit."]
    return out
