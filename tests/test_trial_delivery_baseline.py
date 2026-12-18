"""Measure the trial handoff at each boundary of a staged review install."""
import unittest
from pathlib import Path

from house import runtime
from house.home import Coordinator
from tests import test_review_install


class TrialDeliveryBaseline(unittest.TestCase):
    def setUp(self):
        fixture = test_review_install.ReviewInstallTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fixture = fixture

    def test_current_workflow_misses_the_trial(self):
        staged = self.fixture
        staged.migrate()
        staged.candidate()
        before = staged.record.read_state()

        def new_work():
            state = staged.record.read_state()
            return (len(state["life"]["requests"].keys() - before["life"]["requests"].keys()),
                    len(state["tasks"].keys() - before["tasks"].keys()))

        reviewed = staged.publish()
        self.assertEqual(reviewed["status"], "integrated")
        self.assertEqual(reviewed["review_install"]["status"], "queued")
        self.assertFalse(staged.install(staged.batch_due() - 1))
        self.assertEqual(runtime.selected(staged.record), staged.active)
        queued = new_work()

        self.assertTrue(staged.install())
        self.assertTrue(staged.coordinator.restarting)
        selected = runtime.selected(staged.record)
        self.assertEqual(selected["source_head"], reviewed["candidate_head"])
        selected_before_start = new_work()

        counts = [queued, selected_before_start]
        for _ in range(2):
            coordinator = Coordinator(staged.record, Path(selected["entry"]))
            coordinator.recover()
            self.assertFalse(coordinator.restarting)
            coordinator.renovate()
            self.assertFalse(coordinator.restarting)
            counts.append(new_work())
        print(f"New help requests and tasks at queue, selection, startup, restart: {counts}")
        self.assertEqual(counts, [(0, 0)] * 4)
