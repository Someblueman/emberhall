"""A mistyped mailbox command shows the right shape, keeping the legacy first line.

Callers scripts/fixed_read.py and scripts/prepare_choice_brief.py match the
exact first line to retry against an older client, so the first line must stay
exactly 'invalid resident command arguments' and the shape hint follows it.
"""
import tempfile
import unittest
from pathlib import Path

from house import mailbox


class ArgumentHintTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = Path(scratch.name) / "repo"
        self.workspace = Path(scratch.name) / "workspace"
        self.repo.mkdir()
        self.workspace.mkdir()

    def refusal(self, argv):
        with self.assertRaises(ValueError) as caught:
            mailbox.parse(argv, self.repo, self.workspace, "carol")
        return str(caught.exception)

    def test_missing_required_flag_is_named(self):
        message = self.refusal(["claim", "task-x", "--as", "carol", "--token", "tok"])
        self.assertEqual(message.splitlines()[0], "invalid resident command arguments")
        self.assertIn("usage:", message)
        self.assertIn("--expect", message)
        self.assertIn("required", message)

    def test_unknown_flag_is_named(self):
        message = self.refusal(["read", "--as", "carol", "--nope"])
        self.assertEqual(message.splitlines()[0], "invalid resident command arguments")
        self.assertIn("--nope", message)
        self.assertIn("unrecognized", message)

    def test_hint_never_shows_source_roots(self):
        message = self.refusal(["claim", "task-x", "--as", "carol", "--token", "tok"])
        self.assertNotIn(str(self.repo), message)
        self.assertNotIn(str(self.workspace), message)


if __name__ == "__main__":
    unittest.main()
