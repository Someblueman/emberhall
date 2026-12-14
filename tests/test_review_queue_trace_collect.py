from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import os
import unittest
from unittest.mock import patch

from house import service_trace
from house.record_work import FIELDS
from scripts import review_queue_trace_collect as collector
from scripts.mailbox_installed_capture import Process
from scripts.review_queue_trace_retention import load_chunks


ARCHIVE = "a" * 64


class ReviewTraceCollectTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.process = Process(os.getpid(), 1000, ARCHIVE, root / "private")
        self.process.private.mkdir(mode=0o700)
        self.destination = root / "retained"
        self.destination.mkdir(mode=0o700)

    def write_tick(self, tick):
        elapsed = 0
        clock = SimpleNamespace(time=lambda: 1000 + tick + elapsed, monotonic=lambda: tick + elapsed)
        with patch.object(service_trace, "time", clock):
            batch = service_trace.Batch(ARCHIVE, "executing-archive")
            batch.tick = tick
            root = batch.begin("tick")
            elapsed = .03125
            review = batch.begin("source_review")
            review["waiting_reviews"] = tick % 2
            elapsed = .0625
            batch.end(review, False)
            admission = batch.begin("admission")
            elapsed = .125
            batch.end(admission, False)
            elapsed = .25
            batch.end(root, False)
            for span in batch.spans:
                span["record_work"] = dict.fromkeys(FIELDS, 0)
            batch.save(self.process.private, (tick - 1) % service_trace.SLOTS)

    def collect(self, last_tick, timeout=60):
        return collector.collect_chunks(self.destination, lambda: self.process,
                                        ARCHIVE, 1, last_tick, timeout=timeout)

    def test_retains_a_window_longer_than_the_ring(self):
        current = 0

        def advance(seconds):
            nonlocal current
            self.assertEqual(seconds, 1)
            current += 1
            self.write_tick(current)

        with patch.object(collector, "monotonic", lambda: current), patch.object(collector, "sleep", advance):
            chunks = list(self.collect(26))

        self.assertEqual(current, 26)
        self.assertEqual(len(chunks), 4)
        self.assertEqual(len(list(self.process.private.glob("coordinator-phases-*.json"))), 16)
        captures = load_chunks(chunks, ARCHIVE, 1, 26)
        rows = [row for capture in captures for row in capture.review_tick_rows()]
        self.assertEqual([row["tick"] for row in rows], list(range(1, 27)))
        self.assertEqual([row["waiting_reviews"] for row in rows], [tick % 2 for tick in range(1, 27)])
        self.assertEqual({row["source_review_seconds"] for row in rows}, {.03125})
        self.assertEqual({row["admission_seconds"] for row in rows}, {.0625})

    def test_stops_at_a_gap_and_at_an_overwritten_slot(self):
        self.write_tick(2)
        with self.assertRaisesRegex(FileNotFoundError, "coordinator-phases-0.json"):
            list(self.collect(2))
        self.write_tick(2 + service_trace.SLOTS)
        with self.assertRaisesRegex(ValueError, "tick 2 already rotated out"):
            list(self.collect(2))
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_stops_when_the_observed_process_restarts(self):
        for tick in range(1, 9):
            self.write_tick(tick)
        chunks = self.collect(9)
        first = next(chunks)
        self.process = replace(self.process, started_at=1001)
        self.write_tick(9)
        with self.assertRaisesRegex(ValueError, "coordinator changed"):
            next(chunks)
        self.assertEqual(len(load_chunks([first], ARCHIVE, 1, 8)), 1)

    def test_timeout_preserves_the_completed_prefix(self):
        for tick in range(1, 9):
            self.write_tick(tick)
        chunks = self.collect(9, timeout=1.5)
        current = 0

        def advance(seconds):
            nonlocal current
            current += seconds

        with patch.object(collector, "monotonic", lambda: current), patch.object(collector, "sleep", advance):
            first = next(chunks)
            with self.assertRaisesRegex(TimeoutError, "waiting for tick 9"):
                next(chunks)

        self.assertEqual(current, 1.5)
        self.assertEqual(len(load_chunks([first], ARCHIVE, 1, 8)), 1)
        with self.assertRaisesRegex(ValueError, "ends before the requested ticks"):
            load_chunks([first], ARCHIVE, 1, 9)

    def test_partial_slot_write_can_complete_before_the_deadline(self):
        slot = self.process.private / "coordinator-phases-0.json"
        slot.write_text('{"tick":')
        slot.chmod(0o600)
        with patch.object(collector, "sleep", side_effect=lambda _: self.write_tick(1)) as wait:
            chunks = list(self.collect(1))
        wait.assert_called_once()
        self.assertEqual(len(load_chunks(chunks, ARCHIVE, 1, 1)), 1)


if __name__ == "__main__":
    unittest.main()
