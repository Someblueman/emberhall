"""Parked projects (28 November): a project whose only open tasks are parked is named to its owner."""
from __future__ import annotations

import unittest

from house import home
from tests.test_done_and_shown import house_state


def parked_state(*, migrated: bool) -> dict:
    state = house_state(shown=True)
    state["tasks"]["t3"] = {"project": "great-x", "status": "open", "ready": False, "owner": None,
                            "until": 0.0, "generation": 2, "artifacts": []}
    state["tasks"]["t7"] = {"project": "great-x", "status": "done", "artifacts": []}
    if migrated:
        state["maintenance"]["migrations"][home.PARKED] = {"at": 0.0}
    return state


class ParkedProjectsTests(unittest.TestCase):
    def test_nothing_changes_before_the_migration(self):
        state = parked_state(migrated=False)
        self.assertEqual({}, home.parked_projects(state))
        self.assertEqual("", home.parked_line(state, "rook"))

    def test_the_owner_is_told_which_tasks_are_parked_and_what_to_do(self):
        state = parked_state(migrated=True)
        self.assertEqual({"great-x": ["t3"]}, home.parked_projects(state))
        line = home.parked_line(state, "rook")
        self.assertIn("YOUR PROJECT great-x (Great X) HAS ONLY PARKED TASKS: t3 (generation 2)", line)
        self.assertIn("project-done", line)
        self.assertIn("ready TASK --expect GENERATION", line)
        self.assertIn("--project great-x and --ready", line)
        self.assertEqual("", home.parked_line(state, "tern"), "another owner hears nothing")
        self.assertNotIn("great-x", home.closing_projects(state), "a parked task does not wake the owner first")

    def test_a_ready_or_claimed_task_keeps_the_project_moving(self):
        state = parked_state(migrated=True)
        state["tasks"]["t8"] = {"project": "great-x", "status": "open", "ready": True, "owner": None}
        self.assertEqual({}, home.parked_projects(state))
        del state["tasks"]["t8"]
        state["tasks"]["t9"] = {"project": "great-x", "status": "claimed", "owner": "fern", "until": 500.0}
        self.assertEqual({}, home.parked_projects(state))

    def test_a_lapsed_claim_on_a_parked_task_still_counts_as_parked(self):
        state = parked_state(migrated=True)
        state["tasks"]["t3"].update(status="claimed", owner="fern", until=50.0)
        self.assertEqual({"great-x": ["t3"]}, home.parked_projects(state))
        state["tasks"]["t3"]["until"] = 500.0
        self.assertEqual({}, home.parked_projects(state), "a live claim is someone working")

    def test_during_house_repairs_only_house_projects_are_named(self):
        from house import shelf
        state = parked_state(migrated=True)
        state["maintenance"]["migrations"][shelf.HOUSE_REPAIRS] = {"at": 0.0}
        self.assertEqual({}, home.parked_projects(state), "a paused great project waits for the period to end")
        state["shelf"]["projects"]["great-x"]["slot"] = "house"
        self.assertEqual({"great-x": ["t3"]}, home.parked_projects(state))

    def test_finished_and_dropped_projects_are_not_named(self):
        state = parked_state(migrated=True)
        state["shelf"]["projects"]["great-x"]["status"] = "dropped"
        self.assertEqual({}, home.parked_projects(state))


if __name__ == "__main__":
    unittest.main()
