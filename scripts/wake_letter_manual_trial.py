"""Read-only resident manual candidate for a disposable mailbox trial."""
import argparse
import hashlib
import re
import time

from house import wake_policy
from house.governance import canonical

MAX_MANUAL_BYTES = 64_000
SHARED_DUTIES = (
    "Use your assigned identity. Returning residents wake and read from their saved cursor. "
    "Follow each returned cursor and acknowledge only entries you have seen.",
    "Claim the current generation with a fresh token and a finite lease before editing. "
    "Work only on owned files. Finish with evidence and release unfinished claims before sleep.",
    "Route requests for help through the controller. A note alone does not wake another resident.",
)
ROLE_DUTIES = {
    "builder": (
        "Build and test the assigned milestone. Keep the checked files in the private room "
        "for the coordinator to preserve. Another resident reviews and integrates them."
    ),
    "reviewer": (
        "Review independent work. Inspect the exact contribution and run relevant checks "
        "before asking the trusted integration channel to publish. Preserve conflicts."
    ),
    "explorer": (
        "Follow the assigned research scope. During house focus, research house work only. "
        "Use supported read-only web tools, credit sources, and leave evidence on the idea shelf."
    ),
}


def build_manual(state, policy, role, full_text):
    """Build the manual and revision from a single verified state projection."""
    manual = {
        "role": role,
        "charter": state["rules"],
        "charter_revision": state["rule_revision"],
        "wake_prompt": policy["text"],
        "protected_limits": policy["protected_limits"],
        "shared_duties": SHARED_DUTIES,
        "role_duties": ROLE_DUTIES[role],
        "full_text": full_text,
    }
    revision = hashlib.sha256(canonical(manual)).hexdigest()
    return manual, revision


def retrieve(record, *, resident, run_id, role, full_text, policy_revision, rules_revision,
             manual_revision, now=None):
    """Bind a one-shot read to a trusted run and its controller-assigned role.

    The mailbox supplies resident, run_id and role. The request supplies only
    expected revisions and cannot select another assignment or a source path.
    """
    for revision in (policy_revision, rules_revision, manual_revision):
        if not re.fullmatch(r"[0-9a-f]{64}", revision):
            raise ValueError("expected a full SHA-256 revision")
    state = record.read_state()
    run = state["life"]["runs"].get(run_id)
    person = state["residents"].get(resident)
    if (not run or run["resident"] != resident or run["status"] != "active"
            or "launched_sequence" not in run or not person or not person["awake"]):
        raise ValueError("manual requires the assigned awake resident")
    policy = wake_policy.active_policy(state)
    if policy_revision != policy["revision"] or policy_revision != run["policy_revision"]:
        return {"status": "stale", "reason": "wake policy changed"}
    if rules_revision != state["rule_revision"]:
        return {"status": "stale", "reason": "active rules changed"}
    manual, revision = build_manual(state, policy, role, full_text)
    if revision != manual_revision:
        return {"status": "stale", "reason": "manual revision changed"}
    now = time.time() if now is None else now
    claims = [
        {"task": name, "generation": task["generation"], "until": task["until"]}
        for name, task in sorted(state["tasks"].items())
        if task["status"] == "claimed" and task["owner"] == resident and task["until"] > now
    ]
    answer = {
        "status": "ok",
        "resident": resident,
        "run": run_id,
        "through": state["sequence"],
        "policy_revision": policy_revision,
        "manual_revision": revision,
        "claims": claims,
        "manual": manual,
    }
    if len(canonical(answer)) > MAX_MANUAL_BYTES:
        return {"status": "too_large", "reason": "manual exceeds the trial response limit"}
    return answer

def command_arguments(actor, policy_revision, rules_revision, manual_revision):
    """Link arguments for a fixed-channel client once the command is installed."""
    return ["resident-manual", "--as", actor, "--wake-revision", policy_revision,
            "--rules-revision", rules_revision, "--manual-revision", manual_revision]

class ManualArguments(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(f"invalid manual request: {message}")


def parse_command(argv, assigned_actor):
    parser = ManualArguments(add_help=False, allow_abbrev=False)
    parser.add_argument("command", choices=("resident-manual",))
    parser.add_argument("--as", dest="actor", required=True)
    parser.add_argument("--wake-revision", required=True)
    parser.add_argument("--rules-revision", required=True)
    parser.add_argument("--manual-revision", required=True)
    args = parser.parse_args(argv)
    if args.actor != assigned_actor:
        raise ValueError("this mailbox belongs to another resident")
    return args
