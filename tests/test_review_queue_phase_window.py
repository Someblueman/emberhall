import os
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from house.record_work import initialize
from house.service_trace import SLOTS, phase, review_queue_depth, traced
from scripts.mailbox_installed_capture import Capture, Process, ReceiptTiming, ReviewPhases, capture
from scripts.review_queue_live_comparison import phase_samples
from scripts.review_queue_phase_window import export_journal_phase_window, export_phase_window
from tests.support import HouseCase


@traced("tick", batch=True)
def write_tick(owner, depth, advance=lambda _: None):
    requests = {str(index): {"review_run": "fixture", "status": "pending"} for index in range(depth)}
    advance(0.01)
    with phase(owner, "source_review"):
        review_queue_depth(owner, {"life": {"requests": requests}})
        advance(0.01)
    with phase(owner, "admission"):
        advance(0.01)


class ReviewPhaseWindowTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.runtime = "a" * 64
        # Keep wall and monotonic clocks locked together while running the real
        # trace writer so parallel CPU preemption between time.time() and
        # time.monotonic() cannot trip the 1 ms capture clock-continuity check.
        base_wall = 1_700_000_000.0
        mono = 100.0

        def advance(step):
            nonlocal mono
            mono += step

        self.process = Process(os.getpid(), base_wall + mono - 1.0, self.runtime, Path(directory))
        owner = SimpleNamespace(private=self.process.private, record=SimpleNamespace(),
                                _service_trace_runtime_sha256=self.runtime,
                                _service_trace_runtime_binding="executing-archive")
        initialize(owner.record)
        self.last_tick = SLOTS + 4
        with patch("house.service_trace.time.time", side_effect=lambda: base_wall + mono), \
             patch("house.service_trace.time.monotonic", side_effect=lambda: mono):
            for tick in range(1, SLOTS + 1):
                advance(0.05)
                write_tick(owner, tick % 2, advance)
            self.first = self.grab(1, SLOTS)
            for tick in range(SLOTS + 1, self.last_tick + 1):
                advance(0.05)
                write_tick(owner, tick % 2, advance)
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


class ReviewJournalPhaseWindowTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.archive = "a" * 64
        origin = self.record.read_state()["at"] + 10
        self.starts_at = origin + 2
        self.ends_at = origin + 6
        self.first = self.say_at(self.starts_at)
        self.last = self.say_at(self.ends_at)
        self.say_at(self.ends_at + 10)
        self.window = self.first["sequence"], self.last["sequence"]
        self.process = Process(os.getpid(), origin - 1, self.archive, self.root)
        self.left = self.chunk([(7, origin + 1, None), (8, self.starts_at, 3), (9, origin + 4, 4)])
        self.right = self.chunk([(10, self.ends_at, 5), (11, origin + 8, None)])

    def say_at(self, clock):
        with patch("house.record.time.time", return_value=clock):
            return self.record.append("say", "alice", {"text": "Fixture journal event"})

    def chunk(self, samples):
        phases = tuple(ReviewPhases(tick, clock, 0.125, 0.25, depth) for tick, clock, depth in samples)
        receipts = ReceiptTiming(0, 0, (), (), ())
        return Capture(self.process, (1.0,) * len(phases), (0,) * len(phases), None, self.archive,
                       "executing-archive", True, receipts, phases)

    def export(self, *chunks, window=None):
        return export_journal_phase_window(self.record, window or self.window, iter(chunks),
                                           runtime_sha256=self.archive)

    def test_joins_chunks_inclusive_of_boundaries_and_preserves_guards(self):
        result = self.export(self.left, self.right)
        self.assertEqual(result["window"], list(self.window))
        self.assertEqual(result["verified_head"], self.last["head"])
        self.assertEqual(result["guard_ticks"], [7, 11])
        self.assertEqual([(row["tick"], row["waiting_reviews"]) for row in result["ticks"]],
                         [(8, 3), (9, 4), (10, 5)])
        self.assertEqual([phase.tick for phase in self.left.review_phases], [7, 8, 9])
        self.assertEqual([phase.tick for phase in self.right.review_phases], [10, 11])

    def test_refuses_unrelated_or_incomplete_coverage(self):
        unrelated = self.chunk([(1, self.ends_at + 11, 1), (2, self.ends_at + 12, 1)])
        empty = self.chunk([(1, self.starts_at - 1, None), (2, self.ends_at + 1, None)])
        for chunks, error in [((self.left,), "do not bracket"), ((self.right,), "do not bracket"),
                              ((unrelated,), "do not bracket"), ((empty,), "no source-review phase starts")]:
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                self.export(*chunks)
        with self.assertRaisesRegex(ValueError, "verified journal does not cover"):
            self.export(self.left, self.right, window=(self.window[0], self.window[1] + 2))

    def test_refuses_a_missing_tick_even_with_both_guards(self):
        gap = replace(self.right, review_phases=self.right.review_phases[1:])
        with self.assertRaisesRegex(ValueError, "ticks are not consecutive"):
            self.export(self.left, gap)

    def test_refuses_out_of_order_wall_clocks_and_another_process(self):
        clock_back = self.chunk([(10, self.starts_at - 0.5, 5), (11, self.ends_at + 1, None)])
        with self.assertRaisesRegex(ValueError, "wall clocks are missing or out of order"):
            self.export(self.left, clock_back)
        restart = replace(self.right, process=replace(self.process, pid=self.process.pid + 1))
        with self.assertRaisesRegex(ValueError, "coordinator instance changed"):
            self.export(self.left, restart)
