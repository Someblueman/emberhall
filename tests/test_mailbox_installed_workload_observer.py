import os
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from house.record_work import initialize
from house.service_trace import traced
from scripts.mailbox_installed_capture import Process, capture, compare
from scripts.mailbox_installed_workload_observer import Schedule, observe


class Clock:
    now = 1000

    def read(self):
        return self.now

    def sleep(self, seconds):
        self.now += round(seconds * 1_000_000_000)


class ObserverTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.process = Process(os.getpid(), 1, "a" * 64, Path(directory.name))
        self.schedule = Schedule(("room-requests", "queued-actions"), (0, 100), 10, "f" * 64)
        self.clock = Clock()

    def sample(self, reader, process_reader=None, *, origin=1000):
        return observe(self.schedule, self.process, 1, origin,
                       process_reader or (lambda: self.process), reader,
                       clock=self.clock.read, sleep=self.clock.sleep)

    def test_capture_consumes_precollected_counts_with_real_trace_writer(self):
        record = SimpleNamespace()
        initialize(record)
        owner = SimpleNamespace(private=self.process.private, record=record)

        @traced("tick", batch=True)
        def tick(_):
            pass

        fixture = self.process.private / "fixture"
        for at, counts in ((1000, (2, 1)), (1100, (0, 1))):
            for name, count in zip(self.schedule.classes, counts):
                queue = fixture / str(at) / name
                queue.mkdir(parents=True)
                for index in range(count):
                    (queue / str(index)).touch()

        def read(classes):
            self.assertEqual(classes, self.schedule.classes)
            return tuple(len(list((fixture / str(self.clock.now) / name).iterdir()))
                         for name in classes)

        observation = self.sample(read)
        tick(owner)
        tick(owner)
        result = capture(lambda: self.process, self.process.runtime_sha256, 1, 2,
                         observe_workload=observation.workload)
        self.assertEqual(result.workload.pending, ((2, 1), (0, 1)))
        self.assertEqual(compare(result, result)["baseline_tick_replay_attempts"], (0, 0))
        self.assertEqual([s.began_ns for s in observation.samples], [1000, 1100])
        self.assertTrue(all(s.before == s.after == self.process for s in observation.samples))

    def test_late_wake_does_not_backfill_and_next_window_is_observed(self):
        self.clock.now = 1010
        calls = []
        observation = self.sample(lambda _: calls.append(self.clock.now) or (0, 0))
        self.assertEqual(calls, [1100])
        self.assertEqual([s.status for s in observation.samples], ["late", "scheduled"])
        self.assertIsNone(observation.samples[0].pending)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            observation.workload(self.process, range(1, 3))

    def test_snapshot_returning_at_deadline_cannot_be_used(self):
        def slow_read(_):
            self.clock.now += 10
            return (9, 4)

        observation = self.sample(slow_read)
        self.assertEqual(observation.samples[0].ended_ns, 1010)
        self.assertEqual(observation.samples[0].after, self.process)
        self.assertEqual([s.status for s in observation.samples], ["late", "late"])
        self.assertTrue(all(s.pending is None for s in observation.samples))
        with self.assertRaisesRegex(ValueError, "incomplete"):
            observation.workload(self.process, range(1, 3))

    def test_same_pid_with_new_start_is_a_different_process(self):
        restarted = replace(self.process, started_at=2)
        identities = iter((self.process, restarted, restarted))
        observation = self.sample(lambda _: (0, 0), lambda: next(identities))
        self.assertEqual([s.status for s in observation.samples],
                         ["identity unavailable or changed"] * 2)
        self.assertIsNone(observation.samples[0].pending)

    def test_exact_tick_coverage_and_frozen_class_order(self):
        observation = self.sample(lambda _: (1, 0))
        for process, ticks in ((self.process, [2, 3]),
                               (replace(self.process, pid=self.process.pid + 1), [1, 2])):
            with self.assertRaisesRegex(ValueError, "tick range"):
                observation.workload(process, ticks)
        self.assertNotEqual(self.schedule.digest(),
                            replace(self.schedule, classes=self.schedule.classes[::-1]).digest())
        self.assertNotEqual(self.schedule.digest(),
                            replace(self.schedule, plan_sha256="e" * 64).digest())
        with self.assertRaisesRegex(ValueError, "nonoverlapping"):
            replace(self.schedule, window_ns=101)

    def test_unavailable_or_malformed_counts_are_not_zero_work(self):
        def unavailable(_):
            raise FileNotFoundError

        for read in (unavailable, lambda _: (True, 0), lambda _: (0,)):
            self.clock.now = 1000
            observation = self.sample(read)
            self.assertEqual([s.status for s in observation.samples], ["pending counts unavailable"] * 2)
            with self.assertRaisesRegex(ValueError, "incomplete"):
                observation.workload(self.process, [1, 2])
