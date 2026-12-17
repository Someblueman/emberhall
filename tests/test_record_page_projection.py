"""Bounded pages retain full replay authority without copying unused history."""
import copy
from unittest.mock import patch

from house import record as record_module, record_work
from house.__main__ import parser, run
from house.custodian import read_page as endpoint_page
from house.digest import build_digest
from house.record import ANCHOR, REF, Record
from tests import test_mailbox
from tests.support import HouseCase
from tests.test_lesson_artifacts import envelope


class PageProjectionTests(HouseCase):
    def dispatch(self, *argv):
        return run(parser().parse_args(['--repo', str(self.repo), *argv]), record=self.record)

    def test_pages_match_existing_endpoint_for_start_middle_end_and_default_cursor(self):
        self.record.append('say', 'alice', {'text': 'A later letter'})
        state, events, head = self.record.read()
        for after, limit in [(0, 1), (1, 2), (len(events)-1, 200), (len(events), 1), (None, 50)]:
            with self.subTest(after=after, limit=limit):
                expected = endpoint_page(state, events, 'alice', dict(after=after, limit=limit))
                page, observed_head = self.record.read_page('alice', after=after, limit=limit)
                self.assertEqual(page, expected)
                self.assertEqual(observed_head, head)
        self.assertEqual(self.record.read()[0], state, 'reading must never acknowledge a page')

    def test_cli_and_digest_use_bounded_projection_without_full_read(self):
        state, events, head = self.record.read()
        page = endpoint_page(state, events, 'alice', dict(after=1, limit=1))
        with patch.object(self.record, 'read', side_effect=AssertionError('full read')):
            self.assertEqual(self.dispatch('read', '--as', 'alice', '--after', '1', '--limit', '1'), page)
            digest = self.dispatch('digest', '--as', 'alice', '--after', '1', '--limit', '1')
        self.assertEqual({k: digest[k] for k in build_digest([page])}, build_digest([page]))
        self.assertEqual(digest['source'], dict(journal_head=head, after=1))
        self.assertEqual(digest['next'], 'read --as alice --after 1 --limit 1')
        self.assertIn('not acknowledgement', digest['note'])

    def test_default_digest_cursor_uses_saved_sleep_position(self):
        self.record.append('sleep', 'alice', {'through': 2, 'note': 'Fixture sleep'})
        state, events, head = self.record.read()
        expected = endpoint_page(state, events, 'alice', dict(after=None, limit=1))
        digest = self.dispatch('digest', '--as', 'alice', '--limit', '1')
        self.assertEqual(digest['source'], dict(journal_head=head, after=2))
        self.assertEqual(self.dispatch('read', '--as', 'alice', '--limit', '1'), expected)
        self.assertEqual(self.record.read()[0]['residents']['alice']['cursor'], 2)

    def test_exact_read_rejects_duplicates_and_more_than_four_sequences(self):
        for sequences, message in [(('1', '1'), 'must be distinct'),
                                   (('1', '2', '3', '4', '5'), 'at most 4'),
                                   (('1', '0'), 'invalid full-event sequence')]:
            with self.subTest(sequences=sequences), self.assertRaisesRegex(ValueError, message):
                self.dispatch('read', '--as', 'alice', *(f'--full={sequence}' for sequence in sequences))

    def test_returned_nested_data_and_lists_never_mutate_borrowed_replay(self):
        self.record.append('learn', 'alice', dict(lesson='proof', key='proof', claim='Checkable',
            evidence='Fixture', artifacts={'proof.txt': envelope(b'proof')}))
        before = self.record.read()
        page, _ = self.record.read_page('alice', after=len(before[1])-1)
        page['events'][0]['data']['artifacts']['proof.txt']['sha256'] = 'changed'
        page['events'][0]['data']['claim'] = 'changed'
        page['events'].clear()
        self.assertEqual(self.record.read(), before)

    def test_artifact_bytes_are_redacted_before_copying(self):
        self.record.append('learn', 'alice', dict(lesson='proof', key='proof', claim='Checkable',
            evidence='Fixture', artifacts={'proof.txt': envelope(b'large private payload')}))
        self.record.read()
        copied = []
        real = copy.deepcopy
        def observe(value, *args, **kwargs):
            copied.append(value)
            return real(value, *args, **kwargs)
        with patch('house.record.copy.deepcopy', side_effect=observe):
            page, _ = self.record.read_page('alice', after=3, limit=1)
        self.assertEqual(len(copied), 1)
        self.assertEqual(copied[0], page)
        self.assertEqual(set(copied[0]['events'][0]['data']['artifacts']['proof.txt']), {'sha256'})
        self.assertNotIn('base64', str(page))
        self.assertIn('base64', self.record.read()[1][-1]['data']['artifacts']['proof.txt'])

    def test_empty_page_copies_neither_state_nor_history(self):
        state, events, _ = self.record.read()
        borrowed_state = self.record._replay['state']
        borrowed_events = self.record._replay['events']
        real = copy.deepcopy
        seen = []
        def observe(value, *args, **kwargs):
            seen.append(value)
            return real(value, *args, **kwargs)
        with patch('house.record.copy.deepcopy', side_effect=observe):
            page, _ = self.record.read_page('alice', after=len(events))
        self.assertEqual(page['events'], [])
        self.assertFalse(any(v is borrowed_state or v is borrowed_events for v in seen))
        self.assertEqual(seen, [page])
        self.assertEqual(self.record.read()[0], state)

    def test_unchanged_page_preserves_reference_checks_and_zero_replay(self):
        self.record.read_page('alice')
        before = record_work.snapshot(self.record)
        with patch('house.record.apply_event', wraps=record_module.apply_event) as apply:
            self.record.read_page('alice', after=3)
        self.assertEqual(apply.call_count, 0)
        self.assertEqual(record_work.difference(before, record_work.snapshot(self.record)),
            dict(read_calls=1, ref_checks=2, replay_apply_attempts=0, append_apply_attempts=0))

    def test_external_append_replays_once_and_matches_cold_page(self):
        self.record.read_page('alice')
        Record(self.repo).append('say', 'alice', {'text': 'External letter'})
        with patch('house.record.apply_event', wraps=record_module.apply_event) as apply:
            actual = self.record.read_page('alice', after=3)
        self.assertEqual(apply.call_count, 1)
        self.assertEqual(actual, Record(self.repo).read_page('alice', after=3))
        self.assertEqual(actual[0]['events'][0]['data'], {'text': 'External letter'})

    def test_changed_foundation_is_refused_even_for_empty_page(self):
        self.record.read_page('alice')
        self.record.git('update-ref', ANCHOR, self.record.ref(REF))
        with self.assertRaisesRegex(ValueError, 'foundation anchor mismatch'):
            self.record.read_page('alice', after=3)

    def test_rewind_revalidates_and_does_not_return_removed_event(self):
        before = self.record.read_page('alice')
        self.record.append('say', 'alice', {'text': 'Will be rewound'})
        self.record.read_page('alice')
        self.record.git('update-ref', REF, before[1])
        self.assertEqual(self.record.read_page('alice'), before)
        self.assertEqual(self.record.read_page('alice'), Record(self.repo).read_page('alice'))

    def test_invalid_external_history_is_refused_and_cache_cleared(self):
        self.record.read_page('alice')
        state, _, head = self.record.read()
        event = dict(id='invalid-page-fixture', op='say', actor='absent-resident',
                     at=state['at'], data={'text': 'Invalid fixture'})
        invalid = self.record.commit(event, head)
        self.record.git('update-ref', REF, invalid, head)
        with self.assertRaises(ValueError): self.record.read_page('alice', after=3)
        self.assertIsNone(self.record._replay)

    def test_replay_fault_is_not_hidden_by_projection(self):
        self.record.read_page('alice')
        Record(self.repo).append('say', 'alice', {'text': 'External letter'})
        with patch('house.record.apply_event', side_effect=ValueError('fixture replay failure')):
            with self.assertRaisesRegex(ValueError, 'fixture replay failure'):
                self.record.read_page('alice', after=3)
        self.assertIsNone(self.record._replay)
        self.assertEqual(self.record.read_page('alice'), Record(self.repo).read_page('alice'))

    def test_cursor_and_limit_bounds_are_enforced(self):
        for after in (-1, 4, True, 1.5):
            with self.subTest(after=after), self.assertRaisesRegex(ValueError, 'invalid read cursor'):
                self.record.read_page('alice', after=after)
        for limit in (0, 201, True, 1.5):
            with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, 'read limit'):
                self.record.read_page('alice', limit=limit)
        with self.assertRaises(KeyError): self.record.read_page('unknown')
        # The CLI historically permits an explicit cursor without looking up
        # the actor; preserve that behavior. The mailbox separately binds it.
        self.assertEqual(self.record.read_page('unknown', after=3)[0]['events'], [])

    def test_projection_does_not_skip_verification_for_invalid_page_arguments(self):
        self.record.read_page('alice')
        self.record.git('update-ref', ANCHOR, self.record.ref(REF))
        with self.assertRaisesRegex(ValueError, 'foundation anchor mismatch'):
            self.record.read_page('alice', after=-1)


class ExactReadMailboxTests(test_mailbox.MailboxCase):
    def test_four_nonconsecutive_events_take_one_exchange(self):
        self.arrive()
        proof = self.record.append('learn', self.resident, dict(lesson='proof', key='proof', claim='Checkable',
            evidence='Fixture', artifacts={'proof.txt': envelope(b'private payload')}))['sequence']
        sequences = [proof]
        for index in range(3):
            self.record.append('say', self.resident, {'text': 'Unrelated event'})
            sequences.append(self.record.append('say', self.resident, {'text': f'Finding {index}'})['sequence'])
        sequences.reverse()

        command = ('read', '--as', self.resident)
        state = self.record.read_state()
        before = set(self.responses.glob('*.json'))
        individual = [self.call(*command, '--full', str(sequence)) for sequence in sequences]
        after_individual = set(self.responses.glob('*.json'))
        self.assertEqual(len(after_individual - before), 4)

        combined = self.call(*command, *(f'--full={sequence}' for sequence in sequences))
        self.assertEqual(len(set(self.responses.glob('*.json')) - after_individual), 1)
        self.assertEqual(combined, {'events': [reply['event'] for reply in individual],
                                    'journal_head': self.record.ref(REF)})
        self.assertEqual([event['sequence'] for event in combined['events']], sequences)
        self.assertEqual(set(combined['events'][-1]['data']['artifacts']['proof.txt']), {'sha256'})
        self.assertEqual(self.record.read_state(), state)
