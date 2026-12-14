from dataclasses import replace
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from house.record_work import FIELDS
from house.service_trace import SLOTS
from scripts.mailbox_installed_capture import Process, capture
from scripts.review_queue_live_comparison import phase_samples
from scripts.review_queue_safety_window import export_safety_window
from scripts.review_queue_trace_retention import collect_chunks, load_chunks, retain_chunk
from tests.test_review_queue_safety_window import ARCHIVE, REVIEWER, SECOND_REVIEWER, journal


class ReviewTraceRetentionTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.process = Process(123, 1000, ARCHIVE, root / "private")
        self.destination = root / "retained"
        self.process.private.mkdir(mode=0o700)
        self.destination.mkdir(mode=0o700)

    def write_tick(self, tick, *, process=None, binding="executing-archive",
                   records=(), include_admission=True, depth=2, wall_start=None):
        process = self.process if process is None else process
        wall = 1000 + tick if wall_start is None else wall_start
        counters = dict.fromkeys(FIELDS, 0)
        spans = [
            dict(id=index, parent=None if index == 0 else 0, phase=name, start=start, end=end,
                 elapsed=end - start, wall_start=wall + start, wall_end=wall + end,
                 failed=False, record_work=counters)
            for index, (name, start, end) in enumerate(
                [("tick", 0, .25), ("source_review", .03125, .0625), ("admission", .0625, .125)]
            )
        ]
        spans[1]["waiting_reviews"] = depth
        if include_admission:
            spans[2]["review_admissions"] = [
                {"sequence": seq, "run": run, "readable": readable}
                for seq, run, readable in records
            ]
        else:
            spans.pop()
        batch = dict(format="house-coordinator-phase-v1", pid=process.pid, tick=tick,
                     wall_start=wall, wall_end=wall + .25, monotonic_start=tick,
                     elapsed=.25, dropped=0, trace_faulted=False, spans=spans,
                     runtime_sha256=process.runtime_sha256, runtime_binding=binding)
        path = process.private / f"coordinator-phases-{(tick - 1) % SLOTS}.json"
        path.write_text(json.dumps(batch))
        path.chmod(0o600)

    def retain(self, first, last=None, observer=None, archive=ARCHIVE):
        return retain_chunk(self.destination, observer or (lambda: self.process),
                            archive, first, first if last is None else last)

    def collect(self, first, last, **options):
        return collect_chunks(self.destination, lambda: self.process, ARCHIVE, first, last, **options)

    def test_one_collection_keeps_twenty_four_ticks_across_rotation(self):
        now = 0

        def advance(seconds):
            nonlocal now
            now += seconds
            self.write_tick(int(now))

        refs = list(self.collect(1, 24, timeout=30, clock=lambda: now, sleep=advance))
        self.assertEqual(now, 24)
        self.assertEqual(len(refs), 3)
        captures = load_chunks(refs, ARCHIVE, 1, 24)
        self.assertEqual([row["tick"] for sample in captures for row in sample.review_tick_rows()],
                         list(range(1, 25)))
        with self.assertRaisesRegex(ValueError, "missing or rotated"):
            capture(lambda: self.process, ARCHIVE, 1, 8)

    def test_collection_stops_on_rotation_or_restart_and_preserves_prior_chunk(self):
        for interruption in ("rotation", "restart"):
            with self.subTest(interruption=interruption):
                original_process = self.process
                for tick in range(1, 9):
                    self.write_tick(tick)
                chunks = self.collect(1, 16, timeout=30, clock=lambda: 0)
                first = next(chunks)
                if interruption == "rotation":
                    self.write_tick(25)
                    error = "rotated before"
                else:
                    self.process = replace(self.process, pid=456)
                    error = "coordinator changed"
                with self.assertRaisesRegex(ValueError, error):
                    next(chunks)
                sample, = load_chunks([first], ARCHIVE, 1, 8)
                self.assertEqual(sample.review_tick_rows()[-1]["tick"], 8)
                self.assertEqual(list(self.destination.iterdir()), [first.path])
                self.process = original_process

    def test_collection_waits_for_a_partial_slot_and_honors_the_deadline(self):
        slot = self.process.private / "coordinator-phases-0.json"
        slot.write_text('{"tick":')
        slot.chmod(0o600)
        now = 0

        def advance(seconds):
            nonlocal now
            now += seconds
            if now == 1:
                self.write_tick(1)

        refs = list(self.collect(1, 1, timeout=2, clock=lambda: now, sleep=advance))
        self.assertEqual(len(refs), 1)
        with self.assertRaisesRegex(ValueError, "timed out"):
            list(self.collect(2, 2, timeout=.25, clock=lambda: now, sleep=advance))
        self.assertEqual(now, 1.25)
        self.assertEqual(list(self.destination.iterdir()), [refs[0].path])

    def test_more_than_a_ring_survives_rotation_for_phase_and_safety_exports(self):
        for tick in range(1, 25):
            records = {2: ((1, REVIEWER, True),), 18: ((2, SECOND_REVIEWER, False),)}
            self.write_tick(tick, records=records.get(tick, ()))
            if tick == 12:
                early = self.retain(1, 12)
        late = self.retain(13, 24)

        with self.assertRaisesRegex(ValueError, "missing or rotated"):
            capture(lambda: self.process, ARCHIVE, 1, 8)
        captures = load_chunks([early, late], ARCHIVE, 1, 24)
        rows = [row for sample in captures for row in sample.review_tick_rows()]
        self.assertEqual(phase_samples({"ticks": rows}), {2: [(i, .03125, .0625) for i in range(1, 25)]})
        audit = export_safety_window(journal(close_after_stop=True), 1, 4, captures, runtime_sha256=ARCHIVE)
        self.assertEqual(audit["admission"]["violation_sequences"], [2])
        self.assertTrue(audit["safety"]["complete"])
        self.assertEqual(audit["safety"]["assigned_reviews_closed_early"], 0)
        self.assertNotIn(str(self.process.private), early.path.read_text())
        self.assertEqual(early.path.stat().st_mode & 0o777, 0o600)

    def test_capturing_phases_does_not_depend_on_unfinished_mailbox_receipts(self):
        self.write_tick(1)
        mailbox = self.process.private / ("1" * 32) / "mailbox"
        mailbox.mkdir(parents=True)
        unusable = mailbox / ("a" * 64 + ".json")
        unusable.write_text("{}")
        unusable.chmod(0o600)
        with self.assertRaisesRegex(ValueError, "invalid mailbox receipt"):
            capture(lambda: self.process, ARCHIVE, 1, 1)
        retained = load_chunks([self.retain(1)], ARCHIVE, 1, 1)
        self.assertEqual(retained[0].review_tick_rows()[0]["tick"], 1)
        self.assertIsNone(retained[0].receipts)

    def test_retries_keep_existing_bytes_and_reject_a_different_observation(self):
        self.write_tick(1)
        first = self.retain(1)
        self.assertEqual(first, self.retain(1))
        self.write_tick(1, depth=3)
        with self.assertRaisesRegex(ValueError, "different evidence"):
            self.retain(1)
        sample, = load_chunks([first], ARCHIVE, 1, 1)
        self.assertEqual(sample.review_tick_rows()[0]["waiting_reviews"], 2)

    def test_coverage_refuses_gaps_duplicates_and_truncated_windows(self):
        self.write_tick(1)
        self.write_tick(3)
        first, third = self.retain(1), self.retain(3)
        for chunks, message in (([first, third], "do not cover"),
                                ([first, first], "do not cover"),
                                ([first], "ends before")):
            with self.subTest(chunks=chunks), self.assertRaisesRegex(ValueError, message):
                load_chunks(chunks, ARCHIVE, 1, 3)

    def test_chunk_identity_survives_reload_and_detects_restarts(self):
        self.write_tick(1)
        first = self.retain(1)
        restarted = replace(self.process, started_at=1001.5)
        self.write_tick(2, process=restarted)
        second = self.retain(2, observer=lambda: restarted)
        with self.assertRaisesRegex(ValueError, "changed across"):
            load_chunks([first, second], ARCHIVE, 1, 2)
        with self.assertRaisesRegex(ValueError, "not bound to the executing archive"):
            load_chunks([first], "b" * 64, 1, 1)

    def test_capture_rejects_missing_phases_configured_archives_and_process_changes(self):
        self.write_tick(1, include_admission=False)
        with self.assertRaisesRegex(ValueError, "do not cover"):
            self.retain(1)
        self.write_tick(1, binding="configured-runtime")
        with self.assertRaisesRegex(ValueError, "not bound to the executing archive"):
            self.retain(1)
        self.write_tick(1)
        observed = iter((self.process, replace(self.process, pid=456)))
        with self.assertRaisesRegex(ValueError, "changed during capture"):
            self.retain(1, observer=lambda: next(observed))
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_out_of_order_wall_clocks_cannot_make_one_window(self):
        self.write_tick(1)
        self.write_tick(2, wall_start=1000.5)
        with self.assertRaisesRegex(ValueError, "clocks are out of order"):
            load_chunks([self.retain(1), self.retain(2)], ARCHIVE, 1, 2)

    def test_chunk_digest_mismatch_and_symlink_are_refused(self):
        self.write_tick(1)
        first = self.retain(1)
        with first.path.open("a") as stream:
            stream.write("\n")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            load_chunks([first], ARCHIVE, 1, 1)
        target = first.path.with_name("redirected")
        first.path.rename(target)
        os.symlink(target, first.path)
        with self.assertRaisesRegex(ValueError, "bounded regular file"):
            load_chunks([first], ARCHIVE, 1, 1)


if __name__ == "__main__":
    unittest.main()
