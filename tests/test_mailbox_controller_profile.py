"""Exercise real disposable dispatch, receipt intervals and refusal controls."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from scripts.mailbox_controller_profile import main, profile, runtime_identity, sha, summarize, trial


class ControllerProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = profile(events=2, pairs=2, rounds=50)

    def test_real_pair_outputs_counts_order_and_receipt_clocks(self):
        report = self.report
        self.assertTrue(report['outputs_equal'])
        self.assertTrue(report['warm_read_zero_write_one'])
        self.assertFalse(report['installed_acceptance'])
        self.assertEqual([t['mode'] for t in report['trials']],
                         ['baseline', 'current', 'current', 'baseline'])
        for trial in report['trials']:
            self.assertEqual(len(trial['requests']), 5)
            for row in trial['requests']:
                self.assertLessEqual(row['queued_at'], row['dispatch_started_at'])
                self.assertLessEqual(row['dispatch_started_at'], row['response_ready_at'])
                self.assertLessEqual(row['response_ready_at'], row['observed_at'])
                self.assertEqual(row['apply_event_count'],
                                 (1 if row['command'] == 'say' else 0)
                                 + (5 if trial['mode'] == 'baseline' else 0))
            self.assertEqual(len({j['sha256'] for j in trial['background_jobs']}), 1)
        # No timing thresholds are asserted: machine load may change them.
        self.assertNotIn(tempfile.gettempdir() + '/', json.dumps(report))

    def test_union_does_not_double_count_overlapping_requests(self):
        result = summarize([
            {'queued_at': 1., 'response_ready_at': 4., 'observed_at': 5.},
            {'queued_at': 2., 'response_ready_at': 6., 'observed_at': 7.},
            {'queued_at': 8., 'response_ready_at': 9., 'observed_at': 10.},
        ])
        self.assertEqual(result['mailbox_seconds'], 6.)
        self.assertEqual(result['median_response_seconds'], 3.)
        self.assertEqual(result['median_observed_wall_seconds'], 4.)
        with self.assertRaises(ValueError):
            summarize([{'queued_at': 2., 'response_ready_at': 1., 'observed_at': 3.}])

    def test_output_mismatch_is_retained_and_cannot_pass_thresholds(self):
        def unequal(template, destination, mode, rounds):
            result = copy.deepcopy(self.report['trials'][0])
            result['mode'] = mode
            result['requests'][0]['output_sha256'] = mode
            return result
        with patch('scripts.mailbox_controller_profile.trial', side_effect=unequal):
            result = profile(events=0, pairs=2, rounds=0)
        self.assertFalse(result['outputs_equal'])
        self.assertEqual(len(result['trials']), 4)
        self.assertFalse(result['controlled_thresholds']['controls_pass'])
        self.assertFalse(result['controlled_thresholds']['fivefold_response'])
        self.assertFalse(result['controlled_thresholds']['halved_mailbox_seconds'])

    def test_runtime_archive_is_read_without_execution_and_exact_paths_matter(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / 'runtime.pyz'
            body = b'raise RuntimeError("never execute")\n'
            with zipfile.ZipFile(archive, 'w') as bundle:
                bundle.writestr('house/sample.py', body)
            result = runtime_identity(archive, {'house/sample.py': sha(body)})
            self.assertTrue(result['matches_source'])
            self.assertEqual(result['module_count'], 1)
            self.assertFalse(runtime_identity(archive, {})['matches_source'])
            self.assertFalse(runtime_identity(None, {})['provided'])

    def test_invalid_experiment_bounds_refuse_before_fixture_creation(self):
        for args in ({'events': True}, {'events': -1}, {'events': 5001},
                     {'pairs': 1}, {'pairs': 11}, {'rounds': -1}, {'rounds': True}):
            with self.subTest(args=args), patch('tempfile.TemporaryDirectory') as temporary:
                with self.assertRaises(ValueError):
                    profile(**args)
                temporary.assert_not_called()

    def test_cli_preserves_mismatch_report_and_refuses_existing_output(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'report.json'
            report = copy.deepcopy(self.report)
            report['outputs_equal'] = False
            with patch('sys.argv', ['profile', '--output', str(output)]), \
                    patch('scripts.mailbox_controller_profile.profile', return_value=report), \
                    patch('builtins.print'):
                self.assertEqual(main(), 1)
            self.assertFalse(json.loads(output.read_bytes())['outputs_equal'])
            original = output.read_bytes()
            with patch('sys.argv', ['profile', '--output', str(output)]), \
                    patch('scripts.mailbox_controller_profile.profile') as measure, \
                    patch('sys.stderr'):
                with self.assertRaises(SystemExit) as error:
                    main()
                self.assertEqual(error.exception.code, 2)
                measure.assert_not_called()
            self.assertEqual(output.read_bytes(), original)

    def test_failed_controlled_request_surfaces_mode_command_and_error(self):
        failed = {'id': 'req', 'sha256': '0' * 64, 'ok': False,
                  'error': 'OSError: synthetic load fault'}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            template = root / 'template'
            template.mkdir()
            with patch('scripts.mailbox_controller_profile.Record'), \
                    patch('scripts.mailbox_controller_profile.mailbox.snapshot'), \
                    patch('scripts.mailbox_controller_profile.mailbox.process',
                          return_value=failed):
                with self.assertRaisesRegex(
                    ValueError, r"baseline #0 read.*OSError: synthetic load fault"
                ):
                    trial(template, root / 'dest', 'baseline', 0)
