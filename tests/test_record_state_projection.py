"""State-only reads retain replay authority and isolation while omitting event copies."""
import copy
from unittest.mock import patch

from house import record as record_module
from house.record import ANCHOR, REF, Record
from tests.support import HouseCase


class StateProjectionTests(HouseCase):
    def test_state_parity_and_mutation_isolation_across_both_read_modes(self):
        expected = Record(self.repo).read()[0]
        state = self.record.read_state()
        self.assertEqual(state, expected)
        state['residents']['alice']['name'] = 'Changed'
        state['residents'].clear()
        self.assertEqual(self.record.read_state(), expected)
        full = self.record.read()
        full[0]['residents'].clear();full[1].clear()
        self.assertEqual(self.record.read_state(), expected)
        self.assertEqual(Record(self.repo).read()[0], expected)

    def test_does_not_copy_event_list_but_full_read_still_does(self):
        self.record.read()
        saved_events = self.record._replay['events']
        real = copy.deepcopy
        copied = []
        def observed(value, *args, **kwargs):
            copied.append(value)
            return real(value, *args, **kwargs)
        with patch('house.record.copy.deepcopy', side_effect=observed):
            self.record.read_state()
        self.assertFalse(any(value is saved_events for value in copied))
        self.assertTrue(any(value is self.record._replay['state'] for value in copied))
        copied.clear()
        with patch('house.record.copy.deepcopy', side_effect=observed):
            self.record.read()
        self.assertTrue(any(value is saved_events for value in copied))

    def test_fresh_external_events_and_zero_replay_on_unchanged_read(self):
        self.record.read_state()
        Record(self.repo).append('say','alice',{'text':'External fixture event'})
        expected = Record(self.repo).read()[0]
        real = record_module.apply_event
        with patch('house.record.apply_event', wraps=real) as apply:
            self.assertEqual(self.record.read_state(), expected)
            self.assertEqual(apply.call_count,1)
        with patch('house.record.apply_event', wraps=real) as apply:
            self.record.read_state()
            self.assertEqual(apply.call_count,0)

    def test_changed_anchor_refused_even_when_history_head_is_unchanged(self):
        self.record.read_state(); head = self.record.ref(REF)
        self.record.git('update-ref',ANCHOR,head)
        with self.assertRaisesRegex(ValueError,'foundation anchor mismatch'):
            self.record.read_state()

    def test_rewind_revalidates_and_matches_fresh_full_read(self):
        before = self.record.read()
        self.record.append('say','alice',{'text':'Later fixture event'})
        self.record.read_state()
        self.record.git('update-ref',REF,before[2])
        self.assertEqual(self.record.read_state(), before[0])
        self.assertEqual(self.record.read_state(),Record(self.repo).read()[0])

    def test_invalid_external_commit_refused_and_replay_cleared(self):
        self.record.read_state()
        self.record.append('say','alice',{'text':'New fixture event'})
        with patch('house.record.apply_event',side_effect=ValueError('invalid fixture event')):
            with self.assertRaisesRegex(ValueError,'invalid fixture event'):
                self.record.read_state()
        self.assertIsNone(self.record._replay)
        self.assertEqual(self.record.read_state(),Record(self.repo).read()[0])

    def test_counters_and_reference_checks_are_preserved(self):
        from house import record_work
        self.record.read_state()
        before = record_work.snapshot(self.record)
        self.record.read_state()
        self.assertEqual(record_work.difference(before,record_work.snapshot(self.record)),
            dict(read_calls=1,ref_checks=2,replay_apply_attempts=0,append_apply_attempts=0))

    def test_actually_invalid_external_history_is_not_accepted(self):
        state, _, head = self.record.read()
        event = dict(id='invalid-fixture-event',op='say',actor='unknown-resident',
                     at=state['at'],data={'text':'Invalid fixture event'})
        invalid = self.record.commit(event,head)
        self.record.git('update-ref',REF,invalid,head)
        with self.assertRaises(ValueError): self.record.read_state()
        self.assertIsNone(self.record._replay)
