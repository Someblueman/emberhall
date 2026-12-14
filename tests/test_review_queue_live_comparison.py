import json
from pathlib import Path
import tempfile
import unittest

from scripts import review_queue_live_comparison as review


def arm(start, scale, depth=12, count=20):
    runs = {f"run-{i:02}": scale * 10 for i in range(count)}
    capture = {
        "runtime_sha256": ("a" if start == 1 else "b") * 64,
        "source": "fixture capture", "complete": True,
        "ticks": [{"tick": 1, "waiting_reviews": depth,
                   "source_review_seconds": scale * 6, "admission_seconds": scale * 4}],
        "pickup": {run: {"waiting_reviews": depth, "median_seconds": scale * 10} for run in runs},
        "safety": {"complete": True, "unreadable_reviews_admitted": 0,
                   "assigned_reviews_closed_early": 0},
    }
    summary = {"window": [start, start + 99], "non_review_runs": count, "unknown_lane_runs": 0}
    return capture, runs, summary


class JournalFixture:
    def __init__(self, events, through=210):
        self.events = events
        self.commits = [f"{sequence:040x}" for sequence in range(1, through + 1)]

    def _verified_state(self):
        return {}, self.commits, "fixture head"

    def _read_verified_commit_stream(self, commits, start, stop):
        for sequence, commit in enumerate(commits[start:stop], start + 1):
            yield commit, self.events.get(sequence, {"op": "say"})


def witnessed_arm(journal, start, scale):
    capture, runs, summary = arm(start, scale)
    last = summary["window"][1]
    capture["pickup_runtime"] = {
        "complete": True, "outside_process": {}, "verified_through": last,
        "verified_head": journal.commits[last - 1],
    }
    return capture, runs, summary


def install(op="renovation-install", previous="a", current="b"):
    return {"op": op, "data": {"proposal": "fixture-install", "previous_runtime_sha256": previous * 64,
                              "runtime_sha256": current * 64}}


class InstalledQueueComparisonTests(unittest.TestCase):
    def test_binds_the_recorded_transition_between_windows(self):
        journal = JournalFixture({100: {"op": "renovation-failed"}, 101: install(), 202: install()})
        result = review.compare_installed(journal, witnessed_arm(journal, 1, 1),
                                          witnessed_arm(journal, 102, .2), install_sequence=101)
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(sum(result["matched_runs_by_queue_depth"].values()), 20)
        self.assertEqual(result["installation"], {"sequence": 101, "proposal": "fixture-install",
                                                  "before_runtime_sha256": "a" * 64,
                                                  "after_runtime_sha256": "b" * 64})

    def test_requires_both_pickup_witnesses_from_the_verified_window_prefixes(self):
        journal = JournalFixture({101: install()})
        for label, start, scale in (("before", 1, 1), ("after", 102, .2)):
            for field, value, message in (
                (None, None, f"verified pickup lifetime witness for the {label} window"),
                ("verified_head", journal.commits[start - 1], "does not match the verified journal prefix"),
                ("verified_through", start, "does not match the verified journal prefix"),
                ("outside_process", None, f"valid pickup lifetime evidence for the {label} window"),
            ):
                with self.subTest(label=label, field=field):
                    invalid = witnessed_arm(journal, start, scale)
                    if field is None:
                        del invalid[0]["pickup_runtime"]
                    else:
                        invalid[0]["pickup_runtime"][field] = value
                    before, after = witnessed_arm(journal, 1, 1), witnessed_arm(journal, 102, .2)
                    if label == "before":
                        before = invalid
                    else:
                        after = invalid
                    result = review.compare_installed(journal, before, after, install_sequence=101)
                    self.assertEqual(result["verdict"], "indeterminate")
                    self.assertEqual(result["installation"]["sequence"], 101)
                    self.assertIn(message, " ".join(result["missing"]))

    def test_missing_pickup_witness_preserves_observed_safety_failure(self):
        journal = JournalFixture({101: install()})
        before, after = witnessed_arm(journal, 1, 1), arm(102, .2)
        self.assertEqual(review.compare(before, after)["verdict"], "pass")
        self.assertEqual(review.compare_installed(journal, before, after, install_sequence=101)["verdict"],
                         "indeterminate")
        for safety in ("unreadable_reviews_admitted", "assigned_reviews_closed_early"):
            with self.subTest(safety=safety):
                after[0]["safety"][safety] = 1
                result = review.compare_installed(journal, before, after, install_sequence=101)
                self.assertEqual(result["verdict"], "fail")
                self.assertEqual(result["safety"][safety], 1)
                after[0]["safety"][safety] = 0

    def test_receipt_must_match_both_captured_archives_and_fall_between_windows(self):
        cases = (
            ({101: install(previous="c")}, 101, 210, "captured archives differ"),
            ({101: install(current="c")}, 101, 210, "captured archives differ"),
            ({100: install()}, 100, 210, "strictly between"),
            ({102: install()}, 102, 210, "strictly between"),
            ({101: {"op": "renovation-request"}}, 101, 210, "not a renovation install"),
            ({101: install()}, 101, 200, "does not cover the after window"),
        )
        for events, sequence, through, message in cases:
            with self.subTest(message=message, sequence=sequence):
                result = review.compare_installed(JournalFixture(events, through), arm(1, 1), arm(102, .2),
                                                  install_sequence=sequence)
                self.assertEqual(result["verdict"], "indeterminate")
                self.assertIsNone(result["installation"])
                self.assertIn(message, result["missing"][-1])

    def test_rejects_other_runtime_changes_in_either_window_or_between_them(self):
        for sequence, op in ((1, "renovation-install"), (103, "owner-migrate"), (203, "renovation-install")):
            with self.subTest(sequence=sequence, op=op):
                journal = JournalFixture({101: install(), sequence: install(op, previous="c", current="d")})
                result = review.compare_installed(journal, arm(1, 1), arm(104, .2), install_sequence=101)
                self.assertEqual(result["verdict"], "indeterminate")
                self.assertIn(f"another runtime change at sequence {sequence}", result["missing"][-1])

    def test_bad_install_binding_keeps_observed_safety_failure(self):
        journal = JournalFixture({101: install(current="c")})
        before, after = witnessed_arm(journal, 1, 1), witnessed_arm(journal, 102, .8)
        result = review.compare_installed(journal, before, after, install_sequence=101)
        self.assertEqual(result["verdict"], "indeterminate")
        self.assertEqual(result["worst_after_fraction_of_before"], .8)
        after[0]["safety"]["assigned_reviews_closed_early"] = 1
        result = review.compare_installed(journal, before, after, install_sequence=101)
        self.assertEqual(result["verdict"], "fail")
        self.assertEqual(result["safety"]["assigned_reviews_closed_early"], 1)


class QueueComparisonTests(unittest.TestCase):
    def test_disjoint_phase_and_run_depths_are_incomplete(self):
        baseline, candidate = arm(1, 1), arm(101, 0.2)
        for capture in (baseline[0], candidate[0]):
            capture["ticks"][0]["waiting_reviews"] = 13
        result = review.compare(baseline, candidate)
        self.assertEqual(result["verdict"], "indeterminate")
        self.assertTrue(any("median_pickup_seconds at queue depth 13" in item for item in result["missing"]))
        self.assertTrue(any("median_review_and_admission_seconds at queue depth 12" in item for item in result["missing"]))
        candidate[0]["safety"]["assigned_reviews_closed_early"] = 1
        self.assertEqual(review.compare(baseline, candidate)["verdict"], "fail")

    def test_partially_overlapping_phase_and_run_depths_are_incomplete(self):
        baseline, candidate = arm(1, 1, count=40), arm(101, 0.2, count=40)
        for capture in (baseline[0], candidate[0]):
            capture["ticks"].append({**capture["ticks"][0], "tick": 2, "waiting_reviews": 13})
            for run in list(capture["pickup"])[20:]:
                capture["pickup"][run]["waiting_reviews"] = 14
        result = review.compare(baseline, candidate)
        self.assertEqual(result["verdict"], "indeterminate")
        self.assertEqual(set(result["timings_by_queue_depth"]), {12, 13, 14})
        self.assertTrue(any("queue depth 13" in item for item in result["missing"]))
        self.assertTrue(any("queue depth 14" in item for item in result["missing"]))
        self.assertEqual(len(result["after_fraction_of_before_by_queue_depth"][12]), 3)

    def test_matches_load_and_accepts_sixty_percent_drop(self):
        baseline, candidate = arm(1, 1), arm(101, 0.4)
        baseline[0]["ticks"].append({"tick": 2, "waiting_reviews": 40,
                                    "source_review_seconds": 100, "admission_seconds": 100})
        result = review.compare(baseline, candidate)
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(result["matched_ticks_by_queue_depth"], {12: 1})
        self.assertEqual(result["matched_runs_by_queue_depth"], {12: 20})
        self.assertEqual(result["before"]["unmatched_ticks"], 1)
        self.assertEqual(result["after_fraction_of_before_by_queue_depth"][12]["median_pickup_seconds"], 0.4)
        self.assertEqual(result["worst_after_fraction_of_before"], 0.4)

    def test_requires_comparable_captures_and_enough_non_review_runs(self):
        for candidate in (arm(101, 0.1, depth=2), arm(101, 0.1, count=19)):
            with self.subTest(candidate=candidate[2]):
                result = review.compare(arm(1, 1), candidate)
                self.assertEqual(result["verdict"], "indeterminate")
                self.assertTrue(any("comparable non-review runs" in item for item in result["missing"]))

    def test_unequal_run_cohorts_cannot_claim_ninety_nine_percent(self):
        def biased_baseline():
            runs = {f"run-{i:02}": (100 if i < 20 else 1) for i in range(100)}
            capture = {
                "runtime_sha256": "a" * 64, "source": "fixture capture",
                "complete": True,
                "ticks": [{
                    "tick": i + 1, "waiting_reviews": 12,
                    "source_review_seconds": (60 if i < 20 else 0.6),
                    "admission_seconds": (40 if i < 20 else 0.4),
                } for i in range(100)],
                "pickup": {run: {"waiting_reviews": 12, "median_seconds": sec}
                           for run, sec in runs.items()},
                "safety": {"complete": True, "unreadable_reviews_admitted": 0,
                           "assigned_reviews_closed_early": 0},
            }
            return capture, runs, {"window": [1, 100], "non_review_runs": 100,
                                   "unknown_lane_runs": 0}

        def fast_after():
            runs = {f"run-{i:02}": 1 for i in range(20)}
            capture = {
                "runtime_sha256": "b" * 64, "source": "fixture capture",
                "complete": True,
                "ticks": [{
                    "tick": i + 1, "waiting_reviews": 12,
                    "source_review_seconds": 0.6, "admission_seconds": 0.4,
                } for i in range(20)],
                "pickup": {run: {"waiting_reviews": 12, "median_seconds": 1}
                           for run in runs},
                "safety": {"complete": True, "unreadable_reviews_admitted": 0,
                           "assigned_reviews_closed_early": 0},
            }
            return capture, runs, {"window": [101, 200], "non_review_runs": 20,
                                   "unknown_lane_runs": 0}

        result = review.compare(biased_baseline(), fast_after())
        # 80 of 100 baseline observations are already 1 second; the per-depth
        # median is 1 on both sides, so no improvement can be claimed.
        self.assertNotEqual(result["verdict"], "pass")
        before = result["timings_by_queue_depth"][12]["before"]
        self.assertEqual(before["median_pickup_seconds"], 1)
        self.assertEqual(before["median_review_and_admission_seconds"], 1)
        self.assertEqual(before["median_matched_mailbox_seconds"], 1)

    def test_unequal_tick_cohorts_use_per_depth_median(self):
        baseline, candidate = arm(1, 1), arm(101, 0.1)
        # Keep runs equal-counted and legitimately faster after, but give the
        # baseline 100 ticks where only the first 20 are slow. First-20 tick
        # truncation would hide the 80 fast baseline ticks and claim a pass.
        baseline[0]["ticks"] = [{
            "tick": i + 1, "waiting_reviews": 12,
            "source_review_seconds": (6 if i < 20 else 0.06),
            "admission_seconds": (4 if i < 20 else 0.04),
        } for i in range(100)]
        candidate[0]["ticks"] = [{
            "tick": i + 1, "waiting_reviews": 12,
            "source_review_seconds": 0.6, "admission_seconds": 0.4,
        } for i in range(20)]
        result = review.compare(baseline, candidate)
        self.assertNotEqual(result["verdict"], "pass")
        self.assertEqual(
            result["timings_by_queue_depth"][12]["before"]["median_review_and_admission_seconds"], 0.1)

    def test_depth_mix_shift_cannot_pass_with_unchanged_per_depth_timings(self):
        # The depth-mix failure that sank the earlier comparison: baseline 80
        # slow depth-0 and 20 fast depth-1 observations shrink to 20 slow and
        # grow to 80 fast in the after window, while per-depth timings on all
        # three measures are unchanged. Pooled medians fall from 10s to 1s
        # purely from the mix shift; the stratified verdict must fail.
        def arm(start, slow, fast):
            slow_runs = {f"slow-{i:02}": 10 for i in range(slow)}
            fast_runs = {f"fast-{i:02}": 1 for i in range(fast)}
            capture = {
                "runtime_sha256": ("a" if start == 1 else "b") * 64,
                "source": "fixture capture", "complete": True,
                "ticks": ([{"tick": i + 1, "waiting_reviews": 0,
                            "source_review_seconds": 6, "admission_seconds": 4}
                           for i in range(slow)]
                          + [{"tick": slow + i + 1, "waiting_reviews": 1,
                              "source_review_seconds": 0.6, "admission_seconds": 0.4}
                             for i in range(fast)]),
                "pickup": ({run: {"waiting_reviews": 0, "median_seconds": 10}
                            for run in slow_runs}
                           | {run: {"waiting_reviews": 1, "median_seconds": 1}
                              for run in fast_runs}),
                "safety": {"complete": True, "unreadable_reviews_admitted": 0,
                           "assigned_reviews_closed_early": 0},
            }
            return capture, {**slow_runs, **fast_runs}, {"window": [start, start + 99],
                                                    "non_review_runs": slow + fast,
                                                    "unknown_lane_runs": 0}

        result = review.compare(arm(1, 80, 20), arm(101, 20, 80))
        self.assertEqual(result["verdict"], "fail")
        self.assertEqual(result["matched_ticks_by_queue_depth"], {0: 20, 1: 20})
        self.assertEqual(result["matched_runs_by_queue_depth"], {0: 20, 1: 20})
        for depth in (0, 1):
            for fraction in result["after_fraction_of_before_by_queue_depth"][depth].values():
                self.assertEqual(fraction, 1)
        self.assertEqual(result["worst_after_fraction_of_before"], 1)

    def test_rejects_smaller_improvement_and_unsafe_outcome(self):
        self.assertEqual(review.compare(arm(1, 1), arm(101, 0.41))["verdict"], "fail")
        candidate = arm(101, 0.2)
        candidate[0]["safety"]["assigned_reviews_closed_early"] = 1
        self.assertEqual(review.compare(arm(1, 1), candidate)["verdict"], "fail")
        self.assertEqual(review.compare((None, {}, {"window": [1, 100]}), candidate)["verdict"], "fail")

    def test_requires_real_zero_counts_and_distinct_archives(self):
        baseline, candidate = arm(1, 1), arm(101, 0.2)
        candidate[0]["safety"].pop("unreadable_reviews_admitted")
        candidate[0]["runtime_sha256"] = baseline[0]["runtime_sha256"]
        result = review.compare(baseline, candidate)
        self.assertEqual(result["verdict"], "indeterminate")
        self.assertEqual(result["safety"]["unreadable_reviews_admitted"], None)
        self.assertIn("distinct before and after running archives", result["missing"])

    def test_journal_joins_runs_and_skips_late_or_unverified_observations(self):
        def say(seq, prefix, run, actor="watch-keeper", **data):
            return {"sequence": seq, "actor": actor, "op": "say",
                    "data": {"text": prefix + json.dumps({"run": run, **data})}}

        def finish(seq, run):
            return {"sequence": seq, "actor": "watch-keeper", "op": "life",
                    "data": {"kind": "run-finish", "run": run}}

        duration = {"mailbox_seconds": 14, "voluntary_seconds": 2,
                    "measured_requests": 3, "unmeasured_requests": 1}
        rows = [say(1, review.ASSIGNMENT, "work", lane="work"),
                say(2, review.ASSIGNMENT, "review", lane="review"),
                say(3, review.ASSIGNMENT, "late", lane="explore"),
                say(4, review.ASSIGNMENT, "unknown", actor="someone-else", lane="work"),
                say(5, review.WAIT, "work", **duration), finish(6, "work"),
                say(7, review.WAIT, "review", **duration), finish(8, "review"),
                finish(9, "late"), finish(10, "unknown"), say(11, review.WAIT, "late", **duration)]
        runs, report = review.journal_runs([{"events": rows[:6]}, {"events": rows[5:]}], (5, 10))
        self.assertEqual(runs, {"work": 4})
        self.assertEqual(report["finished_runs"], 4)
        self.assertEqual(report["non_review_runs"], 2)
        self.assertEqual(report["unknown_lane_runs"], 1)
        self.assertEqual(report["unmeasured_requests_in_sample"], 1)

    def test_manifest_requires_consecutive_complete_journal_pages(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = root / "manifest.json"
            page = root / "page.json"
            manifest.write_text(json.dumps({"window": "3:10", "pages": [{"after": 0, "file": page.name}]}))
            page.write_text(json.dumps({"kinds": ["life:run-finish", "say"], "events": [], "through": 9}))
            with self.assertRaisesRegex(ValueError, "end inside"):
                review.read_manifest(manifest)
            page.write_text(json.dumps({"kinds": ["life:run-finish", "say"], "events": [], "through": 10}))
            self.assertEqual(review.read_manifest(manifest)[2]["finished_runs"], 0)


class PickupLifetimeComparisonTests(unittest.TestCase):
    def fixture(self, after_scale=0.4):
        from types import SimpleNamespace

        from scripts.mailbox_installed_capture import Capture, Process, ReceiptTiming, ReviewPhases

        items = {}
        before, after = arm(1, 1), arm(101, after_scale)
        commits = [f"{sequence:040x}" for sequence in range(1, 201)]
        evidence = []
        for capture, runs, summary in (before, after):
            first, last = summary["window"]
            for run in tuple(runs):
                key = f"{first}-{run}"
                runs[key] = runs.pop(run)
                capture["pickup"][key] = capture["pickup"].pop(run)
                items[key] = {"started_at": first + 10, "elapsed_seconds": 40,
                              "ended_at": first + 55, "ended_sequence": first + 55}
            archive = capture["runtime_sha256"]
            process = Process(first, first + 5, archive, None)
            phases = (ReviewPhases(1, first + 60, 1, 1, 12),)
            chunk = Capture(process, (), (), None, archive, "executing-archive", True,
                            ReceiptTiming(0, 0, (), (), ()), phases)
            export = {"window": [first, last], "verified_through": last,
                      "verified_head": commits[last - 1], "pickup": capture["pickup"],
                      "pickup_complete": True}
            evidence.append((export, (chunk,)))
        record = SimpleNamespace(_verified_state=lambda: ({"life": {"runs": items}}, commits, commits[-1]))
        return before, after, items, {"record": record, "pickup_evidence": evidence}

    def test_trusted_lifetime_binding_keeps_sixty_percent_improvement(self):
        before, after, _, trusted = self.fixture()
        report = review.compare(before, after, **trusted)
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["worst_after_fraction_of_before"], 0.4)
        self.assertEqual(report["matched_runs_by_queue_depth"], {12: 20})
        self.assertTrue(all(witness["complete"] for witness in report["pickup_runtime"].values()))

    def test_crossing_either_lifetime_blocks_both_timing_verdicts(self):
        for label, key, clock, value, reason in (
                ("before", "1-run-00", "started_at", 5, "run began before coordinator start"),
                ("after", "101-run-00", "ended_at", 162, "run extends beyond last coordinator observation")):
            for after_scale in (0.4, 0.41):
                with self.subTest(label=label, after_scale=after_scale):
                    before, after, items, trusted = self.fixture(after_scale)
                    items[key][clock] = value
                    report = review.compare(before, after, **trusted)
                    self.assertEqual(report["verdict"], "indeterminate")
                    self.assertEqual(report["pickup_runtime"][label]["outside_process"], {key: reason})
                    self.assertIn(f"{label} pickup runs cross the coordinator lifetime ({reason})",
                                  report["missing"])
                    self.assertNotIn("worst_after_fraction_of_before", report)

    def test_exported_witness_reaches_comparison_and_safety_still_fails(self):
        from scripts.review_queue_pickup_runtime import bind_pickup_runtime

        before, after, items, trusted = self.fixture()
        items["101-run-00"]["started_at"] = 105
        bound = bind_pickup_runtime(trusted["record"], after, *trusted["pickup_evidence"][1])
        exported = json.loads(json.dumps(bound[0]))
        report = review.compare(before, (exported, *bound[1:]))
        self.assertEqual(report["verdict"], "indeterminate")
        self.assertIn("after pickup runs cross the coordinator lifetime (run began before coordinator start)",
                      report["missing"])
        for key in ("unreadable_reviews_admitted", "assigned_reviews_closed_early"):
            with self.subTest(safety=key):
                after[0]["safety"][key] = 1
                report = review.compare(before, after, **trusted)
                self.assertEqual(report["verdict"], "fail")
                self.assertEqual(report["safety"][key], 1)
                self.assertTrue(report["pickup_runtime"]["after"]["outside_process"])
                after[0]["safety"][key] = 0


if __name__ == "__main__":
    unittest.main()
