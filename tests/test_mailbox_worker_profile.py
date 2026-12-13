"""Fixture verifies production authority refusals and exclusive timing arithmetic."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('worker_profile',
    Path(__file__).resolve().parents[1]/'scripts/mailbox_worker_profile.py')
profile = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(profile)


class WorkerProfileTests(unittest.TestCase):
    def test_nested_meter_does_not_double_count(self):
        m = profile.Meter()
        child = m.wrap('child', lambda: 42)
        parent = m.wrap('parent', child)
        with patch.object(profile.time, 'perf_counter', side_effect=[0.,1.,4.,6.]):
            self.assertEqual(parent(),42)
        self.assertEqual(m.seconds, {'child':3.,'parent':3.})
        self.assertEqual(m.calls, {'child':1,'parent':1})
        self.assertEqual(m.stack, [])

    def test_meter_preserves_exception_and_closes_stack(self):
        m = profile.Meter(); error = RuntimeError('fixture')
        def failed(): raise error
        with self.assertRaises(RuntimeError) as caught:
            m.wrap('failed',failed)()
        self.assertIs(caught.exception,error)
        self.assertEqual(m.stack,[])
        self.assertEqual(m.calls,{'failed':1})

    def test_unchanged_queued_jobs_share_one_verified_read_per_journal_head(self):
        # Before 13 December each queued job cost two full state reads per poll (four here).
        # Polls now reuse one verified snapshot until the journal head moves.
        result = profile.profile(events=3,queued=2,samples=2)
        self.assertFalse(result['milestone_acceptance'])
        self.assertEqual(result['terminal_errors'],[])
        first, later = result['rows']
        for row, reads in ((first, 1), (later, 0)):
            self.assertEqual(row['launch_attempts'],2)
            self.assertEqual(row['calls'].get('record_read_state',row['calls'].get('record_read', 0)),reads)
            self.assertEqual(row['record_work']['read_calls'],reads)
            self.assertEqual(row['record_work']['replay_apply_attempts'],0)
            self.assertEqual(row['record_work']['append_apply_attempts'],0)
            self.assertTrue(all(t>=0 for t in row['exclusive_seconds'].values()))

    def test_stopped_resident_still_refused_before_launch(self):
        result = profile.profile(events=0,queued=1,samples=1,control='stopped')
        self.assertEqual(result['rows'][0]['launch_attempts'],0)
        self.assertEqual(result['terminal_errors'],['requesting resident has stopped'])

    def test_changed_runtime_still_refused_before_launch(self):
        result = profile.profile(events=0,queued=1,samples=1,control='runtime-changed')
        self.assertEqual(result['rows'][0]['launch_attempts'],0)
        self.assertEqual(result['terminal_errors'],['trusted action runtime bytes changed before launch'])

    def test_refuses_unbounded_fixture_settings(self):
        for kwargs in ({'events':5001},{'queued':0},{'samples':11},{'control':'live'}, {'events':True}):
            with self.assertRaises(ValueError): profile.profile(**kwargs)

    def test_full_read_control_preserves_authority_counts_and_launch_decisions(self):
        projected = profile.profile(events=2,queued=1,samples=1)
        full = profile.profile(events=2,queued=1,samples=1,full_read_control=True)
        self.assertEqual(projected['rows'][0]['record_work'],full['rows'][0]['record_work'])
        self.assertEqual(projected['rows'][0]['launch_attempts'],full['rows'][0]['launch_attempts'])
        self.assertEqual(projected['terminal_errors'],full['terminal_errors'])


if __name__ == '__main__': unittest.main()
