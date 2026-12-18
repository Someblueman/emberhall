"""A room turn builds rooms again, whatever house project is active (29 November)."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from house import course, home, providers, shelf


def state(migrated: bool) -> dict:
    migrations = {home.ROOM_TURN: {"sequence": 9}} if migrated else {}
    return {"at": 100.0 + 14 * 86400, "shelf": {}, "maintenance": {"migrations": migrations},
            "life": {"rooms": {"door": {"name": "The Door", "status": "open", "opened_at": 100.0}}}}


class Stub:
    def __init__(self, count):
        self.count = count
        self.running = {}

    def focus_record(self):
        return {"count": self.count}

    def improve_backing_off(self, state=None):
        return False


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

    def test_house_work_migration_retires_room_turns_in_both_rotations(self):
        current = state(True)
        current["maintenance"]["migrations"][course.SCOPE] = {"at": 1}
        with patch("house.shelf.house_only", return_value=False):
            self.assertEqual("room", home.Coordinator.home_focus(Stub(1), current))
        self.assertTrue(home.room_turn(current))
        current["maintenance"]["migrations"][shelf.HOUSE_WORK_MATTERS] = {"at": 2}
        self.assertFalse(home.room_turn(current))
        self.assertEqual(["improve"] * 6, rotation(current, 6))
        with patch("house.shelf.house_only", return_value=False):
            self.assertEqual("improve", home.Coordinator.home_focus(Stub(1), current))
        with patch("house.shelf.house_only", return_value=True), \
                patch("house.home.house_work_line", return_value="ADVANCE THE HOUSE PROJECT.\n"):
            self.assertIn("ADVANCE THE HOUSE PROJECT", home.focus_prompt(current, "room"))
        line = home.room_line(current)
        self.assertIn("only when an active house project's milestone needs one", line)
        self.assertNotIn("ROOM TURN", line)
        self.assertNotIn("visitor", line)


class FloorLineTests(unittest.TestCase):
    def test_room_lines_say_how_full_each_floor_is_and_how_to_earn_the_next(self):
        current = state(True)
        current["life"]["rooms"] = {f"room-{index}": {"name": f"Room {index}", "status": "open", "floor": 0,
                                                       "opened_at": 100.0} for index in range(23)}
        line = home.room_line(current)
        self.assertIn("Ground floor 23/24 rooms", line)
        self.assertIn("New rooms go on floor 0", line)
        self.assertIn("propose floor 1 through the council", line)
        self.assertIn("--as YOUR-ID propose FLOOR-ID --mode floor --title TITLE --file FLOOR.json --reason", line)
        current["life"]["rooms"]["room-23"] = {"name": "Room 23", "status": "closed", "floor": 0}
        line = home.room_line(current)
        self.assertIn("No approved floor has space", line)
        self.assertIn("floor N once the council has enacted a floor with space, task", line)
        self.assertNotIn("floor 0, task", line)
        current["maintenance"]["migrations"][shelf.HOUSE_WORK_MATTERS] = {"at": 2}
        line = home.room_line(current)
        self.assertIn("only when an active house project's milestone needs one", line)
        self.assertIn("No approved floor has space", line)


class CouncilTurnTests(unittest.TestCase):
    def setUp(self):
        self.state = state(True)
        self.state.update(tasks={}, proposals={}, rule_revision="current")
        self.migrations = self.state["maintenance"]["migrations"]
        self.migrations[course.SCOPE] = {"at": 1}
        self.now = self.state["at"]
        self.coordinator = home.Coordinator.__new__(home.Coordinator)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.coordinator.private = Path(folder.name)
        self.coordinator.running = {}

    def focus(self, house_only):
        with patch("house.shelf.house_only", return_value=house_only), \
                patch("house.home.time.time", return_value=self.now):
            return self.coordinator.home_focus(self.state)

    def record(self, run, focus, hours_ago):
        with patch("house.home.time.time", return_value=self.now - hours_ago * 3600):
            self.coordinator.record_focus(run, focus)

    def enable(self):
        self.migrations[providers.COUNCIL_TURN] = {"at": 1}
        self.migrations[providers.INSTALL_AFTER_REVIEW] = {"at": 1}

    def test_daily_turn_interrupts_both_rotations_and_the_ordinary_count_resumes(self):
        for index in range(5):
            self.record(f"ordinary-{index}", "improve", 1)
        before = [self.focus(house_only) for house_only in (False, True)]
        self.assertNotIn("council", before)
        self.assertEqual("room", before[1])
        self.enable()
        self.assertEqual(["council", "council"], [self.focus(False), self.focus(True)])
        self.record(None, "council", 0)
        self.assertEqual("council", self.focus(False), "refused admission did not start a turn")
        self.record("daily", "council", 0)
        self.assertEqual(5, self.coordinator.focus_record()["count"])
        self.assertEqual(before, [self.focus(False), self.focus(True)])
        self.record("ordinary-5", "room", 0)
        self.assertEqual("daily", self.coordinator.focus_record()["council"]["run"])
        self.assertEqual("improve", self.focus(True))
        self.now += 24 * 3600 - 1
        self.assertNotEqual("council", self.focus(True))
        self.now += 1
        self.assertEqual("council", self.focus(True))

    def test_pending_steps_allow_a_followup_after_two_hours(self):
        self.enable()
        proposal = {"mode": "rule", "status": "pending", "base": "current", "author": "alice",
                    "trial": {"task": "trial"}, "endorsements": {"bob": {}, "carol": {}},
                    "notice": {"at": self.now - 24 * 3600}}
        for step, changes in (
            ("trial", {"trial": None, "endorsements": {}, "notice": None}),
            ("endorsement", {"endorsements": {"bob": {}}, "notice": None}),
            ("notice", {"notice": None}),
            ("enact", {}),
        ):
            with self.subTest(step=step):
                self.state["proposals"]["rule"] = proposal | changes
                self.record("earlier", "council", 1.99)
                self.assertNotEqual("council", self.focus(True))
                self.record("earlier", "council", 2)
                self.assertEqual("council", self.focus(False))
                self.assertEqual("council", self.focus(True))

        for reason, changes in (
            ("veto window", {"notice": {"at": self.now - 24 * 3600 + 1}}),
            ("vetoed", {"status": "vetoed"}),
            ("stale", {"base": "previous"}),
            ("retired install path", {"mode": "renovation", "trial": None}),
            ("Steward enactment", {"mode": "wake-prompt"}),
        ):
            with self.subTest(reason=reason):
                self.state["proposals"]["rule"] = proposal | changes
                self.assertNotEqual("council", self.focus(True))

    def test_active_council_run_blocks_another_even_after_24_hours(self):
        self.enable()
        self.record("still-home", "council", 25)
        run = {"status": "active", "started_at": self.now - 25 * 3600}
        self.state["life"]["runs"] = {"still-home": run}
        self.assertNotEqual("council", self.focus(False), "also blocked before reconnecting to the run")
        self.assertNotEqual("council", self.focus(True))
        run["status"] = "ended"
        self.assertEqual("council", self.focus(True))

    def test_council_prompt_has_all_steps_in_both_variants(self):
        self.enable()
        for slim in (False, True):
            for house_only in (False, True):
                with self.subTest(slim=slim, house_only=house_only), \
                        patch("house.shelf.house_only", return_value=house_only):
                    prompt = home.focus_prompt(self.state, "council", slim=slim)
                    steps = ["python3 -m house.steward --as YOUR-ID sync", "Run and record a trial",
                             "failed or rejected runs and reviews", "docs/proposals/<rule-id>.md",
                             "Never post VETO or REPEAL"]
                    positions = [prompt.index(step) for step in steps]
                    self.assertEqual(sorted(positions), positions)
                    for words in ("fixed journal channel", "independent assessment", "never your own proposal",
                                  "never to make up a quorum", "Post notice", "24-hour veto window", "house status",
                                  "the journal", "`learn` events", "docs/STEWARD_ORDERS.md", "owner changes",
                                  "Hearth complaints", "propose --mode rule", "citing the evidence",
                                  "one Hearth line", "No ceremonial proposals", "docs/COUNCIL.md"):
                        self.assertIn(words, prompt)

    def test_install_guidance_preserves_earlier_prompts(self):
        for slim in (False, True):
            with self.subTest(slim=slim):
                self.migrations.pop(providers.COUNCIL_TURN, None)
                self.migrations.pop(providers.INSTALL_AFTER_REVIEW, None)

                def prompts():
                    return (home.focus_prompt(self.state, "improve", slim=slim),
                            home.course_prompt(self.state, {}, slim=slim))

                for prompt in prompts():
                    self.assertIn("council renovation", prompt)
                self.migrations[providers.INSTALL_AFTER_REVIEW] = {"at": 1}
                for prompt in prompts():
                    self.assertNotIn("integrate RUN --publish", prompt)
                self.enable()
                for prompt in prompts():
                    self.assertNotIn("council renovation", prompt)
                    self.assertIn("Independent review and successful integration", prompt)
                    self.assertIn("integrate RUN --publish", prompt)


if __name__ == "__main__":
    unittest.main()
