#!/usr/bin/env python3
"""Count sections of a deterministic returning-builder wake."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house import body, course, home, life, providers, staffing, wake_policy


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
        record=SimpleNamespace(read=lambda: (state, [], None)),
        private=private,
        focus="improve",
    )
    workspace = private / "fixture-room"
    workspace.mkdir()
    return coordinator, state, run, resident, FixtureRoom(workspace), Path("/fixture/room/client"), None


def main() -> None:
    with TemporaryDirectory(prefix="wake-meter-") as directory:
        sections: list[tuple[str, int]] = []
        args = builder_fixture(Path(directory))
        prompt = home.Coordinator.prompt(*args, sections=sections)
    total = sum(size for _, size in sections)
    if total != len(prompt):
        raise SystemExit(f"Section counts sum to {total}, but the render has {len(prompt)} characters")
    print("Returning builder wake (characters)")
    for name, size in sections:
        print(f"{size:>6}  {name}")
    print(f"{total:>6}  Total")


if __name__ == "__main__":
    main()
