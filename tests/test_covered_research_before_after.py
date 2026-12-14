"""TDD tests for scripts/covered_research_before_after.py.

Project: house-choice-20261213-covered-research-or-leaf-row
(Wait Briefly When Research Finds the Work Already Covered).
"""
from __future__ import annotations

import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from house import covered_research, covered_research_windows, life, shelf
from house.record import Record
from scripts import covered_research_before_after as meter
from tests import test_covered_research
from tests.support import HouseCase
from tests.test_who_asked import HOUR


def _add_explorer_run(
    state: dict,
    run_id: str,
    *,
    started_seq: int,
    started_at: float,
    ended_seq: int | None = None,
    ended_at: float | None = None,
    elapsed_seconds: float | None = 120.0,
    usage: dict | None = None,
    status: str = "completed",
    generation: int = 1,
) -> None:
    record = {
        "kind": "run-start",
        "run": run_id,
        "resident": "alice",
        "agent": "codex",
        "model": "gpt-5",
        "mode": "work",
        "workspace": f"residents/{run_id}",
        "explore_generation": generation,
        "status": status,
        "started_at": started_at,
        "started_sequence": started_seq,
        "launched_sequence": started_seq + 1,
    }
    if status == "completed":
        record["ended_sequence"] = ended_seq if ended_seq is not None else started_seq + 2
        record["ended_at"] = ended_at if ended_at is not None else started_at + (elapsed_seconds or 0.0)
        if elapsed_seconds is not None:
            record["elapsed_seconds"] = elapsed_seconds
        if usage is not None:
            record["usage"] = dict(usage)
    state["life"]["runs"][run_id] = record


def _add_round(
    state: dict,
    round_id: str,
    *,
    started_seq: int,
    closed_seq: int,
    closed_at: float,
    status: str = "released",
    covered_by: str | None = None,
) -> None:
    entry = {
        "owner": "alice",
        "started_at": closed_at - 60.0,
        "started_sequence": started_seq,
        "until": closed_at + 3600.0,
        "status": status,
        "closed_at": closed_at,
        "closed_sequence": closed_seq,
        "ideas": [],
    }
    if covered_by is not None:
        entry["covered_by"] = covered_by
    state["shelf"]["rounds"][round_id] = entry


def _add_kept_house_idea(
    state: dict,
    idea_id: str,
    *,
    shelved_seq: int,
    shelved_at: float,
    keep_seqs: tuple[int, int, int],
) -> None:
    brief = test_covered_research.house_brief() | {"author": "alice", "sequence": shelved_seq}
    keeps = [
        {"author": "bob", "kind": "muse", "finding": "checked", "brief": shelved_seq,
         "at": shelved_at + 10.0, "sequence": keep_seqs[0]},
        {"author": "carol", "kind": "agy", "finding": "checked", "brief": shelved_seq,
         "at": shelved_at + 20.0, "sequence": keep_seqs[1]},
        {"author": "dave", "kind": "opencode", "finding": "checked", "brief": shelved_seq,
         "at": shelved_at + 30.0, "sequence": keep_seqs[2]},
    ]
    state["shelf"]["ideas"][idea_id] = {
        "author": "alice",
        "scale": "house",
        "status": "shelved",
        "shelved_at": shelved_at,
        "shelved_sequence": shelved_seq,
        "brief": brief,
        "seconds": keeps,
        "second": keeps[-1],
        "history": [],
        "losses": 0,
    }


def _snapshot_state(
    *,
    project_id: str = "active-house-proj",
    started_seq: int | None = 50,
    status: str = "active",
    closed_seq: int | None = None,
    closed_at: float | None = None,
    deadline: float | None = 50_000.0,
    extended: bool = False,
    extended_seq: int | None = None,
    snapshot_seq: int = 300,
    snapshot_at: float = 20_000.0,
    slot: str = "house",
) -> dict:
    state = test_covered_research.build_state(
        with_kept_house=True, with_active_house_project=False, now=snapshot_at
    )
    state["sequence"] = snapshot_seq
    state["at"] = snapshot_at
    state["shelf"]["ideas"][f"{project_id}-idea"] = {
        "author": "alice",
        "scale": slot,
        "status": "project",
        "shelved_sequence": 10,
        "history": [],
        "losses": 0,
    }
    project = {
        "idea": f"{project_id}-idea",
        "owner": "alice",
        "status": status,
        "slot": slot,
        "milestone": "Keep Explorer savings verifiable.",
        "extended": extended,
        "extension_votes": {},
    }
    if started_seq is not None:
        project["started_sequence"] = started_seq
    if deadline is not None:
        project["deadline"] = deadline
    if closed_seq is not None:
        project["closed_sequence"] = closed_seq
    if closed_at is not None:
        project["closed_at"] = closed_at
    if extended_seq is not None:
        project["extended_sequence"] = extended_seq
    state["shelf"]["projects"][project_id] = project
    return state


class ActiveProjectMatchingTests(unittest.TestCase):
    def test_project_activated_after_before_window_is_not_matched_or_met(self):
        """Regression for rejection 130954: activation after before window must never pass."""
        state = _snapshot_state(started_seq=180, snapshot_seq=300)
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0,
            usage={"input_tokens": 1000, "output_tokens": 500, "cached_input_tokens": 200},
        )
        _add_explorer_run(
            state, "before-2", started_seq=120, started_at=11_300.0,
            usage={"input_tokens": 1000, "output_tokens": 500, "cached_input_tokens": 100},
        )
        # Zero launches in after window (100% apparent reduction) — must STILL NOT pass!
        report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260)
        )
        self.assertFalse(report["matched_active_project"])
        self.assertEqual(report["project_match"]["status"], "not_matched")
        self.assertEqual(report["project_match"]["before"]["status"], "inactive")
        self.assertEqual(report["project_match"]["after"]["status"], "active")
        self.assertEqual(report["gate"]["status"], "not_matched")
        self.assertFalse(report["gate"]["met"])

    def test_project_activated_midway_through_before_window_is_not_matched(self):
        state = _snapshot_state(started_seq=125, snapshot_seq=300)
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0,
            usage={"input_tokens": 2000, "output_tokens": 500},
        )
        report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260)
        )
        self.assertFalse(report["matched_active_project"])
        self.assertEqual(report["project_match"]["before"]["status"], "inactive")
        self.assertEqual(report["gate"]["status"], "not_matched")
        self.assertFalse(report["gate"]["met"])

    def test_project_closed_during_after_window_is_not_matched(self):
        state = _snapshot_state(
            started_seq=50, status="done", closed_seq=230, closed_at=18_000.0, snapshot_seq=300
        )
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0,
            usage={"input_tokens": 2000, "output_tokens": 500},
        )
        report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260)
        )
        self.assertFalse(report["matched_active_project"])
        self.assertEqual(report["project_match"]["before"]["status"], "active")
        self.assertEqual(report["project_match"]["after"]["status"], "inactive")
        self.assertEqual(report["gate"]["status"], "not_matched")
        self.assertFalse(report["gate"]["met"])

    def test_project_closed_after_both_windows_still_matches(self):
        state = _snapshot_state(
            started_seq=50, status="done", closed_seq=280, closed_at=19_000.0,
            deadline=50_000.0, snapshot_seq=300,
        )
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0,
            usage={"input_tokens": 2000, "output_tokens": 1000},
        )
        report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260)
        )
        self.assertTrue(report["matched_active_project"])
        self.assertEqual(report["project_match"]["status"], "matched")
        self.assertEqual(report["gate"]["status"], "indeterminate")
        self.assertFalse(report["gate"]["met"])
        self.assertFalse(report["after"]["bench"]["observed"])
        self.assertEqual(
            report["after"]["replayed_demand_block"], {"status": "unavailable", "sample": None}
        )

    def test_missing_started_sequence_reports_indeterminate(self):
        state = _snapshot_state(started_seq=None, snapshot_seq=300)
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0,
            usage={"input_tokens": 2000, "output_tokens": 500},
        )
        report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260)
        )
        self.assertFalse(report["matched_active_project"])
        self.assertEqual(report["project_match"]["status"], "indeterminate")
        self.assertEqual(report["gate"]["status"], "indeterminate")
        self.assertFalse(report["gate"]["met"])

    def test_window_past_snapshot_sequence_reports_indeterminate(self):
        state = _snapshot_state(started_seq=50, snapshot_seq=240)
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0,
            usage={"input_tokens": 2000, "output_tokens": 500},
        )
        report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260)
        )
        self.assertFalse(report["matched_active_project"])
        self.assertEqual(report["project_match"]["after"]["status"], "indeterminate")
        self.assertEqual(report["gate"]["status"], "indeterminate")
        self.assertFalse(report["gate"]["met"])

    def test_expired_at_snapshot_without_events_reports_indeterminate_for_earlier_window(self):
        state = _snapshot_state(
            started_seq=50, deadline=15_000.0, snapshot_seq=300, snapshot_at=20_000.0
        )
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0,
            usage={"input_tokens": 2000, "output_tokens": 500},
        )
        report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260)
        )
        self.assertFalse(report["matched_active_project"])
        self.assertEqual(report["project_match"]["status"], "indeterminate")
        self.assertEqual(report["gate"]["status"], "indeterminate")
        self.assertFalse(report["gate"]["met"])

    def test_extended_mid_span_without_events_reports_indeterminate(self):
        state = _snapshot_state(
            started_seq=50, extended=True, extended_seq=175,
            deadline=50_000.0, snapshot_seq=300, snapshot_at=20_000.0,
        )
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0,
            usage={"input_tokens": 2000, "output_tokens": 500},
        )
        report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260)
        )
        self.assertFalse(report["matched_active_project"])
        self.assertEqual(report["project_match"]["status"], "indeterminate")
        self.assertEqual(report["gate"]["status"], "indeterminate")

    def test_non_house_project_is_not_matched(self):
        state = _snapshot_state(started_seq=50, slot="small", snapshot_seq=300)
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0,
            usage={"input_tokens": 2000, "output_tokens": 500},
        )
        report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260)
        )
        self.assertFalse(report["matched_active_project"])
        self.assertEqual(report["project_match"]["status"], "not_matched")
        self.assertEqual(report["gate"]["status"], "not_matched")

    def test_overlapping_windows_raise_value_error(self):
        state = _snapshot_state(started_seq=50, snapshot_seq=300)
        with self.assertRaises(ValueError):
            meter.build_report(
                state, project_id="active-house-proj", before=(100, 200), after=(200, 260)
            )


class SavingsMetricsAndGateTests(unittest.TestCase):
    def test_launch_and_usage_belong_to_the_window_with_the_launch_receipt(self):
        state = _snapshot_state(started_seq=50, snapshot_seq=300)
        _add_explorer_run(state, "failed-reservation", started_seq=95, started_at=10_000.0)
        del state["life"]["runs"]["failed-reservation"]["launched_sequence"]
        _add_explorer_run(
            state, "launched", started_seq=100, started_at=10_010.0,
            usage={"input_tokens": 8000, "output_tokens": 2000},
        )

        before = meter.measure_window(state, 90, 100)
        self.assertEqual(before["explorer_launches"], 0)
        self.assertEqual(before["tokens"]["missing_usage_runs"], 0)
        self.assertEqual(before["tokens"]["reported_io_tokens"], 0)

        after = meter.measure_window(state, 101, 101)
        self.assertEqual(after["explorer_run_ids"], ["launched"])
        self.assertEqual(after["tokens"]["reported_io_tokens"], 10_000)

    def test_matched_windows_met_with_cached_and_kept_ideas_tracked_separately(self):
        state = _snapshot_state(started_seq=50, snapshot_seq=300)
        _add_round(state, "round-before", started_seq=95, closed_seq=100, closed_at=10_500.0)
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0, elapsed_seconds=180.0,
            usage={"input_tokens": 6000, "output_tokens": 2000, "cached_input_tokens": 9000},
            generation=1,
        )
        _add_explorer_run(
            state, "before-2", started_seq=130, started_at=11_500.0, elapsed_seconds=120.0,
            usage={"input_tokens": 3000, "output_tokens": 1000, "cached_input_tokens": 4000},
            generation=2,
        )
        _add_kept_house_idea(
            state, "idea-before", shelved_seq=115, shelved_at=11_100.0, keep_seqs=(116, 117, 118)
        )
        _add_round(
            state, "round-after", started_seq=195, closed_seq=200, closed_at=15_000.0,
            covered_by="active-house-proj",
        )
        _add_explorer_run(
            state, "after-1", started_seq=240, started_at=17_000.0, elapsed_seconds=90.0,
            usage={"input_tokens": 3000, "output_tokens": 1000, "cached_input_tokens": 50_000},
            generation=3,
        )
        report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260)
        )
        self.assertEqual(report["format"], meter.REPORT_FORMAT)
        self.assertTrue(report["matched_active_project"])
        # Before: 2 launches, 12,000 io tokens (13,000 cached separately), 5.0 min, 1 kept idea
        self.assertEqual(report["before"]["explorer_launches"], 2)
        self.assertEqual(report["before"]["tokens"]["reported_io_tokens"], 12_000)
        self.assertEqual(report["before"]["tokens"]["cached_input_tokens"], 13_000)
        self.assertEqual(report["before"]["tokens"]["missing_usage_runs"], 0)
        self.assertEqual(report["before"]["explorer_run_minutes"], 5.0)
        self.assertEqual(report["before"]["kept_ideas_produced"], 1)
        # After: 1 launch, 4,000 io tokens (50,000 cached separately — never mixed into io!), 1.5 min
        self.assertEqual(report["after"]["explorer_launches"], 1)
        self.assertEqual(report["after"]["covered_releases"], 1)
        self.assertEqual(report["after"]["covered_releases_for_project"], 1)
        self.assertEqual(report["after"]["tokens"]["reported_io_tokens"], 4_000)
        self.assertEqual(report["after"]["tokens"]["cached_input_tokens"], 50_000)
        self.assertEqual(report["after"]["explorer_run_minutes"], 1.5)
        # Reduction: (12000 - 4000) / 12000 = 66.67% >= 25%, launches 1 < 2 -> met!
        self.assertAlmostEqual(report["comparison"]["io_token_reduction_pct"], 66.67, places=2)
        self.assertTrue(report["comparison"]["fewer_launches"])
        self.assertEqual(report["gate"]["status"], "indeterminate")
        self.assertFalse(report["gate"]["met"])
        self.assertFalse(report["after"]["bench"]["observed"])

    def test_missing_usage_in_after_window_keeps_gate_indeterminate(self):
        state = _snapshot_state(started_seq=50, snapshot_seq=300)
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0,
            usage={"input_tokens": 8000, "output_tokens": 2000},
        )
        _add_explorer_run(
            state, "before-2", started_seq=120, started_at=11_300.0,
            usage={"input_tokens": 4000, "output_tokens": 1000},
        )
        # After run completed without usage dict -> missing usage must NOT be counted as 0 tokens!
        _add_explorer_run(
            state, "after-missing", started_seq=220, started_at=15_500.0, usage={}
        )
        report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260)
        )
        self.assertTrue(report["matched_active_project"])
        self.assertEqual(report["after"]["tokens"]["missing_usage_runs"], 1)
        self.assertEqual(report["after"]["tokens"]["missing_usage_run_ids"], ["after-missing"])
        self.assertFalse(report["comparison"]["usage_complete"])
        self.assertEqual(report["gate"]["status"], "indeterminate")
        self.assertFalse(report["gate"]["met"])

    def test_below_25_percent_reduction_or_same_launches_is_not_met(self):
        state = _snapshot_state(started_seq=50, snapshot_seq=300)
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0,
            usage={"input_tokens": 8000, "output_tokens": 2000},
        )
        _add_explorer_run(
            state, "before-2", started_seq=120, started_at=11_300.0,
            usage={"input_tokens": 8000, "output_tokens": 2000},
        )
        # Only 20% reduction (20,000 -> 16,000) with fewer launches -> not_met
        _add_explorer_run(
            state, "after-1", started_seq=220, started_at=15_500.0,
            usage={"input_tokens": 12000, "output_tokens": 4000},
        )
        report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260)
        )
        self.assertTrue(report["matched_active_project"])
        self.assertEqual(report["comparison"]["io_token_reduction_pct"], 20.0)
        self.assertEqual(report["gate"]["status"], "indeterminate")
        self.assertFalse(report["gate"]["met"])

    def test_zero_baseline_tokens_reports_indeterminate(self):
        state = _snapshot_state(started_seq=50, snapshot_seq=300)
        report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260)
        )
        self.assertTrue(report["matched_active_project"])
        self.assertEqual(report["gate"]["status"], "indeterminate")
        self.assertFalse(report["gate"]["met"])

    def test_100000_to_75001_is_below_exact_25_percent_boundary(self):
        state = _snapshot_state(started_seq=50, snapshot_seq=300)
        _add_round(
            state, "round-after", started_seq=195, closed_seq=200, closed_at=15_000.0,
            covered_by="active-house-proj",
        )
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0,
            usage={"input_tokens": 100_000, "output_tokens": 0},
        )
        _add_explorer_run(
            state, "after-1", started_seq=220, started_at=15_500.0,
            usage={"input_tokens": 75_001, "output_tokens": 0},
        )
        active = {
            name: {"status": "active", "reason": "fixture", "project": "active-house-proj",
                   "window": list(window), "started_sequence": 50, "closed_sequence": None,
                   "window_end_at": 0.0, "window_start_at": 0.0, "duration_seconds": 1000.0,
                   "project_expiry": 50_000.0}
            for name, window in (("before", (100, 150)), ("after", (200, 260)))
        }
        observed_bench = {
            name: {"observed": True, "complete": True, "uncertainty": [],
                   "seconds_below_two": 0.0, "max_continuous_seconds_below_two": 0.0,
                   "exceeded_backstop": False}
            for name in active
        }
        with patch.object(covered_research_windows, "_is_full_journal_events", return_value=True), patch.object(
            covered_research_windows, "_replay_windows_single_pass", return_value=(active, observed_bench)
        ):
            report = meter.build_report(
                state, project_id="active-house-proj", before=(100, 150), after=(200, 260),
                events=[{"sequence": 1, "op": "found"}],
            )
        self.assertLess(report["comparison"]["io_token_reduction_pct"], 25.0)
        self.assertEqual(report["gate"]["status"], "not_met")
        self.assertFalse(report["gate"]["met"])

    def _bench_reports(self, state, *times):
        events = {
            seq: {"sequence": seq, "op": "found" if seq == 1 else "say", "at": at}
            for seq, at in enumerate(times, start=1)
        }
        window = (1, len(events))
        with patch.object(meter.record_mod, "apply_event", return_value=state):
            _, bench = meter._replay_windows_single_pass(events, "active-house-proj", {"after": window})
            standalone = covered_research_windows._measure_bench_from_events(events, *window)
        self.assertEqual(bench["after"], standalone)
        return standalone

    def test_kept_idea_expiry_counts_exact_time_below_the_backstop(self):
        state = _snapshot_state(deadline=300_000.0)
        # Before house-improvement filtering, a checked brief without a worth
        # field could still count until its deadline.
        del state["maintenance"]["migrations"][shelf.HOUSE_IMPROVES]
        for index, key in enumerate(("first", "second")):
            _add_kept_house_idea(state, key, shelved_seq=40 + index, shelved_at=4000.0 + 10 * index,
                                 keep_seqs=(42, 43, 44))
            del state["shelf"]["ideas"][key]["brief"]["worth"]
        expiry = shelf.brief_due(state, state["shelf"]["ideas"]["second"])
        self.assertEqual(len(covered_research.kept_house_candidates(state, state["shelf"], expiry - 20)), 3)
        for duration in (1799, 1800, 1801):
            with self.subTest(duration=duration):
                bench = self._bench_reports(state, expiry - 20, expiry + 500, expiry + duration)
                self.assertTrue(bench["complete"])
                self.assertEqual(bench["seconds_below_two"], duration)
                self.assertEqual(bench["max_continuous_seconds_below_two"], duration)
                self.assertEqual(bench["exceeded_backstop"], duration > 1800)

    def test_frozen_and_unkept_expiry_leave_the_bench_full(self):
        state = _snapshot_state(deadline=300_000.0)
        del state["maintenance"]["migrations"][shelf.HOUSE_IMPROVES]
        _add_kept_house_idea(state, "frozen", shelved_seq=40, shelved_at=4000.0, keep_seqs=(41, 42, 43))
        frozen = state["shelf"]["ideas"]["frozen"]
        del frozen["brief"]["worth"]
        state["shelf"]["choices"]["open-choice"] = {"status": "open", "candidates": ["frozen"]}
        expiry = shelf.brief_due(state, frozen)
        unkept = {"status": "shelved", "shelved_at": expiry - shelf.UNASKED_SECONDS,
                  "scale": "small", "history": []}
        state["shelf"]["ideas"]["unkept"] = unkept
        self.assertEqual(shelf.brief_due(state, unkept), expiry)
        bench = self._bench_reports(state, expiry - 10, expiry + 1801)
        self.assertTrue(bench["complete"])
        self.assertEqual(bench["seconds_below_two"], 0)
        self.assertFalse(bench["exceeded_backstop"])


class DisposableReplayAndCLITests(HouseCase):
    def _prepare_seeded_record(self, now: float) -> Record:
        record = Record(self.repo)
        record.append("arrive", "watch-keeper", {"name": "Watch keeper"})
        record.append("life", "alice", {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})
        record.append("life", "bob", {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})
        seq = record.read_state()["sequence"]
        record.append("sleep", "bob", {"through": seq, "note": "ready for Explorer assignment"})
        return record

    def test_replay_from_foundation_without_shelf_completes(self):
        """Windows starting at 1 must not crash before the first shelf event.

        Regression: the foundation projection has no shelf key, so the meter's
        replay once raised KeyError on the missing ideas table.
        """
        now = time.time()
        with patch("house.record.time.time", return_value=now):
            self.record.append("life", "alice", {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})
            self.record.append("life", "bob", {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})
        seq = self.record.read_state()["sequence"]
        report = meter.measure_repo(
            self.repo,
            project_id="house-proj-1",
            before=(1, 2),
            after=(3, seq),
        )
        self.assertFalse(report["matched_active_project"])
        self.assertNotEqual(report["project_match"]["status"], "matched")
        self.assertFalse(report["gate"]["met"])

    def test_disposable_record_replay_verifies_project_activity_and_bench_time(self):
        """Full disposable journal trial comparing ordinary release vs covered_by release."""
        now = time.time()
        seed = test_covered_research._seed_house_journal(now)
        project_id = "house-proj-1"
        with patch("house.record.apply_event", side_effect=seed):
            with patch("house.record.time.time", return_value=now):
                record = self._prepare_seeded_record(now)
                state0 = record.read_state()
                self.assertEqual(state0["shelf"]["projects"][project_id]["status"], "active")
                started_seq = state0["shelf"]["projects"][project_id]["started_sequence"]

            t_rel_before = now + 100.0
            with patch("house.record.time.time", return_value=t_rel_before - 2.0):
                record.append("shelf", "alice", {
                    "kind": "explore-start", "round": "r-covered-before", "expect": 0,
                    "token": "t-covered-before", "seconds": 3600,
                })
                earlier_release = record.append("shelf", "alice", {
                    "kind": "explore-release", "round": "r-covered-before", "token": "t-covered-before",
                    "reason": "covered by active house project", "covered_by": project_id,
                })["sequence"]
            with patch("house.record.time.time", return_value=t_rel_before - 1.0):
                self.assertIsNone(life.explorer_demand(record.read_state(), t_rel_before - 1.0))
                carry_in = record.append("say", "alice", {"text": "delay still active"})["sequence"]

            # The ordinary round clears the earlier delay and allows another launch.
            with patch("house.record.time.time", return_value=t_rel_before):
                record.append("shelf", "alice", {
                    "kind": "explore-start", "round": "r-before", "expect": 1,
                    "token": "t-before", "seconds": 3600,
                })
                rel_before = record.append("shelf", "alice", {
                    "kind": "explore-release", "round": "r-before", "token": "t-before",
                    "reason": "nothing new",
                })
            t_repeat = t_rel_before + 468.0
            with patch("house.record.time.time", return_value=t_repeat):
                gen_before = life.explorer_demand(record.read_state(), t_repeat)
                self.assertIsNotNone(gen_before)
                cur = record.read_state()
                record.append("life", "watch-keeper", {
                    "kind": "run-start", "run": "exp-before-1", "resident": "resident-exp-1",
                    "agent": "codex", "model": "gpt-6.1-sol", "mode": "work",
                    "source_head": "a" * 40, "policy_revision": cur["rule_revision"],
                    "workspace": "residents/exp-before-1", "explore_generation": gen_before,
                })
                record.append("life", "watch-keeper", {
                    "kind": "run-launched", "run": "exp-before-1", "pgid": 101,
                })
                record.append("life", "watch-keeper", {
                    "kind": "run-finish", "run": "exp-before-1", "outcome": "success",
                    "exit_code": 0, "elapsed_seconds": 300.0,
                    "usage": {"input_tokens": 100_000, "output_tokens": 10_000, "cached_input_tokens": 25_000},
                })
            before_end = record.read_state()["sequence"]

            # The after window is long enough for all three baseline choices.
            t_rel_after = t_repeat + 400.0
            with patch("house.record.time.time", return_value=t_rel_after):
                record.append("shelf", "alice", {
                    "kind": "explore-start", "round": "r-after", "expect": 2,
                    "token": "t-after", "seconds": 3600,
                })
                rel_after = record.append("shelf", "alice", {
                    "kind": "explore-release", "round": "r-after", "token": "t-after",
                    "reason": "covered by active house project",
                    "covered_by": project_id,
                })
            t_check_after = t_rel_after + 470.0
            with patch("house.record.time.time", return_value=t_check_after):
                self.assertIsNone(life.explorer_demand(record.read_state(), t_check_after))
                after_end = record.append("say", "alice", {"text": "window boundary"})["sequence"]

            report = meter.measure_repo(
                self.repo,
                project_id=project_id,
                before=(rel_before["sequence"], before_end),
                after=(rel_after["sequence"], after_end),
            )
            self.assertGreaterEqual(rel_before["sequence"], started_seq)
            self.assertTrue(report["matched_active_project"])
            self.assertEqual(report["project_match"]["status"], "matched")
            self.assertEqual(report["before"]["explorer_launches"], 1)
            self.assertEqual(report["before"]["tokens"]["reported_io_tokens"], 110_000)
            self.assertEqual(report["before"]["tokens"]["cached_input_tokens"], 25_000)
            self.assertEqual(report["after"]["explorer_launches"], 0)
            self.assertEqual(report["after"]["covered_releases_for_project"], 1)
            self.assertEqual(report["after"]["replayed_demand_block"], {
                "status": "observed",
                "sample": {
                    "after_sequence": rel_after["sequence"], "at": t_rel_after,
                    "release_sequence": rel_after["sequence"], "covered_by": project_id,
                },
            })
            self.assertEqual(report["comparison"]["io_token_reduction_pct"], 100.0)
            self.assertTrue(report["after"]["bench"]["observed"])
            self.assertEqual(report["after"]["bench"]["seconds_below_two"], 470.0)
            self.assertFalse(report["after"]["bench"]["exceeded_backstop"])
            self.assertEqual(report["gate"]["status"], "met")
            self.assertTrue(report["gate"]["met"])
            self.assertIsNone(report["before"]["opening_delay_release_sequence"])

            for start, release_count, reason in (
                (earlier_release, 1, "before window contains a covered-work release"),
                (carry_in, 0, "before window starts during a covered-work delay"),
            ):
                with self.subTest(reason=reason):
                    blocked = meter.measure_repo(
                        self.repo, project_id=project_id,
                        before=(start, before_end),
                        after=(rel_after["sequence"], after_end),
                    )
                    self.assertTrue(blocked["matched_active_project"])
                    self.assertEqual(blocked["before"]["covered_releases"], release_count)
                    self.assertEqual(blocked["before"]["explorer_launches"], 1)
                    self.assertEqual(blocked["before"]["tokens"]["reported_io_tokens"], 110_000)
                    self.assertEqual(blocked["after"]["explorer_launches"], 0)
                    self.assertEqual(blocked["after"]["tokens"]["reported_io_tokens"], 0)
                    self.assertEqual(blocked["gate"]["status"], "indeterminate")
                    self.assertFalse(blocked["gate"]["met"])
                    self.assertEqual(blocked["gate"]["reasons"], [reason])
                    self.assertEqual(
                        blocked["before"]["opening_delay_release_sequence"], earlier_release,
                    )

            # CLI --repo smoke test produces identical JSON
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = meter.main([
                    "--repo", str(self.repo),
                    "--project", project_id,
                    "--before", f"{rel_before['sequence']}:{before_end}",
                    "--after", f"{rel_after['sequence']}:{after_end}",
                ])
            self.assertEqual(rc, 0)
            cli_report = json.loads(buf.getvalue())
            self.assertEqual(cli_report, report)

            # A later ordinary release followed by an idle coordinator has the same
            # launch and token counts. The earlier covered release is outside this window.
            t_quiet = t_rel_after + 2000.0
            with patch("house.record.time.time", return_value=t_quiet):
                record.append("shelf", "alice", {
                    "kind": "explore-start", "round": "r-quiet", "expect": 3,
                    "token": "t-quiet", "seconds": 3600,
                })
                rel_quiet = record.append("shelf", "alice", {
                    "kind": "explore-release", "round": "r-quiet", "token": "t-quiet",
                    "reason": "nothing new",
                })
            with patch("house.record.time.time", return_value=t_quiet + 468.0):
                quiet_end = record.append("say", "alice", {"text": "window boundary"})["sequence"]

            quiet_report = meter.measure_repo(
                self.repo, project_id=project_id,
                before=(rel_before["sequence"], before_end),
                after=(rel_quiet["sequence"], quiet_end),
            )
            self.assertTrue(quiet_report["matched_active_project"])
            self.assertEqual(quiet_report["after"]["covered_releases"], 0)
            self.assertEqual(
                quiet_report["after"]["replayed_demand_block"],
                {"status": "not_observed", "sample": None},
            )
            self.assertEqual(quiet_report["comparison"]["io_token_reduction_pct"], 100.0)
            self.assertTrue(quiet_report["comparison"]["fewer_launches"])
            self.assertTrue(quiet_report["after"]["bench"]["complete"])
            self.assertFalse(quiet_report["after"]["bench"]["exceeded_backstop"])
            self.assertEqual(quiet_report["gate"]["status"], "indeterminate")
            self.assertEqual(quiet_report["gate"]["reasons"], ["after window has no covered-work release"])

    def test_shorter_after_window_is_indeterminate_and_equal_length_still_passes(self):
        """Duration regression: a 468s win must not pass against a 60s after window."""
        now = time.time()
        seed = test_covered_research._seed_house_journal(now)
        project_id = "house-proj-1"
        with patch("house.record.apply_event", side_effect=seed):
            with patch("house.record.time.time", return_value=now):
                record = self._prepare_seeded_record(now)

            t_rel_before = now + 100.0
            with patch("house.record.time.time", return_value=t_rel_before):
                record.append("shelf", "alice", {
                    "kind": "explore-start", "round": "r-before", "expect": 0,
                    "token": "t-before", "seconds": 3600,
                })
                rel_before = record.append("shelf", "alice", {
                    "kind": "explore-release", "round": "r-before", "token": "t-before",
                    "reason": "nothing new",
                })
            t_repeat = t_rel_before + 468.0
            with patch("house.record.time.time", return_value=t_repeat):
                gen_before = life.explorer_demand(record.read_state(), t_repeat)
                self.assertIsNotNone(gen_before)
                cur = record.read_state()
                record.append("life", "watch-keeper", {
                    "kind": "run-start", "run": "exp-before-1", "resident": "resident-exp-1",
                    "agent": "codex", "model": "gpt-6.1-sol", "mode": "work",
                    "source_head": "a" * 40, "policy_revision": cur["rule_revision"],
                    "workspace": "residents/exp-before-1", "explore_generation": gen_before,
                })
                record.append("life", "watch-keeper", {
                    "kind": "run-launched", "run": "exp-before-1", "pgid": 101,
                })
                record.append("life", "watch-keeper", {
                    "kind": "run-finish", "run": "exp-before-1", "outcome": "success",
                    "exit_code": 0, "elapsed_seconds": 300.0,
                    "usage": {"input_tokens": 100_000, "output_tokens": 10_000, "cached_input_tokens": 25_000},
                })
            before_end = record.read_state()["sequence"]

            t_rel_after = t_repeat + 400.0
            with patch("house.record.time.time", return_value=t_rel_after):
                record.append("shelf", "alice", {
                    "kind": "explore-start", "round": "r-after", "expect": 1,
                    "token": "t-after", "seconds": 3600,
                })
                rel_after = record.append("shelf", "alice", {
                    "kind": "explore-release", "round": "r-after", "token": "t-after",
                    "reason": "covered by active house project",
                    "covered_by": project_id,
                })

            with patch("house.record.time.time", return_value=t_rel_after + 60.0):
                short_end = record.append("say", "alice", {"text": "short boundary"})["sequence"]
            with patch("house.record.time.time", return_value=t_rel_after + 468.0):
                long_end = record.append("say", "alice", {"text": "long boundary"})["sequence"]

            short_report = meter.measure_repo(
                self.repo, project_id=project_id,
                before=(rel_before["sequence"], before_end),
                after=(rel_after["sequence"], short_end),
            )
            self.assertTrue(short_report["matched_active_project"])
            self.assertEqual(short_report["comparison"]["before_duration_seconds"], 468.0)
            self.assertEqual(short_report["comparison"]["after_duration_seconds"], 60.0)
            self.assertEqual(short_report["before"]["duration_seconds"], 468.0)
            self.assertEqual(short_report["after"]["duration_seconds"], 60.0)
            # Launch and token counts alone would pass; the short after window withholds it.
            self.assertTrue(short_report["comparison"]["fewer_launches"])
            self.assertEqual(short_report["comparison"]["io_token_reduction_pct"], 100.0)
            self.assertEqual(short_report["gate"]["status"], "indeterminate")
            self.assertFalse(short_report["gate"]["met"])
            self.assertTrue(any("shorter" in reason for reason in short_report["gate"]["reasons"]))

            long_report = meter.measure_repo(
                self.repo, project_id=project_id,
                before=(rel_before["sequence"], before_end),
                after=(rel_after["sequence"], long_end),
            )
            self.assertTrue(long_report["matched_active_project"])
            self.assertEqual(long_report["comparison"]["before_duration_seconds"], 468.0)
            self.assertEqual(long_report["comparison"]["after_duration_seconds"], 468.0)
            self.assertEqual(long_report["gate"]["status"], "met")
            self.assertTrue(long_report["gate"]["met"])

    def test_savings_gate_requires_demand_sample_at_reservation_expiry(self):
        now = time.time()
        seed = test_covered_research._seed_house_journal(now)
        project_id = "house-proj-1"
        with patch("house.record.apply_event", side_effect=seed):
            with patch("house.record.time.time", return_value=now):
                record = self._prepare_seeded_record(now)
                before_seq = record.read_state()["sequence"]
            reservation_at = now + 100.0
            with patch("house.record.time.time", return_value=reservation_at):
                state = record.read_state()
                generation = life.explorer_demand(state, reservation_at)
                self.assertIsNotNone(generation)
                record.append("life", "watch-keeper", {
                    "kind": "run-start", "run": "exp-reserved", "resident": "resident-exp-1",
                    "agent": "codex", "model": "gpt-6.1-sol", "mode": "work",
                    "source_head": "a" * 40, "policy_revision": state["rule_revision"],
                    "workspace": "residents/exp-reserved", "explore_generation": generation,
                })
                launch = record.append("life", "watch-keeper", {
                    "kind": "run-launched", "run": "exp-reserved", "pgid": 101,
                })
            release_at = reservation_at + 10.0
            with patch("house.record.time.time", return_value=release_at):
                record.append("shelf", "alice", {
                    "kind": "explore-start", "round": "covered", "expect": 0,
                    "token": "covered-token", "seconds": 3600,
                })
                release_seq = record.append("shelf", "alice", {
                    "kind": "explore-release", "round": "covered", "token": "covered-token",
                    "reason": "covered by active house project", "covered_by": project_id,
                })["sequence"]
                self.assertIsNotNone(covered_research.admission_delay(record.read_state(), release_at))
                self.assertIsNone(life.explorer_demand_without_covered_work_delay(record.read_state(), release_at))

            expiry = reservation_at + life.EXPLORER_ADMISSION_SECONDS
            with patch("house.record.time.time", return_value=expiry - 10.0):
                before_expiry = record.append("say", "alice", {"text": "still reserved"})["sequence"]
            with patch("house.record.time.time", return_value=release_at + covered_research.DELAY_SECONDS):
                after_hold = record.append("say", "alice", {"text": "hold has ended"})["sequence"]
                record.append("life", "watch-keeper", {
                    "kind": "run-finish", "run": "exp-reserved", "outcome": "success",
                    "exit_code": 0, "elapsed_seconds": 1810.0,
                    "usage": {"input_tokens": 100_000, "output_tokens": 10_000},
                })

            before = (before_seq, launch["sequence"])
            report = meter.measure_repo(
                self.repo, project_id=project_id,
                before=before, after=(release_seq, before_expiry),
            )
            self.assertEqual(report["after"]["replayed_demand_block"], {
                "status": "not_observed", "sample": None,
            })
            self.assertEqual(report["after"]["covered_releases"], 1)
            self.assertTrue(report["comparison"]["fewer_launches"])
            self.assertEqual(report["comparison"]["io_token_reduction_pct"], 100.0)
            self.assertEqual(report["gate"]["status"], "indeterminate")
            self.assertEqual(report["gate"]["reasons"], ["after window has no observed covered-work demand block"])

            report = meter.measure_repo(
                self.repo, project_id=project_id,
                before=before, after=(release_seq, after_hold),
            )
            self.assertEqual(report["after"]["replayed_demand_block"], {
                "status": "observed",
                "sample": {
                    "after_sequence": before_expiry, "at": expiry,
                    "release_sequence": release_seq, "covered_by": project_id,
                },
            })
            self.assertEqual(report["gate"]["status"], "met")

    def test_bench_below_two_exceeding_30m_backstop_fails_gate(self):
        """Drop condition: bench refill slower than the 30-minute backstop must not pass."""
        now = time.time()
        seed = test_covered_research._seed_house_journal(now)
        project_id = "house-proj-1"
        with patch("house.record.apply_event", side_effect=seed):
            with patch("house.record.time.time", return_value=now):
                record = self._prepare_seeded_record(now)
            t_b = now + 100.0
            with patch("house.record.time.time", return_value=t_b):
                record.append("shelf", "alice", {
                    "kind": "explore-start", "round": "r-b", "expect": 0, "token": "t-b", "seconds": 3600,
                })
                rel_b = record.append("shelf", "alice", {
                    "kind": "explore-release", "round": "r-b", "token": "t-b", "reason": "none",
                })
            with patch("house.record.time.time", return_value=t_b + 300.0):
                gen_b = life.explorer_demand(record.read_state(), t_b + 300.0)
                cur_b = record.read_state()
                record.append("life", "watch-keeper", {
                    "kind": "run-start", "run": "exp-b1", "resident": "resident-exp-2",
                    "agent": "codex", "model": "gpt-6.1-sol", "mode": "work",
                    "source_head": "b" * 40, "policy_revision": cur_b["rule_revision"],
                    "workspace": "residents/exp-b1", "explore_generation": gen_b,
                })
                record.append("life", "watch-keeper", {
                    "kind": "run-launched", "run": "exp-b1", "pgid": 101,
                })
                record.append("life", "watch-keeper", {
                    "kind": "run-finish", "run": "exp-b1", "outcome": "success",
                    "exit_code": 0, "elapsed_seconds": 120.0,
                    "usage": {"input_tokens": 50_000, "output_tokens": 5_000},
                })
            b_end = record.read_state()["sequence"]

            t_a = t_b + 600.0
            with patch("house.record.time.time", return_value=t_a):
                record.append("shelf", "alice", {
                    "kind": "explore-start", "round": "r-a", "expect": 1, "token": "t-a", "seconds": 3600,
                })
                rel_a = record.append("shelf", "alice", {
                    "kind": "explore-release", "round": "r-a", "token": "t-a",
                    "reason": "covered", "covered_by": project_id,
                })
            # Bench stays at 1 kept idea for 2,000s (> 1,800s backstop)
            with patch("house.record.time.time", return_value=t_a + 2000.0):
                a_end = record.append("say", "alice", {"text": "late boundary"})["sequence"]

            report = meter.measure_repo(
                self.repo,
                project_id=project_id,
                before=(rel_b["sequence"], b_end),
                after=(rel_a["sequence"], a_end),
            )
            self.assertTrue(report["matched_active_project"])
            self.assertTrue(report["after"]["bench"]["exceeded_backstop"])
            self.assertEqual(report["gate"]["status"], "not_met")
            self.assertFalse(report["gate"]["met"])

    def test_full_replay_rejects_project_closed_during_after_window(self):
        """Full event replay catches project closure during the after window."""
        now = time.time()
        seed = test_covered_research._seed_house_journal(now)
        project_id = "house-proj-1"
        with patch("house.record.apply_event", side_effect=seed):
            with patch("house.record.time.time", return_value=now):
                record = self._prepare_seeded_record(now)
            t_b = now + 100.0
            with patch("house.record.time.time", return_value=t_b):
                record.append("shelf", "alice", {
                    "kind": "explore-start", "round": "r-b", "expect": 0, "token": "t-b", "seconds": 3600,
                })
                rel_b = record.append("shelf", "alice", {
                    "kind": "explore-release", "round": "r-b", "token": "t-b", "reason": "none",
                })
            with patch("house.record.time.time", return_value=t_b + 300.0):
                gen_b = life.explorer_demand(record.read_state(), t_b + 300.0)
                cur_b = record.read_state()
                record.append("life", "watch-keeper", {
                    "kind": "run-start", "run": "exp-c1", "resident": "resident-exp-3",
                    "agent": "codex", "model": "gpt-6.1-sol", "mode": "work",
                    "source_head": "c" * 40, "policy_revision": cur_b["rule_revision"],
                    "workspace": "residents/exp-c1", "explore_generation": gen_b,
                })
                record.append("life", "watch-keeper", {
                    "kind": "run-launched", "run": "exp-c1", "pgid": 101,
                })
                record.append("life", "watch-keeper", {
                    "kind": "run-finish", "run": "exp-c1", "outcome": "success",
                    "exit_code": 0, "elapsed_seconds": 120.0,
                    "usage": {"input_tokens": 50_000, "output_tokens": 5_000},
                })
            b_end = record.read_state()["sequence"]

            t_a = t_b + 600.0
            with patch("house.record.time.time", return_value=t_a):
                record.append("shelf", "alice", {
                    "kind": "explore-start", "round": "r-a", "expect": 1, "token": "t-a", "seconds": 3600,
                })
                rel_a = record.append("shelf", "alice", {
                    "kind": "explore-release", "round": "r-a", "token": "t-a",
                    "reason": "covered", "covered_by": project_id,
                })
            # Drop the project mid-after window
            with patch("house.record.time.time", return_value=t_a + 200.0):
                record.append("shelf", "alice", {
                    "kind": "project-drop", "project": project_id,
                    "lesson": "Closed mid-window to test replay matching.",
                })
                a_end = record.append("say", "alice", {"text": "after closure"})["sequence"]

            report = meter.measure_repo(
                self.repo,
                project_id=project_id,
                before=(rel_b["sequence"], b_end),
                after=(rel_a["sequence"], a_end),
            )
            self.assertFalse(report["matched_active_project"])
            self.assertEqual(report["project_match"]["before"]["status"], "active")
            self.assertEqual(report["project_match"]["after"]["status"], "inactive")
            self.assertEqual(report["gate"]["status"], "not_matched")
            self.assertFalse(report["gate"]["met"])

            # Also verify a project absent in the before window fails in full replay
            absent = meter.measure_repo(
                self.repo,
                project_id="never-active-project",
                before=(rel_b["sequence"], b_end),
                after=(rel_a["sequence"], a_end),
            )
            self.assertFalse(absent["matched_active_project"])
            self.assertEqual(absent["project_match"]["before"]["status"], "inactive")
            self.assertEqual(absent["gate"]["status"], "not_matched")

    def test_partial_events_resolve_expiry_boundary_for_earlier_windows(self):
        """When snapshot is after expiry, window-end event timestamps distinguish active vs expired."""
        state = _snapshot_state(
            started_seq=50, deadline=15_000.0, snapshot_seq=300, snapshot_at=20_000.0
        )
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0,
            usage={"input_tokens": 5000, "output_tokens": 1000},
        )
        # Window ends at 12_000 and 14_500 (< 15_000 deadline) -> matched!
        events_ok = [
            {"sequence": 150, "at": 12_000.0},
            {"sequence": 260, "at": 14_500.0},
        ]
        ok_report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260),
            events=events_ok,
        )
        self.assertTrue(ok_report["matched_active_project"])
        self.assertEqual(ok_report["gate"]["status"], "indeterminate")
        self.assertFalse(ok_report["gate"]["met"])
        self.assertFalse(ok_report["after"]["bench"]["observed"])

        # After window ends at 15_500 (>= 15_000 deadline) -> not_matched!
        events_expired = [
            {"sequence": 150, "at": 12_000.0},
            {"sequence": 260, "at": 15_500.0},
        ]
        bad_report = meter.build_report(
            state, project_id="active-house-proj", before=(100, 150), after=(200, 260),
            events=events_expired,
        )
        self.assertFalse(bad_report["matched_active_project"])
        self.assertEqual(bad_report["project_match"]["after"]["status"], "inactive")
        self.assertEqual(bad_report["gate"]["status"], "not_matched")

    def test_cli_snapshot_file_reports_not_matched_for_late_activation(self):
        state = _snapshot_state(started_seq=180, snapshot_seq=300)
        _add_explorer_run(
            state, "before-1", started_seq=110, started_at=11_000.0,
            usage={"input_tokens": 5000, "output_tokens": 1000},
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            path.write_text(json.dumps(state), encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = meter.main([
                    str(path),
                    "--project", "active-house-proj",
                    "--before", "100:150",
                    "--after", "200:260",
                ])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertFalse(data["matched_active_project"])
        self.assertEqual(data["gate"]["status"], "not_matched")
        self.assertFalse(data["gate"]["met"])


if __name__ == "__main__":
    unittest.main()
