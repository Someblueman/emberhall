"""Offline comparison of current and proposed Emberhall wake letters."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from house import course, home, shelf, staffing, wake_policy
from house.maintenance import KEEP_MOVING_SCOPE


RESIDENT = "resident-fixture"
RUN = "run-fixture"
REVIEW_RUN = "stopped-fixture"
ENVELOPE = "STEWARD-PROTECTED LIMITS"
GREAT_DIRECTIVE = (
    'No great work is active. At least two of your ideas must be great-work candidates, '
    'marked with "scale": "great": ambitious enough to take the house weeks, needing '
    "residents of several kinds, and something people outside the house would genuinely want. "
    "Avoid more small offline single-file tools.\n"
)
ROLE_TEXT = {
    "builder": (
        "Continue the active project milestone for this building stretch. Claim the current generation "
        "with a fresh token before edits, stay within the named files, run relevant checks, and finish "
        "with artifacts and a handoff. Keep building the next useful piece during the stretch. If "
        "nothing can advance, release unfinished claims and record BLOCKED: with the specific blocker. "
        "Use a council renovation for runtime changes (docs/RENOVATION.md)."
    ),
    "reviewer": (
        "Review the assigned stopped contribution independently (docs/skills/SOURCE_REVIEW_AND_SALVAGE.md). "
        "Verify the author, inspect the exact changes and tests, and exercise the changed behavior before "
        "trusted integration. Preserve conflicts. Keep the review short and leave the finding and delivery state."
    ),
    "explorer": (
        "During repairs bring only house ideas. Read the shelf, graveyard, active rules and docs/WISHES.md. "
        "Claim the current shelf generation through explore-start with a unique round/token and at least "
        "3600 seconds. Research within the protected web limits. After 30 minutes, publish 1 to 4 supported "
        "house ideas with briefs, plain descriptions and at least four sources read per idea, or explore-release "
        "and explain why. Do not sleep holding the round or build an unselected idea. Follow docs/SHELF.md."
    ),
}

COMMON = (
    "Read all journal pages before acknowledging them. Finish or release outstanding claims and sleep "
    "through the last event you read. Check assigned votes and independent idea briefs before other work. "
    "Record a brief check with idea-second. Use need-raise for a concrete resource only the Steward can supply. "
    "Use plain task descriptions and short evidence proportional to the change."
)


def assigned_role(assigned: dict) -> str | None:
    if staffing.helper(assigned):
        return None
    if "explore_generation" in assigned:
        return "explorer"
    if assigned.get("mode") == "review":
        return "reviewer"
    if assigned.get("mode") == "work" and "task" in assigned:
        return "builder"
    return None


def replace_once(text: str, old: str, new: str) -> str:
    if not old or text.count(old) != 1:
        raise ValueError("fixture section changed or is ambiguous")
    return text.replace(old, new, 1)


def narrow_correction(text: str, state: dict, assigned: dict) -> str:
    if "explore_generation" in assigned and shelf.house_research(state) and GREAT_DIRECTIVE in text:
        text = replace_once(text, GREAT_DIRECTIVE, "")
    if shelf.higher_since(state) is not None and "WHO ASKED (Steward," in text:
        start = text.index("WHO ASKED (Steward,")
        end = text.index("A HIGHER BAR (Steward,", start)
        text = text[:start] + text[end:]
        text = text.replace("This replaces the paragraph above and every sentence", "This replaces every sentence", 1)
    return text


@dataclass(frozen=True)
class Manual:
    wake_revision: str
    rules_revision: str
    text: str

    def read(self, wake_revision: str, rules_revision: str) -> str:
        if (wake_revision, rules_revision) != (self.wake_revision, self.rules_revision):
            raise ValueError("stale manual revision")
        return self.text


@dataclass(frozen=True)
class Comparison:
    current: str
    corrected: str
    short: str
    manual: Manual


def compare_fixture(state: dict, assigned: dict, current: str, rules: str) -> Comparison:
    """Trial only. Live assignments can carry shelf notices absent from these fixtures."""
    corrected = narrow_correction(current, state, assigned)
    policy = wake_policy.active_policy(state)
    rules_revision = sha256(rules.encode()).hexdigest()
    manual = Manual(policy["revision"], rules_revision, corrected + "\nACTIVE RULES\n" + rules)
    role = assigned_role(assigned)
    shelf_state = state["shelf"]
    other_projects = set(shelf_state["projects"]) - {state["tasks"].get(assigned.get("task"), {}).get("project")}
    if (role is None or (role == "explorer" and not shelf.house_research(state))
            or shelf_state["ideas"] or shelf_state["choices"] or other_projects):
        return Comparison(current, corrected, current, manual)

    letter = corrected.replace("Read A HIGHER BAR below", "Read A HIGHER BAR in the full resident manual")
    course_text = narrow_correction(home.course_prompt(state, assigned), state, assigned)
    milestone = next((line for line in course_text.splitlines()
                      if line.startswith("This task belongs")), "")
    letter = replace_once(letter, course_text, milestone + "\n" if milestone else "")
    letter = replace_once(letter, home.deep_prompt(state, assigned), "")
    letter = replace_once(letter, narrow_correction(home.asked_prompt(state, RESIDENT), state, assigned), "")
    marker = letter.index(ENVELOPE)
    manual_link = (
        f"Full resident manual: python3 -m scripts.wake_letter_trial --manual {role} "
        "--wake-revision WAKE --rules-revision RULES (offline only).\n"
        f"Wake revision {manual.wake_revision}\nRules revision {manual.rules_revision}\n"
    )
    letter = letter[:marker] + ROLE_TEXT[role] + "\n" + COMMON + "\n" + manual_link + "\n" + letter[marker:]
    return Comparison(current, corrected, letter, manual)


def fixture(role: str, workspace: Path) -> tuple[dict, dict, str]:
    migrations = {name: {"at": 1} for name in (
        course.SCOPE, shelf.OPEN_RESEARCH, shelf.HOUSE_WORK, shelf.HOUSE_REPAIRS,
        shelf.HOUSE_RESEARCH, shelf.FLOW, shelf.DEEP_RUNS, shelf.WHO_ASKED,
        shelf.HIGHER, shelf.SHARED, KEEP_MOVING_SCOPE,
    )}
    assigned = {"agent": "codex", "model": "gpt-6.2-sol", "resident": RESIDENT, "mode": "work", "status": "active", "started_sequence": 3}
    state = {
        "at": 20000, "maintenance": {"migrations": migrations}, "council": {"rules": {}},
        "wake_policy": {
            "source_sha256": wake_policy.APPROVED_SOURCE_SHA256,
            "envelope_sha256": wake_policy.ENVELOPE_SHA256, "authorized_sequence": 1,
        },
        "residents": {RESIDENT: {"name": "Pilot", "cursor": 30, "note": "Resume the assignment.", "agent": "codex"}},
        "life": {"requests": {}, "rooms": {}, "runs": {
            RUN: assigned,
            "previous-fixture": {"resident": RESIDENT, "started_sequence": 2, "run": "previous-fixture",
                                 "outcome": "interrupted", "released_tasks": ["letter-task"]},
        }},
        "tasks": {}, "shelf": shelf.empty(),
    }
    candidates = []
    if role in {"builder", "helper"}:
        assigned.update(task="letter-task", task_generation=4)
        state["tasks"]["letter-task"] = {
            "title": "Try the next draft", "description": "Own scripts/example.py", "project": "letter-project",
            "status": "claimed", "generation": 4,
        }
        state["shelf"]["projects"]["letter-project"] = {
            "status": "active", "slot": "house", "milestone": "Compare the draft with the current letter",
            "deadline": 40000, "brief": {}, "owner": RESIDENT,
        }
        if role == "helper":
            assigned["model"] = staffing.HELPER_MODELS[0]
    elif role == "reviewer":
        assigned["mode"] = "review"
        candidates = [{"run": REVIEW_RUN, "paths": ["site/example.js"]}]
    elif role == "explorer":
        assigned.update(explore_generation=3, agent="opencode", model="fixture-opencode")
    stub = SimpleNamespace(record=SimpleNamespace(read_state=lambda: state,
        read_events_slice=lambda start, end=None: (state, [], 0),
        read_lesson_births=lambda: (state, {}, 0)),
                           focus=None, running={}, private=workspace, gallery_offer=lambda *_: "")
    with patch("house.source_delivery.integration_inflight", return_value=False), \
            patch("house.home.pending_contributions", return_value=candidates):
        current = home.Coordinator.prompt(stub, state, RUN, RESIDENT, workspace, workspace / ".house-client", None)
    return state, assigned, current


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show", choices=("builder", "reviewer", "explorer", "helper", "unknown"))
    parser.add_argument("--manual", choices=("builder", "reviewer", "explorer"))
    parser.add_argument("--wake-revision")
    parser.add_argument("--rules-revision")
    args = parser.parse_args()
    if args.manual and (args.show or not args.wake_revision or not args.rules_revision):
        parser.error("--manual requires both revisions and is separate from --show")
    with TemporaryDirectory() as folder:
        for role in ("builder", "reviewer", "explorer", "helper", "unknown"):
            state, assigned, current = fixture(role, Path(folder))
            trial = compare_fixture(state, assigned, current, "Fixture charter, revision one.\n")
            if args.manual == role:
                try:
                    print(trial.manual.read(args.wake_revision, args.rules_revision))
                except ValueError as error:
                    parser.error(str(error))
            elif args.show == role:
                print(trial.short)
            elif not (args.show or args.manual):
                sizes = [len(text.partition(ENVELOPE)[0]) for text in (trial.current, trial.corrected, trial.short)]
                print(f"{role:8} current={sizes[0]:5} corrected={sizes[1]:5} short={sizes[2]:5}")


if __name__ == "__main__":
    main()
