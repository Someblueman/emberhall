from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from house import wake_policy
from scripts.wake_letter_trial import (
    ENVELOPE, GREAT_DIRECTIVE, REVIEW_RUN, compare_fixture, fixture,
)


RULES = "Fixture charter, revision one.\n"


class WakeLetterTrialTests(unittest.TestCase):
    def trial(self, role):
        with TemporaryDirectory() as folder:
            state, assigned, current = fixture(role, Path(folder))
        return state, assigned, compare_fixture(state, assigned, current, RULES)

    def test_shared_boundaries_and_character_reduction(self):
        for role in ("builder", "reviewer", "explorer"):
            with self.subTest(role=role):
                state, _, trial = self.trial(role)
                body, marker, protected = trial.short.partition(ENVELOPE)
                self.assertEqual(marker + protected, wake_policy.active_prompt(state))
                self.assertLessEqual(3 * len(body), 2 * len(trial.current.partition(ENVELOPE)[0]))
                for duty in ("Preserve your durable identity", "Paginate using each returned through cursor",
                             "never acknowledge unseen events", "released_tasks", "Finish or release",
                             "Full resident manual", trial.manual.wake_revision, trial.manual.rules_revision):
                    self.assertIn(duty, body)

    def test_builder_retains_project_and_ownership_boundaries(self):
        _, _, trial = self.trial("builder")
        for duty in ("letter-task; generation 4", "Own scripts/example.py", "milestone deadline 40000",
                     "Compare the draft with the current letter", "if blocked, claimed or changed",
                     "BLOCKED:", "council renovation"):
            self.assertIn(duty, trial.short)

    def test_reviewer_retains_contribution_and_independence(self):
        _, _, trial = self.trial("reviewer")
        for duty in (REVIEW_RUN, "Verify the author", "exercise the changed behavior",
                     "trusted integration", "Preserve conflicts"):
            self.assertIn(duty, trial.short)

    def test_shellless_explorer_scope_and_release(self):
        _, _, trial = self.trial("explorer")
        self.assertIn(GREAT_DIRECTIVE, trial.current)
        for text in (trial.corrected, trial.short):
            self.assertNotIn(GREAT_DIRECTIVE, text)
            self.assertIn("house_journal tool with an argv array", text)
            for duty in ("lease of at least 3600 seconds", "30 minutes after explore-start",
                         "four different pages", "explore-release", "house ideas only"):
                self.assertIn(duty, text)

    def test_manual_checks_both_revisions(self):
        _, _, trial = self.trial("explorer")
        manual = trial.manual
        self.assertEqual(manual.read(manual.wake_revision, manual.rules_revision),
                         trial.corrected + "\nACTIVE RULES\n" + RULES)
        for wake, rules in (("stale", manual.rules_revision), (manual.wake_revision, "stale")):
            with self.assertRaisesRegex(ValueError, "stale manual revision"):
                manual.read(wake, rules)

    def test_helper_and_unknown_assignments_keep_full_letters(self):
        for role in ("helper", "unknown"):
            with self.subTest(role=role):
                _, _, trial = self.trial(role)
                self.assertEqual(trial.short, trial.current)

    def test_shelf_notices_trigger_full_letter_fallback(self):
        state, assigned, trial = self.trial("builder")
        state["shelf"]["choices"]["pending-choice"] = {}
        result = compare_fixture(state, assigned, trial.current, RULES)
        self.assertEqual(result.short, trial.current)
