"""Analytic interval controls, not tests that mirror a captured live output."""
import copy
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module

queue = load('queue_occupancy', ROOT/'scripts/mailbox_queue_occupancy.py')
controls = load('counter_controls', ROOT/'tests/test_mailbox_counter_witness.py')


class QueueOccupancyTests(unittest.TestCase):
    def test_nested_work_partitions_once_with_clipped_edges(self):
        r = queue.partition(1., 9., [(0.,10.,0,'tick'), (2.,8.,1,'reap'),
                                      (3.,5.,2,'mailbox.service')])
        self.assertEqual(r['by_phase_seconds'], {'tick':2., 'reap':4., 'mailbox.service':2.})
        self.assertEqual(sum(r['by_phase_seconds'].values()), 8.)
        self.assertEqual([p['phase'] for p in r['pieces']],
                         ['tick','reap','mailbox.service','reap','tick'])

    def test_gaps_are_not_assigned_to_nearby_work(self):
        r = queue.partition(0., 10., [(1.,3.,0,'tick'), (6.,8.,0,'tick')])
        self.assertEqual(r['by_phase_seconds'], {'uncovered':6., 'tick':4.})
        self.assertEqual([p['seconds'] for p in r['pieces']], [1.,2.,3.,2.,2.])

    def test_touching_and_zero_intervals(self):
        r = queue.partition(1.,3.,[(0.,1.,0,'tick'),(1.,2.,0,'help'),(2.,3.,0,'reap')])
        self.assertEqual(r['by_phase_seconds'], {'help':1.,'reap':1.})
        self.assertEqual(queue.partition(2.,2.,[])['pieces'], [])

    def test_ambiguous_or_invalid_intervals_refused(self):
        for intervals in ([(0.,4.,0,'tick'),(1.,3.,0,'help')],
                          [(0.,4.,0,'unknown')], [(4.,0.,0,'tick')],
                          [(0.,float('inf'),0,'tick')]):
            with self.assertRaises(ValueError): queue.partition(0.,4.,intervals)

    def test_retains_counter_witness_refusals(self):
        x = controls.fixture(); x['batches'][0]['trace_faulted'] = True
        with self.assertRaises(ValueError): queue.analyze(x)
        x = controls.fixture(); x['receipts'][0]['ok'] = False
        with self.assertRaises(ValueError): queue.analyze(x)
        x = controls.fixture(); x['batches'][0]['spans'][1]['wall_end'] += .1
        with self.assertRaises(ValueError): queue.analyze(x)

    def test_refuses_crossing_siblings_below_distinct_depths(self):
        x = controls.fixture(); rows = x['batches'][0]['spans']
        # A sibling and the child's child share different depths. Merely choosing
        # the deepest interval would hide the malformed overlap.
        sibling = copy.deepcopy(rows[1]); sibling.update(id=2, start=2., end=4.,
            elapsed=2., wall_start=102., wall_end=104., phase='help'); sibling.pop('run')
        rows.append(sibling)
        with self.assertRaisesRegex(ValueError, 'overlapping sibling'):
            queue.analyze(x)

    def test_integration_and_unknown_phase_refusal(self):
        x = controls.fixture(); result = queue.analyze(x)
        self.assertEqual(result['matched_counter_requests'], 1)
        self.assertAlmostEqual(result['requests'][0]['seconds'], .6)
        self.assertAlmostEqual(result['requests'][0]['by_phase_seconds']['tick'], .5)
        self.assertAlmostEqual(result['requests'][0]['by_phase_seconds']['mailbox.service'], .1)
        x['batches'][0]['spans'][1]['phase'] = 'unknown'
        with self.assertRaises(ValueError): queue.analyze(x)

    def test_real_join_reports_missing_retention_as_uncovered(self):
        x = controls.fixture()
        x['receipts'][0].update(queued_at=99.5, wall_seconds=5.)
        result = queue.analyze(x)['requests'][0]
        self.assertEqual(result['by_phase_seconds']['uncovered'], .5)
        self.assertAlmostEqual(sum(result['by_phase_seconds'].values()), 1.6)


if __name__ == '__main__': unittest.main()
