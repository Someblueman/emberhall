import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from house import home, providers, staffing
from scripts.wake_meter import builder_fixture


class WakeMeterTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.args = builder_fixture(Path(directory.name))
        self.state = self.args[1]

    def measure(self):
        sections: list[tuple[str, int]] = []
        text = home.Coordinator.prompt(*self.args, sections=sections)
        self.assertEqual(home.Coordinator.prompt(*self.args), text)
        self.assertEqual(len(text), sum(count for _, count in sections))
        self.assertTrue(all(count > 0 for _, count in sections))
        return sections

    def test_counts_full_returning_builder_prompt(self):
        sections = self.measure()
        self.assertEqual(sections[0][0], "Runner assignment")
        self.assertIn("Assigned task", dict(sections))
        self.assertEqual(sections[-2][0], "Policy separator")
        self.assertEqual(sections[-1][0], "Active wake policy")

    def test_unicode_handoff_changes_only_retained_memory_count(self):
        before = dict(self.measure())
        self.state["residents"][self.args[3]]["note"] += " café"
        after = dict(self.measure())
        self.assertEqual(after.pop("Retained memory") - before.pop("Retained memory"), 5)
        self.assertEqual(before, after)

    def test_disabled_migration_omits_its_section(self):
        before = dict(self.measure())
        del self.state["maintenance"]["migrations"][staffing.LIGHT]
        before.pop("Light runs")
        self.assertEqual(before, dict(self.measure()))

    def test_council_early_return_is_fully_counted(self):
        self.args[0].focus = home.COUNCIL_FOCUS
        self.state["maintenance"]["migrations"][providers.COUNCIL_TURN] = {"at": 0}
        self.assertEqual(
            [name for name, _ in self.measure()][-4:],
            ["Focus", "Public Hearth", "Policy separator", "Active wake policy"],
        )
