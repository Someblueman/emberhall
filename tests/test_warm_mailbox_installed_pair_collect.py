import unittest

from scripts.warm_mailbox_installed_pair_collect import collect


class CollectTests(unittest.TestCase):
    def test_cannot_emit_installed_observation_from_a_plan(self):
        result = collect({"runtime_sha256": {"before": "a" * 64, "after": "b" * 64}})
        self.assertEqual(result["status"], "unsupported")
        self.assertIn("pinned runtime", result["reason"])
        self.assertNotIn("runtime_sha256", result)


if __name__ == "__main__":
    unittest.main()
