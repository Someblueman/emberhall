"""Controls distinguish containing-span bounds from exclusive reply work."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


comparison = load('comparison', 'scripts/mailbox_attributable_comparison.py')
controls = load('controls', 'tests/test_mailbox_counter_witness.py')


def fixture():
    return dict(projection=controls.fixture(), installation=dict(
        runtime_sha256='c'*64, modules={'house/record.py': 'd'*64}, sequence=1))


class AttributableComparisonTests(unittest.TestCase):
    def test_fault_free_exact_control_matches_strict_witness(self):
        x = fixture()
        old = controls.witness.analyze(x['projection'])
        result = comparison.analyze(x)
        self.assertEqual(result['containing_spans_zero_apply'], old['unchanged_coordinator_zero_apply'])
        self.assertEqual(result['service_spans'][0]['record_work'], old['requests'][0]['record_work'])
        self.assertEqual(result['requests'][0]['counter_status'], 'exclusive')
        self.assertTrue(result['full_window_available'])
        self.assertFalse(result['milestone_acceptance'])
        self.assertEqual(result['ticks'][0]['record_work']['read_calls'], 1)
        self.assertEqual(result['targets'], dict(wall_speedup=5, queue_wait_reduction=2))

    def test_eight_reads_remain_shared_and_are_never_divided(self):
        x = fixture()
        for s in x['projection']['batches'][0]['spans']:
            s['record_work'].update(read_calls=8, ref_checks=21)
        result = comparison.analyze(x)
        self.assertEqual(result['requests'][0]['counter_status'], 'shared')
        self.assertEqual(result['service_spans'][0]['record_work']['read_calls'], 8)
        self.assertTrue(result['containing_spans_zero_apply'])
        with self.assertRaises(ValueError):
            controls.witness.analyze(x['projection'])

    def test_two_replies_share_one_group_without_double_counting(self):
        x = fixture()
        r = copy.deepcopy(x['projection']['receipts'][0]); r['request_key'] = 'e'*64
        x['projection']['receipts'].append(r)
        for s in x['projection']['batches'][0]['spans']:
            s['record_work'].update(read_calls=2)
        result = comparison.analyze(x)
        self.assertEqual(len(result['service_spans']), 1)
        self.assertEqual(len(result['service_spans'][0]['request_keys']), 2)
        self.assertEqual(result['service_spans'][0]['record_work']['read_calls'], 2)
        self.assertTrue(all(r['counter_status'] == 'shared' for r in result['requests']))

    def test_failed_ancestor_makes_counts_unavailable_not_zero(self):
        for index in (0, 1):
            with self.subTest(index=index):
                x = fixture(); x['projection']['batches'][0]['spans'][index]['failed'] = True
                result = comparison.analyze(x)
                self.assertIsNone(result['service_spans'][0]['zero_apply_bound'])
                self.assertFalse(result['containing_spans_zero_apply'])
                self.assertFalse(result['full_window_available'])
                self.assertEqual(result['requests'][0]['counter_status'], 'unavailable')
                self.assertFalse(result['requests'][0]['service_occupancy']['coverage_complete'])
                self.assertGreater(result['requests'][0]['service_occupancy']['by_phase_seconds']['failed'], 0)

    def test_unrelated_failure_preserved_without_tainting_other_service(self):
        x = fixture(); b = x['projection']['batches'][0]
        other = copy.deepcopy(b['spans'][1])
        other.update(id=2, phase='source_delivery', start=3., end=4., elapsed=1.,
                     wall_start=103., wall_end=104., failed=True)
        other['record_work'] = dict.fromkeys(comparison.counter.COUNTERS, 0)
        b['spans'].append(other)
        result = comparison.analyze(x)
        self.assertTrue(result['containing_spans_zero_apply'])
        self.assertEqual(result['failed_spans'][0]['phase'], 'source_delivery')
        self.assertFalse(result['full_window_available'])

    def test_uncovered_queue_is_unknown(self):
        x = fixture(); r = x['projection']['receipts'][0]
        r.update(queued_at=99., wall_seconds=5.)
        result = comparison.analyze(x)
        occupancy = result['requests'][0]['queue_occupancy']
        self.assertEqual(occupancy['by_phase_seconds']['uncovered'], 1.)
        self.assertFalse(occupancy['coverage_complete'])
        self.assertFalse(result['full_window_available'])

    def test_nonzero_counts_are_retained(self):
        x = fixture()
        for s in x['projection']['batches'][0]['spans']:
            s['record_work'].update(replay_apply_attempts=9, append_apply_attempts=2)
        result = comparison.analyze(x)
        self.assertFalse(result['containing_spans_zero_apply'])
        self.assertEqual(result['service_spans'][0]['record_work']['replay_apply_attempts'], 9)

    def test_missing_service_is_unavailable(self):
        x = fixture(); x['projection']['batches'][0]['spans'][1]['run'] = 'e'*32
        result = comparison.analyze(x)
        self.assertEqual(result['requests'][0]['counter_status'], 'unavailable')
        self.assertFalse(result['containing_spans_zero_apply'])
        self.assertFalse(result['full_window_available'])

    def test_no_reference_check_cannot_claim_zero(self):
        x = fixture(); x['projection']['batches'][0]['spans'][1]['record_work']['ref_checks'] = 0
        result = comparison.analyze(x)
        self.assertEqual(result['requests'][0]['counter_status'], 'unavailable')
        self.assertIsNone(result['service_spans'][0]['zero_apply_bound'])

    def test_refuses_faulted_dropped_or_missing_counters(self):
        for field, value in [('dropped', 1), ('trace_faulted', True), ('elapsed', float('nan'))]:
            x = fixture(); x['projection']['batches'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError): comparison.analyze(x)
        for value in (None, {}, dict(read_calls=True, ref_checks=4,
                                    replay_apply_attempts=0, append_apply_attempts=0)):
            x = fixture(); x['projection']['batches'][0]['spans'][1]['record_work'] = value
            with self.assertRaises(ValueError): comparison.analyze(x)

    def test_refuses_changed_failed_and_duplicate_receipts(self):
        for field, value in [('events', 1), ('has_more', True), ('ok', False),
                             ('through', 8), ('latest', 8), ('limit', True),
                             ('queued_at', float('nan')), ('wall_seconds', .1)]:
            x = fixture(); x['projection']['receipts'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError): comparison.analyze(x)
        x = fixture(); x['projection']['receipts'] *= 2
        with self.assertRaises(ValueError): comparison.analyze(x)

    def test_refuses_overlaps_clock_jumps_and_counter_containment(self):
        for field, value in [('parent', 1), ('wall_end', 109.), ('end', 5.)]:
            x = fixture(); x['projection']['batches'][0]['spans'][1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError): comparison.analyze(x)
        x = fixture(); b = x['projection']['batches'][0]
        b['spans'][1]['record_work']['read_calls'] = 2
        with self.assertRaises(ValueError): comparison.analyze(x)
        x = fixture(); b = x['projection']['batches'][0]
        other = copy.deepcopy(b['spans'][1]); other['id'] = 2; b['spans'].append(other)
        with self.assertRaises(ValueError): comparison.analyze(x)

    def test_tick_gaps_and_skipped_ticks_remain_visible(self):
        x = fixture(); b = copy.deepcopy(x['projection']['batches'][0])
        b.update(tick=5, wall_start=110., wall_end=114., monotonic_start=910.)
        for s in b['spans']:
            s['wall_start'] += 10.; s['wall_end'] += 10.
        x['projection']['batches'].append(b)
        result = comparison.analyze(x)
        self.assertEqual(result['tick_gaps'], [dict(from_tick=3, to_tick=5, seconds=6., consecutive=False)])
        b['pid'] += 1
        with self.assertRaises(ValueError): comparison.analyze(x)

    def test_disjoint_children_cannot_duplicate_parent_counts(self):
        x = fixture(); b = x['projection']['batches'][0]
        other = copy.deepcopy(b['spans'][1])
        other.update(id=2, start=3., end=4., elapsed=1., wall_start=103., wall_end=104.)
        b['spans'].append(other)
        with self.assertRaisesRegex(ValueError, 'child counter totals'):
            comparison.analyze(x)

    def test_observed_room_service_gaps_are_not_a_fairness_bound(self):
        x = fixture(); b = x['projection']['batches'][0]
        other = copy.deepcopy(b['spans'][1])
        other.update(id=2, start=3.5, end=4., elapsed=.5, wall_start=103.5, wall_end=104.)
        b['spans'][0]['record_work'].update(read_calls=2, ref_checks=8)
        b['spans'].append(other)
        r = copy.deepcopy(x['projection']['receipts'][0])
        r.update(request_key='e'*64, queued_at=103.1, first_seen=103.6,
                 response_ready_at=103.9, wall_seconds=1.)
        x['projection']['receipts'].append(r)
        result = comparison.analyze(x)
        self.assertEqual(result['own_room_service_gaps'], [dict(start=103., end=103.5, seconds=.5)])
        self.assertFalse(result['milestone_acceptance'])
        self.assertIn('fairness bound', result['limits'])

    def test_identity_is_required_and_never_implies_authority_acceptance(self):
        for field, value in [('runtime_sha256', 'private'), ('modules', {}), ('sequence', True)]:
            x = fixture(); x['installation'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError): comparison.analyze(x)
        result = comparison.analyze(fixture())
        self.assertIn('independent canonical verification', result['installation']['limits'])

    def test_baseline_is_descriptive_even_for_identical_controls(self):
        current = comparison.analyze(fixture())
        report = comparison.compare(current, current)
        self.assertFalse(report['comparable'])
        self.assertFalse(report['milestone_acceptance'])
        self.assertNotIn('speedup', report)
        other = copy.deepcopy(current); other['run'] = 'e'*32; other['after'] += 1
        report = comparison.compare(current, other)
        self.assertIn('run differs', report['reasons'])
        self.assertIn('after differs', report['reasons'])

    def test_input_is_not_mutated(self):
        x = fixture(); before = copy.deepcopy(x)
        comparison.analyze(x)
        self.assertEqual(x, before)

    def test_cli_preserves_existing_output_and_refuses_private_error_text(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp)/'input.json'; output = Path(temp)/'output.json'
            source.write_text(json.dumps(fixture()))
            argv = [sys.executable, str(ROOT/'scripts/mailbox_attributable_comparison.py'),
                    str(source), '--output', str(output)]
            done = subprocess.run(argv, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            first = output.read_bytes()
            done = subprocess.run(argv, capture_output=True, text=True)
            self.assertEqual(done.returncode, 2)
            self.assertEqual(output.read_bytes(), first)
            source.write_text('{"private text": null}')
            done = subprocess.run(argv, capture_output=True, text=True)
            self.assertEqual(done.returncode, 2)
            self.assertNotIn('private text', done.stderr)
            source.write_bytes(b' ' * (comparison.counter.LIMIT + 1))
            with self.assertRaisesRegex(ValueError, 'input too large'):
                comparison.read(source)


if __name__ == '__main__':
    unittest.main()
