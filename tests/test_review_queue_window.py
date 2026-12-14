from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from house.life import CONTROLLER
from scripts.mailbox_installed_capture import Capture, Process, ReceiptTiming, ReviewAdmission, ReviewPhases
from scripts.review_queue_live_comparison import ASSIGNMENT, WAIT, compare, read_manifest
from scripts.review_queue_window import assemble_window


def fixture(*, offset=0, archive="a" * 64, factor=1, readable=True):
    events, runs, pickup = [], {}, {}

    def event(at, op, **data):
        sequence = len(events) + 1
        row = {"sequence": sequence, "id": f"fixture-{sequence}", "at": offset + at,
               "actor": CONTROLLER, "op": op, "data": data}
        events.append(row)
        return row["sequence"]

    def say(at, prefix, **data):
        return event(at, "say", text=prefix + json.dumps(data))

    if offset:
        earlier, _, _, _ = fixture()
        earlier_state, earlier_events, _ = earlier.read.return_value
        events.extend(earlier_events)
        runs.update(earlier_state["life"]["runs"])
    workers = [f"{offset + i:032x}" for i in range(20)]
    for worker in workers:
        event(10, "life", kind="run-start", run=worker)
        say(10, ASSIGNMENT, run=worker, lane="work")
    first = event(20, "say", text="Finish window begins")
    reviewer = f"{offset + 20:032x}"
    review_start = event(21, "life", kind="run-start", run=reviewer)
    runs[reviewer] = {"review": {"target": "source", "deadline": offset + 45}}
    for worker in workers:
        say(25, WAIT, run=worker, voluntary_seconds=0, mailbox_seconds=10 * factor,
            measured_requests=1, unmeasured_requests=0)
        finish = event(25, "life", kind="run-finish", run=worker)
        runs[worker] = {"started_at": offset + 10, "elapsed_seconds": 15,
                        "ended_at": offset + 25, "ended_sequence": finish}
        pickup[worker] = {"waiting_reviews": 1, "median_seconds": 5 * factor}
    last = event(30, "say", text="Finish window ends")
    commits = [f"commit-{sequence}" for sequence in range(1, last + 1)]
    state = {"sequence": last, "life": {"runs": runs, "requests": {}}, "tasks": {}}
    record = Mock()
    record.read.return_value = state, events, commits[-1]
    record._verified_state.return_value = state, commits, commits[-1]
    process = Process(123, offset + 1, archive, None)
    phases = tuple(ReviewPhases(tick, offset + at, 2 * factor, factor, 1)
                   for tick, at in enumerate((9, 14, 22, 28, 33), 1))
    receipts = ReceiptTiming(0, 0, (), (), ())
    chunks = [Capture(process, (), (), None, archive, "executing-archive", True, receipts, phases[:2], ()),
              Capture(process, (), (), None, archive, "executing-archive", True, receipts, phases[2:],
                      (ReviewAdmission(review_start, reviewer, readable),))]
    pickup_report = {"window": [first, last], "verified_through": last, "verified_head": commits[-1],
                     "pickup": pickup, "pickup_complete": True, "missing_pickup": {}}
    return record, (first, last), chunks, pickup_report


class ReviewQueueWindowTests(unittest.TestCase):
    def assemble(self, record, window, chunks, pickup, *, archive=None):
        with patch("scripts.review_queue_window.export_pickup_window", return_value=pickup) as export:
            result = assemble_window(record, Path("private-fixture"), window, iter(chunks),
                                     runtime_sha256=archive or chunks[0].runtime_sha256, source="fixture capture")
        export.assert_called_once_with(record, Path("private-fixture"), window)
        return result

    def manifest(self, folder, name, data, *, capture=None):
        record, (first, last), chunks, pickup = data
        captured, witness = self.assemble(record, (first, last), chunks, pickup) if capture is None else capture
        page = folder / f"{name}-page.json"
        events = [row for row in record.read.return_value[1] if row["op"] == "say"
                  or row["data"].get("kind") == "run-finish"]
        page.write_text(json.dumps({"kinds": ["life:run-finish", "say"], "through": last, "events": events}))
        manifest = folder / f"{name}.json"
        manifest.write_text(json.dumps({"window": f"{first}:{last}", "capture": captured,
                                        "pages": [{"file": page.name, "after": 0}]}))
        return read_manifest(manifest), witness

    def test_manifest_pair_uses_earlier_pickup_coverage_and_only_in_window_phase_samples(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            before, witness = self.manifest(folder, "before", fixture())
            after, _ = self.manifest(folder, "after", fixture(offset=100, archive="b" * 64, factor=0.3))
        self.assertEqual([10, 30], witness["required_coverage_at"])
        self.assertEqual([20, 30], witness["phase_window_at"])
        self.assertEqual([3, 4], [row["tick"] for row in before[0]["ticks"]])
        self.assertTrue(before[0]["complete"])
        self.assertEqual("pass", compare(before, after)["verdict"])

    def test_tick_gap_stays_incomplete_and_preserves_verified_unreadable_admission(self):
        data = fixture(offset=100, archive="b" * 64, factor=0.3, readable=False)
        record, window, chunks, pickup = data
        chunks[0] = replace(chunks[0], review_phases=chunks[0].review_phases[:1])
        captured, witness = self.assemble(record, window, chunks, pickup)
        self.assertFalse(captured["complete"])
        self.assertTrue(witness["phase"]["wall_bounds_bracketed"])
        self.assertFalse(witness["phase"]["ticks_contiguous"])
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            before, _ = self.manifest(folder, "before", fixture())
            after, _ = self.manifest(folder, "after", data, capture=(captured, witness))
        report = compare(before, after)
        self.assertEqual("fail", report["verdict"])
        self.assertEqual(1, report["safety"]["unreadable_reviews_admitted"])

    def test_window_without_left_anchor_at_earlier_run_start_stays_incomplete(self):
        record, window, chunks, pickup = fixture()
        capture, witness = self.assemble(record, window, chunks[1:], pickup)
        self.assertFalse(capture["complete"])
        self.assertFalse(witness["phase"]["wall_bounds_bracketed"])
        self.assertEqual(2, len(capture["ticks"]))

    def test_window_without_right_anchor_stays_incomplete(self):
        record, window, chunks, pickup = fixture()
        chunks[1] = replace(chunks[1], review_phases=chunks[1].review_phases[:-1])
        capture, witness = self.assemble(record, window, chunks, pickup)
        self.assertFalse(capture["complete"])
        self.assertFalse(witness["phase"]["wall_bounds_bracketed"])
        self.assertEqual(2, len(capture["ticks"]))

    def test_missing_pickup_or_in_window_depth_stays_incomplete(self):
        record, window, chunks, pickup = fixture()
        pickup = dict(pickup, pickup_complete=False, missing_pickup={"one": "no archive"})
        captured, witness = self.assemble(record, window, chunks, pickup)
        self.assertTrue(witness["phase"]["complete"])
        self.assertFalse(captured["complete"])
        phases = chunks[1].review_phases
        chunks[1] = replace(chunks[1], review_phases=(replace(phases[0], waiting_reviews=None), *phases[1:]))
        captured, witness = self.assemble(record, window, chunks, dict(pickup, pickup_complete=True))
        self.assertEqual(1, witness["phase"]["missing_depth_count"])
        self.assertFalse(captured["complete"])

    def test_wrong_archive_and_wrong_journal_prefix_are_rejected(self):
        record, window, chunks, pickup = fixture()
        with self.assertRaisesRegex(ValueError, "not bound to the installed archive"):
            assemble_window(record, None, window, chunks, runtime_sha256="b" * 64, source="fixture capture")
        with patch("scripts.review_queue_window.export_pickup_window", return_value=dict(pickup, verified_head="other")):
            with self.assertRaisesRegex(ValueError, "journal windows disagree"):
                assemble_window(record, None, window, chunks, runtime_sha256="a" * 64, source="fixture capture")

    def test_later_append_leaves_verified_window_bound_to_its_original_head(self):
        record, window, chunks, pickup = fixture()
        state, commits, _ = record._verified_state.return_value
        record._verified_state.return_value = state, commits + ["later"], "later"
        captured, witness = self.assemble(record, window, chunks, pickup)
        self.assertTrue(captured["complete"])
        self.assertEqual(commits[-1], witness["verified_window_head"])

    def test_clock_step_keeps_verified_safety_finding(self):
        record, window, chunks, pickup = fixture(readable=False)
        phases = chunks[1].review_phases
        chunks[1] = replace(chunks[1], review_phases=(replace(phases[0], source_review_wall_start=13), *phases[1:]))
        capture, witness = self.assemble(record, window, chunks, pickup)
        self.assertFalse(capture["complete"])
        self.assertEqual(1, capture["safety"]["unreadable_reviews_admitted"])
        self.assertIn("wall clock", witness["phase"]["reason"])
        self.assertIn("observation clock", witness["pickup_runtime_error"])

    def test_process_restart_cannot_certify_contiguous_phases(self):
        record, window, chunks, pickup = fixture()
        chunks[1] = replace(chunks[1], process=replace(chunks[1].process, pid=456))
        captured, witness = self.assemble(record, window, chunks, pickup)
        self.assertFalse(captured["complete"])
        self.assertEqual([], captured["ticks"])
        self.assertIn("one captured coordinator process", witness["phase"]["reason"])
        self.assertIn("coordinator instance changed", witness["pickup_runtime_error"])
