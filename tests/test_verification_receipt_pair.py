from copy import deepcopy
import tempfile
from pathlib import Path
import unittest

from house.verification_receipts import seal
from scripts.verification_receipt_pair import compare


class VerificationReceiptPairTests(unittest.TestCase):
    def setUp(self):
        plan = [["python3", "-m", "unittest", module]
                for module in ("tests.test_room", "tests.test_queue", "tests.test_lease")]
        inputs = {
            "run": "trial-contribution",
            "base": "a" * 40,
            "contribution": "b" * 40,
            "candidate_tree": "c" * 40,
            "test_scope": "house",
            "test_commands": plan,
            "test_exit": 0,
        }
        with tempfile.TemporaryDirectory() as folder:
            receipt = seal(private_dir=Path(folder), actor="first-reviewer",
                           output_bytes=b"passing fixture output", **inputs)
        proof = {"digest": receipt["input_digest"], "output_sha256": receipt["output_sha256"]}
        self.full = dict(inputs, status="reviewed", full_test_seconds=12.5, verification=proof)
        self.reuse = dict(inputs, status="integrated", verification=dict(
            proof, mode="reuse", spot_command=receipt["spot_check"], spot_seconds=0.75))

    def test_reports_test_commands_and_elapsed_savings_for_exact_pair(self):
        result = compare(self.full, self.reuse)
        self.assertEqual(result["command_executions"], {"full": 3, "reuse": 1, "saved": 2})
        self.assertEqual(result["full_plan_executions"], {"full": 1, "reuse": 0})
        self.assertEqual(result["test_seconds"], {"full": 12.5, "reuse": 0.75, "saved": 11.75})
        self.assertEqual(result["spot_command"], self.full["test_commands"][-1])

    def test_refuses_mismatched_source_plan_or_seal(self):
        changes = {
            "run": "other-contribution",
            "base": "d" * 40,
            "contribution": "d" * 40,
            "candidate_tree": "d" * 40,
            "test_scope": "other-scope",
            "test_commands": self.full["test_commands"][::-1],
            "digest": "d" * 64,
            "output_sha256": "d" * 64,
        }
        for field, value in changes.items():
            with self.subTest(field=field):
                other = deepcopy(self.reuse)
                record = other["verification"] if field in other["verification"] else other
                record[field] = value
                with self.assertRaisesRegex(ValueError, f"differ in .*{field}"):
                    compare(self.full, other)

    def test_refuses_fallback_failed_or_incomplete_evidence(self):
        full_proof, spot_proof = self.full["verification"], self.reuse["verification"]
        cases = (
            (self.full, dict(self.reuse, test_exit=1), "passing integration"),
            (self.full, dict(self.reuse, candidate_tree=None), "candidate_tree"),
            (self.full, dict(self.reuse, verification=dict(spot_proof, mode="full-check")),
             "successful spot check"),
            (self.full, dict(self.reuse, verification=dict(spot_proof, spot_command=[])),
             "recorded spot-check command"),
            (dict(self.full, verification=dict(full_proof, mode="reuse")), self.reuse,
             "seal a full execution"),
            (self.full, dict(self.reuse, verification=dict(spot_proof, spot_seconds=float("nan"))),
             "invalid spot_seconds"),
        )
        for full, reuse, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                compare(full, reuse)

    def test_leaves_missing_seconds_unknown_and_counts_a_repeated_single_command(self):
        plan = [self.reuse["verification"]["spot_command"]]
        full = dict(self.full, test_commands=plan, full_test_seconds=None)
        reuse = dict(self.reuse, test_commands=plan)
        result = compare(full, reuse)
        self.assertEqual(result["test_seconds"], {"full": None, "reuse": 0.75, "saved": None})
        self.assertEqual(result["command_executions"], {"full": 1, "reuse": 1, "saved": 0})
        self.assertEqual(result["full_plan_executions"], {"full": 1, "reuse": 1})
