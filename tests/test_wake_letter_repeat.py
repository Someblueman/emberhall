import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from house.home import Coordinator
from scripts.wake_letter_repeat import measure, sha256
from scripts.wake_meter import KINDS, builder_fixture, role_fixture


def render(args):
    sections = []
    letter = Coordinator.prompt(*args, sections=sections)
    return letter, sections


class WakeLetterRepeatTests(unittest.TestCase):
    def test_each_varied_render_counts_its_own_sections_once(self):
        for kind in KINDS:
            with self.subTest(kind=kind), TemporaryDirectory() as directory:
                letter, sections = render(role_fixture(kind, Path(directory)))
                report = measure(letter, letter, sections)
                self.assertEqual(report["complete_copies"], 1)
                self.assertEqual(report["observed_sections"], len(sections))
                self.assertEqual(report["missing_sections"], 0)
                for row in report["section_bodies"]:
                    self.assertEqual(row["expected"], row["observed"])

    def test_changed_client_path_uses_its_own_reference(self):
        with TemporaryDirectory() as directory:
            args = list(builder_fixture(Path(directory)))
            original, _ = render(args)
            args[5] = Path("/another/room with spaces/café/client")
            changed, sections = render(args)
        self.assertNotEqual(changed, original)
        report = measure(changed, changed, sections)
        self.assertEqual(report["observed_sections"], len(sections))
        self.assertEqual(report["missing_sections"], 0)

    def test_repeated_complete_letters_exclude_wrappers_and_substrings(self):
        report = measure("abcabc\nabc", "prefix abcabc\nabc wrapper abcabc\nabc suffix",
                         [("first", 6), ("separator", 1), ("last", 3)])
        self.assertEqual(report["complete_copies"], 2)
        self.assertEqual(report["observed_sections"], 6)
        self.assertEqual(report["missing_sections"], 0)

    def test_partial_letter_counts_shared_bodies_without_double_counting(self):
        report = measure("same\nunique\nsame", "wrapper same\nunique\n",
                         [("first", 5), ("middle", 7), ("last", 4)])
        self.assertEqual(report["complete_copies"], 0)
        self.assertEqual(report["observed_sections"], 2)
        self.assertEqual(report["missing_sections"], 1)
        shared = measure("samesame", "same", [("first", 4), ("last", 4)])
        self.assertEqual(shared["observed_sections"], 1)
        self.assertEqual(shared["missing_sections"], 1)

    def test_cli_binds_layout_and_omits_text_from_output_and_errors(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            body = "private café letter\r\n"
            reference, capture, layout = (root / name for name in ("ref", "capture", "layout"))
            reference.write_bytes(body.encode())
            capture.write_bytes((body * 2).encode())
            cmd = [sys.executable, "scripts/wake_letter_repeat.py",
                   str(reference), str(capture), "--layout", str(layout)]
            layout.write_text(json.dumps({"reference_sha256": sha256(body),
                                          "sections": [["private label", len(body)]]}))
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(result.stdout)["complete_copies"], 2)
            self.assertNotIn("private", result.stdout)
            reference.write_bytes((body + "!").encode())
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("private", result.stderr)


if __name__ == "__main__":
    unittest.main()
