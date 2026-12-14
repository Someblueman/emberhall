import os
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest

from house.record_work import initialize
from house.service_trace import SLOTS, phase, review_queue_depth, traced
from scripts.mailbox_installed_capture import Process, capture
from scripts.review_queue_live_comparison import phase_samples
from scripts.review_queue_phase_window import export_phase_window


@traced("tick", batch=True)
def write_tick(owner, depth):
    requests = {str(index): {"review_run": "fixture", "status": "pending"} for index in range(depth)}
    with phase(owner, "source_review"):
        review_queue_depth(owner, {"life": {"requests": requests}})
    with phase(owner, "admission"):
        pass


class ReviewPhaseWindowTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.runtime = "a" * 64
        self.process = Process(os.getpid(), time.time(), self.runtime, Path(directory))
        owner = SimpleNamespace(private=self.process.private, record=SimpleNamespace(),
                                _service_trace_runtime_sha256=self.runtime,
                                _service_trace_runtime_binding="executing-archive")
        initialize(owner.record)
        self.last_tick = SLOTS + 4
        for tick in range(1, SLOTS + 1):
            write_tick(owner, tick % 2)
        self.first = self.grab(1, SLOTS)
        for tick in range(SLOTS + 1, self.last_tick + 1):
            write_tick(owner, tick % 2)
        self.second = self.grab(SLOTS + 1, self.last_tick)

    def grab(self, first, last):
        return capture(lambda: self.process, self.runtime, first, last)

    def export(self, *chunks):
        return export_phase_window(iter(chunks), 1, self.last_tick, runtime_sha256=self.runtime)

    def test_exports_twenty_ticks_across_rotation(self):
        with self.assertRaisesRegex(ValueError, "missing or rotated"):
            self.grab(1, 1)
        rows = self.export(self.first, self.second)
        self.assertEqual([row["tick"] for row in rows], list(range(1, self.last_tick + 1)))
        self.assertEqual({depth: len(samples) for depth, samples in phase_samples({"ticks": rows}).items()},
                         {0: 10, 1: 10})

    def test_refuses_missing_repeated_misordered_or_excess_ticks(self):
        gap = replace(self.second, review_phases=self.second.review_phases[1:])
        excess = replace(self.second, review_phases=(*self.second.review_phases, self.second.review_phases[-1]))
        for chunks in ((self.first,), (self.first, gap), (self.first, self.first, self.second),
                       (self.second, self.first), (self.first, excess)):
            with self.subTest(chunks=len(chunks)), self.assertRaisesRegex(ValueError, "review phase tick"):
                self.export(*chunks)

    def test_refuses_a_restart_and_unbound_trace(self):
        changed = replace(self.second, process=replace(self.process, started_at=self.process.started_at + 1))
        with self.assertRaisesRegex(ValueError, "coordinator instance changed"):
            self.export(self.first, changed)
        for changes in ({"runtime_embedded": False}, {"runtime_binding": "configured-runtime"},
                        {"runtime_sha256": "b" * 64}):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "not bound"):
                self.export(self.first, replace(self.second, **changes))

    def test_refuses_missing_pair_or_depth(self):
        with self.assertRaisesRegex(ValueError, "incomplete review and admission phase pairs"):
            self.export(self.first, replace(self.second, review_phases=None))
        first_phase, *rest = self.second.review_phases
        missing_depth = replace(self.second, review_phases=(replace(first_phase, waiting_reviews=None), *rest))
        with self.assertRaisesRegex(ValueError, "missing verified review queue depth"):
            self.export(self.first, missing_depth)
