from dataclasses import replace
import json
import unittest
from unittest.mock import Mock

from house.life import CONTROLLER
from scripts.mailbox_installed_capture import Capture, Process, ReviewPhases
from scripts.review_queue_capture_bounds import preflight_window
from scripts.review_queue_live_comparison import ASSIGNMENT, WAIT


ARCHIVE = "a" * 64


def fixture(*, missing_wait=False, late_clock=False, transition=False):
    events, runs = [], {}

    def event(at, op, **data):
        events.append({"actor": CONTROLLER, "at": at, "op": op, "data": data})
        return len(events)

    def start(run, at, lane="work"):
        sequence = event(at, "life", kind="run-start", run=run)
        event(at, "say", text=ASSIGNMENT + json.dumps({"run": run, "lane": lane}))
        runs[run] = {"started_sequence": sequence, "started_at": at}

    def finish(run, at, *, measured=True, elapsed=None):
        if measured:
            wait = {"run": run, "measured_requests": 1, "unmeasured_requests": 0,
                    "mailbox_seconds": 5, "voluntary_seconds": 0}
            event(at, "say", text=WAIT + json.dumps(wait))
        sequence = event(at, "life", kind="run-finish", run=run)
        row = runs[run]
        row.update(ended_sequence=sequence, ended_at=at,
                   elapsed_seconds=at - row["started_at"] if elapsed is None else elapsed)
        return sequence

    start("carryover", 2)
    for run in range(20):
        start(str(run), 12, "explore" if run == 19 else "work")
    start("review", 12, "review")
    first = event(14, "say", text="Archive-side interval begins")
    carryover_finish = finish("carryover", 18)
    event(19, "say", text="Carryover has finished")
    finish("review", 23)
    for run in range(10):
        finish(str(run), 30, measured=not (missing_wait and run == 0))
    if transition:
        event(40, "renovation-install", previous_runtime_sha256=ARCHIVE, runtime_sha256="b" * 64)
    for run in range(10, 20):
        finish(str(run), 45, elapsed=50 if late_clock and run == 10 else None)
    last = event(47, "say", text="Archive-side interval ends")
    commits = [f"commit-{sequence}" for sequence in range(1, last + 1)]
    record = Mock()
    record._verified_state.return_value = {"life": {"runs": runs}}, commits, commits[-1]
    record._read_verified_commit_stream.side_effect = (
        lambda chain, after, through: zip(chain[after:through], events[after:through])
    )

    process = Process(10, 9, ARCHIVE, None)
    phases = tuple(ReviewPhases(tick, at, 0.03, 0.06, 2)
                   for tick, at in enumerate((10, 20, 35, 50), 1))
    early = Capture(process, (), (), None, ARCHIVE, "executing-archive", True, None, phases[:3], ())
    later = replace(early, review_phases=phases[3:])
    return record, (first, last), (early, later), carryover_finish


class ReviewQueueCaptureBoundsTests(unittest.TestCase):
    def test_late_guard_brings_the_sample_to_twenty_without_counting_carryover(self):
        record, window, captures, carryover = fixture()
        partial = preflight_window(record, window, captures[:1], runtime_sha256=ARCHIVE)
        self.assertEqual(partial["measured_non_review_runs"], 10)
        self.assertEqual(partial["additional_measured_runs_needed"], 10)
        self.assertEqual(partial["phase_ticks"], 1)

        full = preflight_window(record, window, iter(captures), runtime_sha256=ARCHIVE)
        self.assertEqual(full["window"], [carryover + 1, window[1]])
        self.assertEqual(full["verified_window_head"], f"commit-{window[1]}")
        self.assertEqual(full["carryover_finishes"], 1)
        self.assertEqual(full["measured_non_review_runs"], 20)
        self.assertEqual(full["additional_measured_runs_needed"], 0)
        self.assertEqual(full["phase_ticks"], 2)

    def test_missing_wait_survives_inside_the_candidate(self):
        record, window, captures, _ = fixture(missing_wait=True)
        result = preflight_window(record, window, captures, runtime_sha256=ARCHIVE)
        self.assertEqual(result["measured_non_review_runs"], 19)
        self.assertEqual(result["non_review_runs_without_measurements"], 1)

    def test_lifetime_can_expire_after_the_finish_event(self):
        record, window, captures, _ = fixture(late_clock=True)
        result = preflight_window(record, window, captures, runtime_sha256=ARCHIVE)
        self.assertEqual(result["finishes_needing_later_guard"], 1)
        self.assertEqual(result["measured_non_review_runs"], 10)

    def test_missing_guard_stays_incomplete_and_gaps_and_restarts_are_refused(self):
        record, window, (early, later), _ = fixture()
        partial = replace(early, review_phases=early.review_phases[:2])
        self.assertIsNone(preflight_window(record, window, (partial,), runtime_sha256=ARCHIVE)["window"])
        with self.assertRaisesRegex(ValueError, "ticks must be consecutive"):
            preflight_window(record, window, (partial, later), runtime_sha256=ARCHIVE)
        restart = replace(later, process=replace(later.process, pid=11))
        with self.assertRaisesRegex(ValueError, "coordinator instance changed"):
            preflight_window(record, window, (early, restart), runtime_sha256=ARCHIVE)

    def test_preflight_refuses_a_journal_interval_with_an_archive_transition(self):
        record, window, captures, _ = fixture(transition=True)
        with self.assertRaisesRegex(ValueError, "contains an archive transition"):
            preflight_window(record, window, captures, runtime_sha256=ARCHIVE)
