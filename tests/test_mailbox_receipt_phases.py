"""Check elapsed coverage, identity joins and refusal without private data disclosure."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.mailbox_receipt_phases import analyze, main


def receipt(index, queued, first, ready):
    return dict(request_key=f"{index:064x}", queued_at=queued,
                first_seen=first, response_ready_at=ready)


class ReceiptPhasesTests(unittest.TestCase):
    def test_overlap_union_and_cross_phase_overlap_are_distinct(self):
        # Request B starts service while A still runs: phase coverage overlaps.
        result = analyze([receipt(1, 1, 3, 7), receipt(2, 2, 5, 8), receipt(3, 10, 10, 11)])
        self.assertEqual(result["receipt_union_seconds"], 8)
        self.assertEqual(result["queue_union_seconds"], 4)
        self.assertEqual(result["service_union_seconds"], 6)
        self.assertGreater(result["queue_union_seconds"] + result["service_union_seconds"],
                           result["receipt_union_seconds"])
        self.assertFalse(result["installed_acceptance"])

    def test_explicit_wall_join_survives_reordering(self):
        result = analyze([receipt(2, 10, 11, 13), receipt(1, 1, 3, 4)],
                         {f"{1:064x}": 5, f"{2:064x}": 4})
        self.assertEqual([r["other_wall_seconds"] for r in result["requests"]], [2, 1])
        self.assertEqual(result["receipt_union_seconds"], 6)
        # Wall samples without identities from the existing live profiler cannot be guessed.
        for wall in ([5, 4], {f"{1:064x}": 5}, {f"{1:064x}": 5, f"{3:064x}": 4}):
            with self.assertRaises(ValueError):
                analyze([receipt(1, 1, 3, 4), receipt(2, 10, 11, 13)], wall)

    def test_clock_and_nonfinite_values_are_refused(self):
        for values in [(-1, 1, 2), (2, 1, 3), (1, 3, 2), (1, 2, float("nan")),
                       (1, 2, float("inf")), (True, 2, 3), (1, 2, 10**400)]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                analyze([receipt(1, *values)])
        for wall in [0, -1, 1.9, True, float("nan"), float("inf")]:
            with self.subTest(wall=wall), self.assertRaises(ValueError):
                analyze([receipt(1, 1, 2, 3)], {f"{1:064x}": wall})

    def test_duplicate_foreign_fields_and_missing_boundaries_refuse(self):
        good = receipt(1, 1, 2, 3)
        for value in [[], {}, [good, good], [dict(good, argv="PRIVATE_PAYLOAD")],
                      [dict(good, request_key="PRIVATE_ID")],
                      [{k: v for k, v in good.items() if k != "first_seen"}]]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                analyze(value)

    def test_live_three_read_projection_reproduces_phase_totals(self):
        rows = [receipt(1, 1795960224.403908, 1795960227.935072, 1795960229.034038),
                receipt(2, 1795960229.3400836, 1795960233.407737, 1795960234.58034),
                receipt(3, 1795960234.9246242, 1795960255.700223, 1795960257.4978461)]
        wall = {f"{i:064x}": v for i, v in enumerate([4.938120, 5.578088, 22.865843], 1)}
        result = analyze(rows, wall)
        self.assertAlmostEqual(result["receipt_union_seconds"], 32.443608, places=6)
        self.assertAlmostEqual(result["queue_union_seconds"], 28.374416, places=6)
        self.assertAlmostEqual(result["service_union_seconds"], 4.069192, places=6)
        self.assertAlmostEqual(result["max_queue_seconds"], 20.775599, places=6)
        self.assertAlmostEqual(result["requests"][2]["other_wall_seconds"], .292621, places=6)

    def test_cli_keeps_existing_output_and_does_not_echo_private_data(self):
        with tempfile.TemporaryDirectory() as folder:
            source, output = Path(folder) / "input.json", Path(folder) / "output.json"
            source.write_text(json.dumps([receipt(1, 1, 2, 3)]))
            argv = ["phases", "--receipts", str(source), "--output", str(output)]
            with patch("sys.argv", argv), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 0)
            original = output.read_bytes()
            for body in ["PRIVATE_INVALID_JSON", json.dumps([dict(receipt(1, 1, 2, 3), argv="PRIVATE")])]:
                source.write_text(body)
                with patch("sys.argv", argv), contextlib.redirect_stderr(io.StringIO()) as error:
                    with self.assertRaises(SystemExit):
                        main()
                self.assertNotIn("PRIVATE", error.getvalue())
                self.assertEqual(output.read_bytes(), original)
            output.unlink()
            with patch("sys.argv", argv), contextlib.redirect_stderr(io.StringIO()) as error:
                with self.assertRaises(SystemExit):
                    main()
            self.assertNotIn("PRIVATE", error.getvalue())
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
