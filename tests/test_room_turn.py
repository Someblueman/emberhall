"""A room turn builds rooms again, whatever house project is active (29 November)."""
import unittest
from unittest.mock import patch

from house import home


def state(migrated: bool) -> dict:
    migrations = {home.ROOM_TURN: {"sequence": 9}} if migrated else {}
    return {"at": 100.0 + 14 * 86400, "shelf": {}, "maintenance": {"migrations": migrations},
            "life": {"rooms": {"door": {"name": "The Door", "status": "open", "opened_at": 100.0}}}}


class Stub:
    def __init__(self, count):
        self.count = count

    def focus_record(self):
        return {"count": self.count}


def rotation(current: dict, turns: int) -> list:
    with patch("house.shelf.house_only", return_value=True):
        return [home.Coordinator.home_focus(Stub(count), current) for count in range(turns)]


class RoomTurnTests(unittest.TestCase):
    def test_one_run_in_six_is_a_room_turn_during_the_house_only_period(self):
        self.assertEqual(["improve", "room"] * 3, rotation(state(False), 6))
        self.assertEqual(["improve"] * 5 + ["room"], rotation(state(True), 6))

    def test_a_room_turn_is_not_sent_to_the_house_project_during_repairs(self):
        with patch("house.shelf.house_only", return_value=True), \
                patch("house.home.house_work_line", return_value="ADVANCE THE HOUSE PROJECT.\n"):
            before = home.focus_prompt(state(False), "room")
            after = home.focus_prompt(state(True), "room")
            improve = home.focus_prompt(state(True), "improve")
        self.assertIn("ADVANCE THE HOUSE PROJECT", before)
        self.assertNotIn("ADVANCE THE HOUSE PROJECT", after)
        self.assertIn("ROOM TURN", after)
        self.assertIn("record life kind room-plan", after)
        self.assertIn("the last room opened 14 day(s) ago", after)
        self.assertIn("naming the rooms you considered", after)
        self.assertIn("ADVANCE THE HOUSE PROJECT", improve, "improve turns still advance the house project")

    def test_a_room_turn_has_its_own_instructions_outside_the_repairs_period(self):
        with patch("house.shelf.house_only", return_value=False), \
                patch("house.home.house_work_line", return_value="ADVANCE THE HOUSE PROJECT.\n"):
            before = home.focus_prompt(state(False), "room")
            after = home.focus_prompt(state(True), "room")
        self.assertIn("If its next piece is a room", before)
        self.assertNotIn("ADVANCE THE HOUSE PROJECT", after)
        self.assertIn("ROOM TURN", after)
        self.assertTrue(after.endswith(".\n"))


if __name__ == "__main__":
    unittest.main()
