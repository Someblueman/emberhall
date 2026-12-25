"""Queue independent reviews and deliver accepted commits, never private drafts."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
import types

from .life import CONTROLLER
from .model import require
from .record import Record
from .review_clock import DEFAULT_REVIEW_LEASE_SECONDS, pending_review
from .review_probe_cache import ProbeCache

SOURCE_REPOSITORY = "Someblueman/emberhall"  # Current source URL; council history retains the former name.


def _readonly_state(record, state: dict | None = None) -> dict:
    """Verified state for read-only tick work, shared at one journal head.

    Uses the head-keyed mailbox state snapshot on a real Record. Cold fixtures,
    record stand-ins and tests that patch read_state to layer state over a fixed
    journal head fall back to record.read_state() so no stale cache is served.
    """
    if state is not None:
        return state
    reader = getattr(record, "read_state", None)
    if not callable(reader):
        raise AttributeError("record has no read_state")
    plain = (isinstance(record, Record)
             and isinstance(reader, types.MethodType)
             and getattr(reader, "__self__", None) is record
             and getattr(reader, "side_effect", None) is None
             and not type(reader).__module__.startswith("unittest.mock"))
    if plain:
        try:
            from . import mailbox
            snapshot = getattr(mailbox, "state_snapshot", None)
            if snapshot is not None:
                return snapshot(record)[0]
        except (AttributeError, TypeError):
            pass
    return reader()


def _clear_readonly_state(record) -> None:
    """Drop the shared snapshot only after a start has changed the house state."""
    try:
        record._mailbox_state_snapshot = None
    except (AttributeError, TypeError):
        pass


def enabled(state: dict) -> bool:
    from .maintenance import DELIVERY_SCOPE
    return DELIVERY_SCOPE in state.get("maintenance", {}).get("migrations", {})


def review_result(private: Path, run: str) -> dict | None:
    path = private / run / "integration.json"
    if not path.exists():
        return None
    try:
        result = json.loads(path.read_text())
        candidate = json.loads((private / run / "contribution.json").read_text())
    except (OSError, ValueError):
        return None  # A partial receipt cannot complete review or authorize publication.
    if not isinstance(result, dict) or not isinstance(candidate, dict):
        return None
    commit = candidate.get("commit")
    if (isinstance(commit, str) and commit
            and result.get("run") == run and result.get("contribution") == commit
            and result.get("status") in {"integrated", "rejected", "conflict", "tests-failed"}):
        return result
    return None


def sweep_expired_reviews(record, private: Path, *, state: dict | None = None) -> int:
    def due(state):
        observed = max(time.time(), state.get("at", 0))
        runs = state["life"]["runs"]
        # An assignment without a recorded deadline has no lease to expire.
        active = [run_id for run_id, item in runs.items()
                  if (review := pending_review(item)) is not None
                  and (deadline := review.get("deadline")) is not None and deadline <= observed]
        # A reviewer who stopped early returned the request to pending; once its
        # recorded deadline arrives without reassignment, expire that request too.
        pending = [assignment for key, request in state["life"]["requests"].items()
                   if request.get("status") == "pending"
                   and (assignment := request.get("review_assignment")) in runs
                   and runs[assignment].get("help_request") == key
                   and (deadline := request.get("review_deadline")) is not None
                   and deadline <= observed
                   and (review := runs[assignment].get("review")) is not None
                   and "outcome" not in review]
        return list(dict.fromkeys(active + pending))

    if not due(_readonly_state(record, state)):
        return 0
    with (private / "integration.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        expired = 0
        for assignment in due(_readonly_state(record)):
            try:
                receipt = record.append("life", CONTROLLER, {"kind": "review-expired", "run": assignment},
                                        f"home-review-{assignment}-expired")
            except ValueError as error:
                if str(error) != "source review already ended":
                    raise
                continue  # A run-finish could record expiry before this sweep writes.
            expired += not receipt["replayed"]
        return expired


def require_review_before_deadline(state: dict, target: str, actor: str) -> str | None:
    now = max(time.time(), state["at"])
    marked = any(request.get("review_run") == target and "lease_seconds" in request
                 and request.get("status") in {"pending", "assigned"}
                 for request in state["life"]["requests"].values())
    for assignment, run in state["life"]["runs"].items():
        if run.get("review", {}).get("target") != target:
            continue
        marked = True
        review = pending_review(run)
        if (review is not None and run["status"] == "active" and now < review["deadline"]
                and run["resident"] == actor):
            return assignment
    if marked:
        raise ValueError("source review deadline reached or reviewer has no live assignment")
    return None


def review_evidence_wait(record, state: dict, run: str, *, fresh: bool = False) -> str | None:
    """Check a stopped run's inspection input, bypassing caches at admission."""
    from .integrate import contribution_source, probe_inspection_diff
    if state["life"]["runs"].get(run, {}).get("status") != "completed":
        return "Contribution source is unavailable."
    try:
        workspace, report = contribution_source(record, run, state, fresh=fresh)
    except (OSError, ValueError, subprocess.SubprocessError):
        return "Contribution source is unavailable."
    try:
        probe_inspection_diff(workspace, report, fresh=fresh)
    except (OSError, subprocess.SubprocessError):
        return "Contribution diff is unavailable for inspection."
    return None


_queue_review_observers = ContextVar("queue_review_observers", default=(None, None, None, None))


@contextmanager
def queue_review_observers(probe, observe_state, *, scan_deferred=None, discover_pending=None):
    """Share tick-local review decisions and observe the queue's input state."""
    token = _queue_review_observers.set((probe, observe_state, scan_deferred, discover_pending))
    try:
        yield
    finally:
        _queue_review_observers.reset(token)


PREREQUISITE_WAIT = "Waiting for the exact earlier change to be independently accepted into shared source."


def source_prerequisite_pending(record, state: dict, run: str) -> bool:
    prerequisite = state.get("life", {}).get("runs", {}).get(run, {}).get("source_prerequisite")
    if prerequisite is None:
        return False
    earlier = state["life"]["runs"].get(prerequisite["run"], {})
    result = review_result(record.common / "house-home", prerequisite["run"])
    if not result or earlier.get("status") != "completed" or result["status"] != "integrated":
        return True
    reviewer = result.get("actor")
    target = result.get("candidate_head", "")
    source = prerequisite["source"]
    test_exit = result.get("test_exit")
    if (not isinstance(reviewer, str) or reviewer not in state["residents"] or reviewer == earlier["resident"]
            or result["contribution"] != source or type(test_exit) is not int or test_exit != 0
            or not isinstance(target, str) or not re.fullmatch(r"[0-9a-f]{40}", target)
            or result.get("canonical_commit", target) != target):
        return True
    try:
        return not (ancestor(record.root, target, "refs/heads/main") and ancestor(record.root, source, target))
    except (OSError, ValueError, subprocess.SubprocessError):
        return True


def review_target(item: dict, tasks: dict) -> str | None:
    """Find the stopped contribution named directly or by an unfinished review task."""
    if "review_run" in item:
        return item["review_run"]
    task = tasks.get(item.get("task"), {})
    if task.get("status") in {"open", "claimed"}:
        return task.get("review_run")
    return None


def active_reviewers(state: dict, *, at: float | None = None) -> dict[str, str]:
    """Return each contribution's earliest active assigned reviewer."""
    life = state.get("life", {})
    runs = life.get("runs", {})
    tasks = state.get("tasks", {})
    first: dict[str, dict] = {}
    now = max(time.time(), state.get("at", 0)) if at is None else at

    def remember(target: str | None, run: dict) -> None:
        if target is None or run.get("status") != "active":
            return
        if "review" in run:
            review = pending_review(run)
            if review is None or now >= review["deadline"]:
                return
        if target not in first or run["started_sequence"] < first[target]["started_sequence"]:
            first[target] = run

    for request in life.get("requests", {}).values():
        if request["status"] == "assigned":
            remember(review_target(request, tasks), runs.get(request.get("run"), {}))
    for run in runs.values():
        if run["status"] != "active":
            continue
        if "review" in run:
            remember(run["review"]["target"], run)
        elif "task" in run:
            remember(review_target(run, tasks), run)
    return {target: run["resident"] for target, run in first.items()}


def deferred_reviews(record, state: dict, at: float, *, evidence_wait=None) -> dict:
    """Derive scheduler waits from completed attempts and current source availability."""
    from .providers import help_backoff_changed
    if evidence_wait is None:
        evidence_wait = review_evidence_wait
    backoff = help_backoff_changed(state)
    life = state.get("life", {})
    pending = {key: item["review_run"] for key, item in life.get("requests", {}).items()
               if item["status"] == "pending" and "review_run" in item}
    if not pending:
        return {}
    attempts = {}
    if backoff:
        for run in life["runs"].values():
            key = run.get("help_request")
            if key in pending and run["status"] != "active":
                count, last_end = attempts.get(key, (0, 0))
                attempts[key] = count + 1, max(last_end, run["ended_at"])
    reviewers = active_reviewers(state)
    deferred = {}
    for key, target in pending.items():
        if target in reviewers:
            deferred[key] = {"review_run": target, "status": "waiting",
                             "reason": "This change already has an active reviewer."}
            continue
        if source_prerequisite_pending(record, state, target):
            deferred[key] = {"review_run": target, "status": "blocked", "reason": PREREQUISITE_WAIT}
            continue
        if not backoff:
            continue
        if review_result(record.common / "house-home", target):
            continue
        count, last_end = attempts.get(key, (0, 0))
        detail = {"review_run": target, "attempts": count}
        if count >= 2:
            retry_at = last_end + 3 * 3600 * (2 ** min(count - 2, 3))
            if at < retry_at:
                deferred[key] = {**detail, "status": "waiting", "retry_at": retry_at}
                continue
        if reason := evidence_wait(record, state, target):
            deferred[key] = {**detail, "status": "blocked", "reason": reason}
    return deferred


def integration_busy(private: Path) -> bool:
    """Probe kernel ownership, not the persistent lock filename."""
    with (private / "integration.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False


def integration_inflight(record, private: Path) -> bool:
    from .mailbox_jobs import jobs
    return integration_busy(private) or ((private / "jobs").exists() and any(
        item["status"] in {"queued", "running"} and item["argv"]
        and item["argv"][0] == "integrate"
        and not {"--inspect", "--finding"}.intersection(item["argv"])
        for item in jobs(record)))


REVIEW_PATHS = 25    # paths named in a review request
STALE_REVIEW_SECONDS = 72 * 3600
STALE_REVIEW_BATCH = 10
STALE_REVIEW_PENDING = "stale-review-pending.json"
STALE_REASON = "Went unreviewed for 72 hours. Resubmit on current main if it still matters."
ALREADY_IN_MAIN = "Already in shared source."
REVIEW_RETRY_PREFIX = "source-review-retry-"
_PRESENT_PROBE_ATTEMPTS = ProbeCache()
# A source-review help nobody ever took has no review_deadline and no lease to
# sweep, so it can hold a review slot forever. Close it out of the pending slot
# once it is older than this, so the 72-hour stale close can write its receipt.
NEVER_TAKEN_REVIEW_SECONDS = 48 * 3600
NEVER_TAKEN_REASON = ("Never taken for review after 48 hours with no active reviewer; "
                      "closed from the pending slot so the stale close can proceed.")


def under_review(requests: dict, run: str) -> bool:
    return any(r.get("review_run") == run and r["status"] in {"pending", "assigned"}
               for r in requests.values())


class ReviewClosureChanged(ValueError):
    """A review opened or main moved before an automatic closure was recorded."""


def close_review(record, private: Path, candidate: dict, head: str, reason: str) -> None:
    """Use the same terminal rejection receipt for both automatic closures."""
    from .home import write_private
    from .integrate import save_result

    run = candidate["run"]
    path = private / run / "integration.json"
    if path.exists():
        return  # The integration lock protects any receipt already there.
    pending = path.with_name(STALE_REVIEW_PENDING)
    try:
        if pending.exists():
            receipt = json.loads(pending.read_text())
        else:
            receipt = {"run": run, "actor": CONTROLLER, "base": head, "contribution": candidate["commit"],
                       "status": "rejected", "reason": reason}
        already_present = receipt["reason"] == ALREADY_IN_MAIN

        def check(state: dict) -> None:
            if under_review(state["life"]["requests"], run) or run in active_reviewers(state):
                raise ReviewClosureChanged
            if already_present and git(record.root, "rev-parse", "refs/heads/main") != receipt["base"]:
                raise ReviewClosureChanged

        request = ("source-review-present-" if already_present else "source-review-stale-") + run
        # Finish an interrupted notice with the same payload before exposing the receipt.
        save_result(record, CONTROLLER, pending, receipt, request, check=check)
        pending.replace(path)
    except ReviewClosureChanged:
        pending.unlink(missing_ok=True)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        write_private(private / "source-review-error.json", {"at": time.time(), "run": run,
            "error": type(error).__name__, "reason": str(error)[:500]})


def expire_stale_reviews(record, private: Path, candidates: list[dict]) -> None:
    with (private / "integration.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        head = git(record.root, "rev-parse", "HEAD")
        for candidate in candidates[:STALE_REVIEW_BATCH]:
            close_review(record, private, candidate, head, STALE_REASON)


def stale_review_copy(folder: Path, cutoff: float) -> bool:
    """Preserve the review window measured from publication after recovery."""
    try:
        recovered_at = json.loads((folder / "contribution.json").read_text()).get("recovered_at")
    except (OSError, ValueError, AttributeError):
        return False
    return recovered_at is None or (type(recovered_at) in (int, float) and recovered_at < cutoff)


def unchanged_main(record, state: dict, candidate: dict, *, main: str | None = None) -> str | None:
    """Return the exact main commit only if a clean merge produces its tree."""
    from .integrate import contribution_source, merge_preview

    run = candidate["run"]
    if not state["life"]["runs"][run].get("source_head"):
        return None
    try:
        if main is None:
            main = git(record.root, "rev-parse", "--verify", "refs/heads/main")
        workspace, report = contribution_source(record, run, state)
        if report["commit"] != candidate["commit"]:
            return None
        status, output, _ = merge_preview(record.root, workspace, main, report["commit"])
        tree = git(record.root, "rev-parse", main + "^{tree}")
        if status == "clean" and output.partition("\n")[0] == tree:
            return main
    except (OSError, ValueError, subprocess.SubprocessError):
        return None  # An unavailable preview leaves the contribution for review.
    return None


def automatic_reviews(requests: dict) -> dict:
    """Find the latest coordinator request for each source contribution."""
    latest = {}
    order = {}
    for key, request in requests.items():
        target = request.get("review_run")
        if target is None or request.get("resident") != CONTROLLER:
            continue
        if key == "source-review-" + target:
            attempt = 0
        elif key.startswith(REVIEW_RETRY_PREFIX) and key[len(REVIEW_RETRY_PREFIX):].isdecimal():
            attempt = int(key[len(REVIEW_RETRY_PREFIX):])
        else:
            continue
        if attempt > order.get(target, -1):
            latest[target] = request
            order[target] = attempt
    return latest


def automatic_review_key(record, private: Path, state: dict, candidate: dict,
                         previous: dict | None) -> str | None:
    """Keep old outcomes and open a fresh request when a review can be retried."""
    if previous and previous["status"] in {"pending", "assigned"}:
        return None
    run = candidate["run"]
    runs = state["life"]["runs"]
    folder = private / run
    approved = prepared_approval(state, candidate, folder / "integration.json")
    if approved:
        from .integrate import prepared_is_stale
        try:
            stale = prepared_is_stale(record, approved, git(record.root, "rev-parse", "HEAD"))
        except (OSError, subprocess.SubprocessError):
            return None
        if not stale:
            return None  # Its tested checkout can still finish the same approval.
    if previous and previous["status"] == "expired":
        expired = runs.get(previous.get("review_assignment"), {})
        if expired.get("status") != "completed":
            return None
        return REVIEW_RETRY_PREFIX + str(expired["started_sequence"])
    if previous and previous.get("resolution") == ALREADY_IN_MAIN:
        # A crash or a moved main can interrupt creation of the terminal receipt
        # after the pending help is resolved. Re-evaluate the candidate normally.
        previous_key = next((key for key, item in state["life"]["requests"].items()
                             if item is previous), previous.get("request"))
        resolution = (state["receipts"].get(f"source-review-present-{previous_key}-resolved")
                      if previous_key is not None else None)
        if resolution is not None:
            return REVIEW_RETRY_PREFIX + str(resolution)
    if approved:
        return REVIEW_RETRY_PREFIX + str(runs[approved["review_assignment"]]["started_sequence"])
    # A fresh reviewer can stop after archiving the obsolete receipt and
    # before writing a new one. The old approval still explains the retry.
    archived = [runs[receipt["review_assignment"]]["started_sequence"]
                for path in folder.glob("integration-stale-*.json")
                if (receipt := prepared_approval(state, candidate, path))]
    if archived:
        return REVIEW_RETRY_PREFIX + str(max(archived))
    return "source-review-" + run if previous is None else None


def prepared_approval(state: dict, candidate: dict, path: Path) -> dict | None:
    from .integrate import review_decision_recorded

    try:
        receipt = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if (isinstance(receipt, dict) and receipt.get("status") == "prepared"
            and receipt.get("run") == candidate["run"] and receipt.get("contribution") == candidate["commit"]
            and all(isinstance(receipt.get(key), str) for key in
                    ("base", "candidate_head", "review_assignment"))
            and review_decision_recorded(state, receipt, "approved")):
        return receipt
    return None


def close_never_taken_reviews(record, state: dict) -> int:
    """Close never-taken source-review helps out of the pending review slot.

    A pending help with no review_assignment never received a run, so it has no
    review_deadline for sweep_expired_reviews and blocks the 72-hour stale close
    via under_review. Resolving it through help-resolved frees the slot and lets
    the stale close write its rejection receipt. The contribution is never deleted.
    Returns how many requests were closed.
    """
    # Both the request age and the observation are journal times, so compare
    # them directly; wall-clock time would look ancient against replay fixtures.
    # Without a journal observation time age cannot be proven, so skip.
    observed = state.get("at")
    if not isinstance(observed, (int, float)):
        return 0
    cutoff = observed - NEVER_TAKEN_REVIEW_SECONDS
    reviewers = active_reviewers(state)
    closed = 0
    for key, request in list(state["life"]["requests"].items()):
        if (request.get("status") != "pending" or "review_run" not in request
                or "review_assignment" in request):
            continue
        created = request.get("at")
        if not isinstance(created, (int, float)) or created > cutoff:
            continue
        if request["review_run"] in reviewers:
            continue
        try:
            record.append("life", CONTROLLER,
                          {"kind": "help-resolved", "request": key,
                           "reason": NEVER_TAKEN_REASON},
                          f"source-review-never-taken-{key}-closed")
        except ValueError:
            continue  # Already resolved or expired by a concurrent pass.
        closed += 1
    return closed


def _main_head(record) -> str | None:
    root = getattr(record, "root", None)
    if root is None:
        return None  # Without a source repository no presence decision is possible.
    try:
        # Symlink-safe loose-ref fast path with Git fallback for packed or complex refs.
        from .watch_recovery import main_ref_revision

        loose = main_ref_revision(root, getattr(record, "common", None))
        if loose is not None:
            return loose
    except (OSError, ValueError):
        pass
    try:
        return git(root, "rev-parse", "--verify", "refs/heads/main")
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def close_pending_present_review(record, private: Path, state: dict, candidates: list[dict]) -> bool:
    """Free one untouched automatic review place backed by a fresh presence check."""
    requests = state["life"]["requests"]
    reviewers = active_reviewers(state)
    assigned = {item.get("review_run") for item in requests.values() if item["status"] == "assigned"}
    by_run = {candidate["run"]: candidate for candidate in candidates}
    main = None
    probed = False
    for run, request in automatic_reviews(requests).items():
        if (request["status"] != "pending" or "review_assignment" in request
                or run in reviewers or run in assigned):
            continue
        key = next((item_key for item_key, item in requests.items() if item is request), None)
        if key is None:
            continue  # Without the request key there is no safe help to resolve.
        terminal = review_result(private, run)
        present = terminal is not None and (
            terminal["status"] == "integrated" or terminal.get("reason") == ALREADY_IN_MAIN)
        candidate = by_run.get(run)
        if not present:
            if (probed or candidate is None or not isinstance(candidate["commit"], str)
                    or (private / run / "integration.json").exists()):
                continue
            if main is None:
                main = _main_head(record)
                if main is None:
                    probed = True
                    continue
            attempt = (str(private / run), main + ":" + candidate["commit"])
            if _PRESENT_PROBE_ATTEMPTS.lookup(attempt):
                continue
            # Bound the extra Git work to one merge preview per tick. Recent
            # attempts only defer probes. They never supply a closure decision.
            probed = True
            _PRESENT_PROBE_ATTEMPTS.store(attempt)
            if (source_prerequisite_pending(record, state, run)
                    or unchanged_main(record, state, candidate, main=main) is None):
                continue

        def check(current: dict) -> None:
            live = current["life"]["requests"]
            if (live.get(key) != request or run in active_reviewers(current)
                    or any(item.get("review_run") == run and item["status"] == "assigned"
                           for item in live.values())):
                raise ReviewClosureChanged
            if present:
                if review_result(private, run) != terminal:
                    raise ReviewClosureChanged
            elif _main_head(record) != main:
                raise ReviewClosureChanged

        with (private / "integration.lock").open("a+b") as lock:
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                record.append("life", CONTROLLER,
                              {"kind": "help-resolved", "request": key, "reason": ALREADY_IN_MAIN},
                              f"source-review-present-{key}-resolved", check=check)
            except (BlockingIOError, ReviewClosureChanged):
                continue
            if not present:
                close_review(record, private, candidate, main, ALREADY_IN_MAIN)
        return True
    return False


def queue_review(record, private: Path) -> None:
    from .daughter_policy import profile
    from .home import pending_contributions
    state = _readonly_state(record)
    probe, observe_state, scan_deferred, discover_pending = _queue_review_observers.get()
    if observe_state is not None:
        observe_state(state)
    if not enabled(state):
        return
    evidence_wait = probe or review_evidence_wait
    delivery_note = ("The accepted commit stays in Reedbank's local main. " if profile(state) is not None
                     else "The coordinator separately pushes accepted commits and records verified remote delivery. "
                          "Do not claim publication from local integration. ")

    def scan(state):
        at = max(time.time(), state.get("at", 0))
        if scan_deferred is not None:
            return scan_deferred(record, state, at)
        return deferred_reviews(record, state, at, evidence_wait=evidence_wait)

    if sweep_expired_reviews(record, private, state=state):
        state = _readonly_state(record)
    if close_never_taken_reviews(record, state):
        state = _readonly_state(record)
    from .providers import help_backoff_changed, review_queue_changed
    from .home import write_private
    from .staffing import review_slots
    changed = review_queue_changed(state)
    backoff = help_backoff_changed(state)
    slots = review_slots(state)
    keeping_up = slots > 0
    if not keeping_up and integration_inflight(record, private):
        return
    deferred = {}

    def opened(requests: dict) -> int:
        # After the migration only the coordinator's own review requests fill the slots, so requests a resident
        # files cannot hold the queue (or, in staffing.review_room, the extra places) shut.
        return sum("review_run" in r and r["status"] in {"pending", "assigned"}
                   and (not keeping_up or r.get("resident") == CONTROLLER)
                   and (r["status"] == "assigned" or key not in deferred)
                   for key, r in requests.items())

    requests = state["life"]["requests"]
    limit = max(1, slots)
    if not changed:
        deferred = scan(state)
        if opened(requests) >= limit:
            return  # Before the Steward's migration of 30 November, one review assignment at a time.
    candidates = (discover_pending(private, state, skip_unreadable=backoff)
                  if discover_pending is not None
                  else pending_contributions(private, skip_unreadable=backoff))
    if changed:
        if close_pending_present_review(record, private, state, candidates):
            state = _readonly_state(record)
            requests = state["life"]["requests"]
        deferred = scan(state)
    automatic = automatic_reviews(requests)
    reviewers = active_reviewers(state)
    runs = state["life"]["runs"]
    closing = {}
    if keeping_up:
        # Run IDs are random. Use the recorded completion order.
        candidates.sort(key=lambda c: (runs.get(c["run"], {}).get("ended_sequence", 0), c["run"]), reverse=changed)
    else:
        candidates.sort(key=lambda c: (not any(p.startswith("projects/") for p in c["paths"]), c["run"]))
    if changed:
        cutoff = time.time() - STALE_REVIEW_SECONDS
        for candidate in reversed(candidates):
            run = candidate["run"]
            item = runs.get(run, {})
            if item.get("status") != "completed":
                continue
            folder = private / run
            if (folder / "integration.json").exists():
                continue
            # A notice that already committed can finish its private receipt
            # even if a review request appeared after the notice.
            if (folder / STALE_REVIEW_PENDING).exists():
                closing[run] = candidate
            # The completion time is not the age of a review that had to wait for a prerequisite.
            elif ("source_prerequisite" not in item and item.get("ended_at", cutoff) < cutoff
                  and not under_review(requests, run) and run not in reviewers
                  and automatic.get(run, {}).get("status") != "expired"
                  and automatic.get(run, {}).get("resolution") != ALREADY_IN_MAIN
                  and stale_review_copy(folder, cutoff)):
                closing[run] = candidate
        if closing:
            expire_stale_reviews(record, private, list(closing.values()))
            requests = _readonly_state(record)["life"]["requests"]
    if opened(requests) >= limit:
        return
    already_present = 0
    for candidate in candidates:
        run = candidate["run"]
        if run in closing:
            continue
        item = state["life"]["runs"].get(run)
        if not item or item["status"] != "completed" or review_result(private, run):
            continue
        if run in reviewers or ((keeping_up or backoff) and under_review(requests, run)):
            continue
        key = automatic_review_key(record, private, state, candidate, automatic.get(run))
        if key is None or key in requests:
            continue
        if source_prerequisite_pending(record, state, run):
            continue
        if backoff and evidence_wait(record, state, run):
            continue
        if changed and not (private / run / "integration.json").exists():
            main = unchanged_main(record, state, candidate)
            if main is not None:
                with (private / "integration.lock").open("a+b") as lock:
                    try:
                        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        continue  # Leave this candidate for the next pass and keep filling review slots.
                    close_review(record, private, candidate, main, ALREADY_IN_MAIN)
                already_present += 1
                if already_present >= STALE_REVIEW_BATCH:
                    return
                continue
        # Steward, 3 December: one contribution touching 2,758 files made this request longer than the
        # journal allows, and the queue stopped there for two days. Name a few paths; inspect lists them all.
        paths = candidate["paths"]
        named = json.dumps(paths[:REVIEW_PATHS]) + (
            f" and {len(paths) - REVIEW_PATHS} more (inspect lists them all)" if len(paths) > REVIEW_PATHS else "")
        reason = (
            f"Independently review stopped contribution {run}, commit {candidate['commit']}, "
            f"paths {named}. You are not its author. "
            f"First use integrate {run} --inspect via your fixed journal channel; "
            "use --inspect --path EXACT-CHANGED-PATH for bounded committed text. "
            "Check review_findings for advisory evidence from earlier reviewers. "
            "Verify gaps, and make your own decision from the changed source and task evidence. "
            f"If interrupted, save checked paths with integrate {run} --finding SUMMARY "
            "--finding-for BASE:CONTRIBUTION --paths EXACT-CHANGED-PATH. "
            "Own no implementation paths for this review. Check correctness, task ownership, privacy, "
            "and relevant acceptance evidence. If acceptable and all changes are new Markdown task reports "
            f"in evidence/native-residents/, run integrate {run} --publish directly. "
            # The Steward, 30 November: a report about one task is that task's finish artifact under
            # evidence/native-residents/. Reviewers used to reject correct contributions for a missing
            # docs/README.md index line (journal sequence 181244). Say where a task report is filed.
            "A task report under evidence/native-residents/ is that task's finish artifact and is never "
            "listed in docs/README.md; only a new lasting document under docs/ needs an index line there. "
            f"The worker applies its "
            f"usual acceptance checks. For other acceptable changes, run integrate {run} first to test and "
            "seal a verification receipt. The full house suite often takes 10 to 20 minutes. "
            f"After a passing reviewed result, run integrate {run} --publish. Publication reuses the sealed "
            "receipt with a spot check when the plan allows. If publication runs the full checks again, "
            "record its verification note. Stay with wait until each result arrives. Leaving can cancel "
            "a queued action. If --inspect shows a terminal decision, replay its receipt. "
            + delivery_note + "If unsuitable, use "
            f"integrate {run} --reject REASON to record a terminal refusal while preserving source. "
            "Preserve conflicts and failed checks; "
            "report concrete blockers and request bounded repairs with exclusive file ownership. "
            "Leave a brief journal handoff and sleep after this bounded review; no redundant report file.")
        if key.startswith(REVIEW_RETRY_PREFIX) and key != "source-review-" + run:
            sequence = key[len(REVIEW_RETRY_PREFIX):]
            reason = f"Fresh review following journal sequence {sequence}. " + reason
        if "recovered_at" in candidate:
            reason = f"Recovered review copy published at Unix time {candidate['recovered_at']}. " + reason
        try:
            record.append("life", CONTROLLER, {"kind": "help", "request": key,
                "review_run": run, "reason": reason, "lease_seconds": DEFAULT_REVIEW_LEASE_SECONDS}, key)
        except ValueError as error:
            if not keeping_up:
                raise
            # One refused request must not stop the queue for every contribution behind it.
            write_private(private / "source-review-error.json", {"at": time.time(), "run": run,
                "error": type(error).__name__, "reason": str(error)[:500]})
            continue
        if not keeping_up:
            return
        state = _readonly_state(record)
        requests = state["life"]["requests"]
        if opened(requests) >= limit:    # counted afresh: others may have written meanwhile
            return


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                          check=True, timeout=60).stdout.strip()


def ancestor(root: Path, earlier: str, later: str) -> bool:
    result = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", earlier, later],
                            capture_output=True, timeout=60)
    require(result.returncode in (0, 1), "source ancestry is unavailable")
    return result.returncode == 0


DELIVERY_INDEX_NAME = "source-delivery-index.json"


def _delivery_index_path(private: Path) -> Path:
    return private / DELIVERY_INDEX_NAME


def _runs_fingerprint(state: dict) -> str:
    runs = state.get("life", {}).get("runs", {})
    rows = sorted([run, str(item.get("resident", "")), str(item.get("ended_sequence", ""))]
                  for run, item in runs.items() if item.get("status") == "completed")
    residents = sorted(str(name) for name in state.get("residents", {}).keys())
    digest = hashlib.sha256(json.dumps({"runs": rows, "residents": residents},
                                       sort_keys=True).encode("utf-8"))
    return digest.hexdigest()


def _receipts_fingerprint(private: Path) -> str:
    rows = []
    try:
        entries = sorted(os.scandir(private), key=lambda e: e.name)
    except OSError:
        return ""
    for folder in entries:
        for name in ("integration.json", "contribution.json"):
            try:
                stat = os.stat(os.path.join(folder.path, name))
            except OSError:
                continue
            rows.append([folder.name, name, stat.st_size, stat.st_mtime_ns])
    digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode("utf-8"))
    return digest.hexdigest()


def _load_delivery_index(private: Path) -> dict | None:
    try:
        data = json.loads(_delivery_index_path(private).read_text())
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(data, dict) or data.get("version") != 1:
        return None
    target = data.get("accepted_target")
    if target is not None and not (isinstance(target, str) and re.fullmatch(r"[0-9a-f]{40}", target)):
        return None
    if not isinstance(data.get("main_head"), str) or not isinstance(data.get("runs_fp"), str) \
            or not isinstance(data.get("receipts_fp"), str):
        return None
    return data


def _store_delivery_index(private: Path, *, main_head: str, runs_fp: str,
                          receipts_fp: str, accepted_target: str | None) -> None:
    try:
        payload = {"version": 1, "main_head": main_head, "runs_fp": runs_fp,
                   "receipts_fp": receipts_fp, "accepted_target": accepted_target}
        path = _delivery_index_path(private)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(payload))
        tmp.replace(path)
    except (OSError, TypeError, ValueError):
        pass  # The index is an optimisation; a lost write only costs the next poll.


def accepted_target(record, private: Path, state: dict) -> str | None:
    try:
        main_head = git(record.root, "rev-parse", "--verify", "refs/heads/main")
    except (OSError, ValueError, subprocess.SubprocessError):
        main_head = None
    if main_head is not None:
        runs_fp = _runs_fingerprint(state)
        receipts_fp = _receipts_fingerprint(private)
        index = _load_delivery_index(private)
        if index is not None and index["main_head"] == main_head \
                and index["runs_fp"] == runs_fp and index["receipts_fp"] == receipts_fp:
            return index["accepted_target"]
        target = _accepted_target_full(record, private, state)
        _store_delivery_index(private, main_head=main_head, runs_fp=runs_fp,
                              receipts_fp=receipts_fp, accepted_target=target)
        return target
    return _accepted_target_full(record, private, state)


def _accepted_target_full(record, private: Path, state: dict) -> str | None:
    history = git(record.root, "rev-list", "refs/heads/main").splitlines()
    candidates = []
    for run, item in state["life"]["runs"].items():
        if item["status"] != "completed":
            continue
        result = review_result(private, run)
        if not result or result["status"] != "integrated":
            continue
        require(result.get("actor") in state["residents"] and result["actor"] != item["resident"],
                "accepted source needs an independent resident")
        target = result.get("candidate_head", result.get("canonical_commit"))
        require(isinstance(target, str) and re.fullmatch(r"[0-9a-f]{40}", target),
                "invalid accepted source commit")
        require(target in history, "accepted source is outside main history")
        anchors = [result[key] for key in ("candidate_head", "canonical_commit") if key in result]
        require(all(anchor == target for anchor in anchors), "inconsistent accepted source anchors")
        candidates.append((target, result))
    # Only the newest acceptance can authorize a push. Older historical receipts
    # need not meet today's test-receipt format and must not strand newer work.
    if candidates:
        target, result = min(candidates, key=lambda item: history.index(item[0]))
        if "candidate_head" in result:
            require(result.get("test_exit") == 0 and ancestor(record.root, result["contribution"], target),
                    "accepted source lacks passing tests or contribution ancestry")
        else:
            require(result["actor"] == state.get("council", {}).get("authorized_by"),
                    "curated source requires the recorded owner operator")
        return target
    return None


def approved_remote(root: Path) -> str:
    allowed = {f"https://github.com/{SOURCE_REPOSITORY}", f"https://github.com/{SOURCE_REPOSITORY}.git",
               f"git@github.com:{SOURCE_REPOSITORY}.git"}
    require(git(root, "remote", "get-url", "--all", "origin") in allowed and
            git(root, "remote", "get-url", "--push", "--all", "origin") in allowed,
            "source publication remote differs from the approved repository")
    return SOURCE_REPOSITORY


def deliver(record, private: Path) -> dict | None:
    """A failed/lost push retries the same accepted SHA; never force or push HEAD."""
    state = _readonly_state(record)
    if not enabled(state):
        return None
    with (private / "integration.lock").open("a+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(git(record.root, "symbolic-ref", "HEAD") == "refs/heads/main", "source branch is not main")
        target = accepted_target(record, private, state)
        if target is None:
            return None
        request = "source-delivered-" + target
        if request in state["receipts"]:
            return {"commit": target, "already_recorded": True}
        repository = approved_remote(record.root)
        def remote_head():
            values = git(record.root, "ls-remote", "origin", "refs/heads/main").split()
            require(len(values) == 2 and re.fullmatch(r"[0-9a-f]{40}", values[0])
                    and values[1] == "refs/heads/main", "remote main is unavailable")
            return values[0]
        remote = remote_head()
        if remote != target and not ancestor(record.root, target, remote):
            require(ancestor(record.root, remote, target), "remote main diverged; preserve both histories")
            git(record.root, "push", "origin", target + ":refs/heads/main")
            remote = remote_head()
        require(remote == target or ancestor(record.root, target, remote), "remote delivery was not verified")
        result = {"commit": target, "remote_main": remote, "repository": repository}
        record.append("say", CONTROLLER, {"text": "house-source-delivery-v1 " + json.dumps(result)}, request)
        return result
