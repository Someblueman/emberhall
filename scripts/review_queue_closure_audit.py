"""Audit early source-review closures in a verified journal window."""

import json
from dataclasses import dataclass
from itertools import islice

from house.life import CONTROLLER
from scripts.review_queue_live_comparison import require


TERMINAL_PREFIXES = ("source-review-stale-", "source-review-present-")
INTEGRATION_NOTICE = "house-integration-v1 "


@dataclass(frozen=True)
class Assignment:
    target: str
    request: str | None
    deadline: float | None

    def live_at(self, at):
        return self.deadline is None or at < self.deadline


def _terminal_target(event):
    for prefix in TERMINAL_PREFIXES:
        if event["id"].startswith(prefix):
            target = event["id"][len(prefix):]
            notice = event["data"].get("text", "")
            require(notice.startswith(INTEGRATION_NOTICE), "missing automatic review closure notice")
            receipt = json.loads(notice[len(INTEGRATION_NOTICE):])
            require(isinstance(receipt, dict) and receipt.get("run") == target
                    and receipt.get("status") == "rejected", "invalid automatic review closure notice")
            return target
    return None


def audit(record, first, last):
    """Return the closure part of the safety evidence for inclusive bounds.

    The trusted host supplies a Record, whose read verifies the journal and
    returns its state and full event history at a single head. This audit
    neither needs the mailbox archive nor observes source readability. A host
    collector must bind this window to the installed runtime separately.
    """
    require(type(first) is int and type(last) is int and 1 <= first <= last,
            "expected inclusive journal sequence bounds")
    state, events, head = record.read()
    require(head and len(events) == state["sequence"] and last <= len(events),
            "verified journal does not cover the requested window")

    life = state["life"]
    requests, runs, tasks = life["requests"], life["runs"], state["tasks"]

    def bound_target(item):
        # A later finish changes task status but preserves the review target.
        return item.get("review_run") or tasks.get(item.get("task"), {}).get("review_run")

    active = {}
    observed_assignments = set()
    early_assignments = set()
    violation_sequences = []
    closures = 0
    for seq, event in enumerate(islice(events, last), 1):
        at = event["at"]
        if seq == first:
            observed_assignments.update(run for run, assignment in active.items() if assignment.live_at(at))
        if event["actor"] != CONTROLLER:
            continue
        data = event["data"]
        kind = data.get("kind") if event["op"] == "life" else None
        run = data.get("run")
        request = data.get("help_request")
        affected = []

        if kind == "run-start":
            review = runs[run].get("review", {})
            target = review.get("target") or bound_target(requests.get(request, {})) or bound_target(data)
            if target:
                active[run] = Assignment(target, request, review.get("deadline"))
                if seq >= first:
                    observed_assignments.add(run)
        elif kind == "run-finish":
            active.pop(run, None)
        elif kind == "review-decided":
            active = {key: assignment for key, assignment in active.items()
                      if assignment.target != data["target"]}
        elif kind == "review-expired":
            closures += seq >= first
            deadline = runs[run]["review"]["deadline"]
            if at < deadline:
                affected.append(run)
            active.pop(run, None)
        elif kind == "help-resolved":
            request = data["request"]
            if bound_target(requests[request]):
                closures += seq >= first
                affected = [key for key, assignment in active.items()
                            if assignment.request == request and assignment.live_at(at)]
        elif event["op"] == "say" and (target := _terminal_target(event)) is not None:
            closures += seq >= first
            affected = [key for key, assignment in active.items()
                        if assignment.target == target and assignment.live_at(at)]

        if seq >= first and affected:
            early_assignments.update(affected)
            violation_sequences.append(seq)

    return {"journal_head": head, "window": [first, last],
            "review_assignments_observed": len(observed_assignments),
            "closure_events_observed": closures,
            "assigned_reviews_closed_early": len(early_assignments),
            "violation_sequences": violation_sequences}
