"""Resident-eligible state-only callers use Record.read_state() instead of Record.read()."""
from __future__ import annotations

import ast
import copy
from pathlib import Path
from unittest.mock import patch

from house import (
    checkpoint,
    housekeeping,
    integrate,
    renovation,
    source_delivery,
    work_metrics,
)
from tests.support import HouseCase

HOUSE_DIR = Path(__file__).resolve().parent.parent / "house"
# Steward-only modules cannot be modified via resident review-and-install, and
# house/record.py is owned by sealed-checkpoint-core.
EXCLUDED_MODULES = frozenset(renovation.STEWARD_ONLY | {"house/record.py"})


def _is_zero_index_read(node: ast.AST) -> bool:
    """Match `<expr>.read()[0]`."""
    return (
        isinstance(node, ast.Subscript)
        and isinstance(node.slice, ast.Constant)
        and node.slice.value == 0
        and isinstance(node.value, ast.Call)
        and not node.value.args
        and not node.value.keywords
        and isinstance(node.value.func, ast.Attribute)
        and node.value.func.attr == "read"
    )


def _is_discarding_unpack_read(node: ast.AST) -> bool:
    """Match `<name>, _, _ = <expr>.read()`."""
    if not isinstance(node, ast.Assign) or len(node.targets) != 1:
        return False
    target = node.targets[0]
    if not isinstance(target, (ast.Tuple, ast.List)) or len(target.elts) != 3:
        return False
    _, second, third = target.elts
    if not (
        isinstance(second, ast.Name)
        and second.id == "_"
        and isinstance(third, ast.Name)
        and third.id == "_"
    ):
        return False
    value = node.value
    return (
        isinstance(value, ast.Call)
        and not value.args
        and not value.keywords
        and isinstance(value.func, ast.Attribute)
        and value.func.attr == "read"
    )


def _state_only_read_sites(path: Path) -> list[int]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    lines = set()
    for node in ast.walk(tree):
        if _is_zero_index_read(node) or _is_discarding_unpack_read(node):
            lines.add(node.lineno)
    return sorted(lines)


class StateOnlyCallerMigrationTests(HouseCase):
    def test_no_resident_eligible_house_module_uses_state_only_record_read(self):
        offenders: dict[str, list[int]] = {}
        for py in sorted(HOUSE_DIR.glob("*.py")):
            rel = f"house/{py.name}"
            if rel in EXCLUDED_MODULES:
                continue
            lines = _state_only_read_sites(py)
            if lines:
                offenders[rel] = lines
        self.assertEqual(
            offenders,
            {},
            f"Resident-eligible modules still use state-only record.read(): {offenders}",
        )

    def test_migrated_callers_read_state_without_copying_event_history(self):
        # Prime the warm replay and pre-record the receipt before blocking full read().
        self.record.append("say", "alice", {"text": "metric fixture"}, "home-run1-mailbox-time")
        self.record.read()
        saved_events = self.record._replay["events"]
        private = self.record.common / "house-home"
        private.mkdir(parents=True, exist_ok=True)

        real_deepcopy = copy.deepcopy
        copied_events = []

        def watch_deepcopy(value, *args, **kwargs):
            if value is saved_events:
                copied_events.append(value)
            return real_deepcopy(value, *args, **kwargs)

        with patch.object(
            self.record, "read", side_effect=AssertionError("state-only caller invoked read()")
        ), patch("house.record.copy.deepcopy", side_effect=watch_deepcopy):
            # source_delivery.queue_review and deliver
            source_delivery.queue_review(self.record, private)
            self.assertIsNone(source_delivery.deliver(self.record, private))

            # housekeeping.sweep
            report = housekeeping.sweep(self.record, private, apply=False)
            self.assertEqual(report["applied"], False)

            # work_metrics.observe_wait (already-recorded receipt short-circuits via read_state)
            work_metrics.observe_wait(
                self.record, private, "run1", {"started_at": 1.0}, 2.0
            )

            # integrate.source validates run state via read_state
            with self.assertRaisesRegex(ValueError, "stopped resident"):
                integrate.source(self.record, "missing-run", "alice")

            # checkpoint.guard validates active run state via read_state
            with self.assertRaisesRegex(ValueError, "active"):
                checkpoint.guard(self.record, {"run": "missing-run", "resident": "alice"})

        self.assertEqual(copied_events, [])
