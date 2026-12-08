import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scripts.carve as carve  # noqa: E402

SOURCE = '''\
"""Fixture file."""
from pathlib import Path


@decorator
def helper(x):
    """Docstring."""
    return x + 1


def other():
    return 42
'''


class TestParseRange(unittest.TestCase):
    def test_single_line(self):
        self.assertEqual(carve.parse_range("30"), (30, 30))

    def test_inclusive_range(self):
        self.assertEqual(carve.parse_range("10-40"), (10, 40))

    def test_bad_ranges(self):
        for bad in ["0", "40-10", "x", "10-x"]:
            with self.assertRaises(ValueError):
                carve.parse_range(bad)


class TestPhysicalBoundariesAndDecorators(unittest.TestCase):
    def _write(self, tmp, text):
        target = Path(tmp) / "f.py"
        target.write_text(text, encoding="utf-8")
        return target

    def test_line_separator_inside_string_keeps_physical_lines(self):
        import tempfile
        from io import StringIO
        from contextlib import redirect_stdout

        with tempfile.TemporaryDirectory() as tmp:
            target = self._write(tmp, 'X = """a\u2028b"""\n\ndef chosen():\n    return 1\n')
            buf = StringIO()
            with redirect_stdout(buf):
                code = carve.main([str(target), "--lines", "2"])
            self.assertEqual(code, 0)
            out = buf.getvalue()
            self.assertIn("(4 lines, carved)", out)
            self.assertNotIn("b\"\"\"", out)
            buf = StringIO()
            with redirect_stdout(buf):
                code = carve.main([str(target), "--func", "chosen"])
            self.assertEqual(code, 0)
            out = buf.getvalue()
            self.assertIn("## lines 3-4", out)
            self.assertIn("     4|     return 1", out)

    def test_parenthesized_decorator_keeps_opening_at(self):
        import tempfile
        from io import StringIO
        from contextlib import redirect_stdout

        with tempfile.TemporaryDirectory() as tmp:
            target = self._write(tmp, "@(\n    deco\n)\ndef chosen():\n    return 2\n")
            buf = StringIO()
            with redirect_stdout(buf):
                code = carve.main([str(target), "--func", "chosen"])
            self.assertEqual(code, 0)
            out = buf.getvalue()
            self.assertIn("## lines 1-5", out)
            self.assertIn("     1| @(", out)


class TestFindFunction(unittest.TestCase):
    def test_plain_def(self):
        lines = SOURCE.splitlines(keepends=True)
        self.assertEqual(carve.find_function(lines, "other"), (11, 12))

    def test_decorated_def_includes_decorator(self):
        lines = SOURCE.splitlines(keepends=True)
        self.assertEqual(carve.find_function(lines, "helper"), (5, 8))

    def test_missing_name(self):
        lines = SOURCE.splitlines(keepends=True)
        self.assertIsNone(carve.find_function(lines, "absent"))

    def test_unparseable_source(self):
        with self.assertRaises(ValueError):
            carve.find_function(["def broken(:\n"], "broken")


class TestCollapse(unittest.TestCase):
    def test_short_line_unchanged(self):
        self.assertEqual(carve.collapse("abc"), "abc")

    def test_long_line_collapsed(self):
        line = "x" * 200
        collapsed = carve.collapse(line)
        self.assertEqual(len(collapsed), carve.MAX_WIDTH)
        self.assertTrue(collapsed.endswith("…"))

    def test_exact_width_unchanged(self):
        line = "y" * carve.MAX_WIDTH
        self.assertEqual(carve.collapse(line), line)


class TestFormatAndMain(unittest.TestCase):
    def test_format_numbers_lines_and_headers(self):
        lines = ["a\n", "b\n", "c\n"]
        text = carve.format_carve("f.py", lines, [(2, 3)])
        self.assertIn("# f.py (3 lines, carved)", text)
        self.assertIn("## lines 2-3", text)
        self.assertNotIn("     1|", text)
        self.assertIn("     2| b", text)
        self.assertIn("     3| c", text)

    def test_main_carves_single_range(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "f.py"
            target.write_text(SOURCE, encoding="utf-8")
            from io import StringIO
            from contextlib import redirect_stdout

            buf = StringIO()
            with redirect_stdout(buf):
                code = carve.main([str(target), "--lines", "6-8"])
            self.assertEqual(code, 0)
            out = buf.getvalue()
            self.assertIn("     6| def helper(x):", out)
            self.assertNotIn("def other", out)

    def test_main_carves_function(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "f.py"
            target.write_text(SOURCE, encoding="utf-8")
            from io import StringIO
            from contextlib import redirect_stdout

            buf = StringIO()
            with redirect_stdout(buf):
                code = carve.main([str(target), "--func", "helper"])
            self.assertEqual(code, 0)
            out = buf.getvalue()
            self.assertIn("     5| @decorator", out)
            self.assertIn("     8|     return x + 1", out)
            self.assertNotIn("def other", out)

    def test_main_missing_function_exit_1(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "f.py"
            target.write_text(SOURCE, encoding="utf-8")
            code = carve.main([str(target), "--func", "absent"])
            self.assertEqual(code, 1)

    def test_main_no_selector_exit_2(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "f.py"
            target.write_text(SOURCE, encoding="utf-8")
            code = carve.main([str(target)])
            self.assertEqual(code, 2)

    def test_main_range_past_eof_exit_2(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "f.py"
            target.write_text(SOURCE, encoding="utf-8")
            code = carve.main([str(target), "--lines", "1-999"])
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
