import json
import os
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from house.record_work import FIELDS, initialize
from house.service_trace import SLOTS, traced
from scripts.mailbox_installed_capture import Process, Workload, capture, compare


class InstalledCaptureTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.process = Process(123, 1000, "a" * 64, Path(directory.name))
        self.workload = Workload("f" * 64, ((1, 2), (2, 0)))

    def write_tick(self, tick, **changes):
        wall = 1000 + tick
        row = dict(format="house-coordinator-phase-v1", pid=self.process.pid,
                   tick=tick, wall_start=wall, wall_end=wall + .25,
                   monotonic_start=tick, elapsed=.25, dropped=0, trace_faulted=False,
                   spans=[dict(id=0, parent=None, phase="tick", start=0, end=.25,
                               elapsed=.25, wall_start=wall, wall_end=wall + .25,
                               failed=False, record_work=dict.fromkeys(FIELDS, 0))])
        row.update(changes)
        path = self.process.private / f"coordinator-phases-{(tick - 1) % SLOTS}.json"
        path.write_text(json.dumps(row))
        path.chmod(0o600)

    def grab(self, first=16, last=17, *, process=None, expected=None, workload=None):
        return capture(process or (lambda: self.process),
                       expected or self.process.runtime_sha256, first, last,
                       observe_workload=workload)

    def test_actual_trace_writer_output_is_accepted_under_fixture_provenance(self):
        record = SimpleNamespace()
        initialize(record)
        owner = SimpleNamespace(private=self.process.private, record=record)

        @traced("tick", batch=True)
        def tick(_):
            pass

        tick(owner)
        process = replace(self.process, pid=os.getpid())
        sample = self.grab(1, 1, process=lambda: process)
        self.assertEqual(sample.replay_attempts, (0,))
        self.assertIsNone(sample.workload)

    def test_wrap_is_ordered_and_overwritten_ticks_are_refused(self):
        self.write_tick(16)
        self.write_tick(17)
        self.assertEqual(self.grab().elapsed, (.25, .25))
        self.write_tick(32)
        with self.assertRaisesRegex(ValueError, "missing or rotated"):
            self.grab()

    def test_identical_rows_cannot_substitute_for_running_identity(self):
        self.write_tick(16)
        self.write_tick(17)
        with self.assertRaisesRegex(ValueError, "archive identity"):
            self.grab(expected="b" * 64)
        with self.assertRaisesRegex(ValueError, "another process"):
            self.grab(process=lambda: replace(self.process, started_at=1017))
        changing = iter((self.process, replace(self.process, pid=124)))
        with self.assertRaisesRegex(ValueError, "coordinator changed"):
            self.grab(process=lambda: next(changing))
        self.write_tick(17, pid=124)
        with self.assertRaisesRegex(ValueError, "another process"):
            self.grab()

    def test_missing_faulted_and_clock_discontinuous_ticks_are_refused(self):
        self.write_tick(16)
        with self.assertRaises(FileNotFoundError):
            self.grab()
        self.write_tick(17, trace_faulted=True)
        with self.assertRaisesRegex(ValueError, "incomplete trace"):
            self.grab()
        self.write_tick(17, monotonic_start=18)
        with self.assertRaisesRegex(ValueError, "clock discontinuity"):
            self.grab()

    def test_pair_requires_frozen_schedule_and_exact_pending_counts(self):
        self.write_tick(16)
        self.write_tick(17)

        def observe(process, ticks):
            self.assertEqual(process, self.process)
            self.assertEqual(list(ticks), [16, 17])
            return self.workload

        sample = self.grab(workload=observe)
        self.assertEqual(compare(sample, sample)["candidate_tick_replay_attempts"], (0, 0))
        for workload in (None, Workload("e" * 64, self.workload.pending),
                         Workload("f" * 64, ((2, 1), (2, 0)))):
            with self.assertRaisesRegex(ValueError, "missing or unmatched"):
                compare(sample, self.grab(workload=lambda *_: workload))
        with self.assertRaisesRegex(ValueError, "incomplete scheduled workload"):
            self.grab(workload=lambda *_: Workload("f" * 64, ((1, 2),)))
