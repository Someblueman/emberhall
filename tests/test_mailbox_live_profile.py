"""Timing reports must retain failures and refuse misleading comparisons."""
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from house.digest import slim_lines
from scripts.mailbox_live_profile import compare, main, measure


FULL_PAGE = {'events': [{'sequence': 11, 'op': 'say', 'actor': 'resident-fixture',
                         'data': {'text': 'do not retain'}}],
             'through': 11, 'latest': 20, 'has_more': True}


class LiveProfileTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.client = Path(self.temporary.name) / '.house-client'
        self.client.write_text('fixed client fixture')

    def report(self, body=FULL_PAGE):
        result = subprocess.CompletedProcess([], 0, json.dumps(body), '')
        with patch('scripts.mailbox_live_profile.subprocess.run', return_value=result) as run, \
                patch('scripts.mailbox_live_profile.time.monotonic', side_effect=[0, 2, 3, 7]):
            report = measure(self.client, 'resident-fixture', 10, 2)
        self.assertEqual(run.call_args.args[0][1:],
                         ['read', '--as', 'resident-fixture', '--after', '10', '--limit', '1'])
        self.assertEqual(run.call_args.kwargs['timeout'], 125)
        text = json.dumps(report)
        for private in ('do not retain', 'resident-fixture', str(self.client)):
            self.assertNotIn(private, text)
        return report

    def test_live_report_retains_only_envelope_and_client_wall_wait(self):
        report = self.report()
        self.assertTrue(report['completed'])
        self.assertEqual(report['median_seconds'], 3)
        self.assertEqual(report['max_seconds'], 4)
        self.assertEqual(report['results'][0]['through'], 11)
        self.assertEqual(report['results'][0]['reply_format'], 'full')

    def test_compact_read_preserves_bounds_and_discards_event_lines(self):
        for page in (FULL_PAGE, {'events': [], 'through': 10, 'latest': 10, 'has_more': False}):
            with self.subTest(through=page['through']):
                report = self.report(slim_lines(page))
                self.assertTrue(report['completed'])
                self.assertEqual(report['results'][0]['through'], page['through'])
                self.assertEqual(report['results'][0]['latest'], page['latest'])
                self.assertEqual(report['results'][0]['reply_format'], 'compact')

    def test_malformed_compact_read_stops_after_one_request(self):
        compact = slim_lines(FULL_PAGE)
        for body in (dict(compact, cursor=None), dict(compact, lines=[]),
                     dict(compact, lines=['12 | say | private line']),
                     dict(compact, cursor=dict(compact['cursor'], event_count=True)),
                     dict(compact, cursor=dict(compact['cursor'], has_more=False))):
            with self.subTest(body=body):
                result = subprocess.CompletedProcess([], 0, json.dumps(body), '')
                with patch('scripts.mailbox_live_profile.subprocess.run', return_value=result) as run:
                    report = measure(self.client, 'resident-fixture', 10, 3)
                run.assert_called_once()
                self.assertFalse(report['completed'])
                self.assertEqual(report['results'][0]['status'], 'invalid_response')
                self.assertNotIn('private line', json.dumps(report))

    def test_comparison_keeps_legacy_full_baselines_and_refuses_mixed_formats(self):
        full = self.report()
        legacy = copy.deepcopy(full)
        for row in legacy['results']:
            del row['reply_format']
        self.assertEqual(compare(full, legacy)['observed_median_ratio'], 1)

        compact = self.report(slim_lines(FULL_PAGE))
        self.assertEqual(compare(compact, compact)['observed_median_ratio'], 1)
        with self.assertRaisesRegex(ValueError, 'identical reply formats'):
            compare(compact, legacy)

        compact['results'][0]['reply_format'] = 'full'
        with self.assertRaisesRegex(ValueError, 'one reply format per report'):
            compare(compact, compact)

    def test_timeout_stops_without_repeating_queued_work(self):
        cases = [subprocess.TimeoutExpired(['client'], 125),
                 subprocess.CompletedProcess([], 1, '', 'coordinator reply timed out; private id')]
        for result in cases:
            with self.subTest(result=type(result).__name__):
                kwargs = {'side_effect': result} if isinstance(result, Exception) else {'return_value': result}
                with patch('scripts.mailbox_live_profile.subprocess.run', **kwargs) as run:
                    report = measure(self.client, 'resident-fixture', 10, 3)
                self.assertEqual(run.call_count, 1)
                self.assertEqual(report['timeouts'], 1)
                self.assertFalse(report['completed'])
                self.assertNotIn('private id', json.dumps(report))

    def test_invalid_envelope_and_client_errors_are_not_success(self):
        for code, stdout in ((0, '{}'), (0, '[]'), (0, 'not json'), (1, '')):
            with patch('scripts.mailbox_live_profile.subprocess.run',
                       return_value=subprocess.CompletedProcess([], code, stdout, 'private error')):
                report = measure(self.client, 'resident-fixture', 10, 3)
            self.assertFalse(report['completed'])
            self.assertIsNone(report['median_seconds'])
            self.assertEqual(len(report['results']), 1)

    def test_baseline_refuses_synthetic_partial_unlike_and_nonfinite_data(self):
        report = self.report()
        for key, value in [('kind', 'synthetic'), ('completed', False),
                           ('protocol', dict(report['protocol'], after=9))]:
            other = dict(report, **{key: value})
            with self.assertRaises(ValueError):
                compare(report, other)
        for value in (0, -1, float('nan'), float('inf')):
            other = copy.deepcopy(report)
            other['results'][0]['elapsed_seconds'] = value
            with self.assertRaises(ValueError):
                compare(report, other)

    def test_ratio_recomputes_samples_and_never_awards_acceptance(self):
        report = self.report()
        other = copy.deepcopy(report)
        for row in other['results']:
            row['elapsed_seconds'] *= 6
        other['median_seconds'] = 9999
        result = compare(report, other)
        self.assertEqual(result['observed_median_ratio'], 6)
        self.assertFalse(result['acceptance'])

    def test_existing_output_is_preserved_before_any_request(self):
        output = Path(self.temporary.name) / 'prior.json'
        output.write_text('prior evidence')
        with patch('sys.argv', ['profile', '--as', 'resident-fixture', '--after', '10',
                                '--output', str(output)]), \
                patch('scripts.mailbox_live_profile.measure') as run, \
                patch('sys.stderr'):
            with self.assertRaises(SystemExit) as raised:
                main()
        self.assertEqual(raised.exception.code, 2)
        run.assert_not_called()
        self.assertEqual(output.read_text(), 'prior evidence')

    def test_refused_comparison_preserves_new_report_and_returns_failure(self):
        output = Path(self.temporary.name) / 'new.json'
        baseline = Path(self.temporary.name) / 'baseline.json'
        baseline.write_text(json.dumps({'kind': 'synthetic'}))
        with patch('sys.argv', ['profile', '--as', 'resident-fixture', '--after', '10',
                                '--output', str(output), '--baseline', str(baseline)]), \
                patch('scripts.mailbox_live_profile.measure', return_value=self.report()), \
                patch('builtins.print'):
            self.assertEqual(main(), 2)
        saved = json.loads(output.read_text())
        self.assertTrue(saved['completed'])
        self.assertIn('refused', saved['comparison'])

    def malformed_baselines(self, report):
        yield from (None, [], [report], True, 1, 1.5, 'private baseline text')
        for key, values in {
            'protocol': (None, [], 'private protocol', {}, {'samples': 2}),
            'results': (None, 1, 'private rows', {}, [], [None, None],
                        [[], []], [1, 2], ['private row', {}], [{}, {}]),
            'completed': (1, 'yes', [], None),
            'version': (True, '1', None),
        }.items():
            for value in values:
                yield dict(report, **{key: value})
        for key, values in {
            'command': (None, [], 'say'),
            'actor_sha256': (None, [], 'private identity', 'g' * 64),
            'after': (None, True, -1, [], '10'),
            'limit': (None, True, 2),
            'samples': (None, True, 0, 11, [], '2', 2.0),
            'sequential': (None, 1, 'true'),
            'process_timeout_seconds': (None, True, 125.0, []),
        }.items():
            for value in values:
                yield dict(report, protocol=dict(report['protocol'], **{key: value}))
            protocol = dict(report['protocol'])
            del protocol[key]
            yield dict(report, protocol=protocol)
        for key in ('protocol', 'results'):
            other = dict(report)
            del other[key]
            yield other
        for value in (None, True, [], {}, 'private duration', 0, -1,
                      float('nan'), float('inf'), -float('inf'), 126):
            other = copy.deepcopy(report)
            other['results'][0]['elapsed_seconds'] = value
            yield other

    def test_malformed_baselines_preserve_measurement_at_entry_point(self):
        report = self.report()
        baseline = Path(self.temporary.name) / 'baseline.json'
        for index, other in enumerate(self.malformed_baselines(report)):
            with self.subTest(case=index):
                output = Path(self.temporary.name) / f'new-{index}.json'
                baseline.write_text(json.dumps(other))
                with patch('sys.argv', ['profile', '--as', 'resident-fixture', '--after', '10',
                                       '--output', str(output), '--baseline', str(baseline)]), \
                        patch('scripts.mailbox_live_profile.measure', return_value=copy.deepcopy(report)) as run, \
                        patch('builtins.print'):
                    self.assertEqual(main(), 2)
                run.assert_called_once()
                saved = json.loads(output.read_text())
                comparison = saved.pop('comparison')
                self.assertEqual(saved, report)
                self.assertFalse(comparison['acceptance'])
                self.assertTrue(comparison['refused'])
                self.assertNotIn('private', json.dumps(comparison))
                self.assertNotIn('observed_median_ratio', comparison)

    def test_compare_rejects_malformed_current_reports_too(self):
        report = self.report()
        for index, other in enumerate(self.malformed_baselines(report)):
            with self.subTest(case=index), self.assertRaises(ValueError):
                compare(other, report)

    def test_invalid_json_refused_before_measurement(self):
        baseline = Path(self.temporary.name) / 'baseline.json'
        output = Path(self.temporary.name) / 'new.json'
        baseline.write_text('{invalid json')
        with patch('sys.argv', ['profile', '--as', 'resident-fixture', '--after', '10',
                                '--output', str(output), '--baseline', str(baseline)]), \
                patch('scripts.mailbox_live_profile.measure') as run, patch('sys.stderr'):
            with self.assertRaises(SystemExit) as raised:
                main()
        self.assertEqual(raised.exception.code, 2)
        run.assert_not_called()
        self.assertFalse(output.exists())

    def test_entry_point_distinguishes_absent_and_valid_baseline(self):
        report = self.report()
        baseline = Path(self.temporary.name) / 'baseline.json'
        baseline.write_text(json.dumps(report))
        for supplied in (False, True):
            output = Path(self.temporary.name) / f'complete-{supplied}.json'
            argv = ['profile', '--as', 'resident-fixture', '--after', '10', '--output', str(output)]
            if supplied:
                argv.extend(['--baseline', str(baseline)])
            with patch('sys.argv', argv), \
                    patch('scripts.mailbox_live_profile.measure', return_value=copy.deepcopy(report)), \
                    patch('builtins.print'):
                self.assertEqual(main(), 0)
            saved = json.loads(output.read_text())
            if supplied:
                self.assertEqual(saved['comparison']['observed_median_ratio'], 1)
                self.assertFalse(saved['comparison']['acceptance'])
            else:
                self.assertNotIn('comparison', saved)


if __name__ == '__main__':
    unittest.main()
