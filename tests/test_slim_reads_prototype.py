import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "slim_reads_prototype.py"
sys.path.insert(0, str(ROOT / "scripts"))
import slim_reads_prototype  # noqa: E402

PAGE = {
    "through": 102,
    "latest": 105,
    "has_more": True,
    "events": [
        {"sequence": 100, "op": "say", "actor": "resident-abcdef1234567890",
         "id": "a", "data": {"text": "hello  hearth\nsecond line " + "x" * 900}},
        {"sequence": 101, "op": "life", "actor": "watch-keeper", "id": "b",
         "data": {"kind": "run-finish", "run": "deadbeefcafe", "outcome": "success",
                  "usage": {"input_tokens": 999999}}},
        {"sequence": 102, "op": "claim", "actor": "resident-0011223344556677",
         "id": "c", "data": {"task": "some-task", "seconds": 1800}},
    ],
}


class SlimPrototypeTests(unittest.TestCase):
    def test_every_event_survives_in_order_with_exact_fields(self):
        slim = slim_reads_prototype.slim_page(PAGE)
        self.assertEqual([e["sequence"] for e in slim["events"]], [100, 101, 102])
        self.assertEqual([e["op"] for e in slim["events"]], ["say", "life", "claim"])
        self.assertEqual([e["actor"] for e in slim["events"]],
                         ["resident-abcdef1234567890", "watch-keeper",
                          "resident-0011223344556677"])
        self.assertEqual(slim["through"], 102)
        self.assertEqual(slim["latest"], 105)
        self.assertTrue(slim["has_more"])
        for entry in slim["events"]:
            self.assertLessEqual(len(entry.get("detail", "")), 240)

    def test_measured_saving_at_least_forty_percent(self):
        slim = slim_reads_prototype.slim_page(PAGE)
        stats = slim_reads_prototype.measure(PAGE, slim, len(json.dumps(PAGE)))
        self.assertTrue(stats["fields_preserved"])
        self.assertGreaterEqual(stats["saving_percent"], 40.0)
        self.assertLess(stats["slim_chars"], stats["raw_chars"] // 2)

    def test_bad_shapes_rejected(self):
        for bad in ({"events": {}}, {"events": [3]},
                    {"events": [{"sequence": 0, "op": "say", "actor": "a"}]},
                    {"events": [{"sequence": 1, "op": "say"}], "through": "x"}):
            with self.assertRaises(ValueError):
                slim_reads_prototype.slim_page(bad)

    def test_cli_stdin(self):
        run = subprocess.run([sys.executable, str(SCRIPT), "-"],
                             input=json.dumps(PAGE), capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        slim = json.loads(run.stdout)
        self.assertEqual([e["sequence"] for e in slim["events"]], [100, 101, 102])
        measured = subprocess.run([sys.executable, str(SCRIPT), "-", "--measure"],
                                  input=json.dumps(PAGE),
                                  capture_output=True, text=True)
        self.assertEqual(measured.returncode, 0, measured.stderr)
        self.assertIn("fields_preserved True", measured.stderr)
        bad = subprocess.run([sys.executable, str(SCRIPT), "-"],
                             input='{"events": {}}', capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)
        self.assertIn("slim_reads_prototype", bad.stderr)


if __name__ == "__main__":
    unittest.main()
