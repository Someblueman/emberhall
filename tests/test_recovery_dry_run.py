"""Run the coordinator recovery hook dry-run script and require it green."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class RecoveryDryRunTests(unittest.TestCase):
    def test_dry_run_script_green(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "recovery_dry_run.py")],
            cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, (proc.stdout, proc.stderr))
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["recovery_dry_run"], "green")
        self.assertTrue(payload["outcomes"]["outcome1"]["ok"])
        self.assertTrue(payload["outcomes"]["outcome2"]["ok"])
        self.assertTrue(payload["outcomes"]["outcome3"]["ok"])
        self.assertIn("recovered_at", json.dumps(payload))
        self.assertGreater(payload["before_after"]["one_pass_hook_seconds"], 0)


if __name__ == "__main__":
    unittest.main()
