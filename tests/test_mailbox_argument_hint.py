"""A mistyped mailbox command shows the right shape, keeping the legacy first line.

Callers scripts/fixed_read.py and scripts/prepare_choice_brief.py match the
exact first line to retry against an older client, so the first line must stay
exactly 'invalid resident command arguments' and the shape hint follows it.

The same file covers the other mistyping a resident makes: a first word that is
no command at all. That refusal now names the word and the nearest real command
so the retry needs no separate help round trip, while a malformed request keeps
its legacy line.
"""
import tempfile
import unittest
from pathlib import Path

from house import mailbox


class RefusalHarness(unittest.TestCase):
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


class ArgumentHintTests(RefusalHarness):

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


class UnknownCommandTests(RefusalHarness):
    def test_near_miss_names_the_real_command(self):
        message = self.refusal(["tasks"])
        self.assertIn("unknown resident command 'tasks'", message)
        self.assertIn("did you mean 'task'", message)
        self.assertIn("--help", message)

    def test_unrelated_word_points_at_help_only(self):
        message = self.refusal(["xyzzy"])
        self.assertIn("unknown resident command 'xyzzy'", message)
        self.assertNotIn("did you mean", message)
        self.assertIn("--help", message)

    def test_malformed_request_keeps_the_legacy_line(self):
        self.assertEqual(self.refusal([]), "use a bounded normal resident command")
        self.assertEqual(self.refusal(["status", 7]), "use a bounded normal resident command")

    def test_echo_is_bounded_and_leaks_no_source_roots(self):
        message = self.refusal(["z" * 5000])
        self.assertLess(len(message), 200)
        self.assertNotIn(str(self.repo), message)
        self.assertNotIn(str(self.workspace), message)


if __name__ == "__main__":
    unittest.main()
