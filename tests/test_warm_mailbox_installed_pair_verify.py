import hashlib
import unittest

from scripts.warm_mailbox_installed_pair_verify import validate


def fixture():
    plan = {
        "format": "warm-mailbox-installed-pair-v1",
        "requests": [{"id": "r1"}],
        "ticks": [{"id": "t1", "due_ms": 10}, {"id": "t2", "due_ms": 20}],
    }
    plan_sha = hashlib.sha256(b"frozen plan bytes").hexdigest()
    capture = {
        "format": plan["format"], "phase": "after", "plan_sha256": plan_sha,
        "runtime_sha256": "f" * 64, "traffic_sha256": "e" * 64,
        "raw_trace_sha256": "d" * 64, "dropped_rows": 0,
        "requests": [{"id": "r1", "read_calls": 0, "replay_applies": 0}],
        "ticks": [{"id": "t1"}, {"id": "t2"}],
    }
    return plan, plan_sha, capture


class VerifyTests(unittest.TestCase):
    def test_synthetic_hashes_never_pass_as_installed_evidence(self):
        plan, plan_sha, capture = fixture()
        result = validate(plan, plan_sha, {"after": capture})
        self.assertEqual(result["status"], "unsupported")
        self.assertIn("do not attest execution", result["reason"])

    def test_missing_tick_fails_closed(self):
        plan, plan_sha, capture = fixture()
        capture["ticks"].pop()
        with self.assertRaisesRegex(ValueError, "tick coverage mismatch"):
            validate(plan, plan_sha, {"after": capture})

    def test_duplicate_tick_fails_closed(self):
        plan, plan_sha, capture = fixture()
        capture["ticks"][1]["id"] = "t1"
        with self.assertRaisesRegex(ValueError, "duplicate after tick id"):
            validate(plan, plan_sha, {"after": capture})

    def test_invalid_read_counter_fails_closed(self):
        plan, plan_sha, capture = fixture()
        capture["requests"][0]["read_calls"] = True
        with self.assertRaisesRegex(ValueError, "invalid after read_calls"):
            validate(plan, plan_sha, {"after": capture})


if __name__ == "__main__":
    unittest.main()
