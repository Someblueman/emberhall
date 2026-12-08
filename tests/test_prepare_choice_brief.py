import json
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import call, patch

from tests.test_choice_brief import ALPHA, BETA, CHOICE, ROOT

import prepare_choice_brief


ACTOR = "resident-voter"
VOTE = {"kind": "vote", "id": "house-choice-demo", "slot": "house",
        "opened_sequence": 7, "candidates": ["beta", "alpha"]}
QUEUE = {"items": [VOTE]}
NO_VOTE = {"items": [{"kind": "help"}]}


class PrepareChoiceBriefTests(unittest.TestCase):
    def test_collects_roster_and_opens_every_saved_brief(self):
        with tempfile.TemporaryDirectory() as tmp:
            saved = Path(tmp) / "voter's files"
            saved.mkdir()
            with (patch.object(prepare_choice_brief, "read_mailbox",
                               side_effect=[QUEUE, CHOICE, ALPHA, BETA, QUEUE]) as mailbox,
                  patch.object(prepare_choice_brief.tempfile, "mkdtemp", return_value=str(saved))):
                page = prepare_choice_brief.prepare(ACTOR)
            self.assertEqual(mailbox.call_args_list, [
                call(ACTOR, "status", "--queue", "--limit", "50"),
                call(ACTOR, "read", "--full", "7"),
                call(ACTOR, "status", "--idea", "alpha", "--raw"),
                call(ACTOR, "status", "--idea", "beta", "--raw"),
                call(ACTOR, "status", "--queue", "--limit", "50"),
            ])
            self.assertEqual(json.loads((saved / "choice.json").read_text()), CHOICE)
            self.assertIn("Ship the alpha outcome.", page)
            self.assertIn("Ship the beta outcome.", page)
            self.assertIn("docs/STEWARD_ORDERS.md", page)
            self.assertIn("docs/SHELF.md", page)
            commands = [line.split("expand: ", 1)[1] for line in page.splitlines()
                        if "expand: " in line]
            self.assertEqual(len(commands), 2)
            for command, brief in zip(commands, (ALPHA, BETA), strict=True):
                argv = shlex.split(command)
                self.assertEqual(json.loads(Path(argv[-1]).read_text()), brief)
                result = subprocess.run(argv, cwd=ROOT, check=True, capture_output=True, text=True)
                self.assertIn(brief["idea"]["title"], result.stdout)

    def test_older_mailbox_retries_only_an_argument_refusal(self):
        unsupported = ValueError("house mailbox: invalid resident command arguments")
        with patch.object(prepare_choice_brief, "read_mailbox",
                          side_effect=[unsupported, ALPHA]) as mailbox:
            self.assertEqual(prepare_choice_brief.read_full_idea(ACTOR, "alpha"), ALPHA)
        self.assertEqual(mailbox.call_args_list, [
            call(ACTOR, "status", "--idea", "alpha", "--raw"),
            call(ACTOR, "status", "--idea", "alpha"),
        ])
        with patch.object(prepare_choice_brief, "read_mailbox",
                          side_effect=ValueError("unknown idea: alpha")) as mailbox:
            with self.assertRaisesRegex(ValueError, "unknown idea: alpha"):
                prepare_choice_brief.read_full_idea(ACTOR, "alpha")
        self.assertEqual(mailbox.call_count, 1)

    def test_full_idea_never_accepts_a_compact_fallback(self):
        unsupported = ValueError("house mailbox: invalid resident command arguments")
        with patch.object(prepare_choice_brief, "read_mailbox",
                          side_effect=[unsupported, ALPHA | {"expand": "status --idea alpha --raw"}]):
            with self.assertRaisesRegex(ValueError, "expected a complete idea"):
                prepare_choice_brief.read_full_idea(ACTOR, "alpha")

    def test_absent_and_closed_vote_stop_before_saving(self):
        cases = [([NO_VOTE], "no open house vote"),
                 ([QUEUE, CHOICE, ALPHA, BETA, NO_VOTE], "left your queue")]
        for replies, message in cases:
            with (self.subTest(message=message),
                  patch.object(prepare_choice_brief, "read_mailbox", side_effect=replies),
                  patch.object(prepare_choice_brief.tempfile, "mkdtemp") as make_directory):
                with self.assertRaisesRegex(ValueError, message):
                    prepare_choice_brief.prepare(ACTOR)
                make_directory.assert_not_called()

    def test_declines_a_roster_different_from_the_queue(self):
        wrong_queue = {"items": [VOTE | {"candidates": ["alpha"]}]}
        with patch.object(prepare_choice_brief, "read_mailbox",
                          side_effect=[wrong_queue, CHOICE]) as mailbox:
            with self.assertRaisesRegex(ValueError, "does not match"):
                prepare_choice_brief.prepare(ACTOR)
        self.assertEqual(mailbox.call_count, 2)
