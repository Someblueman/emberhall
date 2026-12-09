"""Project closure removes its remaining tasks from the short ready list."""

import unittest

from house.small_status import small_status
from tests.test_small_status import HEAD, fixture


class SmallStatusProjectActivityTests(unittest.TestCase):
    def test_ready_lists_only_active_project_work_and_ordinary_tasks(self):
        state = fixture()
        state["shelf"]["projects"]["dropped"] = {"status": "dropped"}
        ready = state["tasks"]["ready"]
        state["tasks"]["done-project-work"] = ready | {"project": "done"}
        state["tasks"]["dropped-project-work"] = ready | {"project": "dropped"}
        state["tasks"]["project-work"] = ready | {"project": "project"}

        for section in ("all", "ready"):
            with self.subTest(section=section):
                page = small_status(state, HEAD, "bob", section=section, at=20)["sections"]["ready"]
                self.assertEqual(["project-work", "expired", "ready"],
                                 [row["id"] for row in page["rows"]])
                self.assertEqual(0, page["remaining"])
