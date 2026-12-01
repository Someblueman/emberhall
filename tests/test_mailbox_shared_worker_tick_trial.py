import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import mailbox_shared_worker_tick_trial as shared


class SharedWorkerTickTrialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        process = subprocess.run(
            [sys.executable, str(SCRIPTS / 'mailbox_shared_worker_tick_trial.py'), '--events', '3'],
            capture_output=True, text=True, timeout=90,
        )
        if process.returncode:
            raise AssertionError(process.stderr)
        cls.report = json.loads(process.stdout)
        cls.profile, _, _ = shared.fixture.load_profiles()

    def test_real_worker_and_coordinator_are_counted_once_each(self):
        self.assertTrue(self.report['fixture_only'])
        self.assertTrue(self.report['exact_reply_parity'])
        for side, capture in self.report['sides'].items():
            with self.subTest(side=side):
                tick = capture['tick']
                worker = capture['worker']
                self.assertEqual(tick['attempt'], worker['attempt'])
                self.assertEqual(worker['witness_observed'], 1)
                combined = self.report['combined_counts'][side]
                self.assertEqual(combined, shared.attribute(tick, worker, self.profile))
                self.assertEqual(combined['replay_apply_attempts'],
                                 tick['counters']['independently_counted_tick_applies']
                                 + worker['all_readers']['independent_apply_calls'])
                self.assertEqual(combined['append_apply_attempts'], 0)
        cold = self.report['sides']['cold']
        warm = self.report['sides']['warm']
        self.assertGreater(cold['tick']['counters']['independently_counted_tick_applies'], 0)
        self.assertEqual(warm['tick']['counters']['independently_counted_tick_applies'], 0)
        self.assertEqual(cold['replies'], warm['replies'])
        self.assertFalse(warm['replies']['authority']['ok'])

    def test_rejects_real_worker_observed_outside_tick(self):
        cold = self.report['sides']['cold']
        warm = self.report['sides']['warm']
        self.assertLess(cold['tick']['window_ns'][1], warm['worker']['window_ns'][0])
        with self.assertRaisesRegex(ValueError, self.report['separate_window_refusal']):
            shared.attribute(cold['tick'], warm['worker'], self.profile)

    def test_rejects_mismatched_identity_and_independent_counts(self):
        warm = self.report['sides']['warm']
        worker = copy.deepcopy(warm['worker'])
        worker['attempt']['requestid'] += '-other'
        with self.assertRaisesRegex(ValueError, 'disagree on the exact attempt'):
            shared.attribute(warm['tick'], worker, self.profile)

        worker = copy.deepcopy(warm['worker'])
        worker['all_readers']['independent_apply_calls'] += 1
        with self.assertRaisesRegex(ValueError, 'worker observation'):
            shared.attribute(warm['tick'], worker, self.profile)

        tick = copy.deepcopy(warm['tick'])
        tick['counters']['independently_counted_tick_applies'] += 1
        with self.assertRaisesRegex(ValueError, 'coordinator observation'):
            shared.attribute(tick, warm['worker'], self.profile)


if __name__ == '__main__':
    unittest.main()
