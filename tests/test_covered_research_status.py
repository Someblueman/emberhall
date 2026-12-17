"""Status --covered-research verdict on disposable journal state.

Project: house-choice-20261213-covered-research-or-leaf-row
(Wait Briefly When Research Finds the Work Already Covered).

Follows ReviewClockStatusMailboxTests: the verdict runs through the
in-process mailbox reader, so seeded journal projections apply.
"""
from __future__ import annotations

import time
import unittest
from unittest.mock import patch

from house import covered_research_windows, life
from house.__main__ import parser, run
from house.mailbox_jobs import ColdInspection, ReaderRecord
from house.record import Record
from scripts import covered_research_before_after as meter
from tests import test_covered_research, test_mailbox


class CoveredResearchStatusMailboxTests(test_mailbox.MailboxCase):
    def _build_matched_journal(self, *, exact: bool = False):
        """Seed the house, then an ordinary before-window launch and a covered after-window wait."""
        now = time.time()
        seed = test_covered_research._seed_house_journal(now)
        project_id = "house-proj-1"
        with patch("house.record.apply_event", side_effect=seed) as apply_event:
            # A Record replays incrementally; a fresh one replays from the
            # foundation through the seed, exactly like the peer case in
            # tests.test_covered_research_before_after.
            self.record = record = Record(self.repo)
            record.append("life", "alice",
                          {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})
            record.append("life", "bob",
                          {"kind": "identity", "agent": "codex", "model": "gpt-6.1-sol"})
            seq = record.read_state()["sequence"]
            record.append("sleep", "bob",
                          {"through": seq, "note": "ready for Explorer assignment"})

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
                    "kind": "run-start", "run": "exp-failed", "resident": "resident-exp-2",
                    "agent": "codex", "model": "gpt-6.1-sol", "mode": "work",
                    "source_head": "a" * 40, "policy_revision": cur["rule_revision"],
                    "workspace": "residents/exp-failed", "explore_generation": gen_before,
                })
                record.append("life", "watch-keeper", {
                    "kind": "run-finish", "run": "exp-failed", "outcome": "failed",
                    "exit_code": None, "elapsed_seconds": 0.0, "usage": {},
                })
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
                    "usage": {"input_tokens": 100_000, "output_tokens": 10_000,
                              "cached_input_tokens": 25_000},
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
            with patch("house.record.time.time", return_value=t_rel_after + 468.0):
                after_end = record.append("say", "alice",
                                          {"text": "window boundary"})["sequence"]

            self.arrive()
            before_head = record.read()[2]
            command = ("status", "--covered-research", project_id,
                       "--before-window", f"{rel_before['sequence']}:{before_end}",
                       "--after-window", f"{rel_after['sequence']}:{after_end}",
                       "--as", self.resident)
            if exact:
                command = command + ("--exact",)
            reply = self.call(*command)
            apply_event.reset_mock()
            state, events, head = Record(self.repo).read()
            before = (rel_before["sequence"], before_end)
            after = (rel_after["sequence"], after_end)
            expected = covered_research_windows.build_report(
                state, project_id=project_id, before=before, after=after,
                events=events if exact else None)
            if exact:
                self.assertEqual(apply_event.call_count, state["sequence"] + after_end)
            else:
                self.assertEqual(apply_event.call_count, state["sequence"])
            apply_event.reset_mock()
            args = parser().parse_args(["--repo", str(self.repo), *command])
            self.assertEqual(run(args, record=Record(self.repo)), reply)
            if exact:
                self.assertEqual(apply_event.call_count, state["sequence"] + after_end - before[0] + 1)
            else:
                # Fast head-state path replays only the cached head, not the prefix.
                self.assertLess(apply_event.call_count, state["sequence"] + after_end)
            reader = ReaderRecord(self.repo)
            reader.inspection = True
            with patch("house.mailbox_jobs.warm_workers_changed", return_value=False):
                with self.assertRaises(ColdInspection):
                    run(args, record=reader)
            with patch("house.mailbox_jobs.warm_workers_changed", return_value=True):
                reader.read_state()
                apply_event.reset_mock()
                self.assertEqual(run(args, record=reader), reply)
                if exact:
                    self.assertEqual(apply_event.call_count, after_end)
                else:
                    # Fast head-state status replays only the tail from the warmed state.
                    self.assertLessEqual(apply_event.call_count, after_end)

            self.assertEqual(reply, expected | {"journal_head": head})
            self.assertEqual(reply["format"], "covered-research-before-after-v1")
            self.assertEqual(reply["before"]["explorer_run_ids"], ["exp-before-1"])
            self.assertEqual(reply["before"]["tokens"]["missing_usage_runs"], 0)
            if exact:
                self.assertEqual(reply["project_match"]["status"], "matched")
                self.assertEqual(reply["gate"]["status"], "met")
            else:
                # Fast head-state keeps launch/token counts but bench is incomplete without events.
                self.assertEqual(reply["before"]["explorer_launches"], 1)
                self.assertEqual(reply["gate"]["status"], "indeterminate")
                self.assertIn("bench", " ".join(reply["gate"]["reasons"]).lower())
            self.assertEqual(record.read()[2], before_head)  # read-only: journal unchanged

    def test_verdict_via_status_matches_direct_report_and_is_read_only(self):
        self._build_matched_journal(exact=True)

    def test_fast_head_state_returns_counts_but_indeterminate_gate(self):
        # Fast path keeps quick launch/token counts but cannot prove bench/backstop without events.
        self._build_matched_journal(exact=False)

    def test_requires_a_known_resident(self):
        err = self.collect(self.start(
            "status", "--covered-research", "house-proj-1",
            "--before-window", "1:2", "--after-window", "3:4",
            "--as", self.resident), success=False)
        self.assertIn("known resident", err)

    def test_rejects_bad_verdict_queries(self):
        self.arrive()
        for options, message in (
            (("--covered-research", "house-proj-1", "--before-window", "1:2",
              "--as", self.resident), "requires --before-window"),
            (("--covered-research", "house-proj-1", "--before-window", "3",
              "--after-window", "4:5", "--as", self.resident), "must be START:END"),
            (("--covered-research", "house-proj-1", "--before-window", "5:3",
              "--after-window", "6:7", "--as", self.resident), "must satisfy"),
            (("--covered-research", "house-proj-1", "--before-window", "1:9",
              "--after-window", "8:12", "--as", self.resident), "must strictly precede"),
            (("--covered-research", "house-proj-1", "--before-window", "1:2",
              "--after-window", "3:4", "--as", self.resident, "--tasks"),
             "accepts only"),
            (("--before-window", "1:2", "--after-window", "3:4",
              "--as", self.resident), "require --covered-research"),
            (("--covered-research", "house-proj-1", "--before-window", "1:2",
              "--after-window", "3:4", "--as", self.resident,
              "--review-clock", "0"), "accepts only"),
        ):
            with self.subTest(options=options):
                err = self.collect(self.start("status", *options), success=False)
                self.assertIn(message, err)

    def test_rejects_wide_windows_before_journal_read(self):
        self.arrive()
        responses_before = set(self.responses.iterdir())
        err = self.collect(self.start(
            "status", "--covered-research", "house-proj-1",
            "--before-window", "144000:145500",
            "--after-window", "145701:149007",
            "--as", self.resident), success=False)
        self.assertIn("exceeds 1000", err)
        # The client rejects the command before submitting it to the journal reader.
        self.assertEqual(set(self.responses.iterdir()), responses_before)

    def test_script_still_delegates_to_house_core(self):
        self.assertIs(meter.build_report, covered_research_windows.build_report)
        self.assertIs(meter.measure_window, covered_research_windows.measure_window)
        self.assertIs(meter.project_active_in_window,
                      covered_research_windows.project_active_in_window)


if __name__ == "__main__":
    unittest.main()
