import hashlib
import json
import os
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from house.record_work import FIELDS, initialize
from house.service_trace import SLOTS, traced
from scripts.mailbox_installed_capture import Process, Workload, capture, compare
from scripts.review_queue_live_comparison import phase_samples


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

    def write_service(self, tick, run, start=.05, end=.20, *, failed=False,
                      read_calls=1, ref_checks=2, replay=0):
        # A mailbox.service span inside the tick, carrying its run. Tick 16 then
        # covers wall 1016.05..1016.20; receipt clocks in the tests sit inside.
        wall = 1000 + tick
        path = self.process.private / f"coordinator-phases-{(tick - 1) % SLOTS}.json"
        row = json.loads(path.read_text())
        record_work = dict.fromkeys(FIELDS, 0)
        record_work.update(read_calls=read_calls, ref_checks=ref_checks,
                           replay_apply_attempts=replay)
        floor = dict.fromkeys(FIELDS, 0)
        floor.update(read_calls=9, ref_checks=9, replay_apply_attempts=9)
        row["spans"][0]["record_work"] = floor
        row["spans"].append(dict(id=len(row["spans"]), parent=0, phase="mailbox.service",
                                 start=start, end=end, elapsed=end - start,
                                 wall_start=wall + start, wall_end=wall + end,
                                 failed=failed, run=run, record_work=record_work))
        path.write_text(json.dumps(row))
        path.chmod(0o600)

    def write_receipt(self, run, key, argv, queued, first, ready, **changes):
        signature = hashlib.sha256(
            json.dumps(argv, separators=(",", ":")).encode()).hexdigest()
        item = {"sha256": signature,
                "request": {"version": 1, "id": key, "argv": argv},
                "queued_at": queued, "first_seen": first, "response_ready_at": ready,
                "response": {"id": key, "sha256": signature, "ok": True,
                             "result": {"through": 1}}}
        item.update(changes)
        box = self.process.private / run / "mailbox"
        box.mkdir(parents=True, exist_ok=True)
        path = box / f"{key}.json"
        path.write_text(json.dumps(item))
        path.chmod(0o600)
        return key

    def grab(self, first=16, last=17, *, process=None, expected=None, workload=None):
        return capture(process or (lambda: self.process),
                       expected or self.process.runtime_sha256, first, last,
                       observe_workload=workload)

    def write_review_tick(self, tick, *names, **review_fields):
        wall = 1000 + tick
        counters = dict.fromkeys(FIELDS, 0)
        spans = [dict(id=0, parent=None, phase="tick", start=0, end=.25,
                      elapsed=.25, wall_start=wall, wall_end=wall + .25,
                      failed=False, record_work=counters)]
        boundaries = (.03125, .0625, .125, .21875)
        for index, (name, start, end) in enumerate(zip(names, boundaries, boundaries[1:]), 1):
            spans.append(dict(id=index, parent=0, phase=name, start=start, end=end,
                              elapsed=end - start, wall_start=wall + start, wall_end=wall + end,
                              failed=False, record_work=counters))
            if name == "source_review":
                spans[-1].update(review_fields)
        self.write_tick(tick, spans=spans)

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
        self.assertIsNone(sample.review_phases)

    def test_review_phase_pairs_join_depths_at_the_phase_boundary_across_ring_wrap(self):
        for tick in (16, 17):
            self.write_review_tick(tick, "source_review", "admission")
        depths = {1016.03125: 2, 1017.03125: 0}

        def depth_at(process, tick, wall_start):
            self.assertEqual(process, self.process)
            self.assertEqual(wall_start, 1000 + tick + .03125)
            return depths[wall_start]

        rows = self.grab().review_tick_rows(depth_at)
        self.assertEqual(phase_samples({"ticks": rows}),
                         {2: [(16, .03125, .0625)], 0: [(17, .03125, .0625)]})

    def test_embedded_depth_exports_rows_without_an_external_observation(self):
        self.write_review_tick(16, "source_review", "admission", waiting_reviews=2)
        self.write_review_tick(17, "source_review", "admission", waiting_reviews=0)
        rows = self.grab().review_tick_rows()
        self.assertEqual(phase_samples({"ticks": rows}),
                         {2: [(16, .03125, .0625)], 0: [(17, .03125, .0625)]})

    def test_legacy_depth_can_use_a_fallback_but_invalid_embedded_depth_cannot(self):
        self.write_review_tick(16, "source_review", "admission", waiting_reviews=0)
        self.write_review_tick(17, "source_review", "admission")
        sample = self.grab()
        with self.assertRaisesRegex(ValueError, "missing verified review queue depth at tick 17"):
            sample.review_tick_rows()
        fallback_ticks = []

        def depth_at(_, tick, __):
            fallback_ticks.append(tick)
            return 3

        self.assertEqual([0, 3], [row["waiting_reviews"] for row in sample.review_tick_rows(depth_at)])
        self.assertEqual([17], fallback_ticks)
        for invalid in (None, True, -1, 1.5):
            with self.subTest(invalid=invalid):
                self.write_review_tick(17, "source_review", "admission", waiting_reviews=invalid)
                with self.assertRaisesRegex(ValueError, "incomplete review and admission"):
                    self.grab().review_tick_rows(depth_at)
        self.assertEqual([17], fallback_ticks)

    def test_missing_duplicate_or_reversed_review_phases_leave_the_capture_incomplete(self):
        self.write_review_tick(16, "source_review", "admission")
        for names in (("admission",), ("source_review",),
                      ("source_review", "source_review", "admission"),
                      ("admission", "source_review")):
            with self.subTest(names=names):
                self.write_review_tick(17, *names)
                sample = self.grab()
                self.assertEqual(sample.elapsed, (.25, .25))
                with self.assertRaisesRegex(ValueError, "incomplete review and admission"):
                    sample.review_tick_rows(lambda *_: self.fail("incomplete phase pair was used"))

    def test_unverified_depth_cannot_produce_review_tick_rows(self):
        for tick in (16, 17):
            self.write_review_tick(tick, "source_review", "admission")
        sample = self.grab()
        for depth in (None, True, -1):
            with self.subTest(depth=depth):
                with self.assertRaisesRegex(ValueError, "missing verified review queue depth at tick 17"):
                    sample.review_tick_rows(lambda _, tick, __: 0 if tick == 16 else depth)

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

    def test_batch_runtime_provenance_is_verified_and_reported(self):
        for tick in (16, 17):
            self.write_tick(tick, runtime_sha256="a" * 64,
                            runtime_binding="executing-archive")
        sample = self.grab()
        self.assertTrue(sample.runtime_embedded)
        self.assertEqual("executing-archive", sample.runtime_binding)
        self.assertEqual("a" * 64, sample.runtime_sha256)
        self.assertEqual(0, sample.receipts.joined)  # No receipts is valid quiet work.
        self.write_tick(17, runtime_sha256="b" * 64, runtime_binding="executing-archive")
        with self.assertRaisesRegex(ValueError, "archive identity"):
            self.grab()
        self.write_tick(17, runtime_sha256="a" * 64, runtime_binding="configured-runtime")
        with self.assertRaisesRegex(ValueError, "binding changed"):
            self.grab()
        self.write_tick(17, runtime_sha256="a" * 64, runtime_binding="unknown")
        with self.assertRaisesRegex(ValueError, "binding mismatch"):
            self.grab()
        self.write_tick(17, runtime_binding="executing-archive")
        with self.assertRaisesRegex(ValueError, "archive identity"):
            self.grab()

    def test_batches_without_provenance_still_capture_as_unembedded(self):
        self.write_tick(16)
        self.write_tick(17)
        sample = self.grab()
        self.assertFalse(sample.runtime_embedded)
        self.assertIsNone(sample.runtime_binding)
        self.assertEqual("a" * 64, sample.runtime_sha256)

    def test_receipts_join_service_spans_and_omit_private_data(self):
        run = "c" * 32
        key = "d" * 64
        self.write_tick(16)
        self.write_tick(17)
        self.write_service(16, run)
        self.write_receipt(run, key, ["read", "--as", "canary-runner"], 1016.06, 1016.10, 1016.15)
        sample = self.grab(workload=lambda *_: self.workload)
        self.assertEqual(1, sample.receipts.joined)
        self.assertEqual(0, sample.receipts.outside_window)
        self.assertAlmostEqual(0.04, sample.receipts.queue_seconds[0], places=6)
        self.assertAlmostEqual(0.05, sample.receipts.service_seconds[0], places=6)
        self.assertAlmostEqual(0.09, sample.receipts.wall_seconds[0], places=6)
        # No request key, run identifier or command argument is retained in the
        # exported receipt aggregates or in the comparison output.
        for blob in (json.dumps(asdict(sample.receipts), sort_keys=True),
                     json.dumps(compare(sample, sample), sort_keys=True)):
            for secret in (key, run, "canary-runner"):
                self.assertNotIn(secret, blob)
        joined = compare(sample, sample)
        self.assertEqual(1, joined["baseline_receipts"]["joined"])
        self.assertAlmostEqual(0.04, joined["baseline_receipts"]["median_queue_seconds"], places=6)

    def test_retained_historical_run_directories_are_counted_not_joined(self):
        run = "c" * 32
        history = "e" * 32
        self.write_tick(16)
        self.write_tick(17)
        self.write_service(16, run)
        self.write_receipt(run, "d" * 64, ["read"], 1016.06, 1016.10, 1016.15)
        self.write_receipt(history, "f" * 64, ["read", "--as", "canary-old"],
                           900.0, 900.1, 900.2)
        sample = self.grab()
        self.assertEqual(1, sample.receipts.joined)
        self.assertEqual(1, sample.receipts.outside_window)
        self.assertEqual(1, len(sample.receipts.wall_seconds))
        self.assertNotIn("canary-old", json.dumps(asdict(sample.receipts), sort_keys=True))

    def test_broken_receipt_joins_are_rejected(self):
        run = "c" * 32
        self.write_tick(16)
        self.write_tick(17)
        self.write_service(16, run)
        # A receipt clock inside the window without a response is proof-incomplete.
        self.write_receipt(run, "d" * 64, ["read"], 1016.06, 1016.10, 1016.15, response=None)
        with self.assertRaisesRegex(ValueError, "incomplete or invalid receipt clocks"):
            self.grab()
        # Tampered signature.
        self.write_receipt(run, "d" * 64, ["read"], 1016.06, 1016.10, 1016.15,
                           sha256="e" * 64)
        with self.assertRaisesRegex(ValueError, "invalid mailbox receipt signature"):
            self.grab()
        # Synchronous read split across two service spans.
        self.write_service(16, run, .21, .24)
        self.write_receipt(run, "d" * 64, ["read"], 1016.06, 1016.10, 1016.22)
        with self.assertRaisesRegex(ValueError, "split across service spans"):
            self.grab()

    def test_wait_receipt_may_span_ordered_service_spans(self):
        run = "c" * 32
        self.write_tick(16)
        self.write_tick(17)
        self.write_service(16, run, .05, .10)
        self.write_service(16, run, .15, .20)
        self.write_receipt(run, "d" * 64, ["wait", "--seconds", "30"],
                           1016.06, 1016.07, 1016.18)
        sample = self.grab()
        self.assertEqual(1, sample.receipts.joined)

    def test_traced_run_missing_its_mailbox_directory_is_rejected(self):
        run = "c" * 32
        self.write_tick(16)
        self.write_tick(17)
        self.write_service(16, run)
        with self.assertRaisesRegex(ValueError, "traced run missing"):
            self.grab()

    def test_receipt_without_journal_read_is_rejected(self):
        run = "c" * 32
        self.write_tick(16)
        self.write_tick(17)
        self.write_service(16, run, read_calls=0, ref_checks=2)
        self.write_receipt(run, "d" * 64, ["read"], 1016.06, 1016.10, 1016.15)
        with self.assertRaisesRegex(ValueError, "no journal read"):
            self.grab()

    def test_zero_apply_on_reads_is_verified_aggregately(self):
        run = "c" * 32
        self.write_tick(16)
        self.write_tick(17)
        self.write_service(16, run)
        self.write_receipt(run, "d" * 64, ["read"], 1016.06, 1016.10, 1016.15)
        sample = self.grab(workload=lambda *_: self.workload)
        self.assertEqual(1, sample.receipts.read_spans)
        self.assertIs(True, sample.receipts.zero_apply_on_reads)
        joined = compare(sample, sample)
        self.assertEqual(1, joined["baseline_receipts"]["read_spans"])
        self.assertIs(True, joined["baseline_receipts"]["zero_apply_on_reads"])
        # A read span that replayed reports the verdict as false, not zero.
        self.write_tick(16)
        self.write_service(16, run, .05, .20, replay=1)
        sample = self.grab()
        self.assertEqual(1, sample.receipts.read_spans)
        self.assertIs(False, sample.receipts.zero_apply_on_reads)

    def test_mixed_work_span_is_not_claimed_as_read_only(self):
        run = "c" * 32
        self.write_tick(16)
        self.write_tick(17)
        self.write_service(16, run)
        self.write_receipt(run, "d" * 64, ["read"], 1016.06, 1016.10, 1016.15)
        self.write_receipt(run, "e" * 64, ["say", "--as", "canary-mixed"],
                           1016.07, 1016.11, 1016.16)
        sample = self.grab()
        self.assertEqual(2, sample.receipts.joined)
        self.assertEqual(0, sample.receipts.read_spans)
        self.assertIsNone(sample.receipts.zero_apply_on_reads)
        self.assertNotIn("canary-mixed", json.dumps(asdict(sample.receipts), sort_keys=True))
