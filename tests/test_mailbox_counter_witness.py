"""Refusal controls for the offline installed-counter witness."""
import copy
import importlib.util
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location('counter_witness',
    Path(__file__).resolve().parents[1] / 'scripts/mailbox_counter_witness.py')
witness = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(witness)


def fixture():
    counts = dict(read_calls=1, ref_checks=4, replay_apply_attempts=0, append_apply_attempts=0)
    root = dict(id=0, parent=None, phase='tick', start=0., end=4., elapsed=4.,
                wall_start=100., wall_end=104., failed=False, record_work=counts.copy())
    child = dict(id=1, parent=0, phase='mailbox.service', run='a'*32,
                 start=1., end=3., elapsed=2., wall_start=101., wall_end=103.,
                 failed=False, record_work=counts.copy())
    receipt = dict(request_key='b'*64, command='read', after=7, limit=1,
                   ok=True, events=0, through=7, latest=7, has_more=False,
                   queued_at=100.5, first_seen=101.1, response_ready_at=102.9, wall_seconds=3.)
    batch = dict(format='house-coordinator-phase-v1', pid=12, tick=3,
                 wall_start=100., wall_end=104., monotonic_start=900., elapsed=4.,
                 dropped=0, trace_faulted=False, spans=[root, child])
    return dict(version=1, run='a'*32, after=7, receipts=[receipt], batches=[batch])


class CounterWitnessTests(unittest.TestCase):
    def test_zero_and_nonzero_are_observed_without_summing_parent(self):
        x = fixture()
        r = witness.analyze(x)
        self.assertTrue(r['unchanged_coordinator_zero_apply'])
        self.assertEqual(r['requests'][0]['record_work']['ref_checks'], 4)
        self.assertFalse(r['milestone_acceptance'])
        for s in x['batches'][0]['spans']:
            s['record_work']['replay_apply_attempts'] = 2
        self.assertFalse(witness.analyze(x)['unchanged_coordinator_zero_apply'])

    def test_refuses_incomplete_and_faulted_evidence(self):
        for field, value in [('dropped', 1), ('trace_faulted', True), ('elapsed', float('nan'))]:
            with self.subTest(field=field):
                x = fixture(); x['batches'][0][field] = value
                with self.assertRaises(ValueError): witness.analyze(x)
        for value in (None, {}, dict(read_calls=1, ref_checks=True,
                                      replay_apply_attempts=0, append_apply_attempts=0)):
            x = fixture(); x['batches'][0]['spans'][1]['record_work'] = value
            with self.assertRaises(ValueError): witness.analyze(x)

    def test_refuses_failed_missing_and_discontinuous_spans(self):
        for field, value in [('failed', True), ('wall_end', 103.1), ('parent', 1),
                             ('id', 2), ('end', 5.), ('elapsed', float('inf'))]:
            with self.subTest(field=field):
                x = fixture(); x['batches'][0]['spans'][1][field] = value
                with self.assertRaises(ValueError): witness.analyze(x)
        x = fixture(); del x['batches'][0]['spans'][1]['wall_end']
        with self.assertRaises(ValueError): witness.analyze(x)

    def test_refuses_unsuccessful_changed_or_mismatched_receipts(self):
        for field, value in [('ok', False), ('events', 1), ('latest', 8), ('after', 8),
                             ('has_more', True), ('command', 'say'), ('limit', 2),
                             ('first_seen', 99.), ('response_ready_at', 104.),
                             ('wall_seconds', .1), ('request_key', 'private input')]:
            with self.subTest(field=field):
                x = fixture(); x['receipts'][0][field] = value
                with self.assertRaises(ValueError): witness.analyze(x)

    def test_refuses_missing_duplicate_or_unaccounted_requests(self):
        x = fixture(); x['receipts'].append(copy.deepcopy(x['receipts'][0]))
        with self.assertRaises(ValueError): witness.analyze(x)
        x['receipts'][1]['request_key'] = 'c'*64
        with self.assertRaises(ValueError): witness.analyze(x)
        x = fixture(); x['batches'][0]['spans'][1]['record_work']['read_calls'] = 2
        x['batches'][0]['spans'][0]['record_work']['read_calls'] = 2
        with self.assertRaises(ValueError): witness.analyze(x)
        x = fixture(); other = copy.deepcopy(x['batches'][0]['spans'][1]); other['id'] = 2
        x['batches'][0]['spans'].append(other)
        with self.assertRaises(ValueError): witness.analyze(x)
        x = fixture(); x['batches'][0]['spans'][1]['run'] = 'c'*32
        with self.assertRaises(ValueError): witness.analyze(x)

    def test_refuses_ambiguous_batch_identity(self):
        x = fixture(); x['batches'].append(copy.deepcopy(x['batches'][0]))
        with self.assertRaises(ValueError): witness.analyze(x)
        x['batches'][1]['tick'] += 1
        with self.assertRaises(ValueError): witness.analyze(x)
        x['batches'][1]['pid'] += 1
        with self.assertRaises(ValueError): witness.analyze(x)

    def test_refuses_missing_authority_check(self):
        x = fixture(); x['batches'][0]['spans'][1]['record_work']['ref_checks'] = 0
        with self.assertRaises(ValueError): witness.analyze(x)

    def test_requires_every_observed_read_receipt(self):
        x = fixture(); spans = x['batches'][0]['spans']
        spans[0]['record_work'].update(read_calls=2, ref_checks=8)
        extra = copy.deepcopy(spans[1])
        extra.update(id=2, start=3., end=4., elapsed=1., wall_start=103., wall_end=104.)
        spans.append(extra)
        with self.assertRaisesRegex(ValueError, 'unaccounted service reads'):
            witness.analyze(x)
        receipt = copy.deepcopy(x['receipts'][0])
        receipt.update(request_key='c'*64, queued_at=103., first_seen=103.1,
                       response_ready_at=103.9, wall_seconds=1.)
        x['receipts'].append(receipt)
        result = witness.analyze(x)
        self.assertEqual(len(result['requests']), 2)
        self.assertEqual([r['record_work']['read_calls'] for r in result['requests']], [1, 1])

    def test_refuses_clock_jump_between_disjoint_ticks(self):
        x = fixture(); second = copy.deepcopy(x['batches'][0])
        second.update(tick=4, wall_start=110., wall_end=114., monotonic_start=905.)
        for s in second['spans']:
            s['wall_start'] += 10; s['wall_end'] += 10
        x['batches'].append(second)
        with self.assertRaisesRegex(ValueError, 'clock discontinuity between ticks'):
            witness.analyze(x)


if __name__ == '__main__':
    unittest.main()
