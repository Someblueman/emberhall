"""Reedbank's one-time owner authorization and journaled run limits."""
from __future__ import annotations

import re
from types import MappingProxyType

from . import council
from .governance import canonical, digest
from .model import require

REEDBANK = "0f2f93d7-37a9-49b2-9745-3e14829015b3"
REEDBANK_FOUNDATION = "cda48e97bc19afafc0c73fcc00860956b6a669ee"
KNOWN_DAUGHTERS = MappingProxyType({REEDBANK: (REEDBANK_FOUNDATION, council.APPROVED_HOUSE)})
OP = "daughter-bootstrap"
OPERATOR = "reedbank-steward"
PROFILE = MappingProxyType({
    "concurrent_runs": 1, "runs_per_day": 50, "agent": "codex",
    "inbox": False, "publish": False, "council_bell": False,
})
FLAGS = ("resident_names", "resident_returns", "room_growth", "workspace_layout")
PROTECTED = {"house/daughter.py", "house/daughter_home.py", "house/daughter_policy.py"}
CHECKPOINT_EVENTS = 23
IDLE_FOCUS = "reedbank-improve"
IDLE_SECONDS = 20 * 60
PARENT_LINK = "parent-journal.json"
# Everything the runtime's own enforcement and packaging rest on, including wake_policy.PROTECTED_FILES
# (listed here by name to avoid an import cycle; a test keeps the two in step).
REVIEW_PROTECTED = frozenset(PROTECTED | {"house/" + name + ".py" for name in (
    "life", "home", "staffing", "watch", "runtime", "renovation", "maintenance", "owner_upgrade", "wake_policy",
    "model", "record", "governance", "providers", "council", "steward", "resident_client", "mailbox",
    "mailbox_jobs", "resident_actions", "opencode_tool", "test_sandbox", "inbox", "publish", "body",
    "integrate", "home_work", "watch_recovery", "__main__", "files", "__init__", "home_control",
    "source_delivery")})
DAY = 24 * 60 * 60
# Historical authorization bytes. Keep these fixed when editing BRIEF.
BOOTSTRAP_BRIEF = (
    "You are in Reedbank. Improve your own house and exchange reviewed lessons with Emberhall "
    "through the Steward's seed/adopt handoff (docs/SEED_TRIAL.md). Adopted lessons are advice. Follow Reedbank's "
    "journal charter and this assignment. Reedbank runs Codex only, one run at a time and at most "
    "50 starts per rolling 24 hours, with Emberhall's quota rests taking priority. "
    "Publishing, source delivery, the GitHub inbox and the council bell are off.\n"
)
BRIEF = BOOTSTRAP_BRIEF
IDLE_BRIEF = (
    "Improve Reedbank itself. Pick one change that makes Reedbank more capable or its runs cheaper "
    "or more reliable. Create a task with --ready and name the exact files it owns in its description. "
    "Claim it, build and test it in this room, and finish with evidence (`finish --artifact`) and a handoff. "
    "Leave your files for the coordinator to submit for independent review in a later Reedbank run. "
    "Read Emberhall's lessons through the door. Use learn to record useful advice "
    "with attribution to Emberhall and the lesson ID or journal head. Leave reviewed lessons for Emberhall's "
    "next seed/adopt handoff.\n"
)


def fingerprint(value: dict) -> str:
    return digest(canonical(value).decode())


def profile(state: dict) -> dict | None:
    if state.get("house_id") in KNOWN_DAUGHTERS:
        return state.get("daughter_home", {}).get("profile")
    return None


def admission_refusal(profile: dict, runs: dict, at: float) -> str | None:
    if sum(run["status"] == "active" for run in runs.values()) >= profile["concurrent_runs"]:
        return "daughter concurrent run limit reached"
    if sum(run["started_at"] > at - DAY for run in runs.values()) >= profile["runs_per_day"]:
        return "daughter daily run limit reached"
    return None


def apply(state: dict, event: dict, *, prior_events) -> None:
    from . import building, maintenance, providers, wake_policy

    data = event["data"]
    council.fields(data, {"foundation", "parent", "parent_head", "owner_id", "profile",
                          "configuration", "configuration_sha256"})
    require(KNOWN_DAUGHTERS.get(state["house_id"]) == (data["foundation"], data["parent"]),
            "daughter bootstrap requires a listed daughter and parent")
    require("daughter_home" not in state, "daughter is already bootstrapped")
    require(state["sequence"] >= CHECKPOINT_EVENTS, "daughter bootstrap must follow Reedbank's 23-event checkpoint")
    require(event["actor"] == OPERATOR and type(data["owner_id"]) is int
            and data["owner_id"] == council.OWNER_ID, "daughter bootstrap requires the owner operator")
    require(OPERATOR not in state["residents"] and not state["owner_key"]
            and not {"council", "wake_policy", "maintenance"} & state.keys(),
            "daughter already has authority")
    require(re.fullmatch(r"[0-9a-f]{40}", council.text(data, "parent_head", 40)),
            "invalid parent journal head")
    run_profile = data["profile"]
    require(isinstance(run_profile, dict) and canonical(run_profile) == canonical(dict(PROFILE)),
            "invalid daughter run profile")
    config = data["configuration"]
    require(isinstance(config, dict), "invalid daughter owner configuration")
    council.fields(config, {"migrations", "flags", "parent_manifest_sha256", "source_sha256",
                            "protected_files", "wake"})
    require(data["configuration_sha256"] == fingerprint(config), "daughter owner configuration hash mismatch")
    for key in ("parent_manifest_sha256", "source_sha256"):
        require(re.fullmatch(r"[0-9a-f]{64}", council.text(config, key, 64)),
                "invalid daughter configuration digest")
    scopes, flags, manifest = config["migrations"], config["flags"], config["protected_files"]
    require(isinstance(scopes, list) and all(isinstance(scope, str) and
            (scope in maintenance.SOURCES or maintenance.UPGRADE.fullmatch(scope)) for scope in scopes)
            and scopes == sorted(set(scopes)) and maintenance.COURSE_SCOPE in scopes
            and providers.INSTALL_AFTER_REVIEW in scopes,
            "invalid daughter feature migrations")
    require(isinstance(flags, dict) and set(flags) == set(FLAGS)
            and all(type(value) is bool for value in flags.values()), "invalid daughter maintenance flags")
    require(isinstance(manifest, dict) and (wake_policy.PROTECTED_FILES | PROTECTED) <= manifest.keys()
            and all(isinstance(name, str) and maintenance.HOUSE_MODULE.fullmatch(name)
                    and isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
                    for name, value in manifest.items()), "invalid daughter protected manifest")
    wake = config["wake"]
    require(isinstance(wake, dict), "invalid daughter wake authorization")
    wake_policy.authorize(state, {**event, "data": wake}, prompt=BOOTSTRAP_BRIEF)
    require(all(manifest.get(name) == value for name, value in wake["protected_files"].items()),
            "daughter wake manifest differs from protected source")

    sequence, at = state["sequence"] + 1, event["at"]
    state["daughter_home"] = {key: data[key] for key in
                              ("foundation", "parent", "parent_head", "configuration_sha256")}
    state["daughter_home"]["profile"] = dict(run_profile)
    state["residents"][OPERATOR] = {"name": "Steward", "awake": True, "cursor": 0,
                                    "note": "Reedbank owner operator."}
    # Store only the local owner binding and an empty rules index. The parent's
    # council process, proposals, bell and enacted rules do not travel.
    state["council"] = {"owner_id": council.OWNER_ID, "authorized_by": OPERATOR,
                        "authorized_at": at, "source_sha256": data["configuration_sha256"], "rules": {}}
    current = {key: flags[key] for key in FLAGS if key != "workspace_layout"}
    current.update(at=at, protected_files=dict(manifest), migrations={
        scope: {"at": at, "sequence": sequence, "actor": OPERATOR, "inherited": True}
        for scope in scopes})
    if flags["workspace_layout"]:
        current["workspace_layout_sequence"] = sequence
    state["maintenance"] = current
    if current["room_growth"]:
        building.initialize(state)
    if maintenance.COUNCIL_STALLS in scopes or maintenance.STAGED_MILESTONES in scopes:
        from .project_work import seed_progress
        seed_progress(state, prior_events)
