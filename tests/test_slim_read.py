"""Slim reads at the source: read --slim and read --full SEQ."""
import json
import shlex
import unittest

from tests.support import HouseCase
from tests.test_mailbox import MailboxCase


class SlimReadTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.task()
        self.record.append('say', 'bob', {'text': 'I will finish work. ' + 'x' * 400})

    def test_slim_preserves_every_sequence_op_actor_and_cursor(self):
        for index in range(20):
            self.record.append('say', 'bob', {'text': f'Note {index}. ' + 'y' * 400})
        before = self.record.read()
        page = self.cli('read', '--as', 'alice', '--after', '2', '--limit', '21')
        slim = self.cli('read', '--as', 'alice', '--after', '2', '--limit', '21', '--slim')
        self.assertEqual(len(slim['lines']), len(page['events']))
        for line, event in zip(slim['lines'], page['events']):
            self.assertEqual(line.split(' | ')[:3], [str(event['sequence']), event['op'], event['actor']])
        self.assertEqual(slim['cursor']['through'], page['through'])
        self.assertEqual(slim['cursor']['event_count'], len(page['events']))
        raw = json.dumps(page)
        self.assertLess(len(json.dumps(slim)), len(raw) * 0.6)
        self.assertEqual(self.record.read(), before)

    def test_next_advances_from_the_end_of_the_page(self):
        first = self.cli('read', '--as', 'alice', '--after', '0', '--limit', '1', '--slim')
        self.assertEqual(first['source']['after'], 0)
        self.assertTrue(first['cursor']['has_more'])
        second = self.cli(*shlex.split(first['next']))
        self.assertEqual(second['source']['after'], first['cursor']['through'])
        self.assertEqual(second['cursor']['first_sequence'], first['cursor']['through'] + 1)
        last = self.cli('read', '--as', 'alice', '--after', '0', '--slim')
        self.assertFalse(last['cursor']['has_more'])
        self.assertIsNone(last['next'])

    def test_full_returns_exactly_the_raw_event(self):
        page = self.cli('read', '--as', 'alice', '--after', '2', '--limit', '3')
        target = page['events'][1]
        full = self.cli('read', '--as', 'alice', '--full', str(target['sequence']))
        self.assertEqual(full['sequence'], target['sequence'])
        self.assertEqual(full['event'], target)

    def test_tail_clamps_to_the_beginning_of_a_short_journal(self):
        read = ('read', '--as', 'alice')
        self.assertEqual(self.cli(*read, '--tail', '--limit', '200'),
                         self.cli(*read, '--after', '0', '--limit', '200'))

    def test_tail_rejects_conflicting_cursors_and_unbounded_limits(self):
        read = ('read', '--as', 'alice', '--tail')
        for options, message in (
            (('--after', '0'), '--tail excludes --after'),
            (('--full', '3'), '--full excludes --tail'),
            (('--limit', '0'), 'read limit must be between 1 and 200'),
            (('--limit', '201'), 'read limit must be between 1 and 200'),
        ):
            with self.subTest(options=options):
                self.assertIn(message, self.cli(*read, *options, success=False))

    def test_full_and_slim_conflicts_fail_read_only(self):
        before = self.record.read()
        read = ('read', '--as', 'alice')
        digest = ('digest', '--as', 'alice')
        for args, message in (
            ((*read, '--full', '3', '--slim'), 'not allowed with argument --full'),
            ((*read, '--full', '3', '--after', '0'), '--full excludes --after and --limit'),
            ((*read, '--full', '3', '--limit', '50'), '--full excludes --after and --limit'),
            ((*digest, '--full', '3'), 'unrecognized arguments: --full'),
            ((*digest, '--slim'), 'unrecognized arguments: --slim'),
            ((*read, '--full', '0'), 'invalid read cursor'),
            ((*read, '--full', str(len(before[1]) + 1)), 'invalid full-event sequence'),
        ):
            with self.subTest(args=args):
                self.assertIn(message, self.cli(*args, success=False))
        self.assertEqual(self.record.read(), before)

    def test_slim_default_page_is_100_events_while_raw_stays_50(self):
        for index in range(150):
            self.record.append('say', 'bob', {'text': f'Note {index}. ' + 'y' * 400})
        slim = self.cli('read', '--as', 'alice', '--after', '0', '--slim')
        self.assertEqual(len(slim['lines']), 100)
        self.assertEqual(slim['cursor']['event_count'], 100)
        self.assertTrue(slim['cursor']['has_more'])
        self.assertIn('--limit 100 --slim', slim['next'])
        raw = self.cli('read', '--as', 'alice', '--after', '0')
        self.assertEqual(len(raw['events']), 50)
        self.assertTrue(raw['has_more'])
        explicit = self.cli('read', '--as', 'alice', '--after', '0', '--limit', '7', '--slim')
        self.assertEqual(len(explicit['lines']), 7)

    def test_slim_lines_are_capped_at_140_characters(self):
        self.record.append('learn', 'bob',
                           {'lesson': 'a-very-long-lesson-name-' + 'x' * 60,
                            'key': 'cap-probe', 'evidence': 'z' * 300,
                            'claim': 'y' * 300})
        slim = self.cli('read', '--as', 'alice', '--after', '0', '--limit', '50', '--slim')
        for line in slim['lines']:
            self.assertLessEqual(len(line), 140)
        capped = [line for line in slim['lines'] if '(+more; read --full' in line]
        self.assertTrue(capped)

    def _exchange(self, data, request='slim-request'):
        from house import custodian
        state = self.record.read_state()
        anchor = self.record.ref('refs/house/foundation')
        body = {'version': 1, 'house': state['house_id'], 'resident': 'alice',
                'request': request, 'action': 'read', 'data': data}
        return custodian.handle(self.record, anchor, 'alice', body)['result']

    def test_custodian_slim_and_full(self):
        slim = self._exchange({'after': 0, 'limit': 2, 'slim': True})
        self.assertEqual(slim['cursor']['through'], 2)
        self.assertEqual(slim['next'], 'read --after 2 --limit 2 --slim')
        page = self.cli('read', '--as', 'alice', '--after', '0', '--limit', '2')
        self.assertEqual(slim['cursor']['event_count'], len(page['events']))
        full = self._exchange({'after': 0, 'limit': 2, 'full': 2})
        self.assertEqual(full['sequence'], 2)
        self.assertEqual(full['event'], page['events'][1])
        last = self._exchange({'after': 0, 'limit': 50, 'slim': True})
        self.assertIsNone(last['next'])
        with self.assertRaises(ValueError):
            self._exchange({'after': 0, 'limit': 2, 'slim': True, 'full': 2}, request='r2')


class SlimMailboxTests(MailboxCase):
    def test_fixed_client_reads_a_short_page_and_expands_one_event(self):
        self.arrive()
        actor = ('--as', self.resident)
        page = ('read', *actor, '--after', '0', '--limit', '2')
        raw = self.call(*page, '--raw')
        slim = self.call(*page)
        self.assertEqual(slim, self.call(*page, '--slim'))
        self.assertEqual(slim['cursor']['through'], raw['through'])
        self.assertEqual(slim['cursor']['latest'], raw['latest'])
        self.assertEqual(len(slim['lines']), len(raw['events']))
        sequence = raw['events'][1]['sequence']
        full = self.call('read', *actor, '--full', str(sequence))
        self.assertEqual(full['event'], raw['events'][1])
        self.assertEqual(self.record.read_state()['residents'][self.resident]['cursor'], 0)

    def test_fixed_client_tail_replaces_probe_and_page(self):
        self.arrive()
        read = ('read', '--as', self.resident)
        self.record.append('say', self.resident, {'text': 'A recent note.'})
        before = self.record.read_state()
        initial_replies = len(list(self.responses.glob('*.json')))
        probe = self.call(*read, '--after', '0', '--limit', '1')
        latest = probe['cursor']['latest']
        options = ('--limit', '2')
        by_cursor = ('--after', str(latest - 2), *options)
        expected = self.call(*read, *by_cursor)
        baseline_replies = len(list(self.responses.glob('*.json')))
        self.assertEqual(baseline_replies - initial_replies, 2)

        self.assertEqual(self.call(*read, '--tail', *options), expected)
        self.assertEqual(len(list(self.responses.glob('*.json'))) - baseline_replies, 1)
        self.assertEqual(expected['cursor']['through'], latest)
        self.assertFalse(expected['cursor']['has_more'])
        self.assertEqual(self.call(*read, '--tail', *options, '--raw'),
                         self.call(*read, *by_cursor, '--raw'))
        self.assertEqual(self.record.read_state(), before)

    def test_raw_cannot_be_combined_with_another_read_mode(self):
        from house import mailbox

        for mode in (('--slim',), ('--full', '1')):
            with self.subTest(mode=mode):
                with self.assertRaisesRegex(ValueError, 'read --raw cannot be combined'):
                    mailbox.parse(['read', '--as', self.resident, '--raw', *mode],
                                  self.repo, self.workspace, self.resident)

    def test_fixed_client_rejects_raw_combined_with_slim_or_full(self):
        self.arrive()
        before = self.record.read()
        for mode in (('--slim',), ('--full', '1')):
            with self.subTest(mode=mode):
                process = self.start('read', '--as', self.resident, '--raw', *mode)
                errors = self.collect(process, success=False)
                self.assertIn('read --raw cannot be combined', errors)
        self.assertEqual(self.record.read(), before)

    def test_batch_keeps_complete_pages_without_explicit_mode(self):
        self.arrive()
        actor = ('--as', self.resident)
        page = ['read', *actor, '--after', '0', '--limit', '2']
        raw = self.call(*page, '--raw')
        calls = [{'label': 'existing-read', 'argv': page}]
        batch = ('batch', *actor, '--request', 'read-existing-batch', '--data', json.dumps(calls))
        reply = self.call(*batch)
        self.assertEqual(reply['slots'][0]['response']['result'], raw)
        self.assertEqual(self.call(*batch), reply)

    def test_requests_from_already_pinned_clients_keep_their_format(self):
        from house import mailbox

        self.arrive()
        page = ['read', '--as', self.resident, '--after', '0', '--limit', '2']
        raw = self.call(*page, '--raw')
        key = self.raw(page)
        self.assertEqual(mailbox.service(self.record, self.private, self.run), 1)
        reply = json.loads((self.responses / (key + '.json')).read_text())
        self.assertEqual(reply['result'], raw)


if __name__ == '__main__':
    unittest.main()
