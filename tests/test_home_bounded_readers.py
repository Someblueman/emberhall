"""Coordinator readers keep interval boundaries and legacy progress semantics."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from house import home, home_work


class BoundedCoordinatorReadersTests(unittest.TestCase):
    def test_completed_run_reports_keep_absolute_sequences(self):
        item = {"resident": "author", "started_sequence": 3,
                "launched_sequence": 5, "ended_sequence": 9}
        state = {"life": {"runs": {"run": item}}, "tasks": {"task": {"title": "Result"}}}
        events = [{"op": "say", "actor": "author", "data": {}} for _ in range(10)]
        finish = {"op": "finish", "actor": "author", "data": {
            "task": "task", "artifacts": {"proof.txt": {"sha256": "digest"}}}}
        events[6] = finish
        events[9] = finish  # A finish after the run must never be attributed to it.
        reader = Mock(side_effect=lambda start, end: (state, events[start:end], "head"))
        record = SimpleNamespace(read_events_slice=reader)
        current, window, first = home._run_events(record, state, "run")
        reader.assert_called_once_with(5, 8)
        self.assertEqual(home_work.finished_reports(window, item, start_sequence=first), {
            "proof.txt": {"task": "task", "sequence": 7, "sha256": "digest"}})
        self.assertEqual(home_work.finished_titles(current, window, item, start_sequence=first), ["Result"])

    def test_start_window_includes_handoff_before_launch(self):
        state = {"life": {"runs": {"run": {"started_sequence": 3}}}}
        record = SimpleNamespace(read_events_slice=Mock(return_value=(state, ["sleep"], "head")))
        self.assertEqual(home._run_events(record, state, "run", from_start=True), (state, ["sleep"], 4))
        record.read_events_slice.assert_called_once_with(3, None)
        self.assertEqual(home._run_events(record, state, "run"), (state, [], 1))
        self.assertEqual(record.read_events_slice.call_count, 1)

    def test_project_progress_uses_state_but_preserves_legacy_prefix(self):
        state = {"sequence": 12}
        record = SimpleNamespace(read_events_slice=Mock(return_value=(state, ["legacy"], "head")))
        with (patch.object(home.providers, "efficiency_changed", return_value=True),
              patch.object(home.providers, "council_stalls_changed", return_value=True) as modern,
              patch.object(home.project_work, "staged_milestones", return_value=False),
              patch.object(home.project_work, "stalled_projects", return_value={}) as progress):
            home._stalled_projects(record, state, 100, owner="author")
            record.read_events_slice.assert_not_called()
            progress.assert_called_with(state, [], 100, owner="author")
            modern.return_value = False
            home._stalled_projects(record, state, 100, owner="author")
            record.read_events_slice.assert_called_once_with(0, 12)
            progress.assert_called_with(state, ["legacy"], 100, owner="author")

    def test_admission_checks_only_changes_before_run_start(self):
        state = {"sequence": 10, "tasks": {"task": {"generation": 2, "status": "open"}}}
        record = SimpleNamespace(read_events_slice=Mock(return_value=(state, [
            {"op": "claim", "data": {"task": "task"}}], "head")))
        parity = home.TaskParity("task", 2, ("codex",))
        self.assertFalse(parity.applies_at_admission(record, state, 13))
        record.read_events_slice.assert_called_once_with(10, 12)

    def test_no_coordinator_record_full_read_calls(self):
        tree = ast.parse(Path(home.__file__).read_text())
        calls = [node.lineno for node in ast.walk(tree)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                 and node.func.attr == "read" and not node.args and not node.keywords]
        self.assertEqual(calls, [])
