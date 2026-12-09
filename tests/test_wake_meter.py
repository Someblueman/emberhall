import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from house import home, providers, staffing
from scripts.wake_meter import KINDS, builder_fixture, measure, role_fixture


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

    def test_active_policy_change_moves_only_its_section(self):
        before = dict(self.measure())
        self.state["council"]["rules"]["fixture-policy"] = {
            "mode": "wake-prompt", "status": "active", "text": "A new wake letter.\n",
            "enacted_sequence": 9,
        }
        after = dict(self.measure())
        self.assertNotEqual(before.pop("Active wake policy"), after.pop("Active wake policy"))
        self.assertEqual(before, after)

    def test_repeated_sections_keep_separate_spans_and_one_total(self):
        stalled = {name: {"title": name.title(), "hours": 48} for name in ("first", "second")}
        with patch("house.home.project_work.stalled_projects", return_value=stalled):
            prompt = home.Coordinator.prompt(*self.args)
            manifest = measure("builder", self.args)
        occurrences = [item for item in manifest["occurrences"] if item["key"] == "Stalled project"]
        self.assertEqual(len(occurrences), 2)
        for item, project in zip(occurrences, stalled):
            start = item["offset"]
            self.assertTrue(prompt[start:start + item["length"]].startswith(f"Your project {project} "))
        count = next(item["characters"] for item in manifest["sections"] if item["key"] == "Stalled project")
        self.assertEqual(count, sum(item["length"] for item in occurrences))

    def test_render_without_section_counts_fails(self):
        with patch.object(home.Coordinator, "prompt", return_value="Unmeasured text"):
            with self.assertRaisesRegex(ValueError, "section counts sum to 0"):
                measure("builder", self.args)


class WakeMeterCommandTests(unittest.TestCase):
    def test_every_role_covers_the_direct_render(self):
        expected = {
            "Explorer assignment": {"explorer"},
            "Shared request": {"reviewer", "helper"},
            "Assigned task": {"builder", "reviewer"},
            "Bound task": {"helper"},
            "Helper assignment": {"helper"},
            "New resident": {"arrival"},
            "Retained memory": {"builder", "explorer", "reviewer", "helper"},
        }
        for kind in KINDS:
            with self.subTest(kind=kind), TemporaryDirectory() as directory:
                args = role_fixture(kind, Path(directory))
                prompt = home.Coordinator.prompt(*args)
                manifest = measure(kind, args)
                self.assertEqual(manifest["characters"], len(prompt))
                self.assertEqual(manifest["section_sum"], len(prompt))
                counts = {section["key"]: section["characters"] for section in manifest["sections"]}
                self.assertEqual(sum(counts.values()), len(prompt))
                rebuilt = []
                offset = 0
                for item in manifest["occurrences"]:
                    self.assertEqual(item["offset"], offset)
                    self.assertGreater(item["length"], 0)
                    end = offset + item["length"]
                    rebuilt.append(prompt[offset:end])
                    offset = end
                self.assertEqual("".join(rebuilt), prompt)
                for section, roles in expected.items():
                    self.assertEqual(section in counts, kind in roles, section)

    def test_documented_command_and_diff(self):
        script = Path(__file__).resolve().parents[1] / "scripts" / "wake_meter.py"
        command = [sys.executable, str(script)]
        report = subprocess.check_output(command, text=True, timeout=15)
        self.assertEqual([line.split(":")[0] for line in report.splitlines() if "characters=" in line], list(KINDS))
        self.assertIn("every character counted exactly once: yes", report)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            before = root / "before.json"
            before.write_text(subprocess.check_output(command + ["--kind", "builder", "--json"],
                                                      text=True, timeout=15))
            args = role_fixture("builder", root)
            del args[1]["maintenance"]["migrations"][staffing.LIGHT]
            after = root / "after.json"
            after.write_text(json.dumps([measure("builder", args)]))
            diff = subprocess.check_output(command + ["--diff", str(before), str(after)], text=True, timeout=15)
            lines = diff.splitlines()
            self.assertEqual(len(lines), 2)
            self.assertRegex(lines[1], r"Light runs: \d+ -> 0 \(-\d+\)")
