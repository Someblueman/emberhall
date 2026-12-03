"""Queue independent reviews and deliver accepted commits, never private drafts."""
from __future__ import annotations

import fcntl
import json
from pathlib import Path
import re
import subprocess
import time

from .life import CONTROLLER
from .model import require

SOURCE_REPOSITORY = "Someblueman/emberhall"  # Current source URL; council history retains the former name.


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
    if (result.get("run") == run and result.get("contribution") == candidate.get("commit")
            and result.get("status") in {"integrated", "rejected", "conflict", "tests-failed"}):
        return result
    return None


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
        and item["argv"][0] == "integrate" and "--inspect" not in item["argv"]
        for item in jobs(record)))


REVIEW_PATHS = 25    # paths named in a review request
STALE_REVIEW_SECONDS = 72 * 3600
STALE_REVIEW_BATCH = 10
STALE_REVIEW_PENDING = "stale-review-pending.json"


def under_review(requests: dict, run: str) -> bool:
    return any(r.get("review_run") == run and r["status"] in {"pending", "assigned"}
               for r in requests.values())


class ReviewRequestOpened(ValueError):
    """A request arrived while the coordinator was closing a stale contribution."""


def expire_stale_reviews(record, private: Path, candidates: list[dict]) -> None:
    from .home import write_private
    from .integrate import save_result

    with (private / "integration.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        head = None
        for candidate in candidates[:STALE_REVIEW_BATCH]:
            run = candidate["run"]
            path = private / run / "integration.json"
            if path.exists():
                continue  # Preserve any work from an integrator that held the lock before us.

            def check(state: dict) -> None:
                if under_review(state["life"]["requests"], run):
                    raise ReviewRequestOpened

            # Keep the exact notice payload across retries. A final receipt is
            # made visible only after its matching journal notice is durable.
            pending = path.with_name(STALE_REVIEW_PENDING)
            try:
                if pending.exists():
                    receipt = json.loads(pending.read_text())
                else:
                    if head is None:
                        head = git(record.root, "rev-parse", "HEAD")
                    receipt = {"run": run, "actor": CONTROLLER, "base": head,
                               "contribution": candidate["commit"], "status": "rejected",
                               "reason": "Went unreviewed for 72 hours. Resubmit on current main if it still matters."}
                save_result(record, CONTROLLER, pending, receipt, "source-review-stale-" + run, check=check)
                pending.replace(path)
            except ReviewRequestOpened:
                pending.unlink(missing_ok=True)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                write_private(private / "source-review-error.json", {"at": time.time(), "run": run,
                    "error": type(error).__name__, "reason": str(error)[:500]})


def queue_review(record, private: Path) -> None:
    from .home import pending_contributions
    state = record.read()[0]
    if not enabled(state):
        return
    from .providers import review_queue_changed
    from .home import write_private
    from .staffing import review_slots
    changed = review_queue_changed(state)
    slots = review_slots(state)
    keeping_up = slots > 0
    if not keeping_up and integration_inflight(record, private):
        return
    def opened(requests: dict) -> int:
        # After the migration only the coordinator's own review requests fill the slots, so requests a resident
        # files cannot hold the queue (or, in staffing.review_room, the extra places) shut.
        return sum("review_run" in r and r["status"] in {"pending", "assigned"}
                   and (not keeping_up or r.get("resident") == CONTROLLER) for r in requests.values())

    requests = state["life"]["requests"]
    limit = max(1, slots)
    if not changed and opened(requests) >= limit:
        return  # Before the Steward's migration of 30 November, one review assignment at a time.
    runs = state["life"]["runs"]
    stale = {}
    if keeping_up:
        # Run IDs are random. Use the recorded completion order.
        candidates = sorted(pending_contributions(private), key=lambda c:
                            (runs.get(c["run"], {}).get("ended_sequence", 0), c["run"]), reverse=changed)
    else:
        candidates = sorted(pending_contributions(private), key=lambda c:
                            (not any(p.startswith("projects/") for p in c["paths"]), c["run"]))
    if changed:
        cutoff = time.time() - STALE_REVIEW_SECONDS
        for candidate in reversed(candidates):
            run = candidate["run"]
            item = runs.get(run, {})
            if item.get("status") != "completed" or item.get("ended_at", cutoff) >= cutoff:
                continue
            folder = private / run
            if (folder / "integration.json").exists():
                continue
            # A notice that already committed can finish its private receipt
            # even if a review request appeared after the notice.
            if under_review(requests, run) and not (folder / STALE_REVIEW_PENDING).exists():
                continue
            stale[run] = candidate
        if stale:
            expire_stale_reviews(record, private, list(stale.values()))
            requests = record.read()[0]["life"]["requests"]
    if opened(requests) >= limit:
        return
    for candidate in candidates:
        run = candidate["run"]
        if run in stale:
            continue
        item = state["life"]["runs"].get(run)
        if not item or item["status"] != "completed" or review_result(private, run):
            continue
        key = "source-review-" + run
        if key in requests or (keeping_up and under_review(requests, run)):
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
            "Read the finished task artifacts and actual changed source before acceptance. "
            "Own no implementation paths for this review. Check correctness, task ownership, privacy, "
            "and relevant acceptance evidence. If acceptable, use your fixed journal channel "
            f"integrate {run} --publish; this tests and merges into shared source. "
            "It waits its turn and runs the checks the change needs (for house source the full suite, "
            "often 10 to 20 minutes): stay with wait until its result arrives, because leaving cancels it "
            "if it has not started. If --inspect already shows an outcome, it was decided. "
            "The coordinator separately pushes accepted commits and records verified remote delivery. "
            "Do not claim publication from local integration. If unsuitable, use "
            f"integrate {run} --reject REASON to record a terminal refusal while preserving source. "
            "Preserve conflicts and failed checks; "
            "report concrete blockers and request bounded repairs with exclusive file ownership. "
            "If another reviewer already accepted it, replay the receipt rather than repeat tests. "
            "Leave a brief journal handoff and sleep after this bounded review; no redundant report file.")
        try:
            record.append("life", CONTROLLER, {"kind": "help", "request": key,
                "review_run": run, "reason": reason}, key)
        except ValueError as error:
            if not keeping_up:
                raise
            # One refused request must not stop the queue for every contribution behind it.
            write_private(private / "source-review-error.json", {"at": time.time(), "run": run,
                "error": type(error).__name__, "reason": str(error)[:500]})
            continue
        if not keeping_up:
            return
        state = record.read()[0]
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


def accepted_target(record, private: Path, state: dict) -> str | None:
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
    state = record.read()[0]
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
