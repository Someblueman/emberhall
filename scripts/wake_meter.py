#!/usr/bin/env python3
"""Measure the wake letter for five deterministic resident roles."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house import body, course, home, life, providers, shelf, staffing, wake_policy

KINDS = ("builder", "explorer", "reviewer", "helper", "arrival")


class FixtureRoom:
    """Use a stable display path while confining file lookups to a temp room."""

    def __init__(self, private: Path):
        self.private = private

    def __str__(self) -> str:
        return "/fixture/room"

    def __truediv__(self, name: str) -> Path:
        return self.private / name


def builder_fixture(private: Path) -> tuple:
    """Supply the production renderer with a disposable room and synthetic state."""
    resident = "fixture-builder"
    run = "fixture-builder-run"
    previous = "fixture-previous-run"
    task = "fixture-build-task"
    migrations = (
        body.PUBLIC_HEARTH, course.SCOPE, life.NOTES, providers.EFFICIENCY,
        providers.INSTALL_AFTER_REVIEW, providers.ROUTES, staffing.LIGHT,
    )
    state = {
        "at": 0,
        "sequence": 2,
        "maintenance": {"migrations": {name: {"at": 0} for name in migrations}},
        "council": {"rules": {}},
        "wake_policy": {
            "source_sha256": wake_policy.APPROVED_SOURCE_SHA256,
            "envelope_sha256": wake_policy.ENVELOPE_SHA256,
            "authorized_sequence": 0,
        },
        "life": {
            "requests": {},
            "runs": {
                previous: {
                    "run": previous, "resident": resident, "status": "stopped",
                    "started_sequence": 1, "outcome": "success",
                },
                run: {
                    "run": run, "resident": resident, "status": "active",
                    "started_sequence": 2, "agent": "codex", "model": "gpt-6.2-sol",
                    "mode": "work", "task": task, "task_generation": 0,
                },
            },
        },
        "residents": {
            resident: {
                "name": "Rosemary", "agent": "codex", "cursor": 7,
                "note": "The café fixture rendered. Check the builder's next change.",
            },
        },
        "tasks": {
            task: {"title": "Render the fixture", "description": "Keep the renderer output stable."},
        },
    }
    coordinator = SimpleNamespace(
        record=SimpleNamespace(
            read_state=lambda: state,
            read_events_slice=lambda start, end=None: (state, [], None),
            read_lesson_births=lambda: (state, {}, None)),
        private=private,
        focus="improve",
    )
    workspace = private / "fixture-room"
    workspace.mkdir()
    return coordinator, state, run, resident, FixtureRoom(workspace), Path("/fixture/room/client"), None


def role_fixture(kind: str, private: Path) -> tuple:
    """Start from the accepted builder fixture and vary its admission by role."""
    coordinator, state, run, resident, room, client, request = builder_fixture(private)
    assigned = state["life"]["runs"][run]
    migrations = state["maintenance"]["migrations"]
    if kind == "explorer":
        del assigned["task"]
        assigned["explore_generation"] = 1
        migrations[shelf.OPEN_RESEARCH] = {"at": state["at"]}
    elif kind == "reviewer":
        assigned["mode"] = "review"
        state["tasks"][assigned["task"]].update(
            title="Review the fixture contribution",
            description="Check the completed work against its acceptance result.",
        )
        request = {"reason": "Independently review the stopped fixture contribution."}
    elif kind == "helper":
        task = assigned.pop("task")
        assigned["model"] = staffing.HELPER_MODELS[0]
        migrations[staffing.SCOPE] = {"at": state["at"]}
        state["tasks"][task]["generation"] = assigned["task_generation"]
        request = {"task": task, "reason": "Carry out this bounded fixture task."}
    elif kind == "arrival":
        del assigned["task"]
        del state["residents"][resident]
        state["life"]["runs"] = {run: assigned}
    return coordinator, state, run, resident, room, client, request


def measure(kind: str, args: tuple) -> dict:
    """Use the append order for offsets and total repeated sections by name."""
    sections: list[tuple[str, int]] = []
    prompt = home.Coordinator.prompt(*args, sections=sections)
    occurrences = []
    counts: dict[str, int] = {}
    offset = 0
    for name, length in sections:
        occurrences.append({"key": name, "offset": offset, "length": length})
        counts[name] = counts.get(name, 0) + length
        offset += length
    if offset != len(prompt):
        raise ValueError(f"{kind}: section counts sum to {offset}, but the render has {len(prompt)} characters")
    return {
        "kind": kind,
        "characters": len(prompt),
        "section_sum": offset,
        "occurrences": occurrences,
        "sections": [{"key": name, "characters": length} for name, length in counts.items()],
    }


def manifest_for(kind: str) -> dict:
    with TemporaryDirectory(prefix="wake-meter-") as directory:
        return measure(kind, role_fixture(kind, Path(directory)))


def read_manifest(path: Path) -> dict:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(manifest, list) and len(manifest) == 1:
        manifest = manifest[0]
    if not isinstance(manifest, dict):
        raise ValueError(f"{path}: expected a JSON manifest for one fixture kind")
    return manifest


def print_diff(before: dict, after: dict) -> None:
    if before["kind"] != after["kind"]:
        raise ValueError("diff manifests must be the same fixture kind")
    left = {section["key"]: section["characters"] for section in before["sections"]}
    right = {section["key"]: section["characters"] for section in after["sections"]}
    old_total, new_total = before["characters"], after["characters"]
    print(f"{before['kind']}: characters {old_total} -> {new_total} ({new_total - old_total:+d})")
    if left == right:
        print("  no section changed")
    for name in dict.fromkeys((*left, *right)):
        old, new = left.get(name, 0), right.get(name, 0)
        if old != new:
            print(f"  {name}: {old} -> {new} ({new - old:+d})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=KINDS, action="append", help="role to measure (default: all five)")
    parser.add_argument("--json", action="store_true", help="print a JSON manifest")
    parser.add_argument("--diff", nargs=2, type=Path, metavar=("BEFORE", "AFTER"),
                        help="compare two single-role JSON manifests")
    args = parser.parse_args()

    try:
        if args.diff:
            print_diff(*(read_manifest(path) for path in args.diff))
            return
        manifests = [manifest_for(kind) for kind in args.kind or KINDS]
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")

    if args.json:
        print(json.dumps(manifests, indent=2))
        return
    for manifest in manifests:
        print(f"{manifest['kind']}: characters={manifest['characters']} sections={manifest['section_sum']}")
        for section in manifest["sections"]:
            print(f"  {section['key']}: {section['characters']}")
    print("every character counted exactly once: yes")


if __name__ == "__main__":
    main()
