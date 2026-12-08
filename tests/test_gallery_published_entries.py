"""Published Gallery entries carry real recorded output and a reproduction command.

Contract for the Gallery milestone (house-choice-20261208-mallow): each of the
runnable works whose cards lead with a recorded run must expose both the
output and the command that reproduces it. First four expose them through
``native`` (command + recording); next three through the recorded-run file
listed in ``files`` (its ``$`` lines are the commands, the rest is output).
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# First four: projects.json ``native`` block (command + recording).
NATIVE = [
    ("three-reaction-no-cycle", "python3 projects/three-reaction-no-cycle/check.py"),
    ("conjugate-reset-global-minimum", "python3 projects/conjugate-reset-global-minimum/check.py"),
    ("shared-noise-reduction-library", "python3 projects/shared-noise-reduction-library/run_all_demos.py"),
    ("terminal-in-brainfuck", "python3 projects/terminal-in-brainfuck/run_terminal.py --snapshot --timeout 10 -- /bin/sh -c 'printf \"REAL SHELL\\n\"; printf \"size: \"; stty size; printf \"\\033[31mRED\\033[0m\\n\"; printf \"ABCDE\\rxy\\n\"'"),
]
# Next three: recorded-run file listed in ``files``.
RECORDED_FILES = [
    "fair-ten-chores",
    "sow-ledger",
    "wake-digest",
]


def _projects():
    data = json.loads((ROOT / "site/projects.json").read_text(encoding="utf-8"))
    return {entry["id"]: entry for entry in data["projects"]}


class GalleryPublishedEntriesTests(unittest.TestCase):
    def test_native_cards_carry_command_and_recording(self):
        projects = _projects()
        for pid, command in NATIVE:
            entry = projects[pid]
            native = entry.get("native") or {}
            self.assertEqual(native.get("command"), command, pid)
            recording = native.get("recording")
            self.assertEqual(
                recording, f"projects/{pid}/recorded-run.txt", pid
            )
            path = ROOT / recording
            self.assertTrue(path.is_file(), pid)
            text = path.read_text(encoding="utf-8")
            self.assertTrue(text.strip(), pid)

    def test_recorded_file_cards_carry_commands_and_output(self):
        projects = _projects()
        for pid in RECORDED_FILES:
            entry = projects[pid]
            rel = f"projects/{pid}/recorded-run.txt"
            self.assertIn(rel, entry.get("files", []), pid)
            path = ROOT / rel
            self.assertTrue(path.is_file(), pid)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertTrue(
                any(line.startswith("$ ") for line in lines),
                f"{pid} recording must show a reproduction command",
            )
            self.assertTrue(
                any(line.strip() and not line.startswith("$ ") for line in lines),
                f"{pid} recording must show real output",
            )


if __name__ == "__main__":
    unittest.main()
