"""Focused controls for the disposable real-worker cold/warm fixture."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import os
import subprocess
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "worker_fixture", ROOT / "scripts/mailbox_worker_process_fixture.py")
fixture = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fixture)


def coordinator_report(**overrides):
    report = {
        "matched_executable_workload": True, "controls_pass": True,
        "phase_deadline_pass": True, "warm_tick_all_readers_zero_apply": True,
        "median_response_seconds": {"baseline": 2.0, "current": 1.0},
        "baseline_over_current": 2.0,
    }
    report.update(overrides)
    return report


def worker_side(side, **overrides):
    side_data = {
        "seed": {"events_sha256": "x" * 64, "exact_events_sha256": "a" * 64, "event_count": 9},
        "lifetime": {"pid": 4242, "started_at": 1700000000.0, "duration_seconds": 0.5,
                     "exit_code": 0, "job": "j" * 64, "side": side},
        "worker_record_work": {"read_calls": 3, "ref_checks": 6,
                               "replay_apply_attempts": 9, "append_apply_attempts": 0},
        "expected_replay_at_launch": 9, "independent_apply_match": True,
        "witness": {"observed": 1, "unavailable": 0, "all_zero": False},
        "status": "observed", "result_ok": True, "result_sha256": "e" * 64,
        "all_readers": {"pid": 4242, "scope": "all-record-instances-in-process", "work": {
            "read_calls": 3, "ref_checks": 6, "replay_apply_attempts": 9, "append_apply_attempts": 0},
            "instances": 1, "new_instances": 1, "faults": [], "independent_apply_calls": 9,
            "process_complete": True},
    }
    side_data.update(overrides)
    return side_data


def workers(**overrides):
    data = {"labels": {"cold": "cold label", "warm": "warm label"},
            "cold": worker_side("cold"), "warm": worker_side("warm"),
            "impersonation": {s: {"pid": 4242, "refused": True, "exit_code": 0, "result_ok": False,
                              "error": "ValueError: this action belongs to another resident",
                              "journal_unchanged": True, "worker_record_work": None,
                              "all_readers": worker_side(s)['all_readers']} for s in ('cold', 'warm')}}
    data.update(overrides)
    return data


class CombineTests(unittest.TestCase):
    def test_matching_fixture_reports_ratio_and_never_live_acceptance(self):
        report = fixture.combine(coordinator_report(), workers())
        self.assertTrue(report["component_controls_pass"])
        self.assertFalse(report["controls_pass"])
        self.assertEqual(2.0, report["separate_coordinator_fixture_ratio"])
        self.assertIsNone(report["fixture_ratio"])
        self.assertIsNone(report["whole_system_zero_replay"])
        self.assertFalse(report["live_acceptance"])
        self.assertTrue(report["worker_seeds_matched"])

    def test_missing_worker_observation_withholds_ratio(self):
        data = workers(warm=worker_side(
            "warm", status="unavailable: real worker observation missing or invalid",
            worker_record_work=None, independent_apply_match=None))
        report = fixture.combine(coordinator_report(), data)
        self.assertFalse(report["controls_pass"])
        self.assertIsNone(report["fixture_ratio"])

    def test_failed_coordinator_window_withholds_ratio(self):
        report = fixture.combine(coordinator_report(controls_pass=False), workers())
        self.assertFalse(report["controls_pass"])
        self.assertIsNone(report["fixture_ratio"])
        report = fixture.combine(coordinator_report(phase_deadline_pass=False), workers())
        self.assertIsNone(report["fixture_ratio"])

    def test_unmatched_worker_seeds_refuse_comparison(self):
        data = workers(warm=worker_side("warm", seed={"events_sha256": "y" * 64, "event_count": 9}))
        with self.assertRaisesRegex(ValueError, "identical seeded history"):
            fixture.combine(coordinator_report(), data)

    def test_failed_authority_stale_flags_and_nonfinite_ratio_cannot_pass_components(self):
        data = workers(); data['impersonation']['warm']['refused'] = False
        result = fixture.combine(coordinator_report(), data)
        self.assertFalse(result['component_controls_pass'])
        self.assertIsNone(result['separate_coordinator_fixture_ratio'])
        for changed in (
            {"error": "ValueError: trusted action runtime bytes changed"},
            {"journal_unchanged": False},
            {"worker_record_work": {}},
            {"all_readers": None},
            {"exit_code": None},
        ):
            with self.subTest(changed=changed):
                data = workers()
                data['impersonation']['warm'].update(changed)
                result = fixture.combine(coordinator_report(), data)
                self.assertFalse(result['component_controls_pass'])
                self.assertIsNone(result['separate_coordinator_fixture_ratio'])
        data = workers(warm=worker_side("warm", independent_apply_match=False))
        self.assertFalse(fixture.combine(coordinator_report(), data)['component_controls_pass'])
        data = workers(); data['warm']['all_readers']['pid'] = 999
        self.assertFalse(fixture.combine(coordinator_report(), data)['component_controls_pass'])
        data = workers(); data['warm']['worker_record_work']['replay_apply_attempts'] = 999
        self.assertFalse(fixture.combine(coordinator_report(), data)['component_controls_pass'])
        for value in (float('nan'), float('inf'), True, 10**1000):
            result = fixture.combine(coordinator_report(baseline_over_current=value), workers())
            self.assertFalse(result['component_controls_pass'])
            self.assertIsNone(result['separate_coordinator_fixture_ratio'])

    def test_git_redirects_do_not_select_the_decoy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('intended', 'decoy'):
                subprocess.run(['git', 'init', '-q', str(root/name)], check=True,
                               env=fixture.fixture_environment(), capture_output=True)
            with patch.dict(os.environ, {'GIT_DIR': str(root/'decoy/.git')}):
                selected = fixture.git('rev-parse', '--absolute-git-dir', cwd=root/'intended')
            self.assertEqual(Path(selected).resolve(), (root/'intended/.git').resolve())
            def snapshot():
                return {str(p.relative_to(root/'decoy')): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in (root/'decoy').rglob('*') if p.is_file()}
            before = snapshot()
            trial = root/'seed'; trial.mkdir()
            with patch.dict(os.environ, {'GIT_DIR': str(root/'decoy/.git'),
                    'GIT_WORK_TREE': str(root/'decoy'), 'GIT_INDEX_FILE': str(root/'decoy/index-redirect')}):
                result = fixture.seed_worker_journal(trial, 'f'*32, 'fixture-worker-resident', 0)
            self.assertEqual(result['event_count'], 5)
            self.assertEqual(snapshot(), before)

    def test_timeout_kills_and_reaps_the_disposable_worker_group(self):
        child = Mock(pid=123)
        child.communicate.side_effect = [subprocess.TimeoutExpired('fixture', 1), (b'', b'')]
        with patch.object(fixture.os, 'killpg') as kill:
            with self.assertRaises(subprocess.TimeoutExpired): fixture.wait_worker(child, timeout=1)
        kill.assert_called_once_with(123, fixture.signal.SIGKILL)
        self.assertEqual(child.communicate.call_count, 2)

    def test_fresh_path_refuses_existing_target(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "target"
            target.write_text("preserve")
            self.assertFalse(fixture.fresh_path(target))
            self.assertEqual("preserve", target.read_text())


class RealFixtureTests(unittest.TestCase):
    """One real disposable run: archives, coordinator trials, worker subprocesses."""

    def test_full_fixture_run(self):
        with tempfile.TemporaryDirectory(prefix="house-worker-test-") as directory:
            work = Path(directory) / "work"
            report = fixture.run_fixture(work, events=6, pairs=2, rounds=200, rooms=1)
            self.assertTrue(report["component_controls_pass"], json.dumps(report)[:2000])
            self.assertFalse(report["controls_pass"])
            self.assertFalse(report["coupled_window_pass"])
            self.assertFalse(report["live_acceptance"])
            self.assertIsNone(report["whole_system_zero_replay"])
            self.assertIsNone(report["fixture_ratio"])
            self.assertIsNotNone(report["separate_coordinator_fixture_ratio"])
            self.assertIn("not a historical installation", report["fixture_labels"]["cold"])
            self.assertIn("not a historical installation", report["fixture_labels"]["warm"])
            self.assertFalse(report["fixture_archives"]["cold"]["canonical_installation"])
            self.assertFalse(report["fixture_archives"]["warm"]["canonical_installation"])
            for side in ("cold", "warm"):
                worker = report["workers"][side]
                self.assertEqual("observed", worker["status"])
                self.assertGreater(worker["lifetime"]["pid"], 0)
                self.assertGreater(worker["lifetime"]["duration_seconds"], 0)
                self.assertEqual(0, worker["lifetime"]["exit_code"])
                self.assertEqual(worker["expected_replay_at_launch"],
                                 worker["worker_record_work"]["replay_apply_attempts"])
                self.assertTrue(worker["independent_apply_match"])
                self.assertEqual(1, worker["witness"]["observed"])
                self.assertGreater(worker["worker_record_work"]["replay_apply_attempts"], 0)
            self.assertTrue(report["impersonation"]["cold"]["refused"])
            self.assertTrue(report["impersonation"]["warm"]["refused"])
            self.assertTrue(report["coordinator"]["matched_executable_workload"])
            self.assertTrue(report["coordinator"]["phase_deadline_pass"])
            extra_root = Path(directory) / 'extra'; extra_root.mkdir()
            _, _, witness = fixture.load_profiles()
            extra = fixture.run_real_worker(extra_root, 'warm', work/'runtime-warm.pyz',
                'f'*32, 'fixture-worker-resident', 4, witness, extra_reader=True)
            self.assertEqual(extra['all_readers']['instances'], 2)
            self.assertEqual(extra['all_readers']['work']['replay_apply_attempts'], 18)
            self.assertEqual(extra['all_readers']['independent_apply_calls'], 18)
            self.assertEqual(extra['worker_record_work']['replay_apply_attempts'], 9)
            self.assertTrue(extra['independent_apply_match'])


if __name__ == "__main__":
    unittest.main()
