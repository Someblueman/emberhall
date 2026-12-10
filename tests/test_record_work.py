"""Actual Git fixture work counts, independent of elapsed-time guesses."""
import json
from pathlib import Path
from threading import Thread
from types import SimpleNamespace
from unittest.mock import patch

from house import mailbox, record as record_module, record_work, service_trace
from house.record import ANCHOR, REF, Record
from tests.support import HouseCase


class RecordWorkTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.room = self.root / 'room'; self.room.mkdir()
        self.receipts = self.root / 'receipts'; self.receipts.mkdir()
        self.owner = SimpleNamespace(record=self.record, private=self.root,
                                     _service_trace=service_trace.Batch())
        self.transport = 0

    def call(self, *argv):
        self.transport += 1
        key = mailbox.alias_id(str(self.transport))
        request = {'version': 1, 'id': key, 'argv': list(argv)}
        with mailbox.directory(self.receipts) as fd:
            return mailbox.process(self.record, self.room, 'alice', 'a' * 32,
                                   key, request, fd)

    def observed(self, callback):
        before = record_work.snapshot(self.record)
        with patch('house.record.apply_event', wraps=record_module.apply_event) as actual:
            result = callback()
        delta = record_work.difference(before, record_work.snapshot(self.record))
        self.assertEqual(actual.call_count,
                         delta['replay_apply_attempts'] + delta['append_apply_attempts'])
        return result, delta

    def test_cold_read_counts_each_actual_replayed_event(self):
        self.record = Record(self.repo)
        result, counts = self.observed(self.record.read)
        self.assertEqual(3, len(result[1]))
        self.assertEqual(dict(read_calls=1, ref_checks=2,
                              replay_apply_attempts=3, append_apply_attempts=0), counts)

    def test_unchanged_mailbox_read_checks_refs_but_applies_no_events(self):
        mailbox.snapshot(self.record)
        result, counts = self.observed(lambda: self.call(
            'read', '--as', 'alice', '--after', '3', '--limit', '1'))
        self.assertTrue(result['ok'], result)
        self.assertEqual([], result['result']['events'])
        self.assertGreater(counts['ref_checks'], 0)
        self.assertEqual(0, counts['replay_apply_attempts'])
        self.assertEqual(0, counts['append_apply_attempts'])

    def test_external_extension_is_counted_without_a_full_replay(self):
        mailbox.snapshot(self.record)
        Record(self.repo).append('say', 'bob', {'text': 'external extension'})
        result, counts = self.observed(lambda: self.call(
            'read', '--as', 'alice', '--after', '3', '--limit', '1'))
        self.assertTrue(result['ok'], result)
        self.assertEqual(1, len(result['result']['events']))
        self.assertEqual(1, counts['replay_apply_attempts'])
        self.assertEqual(0, counts['append_apply_attempts'])

    def test_warm_write_counts_validation_and_next_read_counts_replay(self):
        mailbox.snapshot(self.record)
        result, counts = self.observed(lambda: self.call(
            'say', '--as', 'alice', 'private body never becomes telemetry'))
        self.assertTrue(result['ok'], result)
        self.assertEqual(0, counts['replay_apply_attempts'])
        self.assertEqual(1, counts['append_apply_attempts'])
        _, counts = self.observed(self.record.read)
        self.assertEqual(1, counts['replay_apply_attempts'])
        self.assertEqual(0, counts['append_apply_attempts'])

    def test_failed_append_is_an_attempt_not_a_success(self):
        self.record.read()
        head = self.record.ref(REF)
        before = record_work.snapshot(self.record)
        with patch('house.record.apply_event', wraps=record_module.apply_event) as actual:
            with self.assertRaises(ValueError):
                self.record.append('say', 'unknown', {'text': 'refused'})
        delta = record_work.difference(before, record_work.snapshot(self.record))
        self.assertEqual(1, actual.call_count)
        self.assertEqual(1, delta['append_apply_attempts'])
        self.assertEqual(0, delta['replay_apply_attempts'])
        self.assertEqual(head, self.record.ref(REF))

    def test_changed_authority_anchor_still_refuses_warm_read(self):
        mailbox.snapshot(self.record)
        anchor = self.record.ref(ANCHOR)
        self.record.git('update-ref', ANCHOR, self.record.ref(REF))
        try:
            with self.assertRaisesRegex(ValueError, 'foundation anchor mismatch'):
                self.record.read()
        finally:
            self.record.git('update-ref', ANCHOR, anchor)
        self.assertEqual(Record(self.repo).read(), self.record.read())

    def test_corrupt_diagnostics_do_not_stop_a_valid_write_or_erase_work_error(self):
        self.record._record_work = ('invalid',)
        result = self.record.append('say', 'alice', {'text': 'still succeeds'})
        self.assertFalse(result['replayed'])
        self.assertIsNone(record_work.snapshot(self.record))
        self.assertTrue(self.record._record_work_faulted)
        with self.assertRaises(ValueError):
            self.record.append('say', 'unknown', {'text': 'still refused'})
        self.assertEqual('still succeeds', Record(self.repo).read()[1][-1]['data']['text'])

    def test_saturation_is_missing_evidence_not_a_zero_delta(self):
        self.record = Record(self.repo)
        self.record._record_work = (0, 0, record_work.LIMIT, 0)
        result = self.record.read()
        self.assertEqual(3, len(result[1]))
        self.assertIsNone(record_work.snapshot(self.record))
        self.assertTrue(self.record._record_work_faulted)
        self.assertLessEqual(max(self.record._record_work), record_work.LIMIT)

    def test_cross_thread_use_invalidates_counts_without_blocking_reads(self):
        results = []
        thread = Thread(target=lambda: results.append(self.record.read()))
        thread.start(); thread.join(timeout=10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(3, len(results[0][1]))
        self.assertIsNone(record_work.snapshot(self.record))
        self.assertEqual(Record(self.repo).read(), self.record.read())

    def test_nested_spans_are_inclusive_and_contain_only_fixed_integer_fields(self):
        self.record.read()
        with service_trace.phase(self.owner, 'outer'):
            with service_trace.phase(self.owner, 'inner'):
                self.record.append('say', 'alice', {'text': 'secret sentinel'})
        spans = self.owner._service_trace.spans
        self.assertEqual(spans[0]['record_work'], spans[1]['record_work'])
        self.assertEqual(1, spans[0]['record_work']['append_apply_attempts'])
        for span in spans:
            self.assertEqual(set(record_work.FIELDS), set(span['record_work']))
            self.assertTrue(all(type(v) is int for v in span['record_work'].values()))
        self.assertNotIn('secret sentinel', json.dumps(spans))
        self.assertNotIn('alice', json.dumps(spans))

    def test_unavailable_counters_mark_trace_fault_and_preserve_exception_identity(self):
        self.record._record_work_faulted = True
        original = ValueError('actual work failure')
        with self.assertRaises(ValueError) as caught:
            with service_trace.phase(self.owner, 'work'):
                raise original
        self.assertIs(original, caught.exception)
        batch = self.owner._service_trace
        self.assertTrue(batch.faulted)
        self.assertIsNone(batch.spans[0]['record_work'])
        self.assertTrue(batch.spans[0]['failed'])
        self.assertEqual([], batch.stack)

    def test_counter_snapshot_failure_still_closes_the_span(self):
        with patch('house.service_trace.record_work.snapshot', side_effect=OSError):
            with service_trace.phase(self.owner, 'work'):
                pass
        batch = self.owner._service_trace
        self.assertTrue(batch.faulted)
        self.assertEqual([], batch.stack)
        self.assertFalse(batch.spans[0]['failed'])
        self.assertIn('elapsed', batch.spans[0])

    def test_counter_difference_failure_does_not_replace_work_error_or_skip_end(self):
        original = ValueError('original')
        with patch('house.service_trace.record_work.difference', side_effect=OSError):
            with self.assertRaises(ValueError) as caught:
                with service_trace.phase(self.owner, 'work'):
                    raise original
        self.assertIs(original, caught.exception)
        batch = self.owner._service_trace
        self.assertTrue(batch.faulted)
        self.assertTrue(batch.spans[0]['failed'])
        self.assertEqual([], batch.stack)

    def test_real_record_counters_fit_existing_trace_caps_and_retention(self):
        @service_trace.traced('tick', batch=True)
        def tick(owner):
            for _ in range(service_trace.MAX_SPANS + 12):
                with service_trace.phase(owner, 'mailbox.service', 'a' * 32):
                    pass
        for _ in range(service_trace.SLOTS + 1):
            tick(self.owner)
        paths = list(self.root.glob('coordinator-phases-*.json'))
        self.assertEqual(service_trace.SLOTS, len(paths))
        for path in paths:
            self.assertLessEqual(path.stat().st_size, service_trace.MAX_BYTES)
            trace = json.loads(path.read_text())
            self.assertEqual(service_trace.MAX_SPANS, len(trace['spans']))
            self.assertGreater(trace['dropped'], 0)
            self.assertFalse(trace['trace_faulted'])
            self.assertTrue(all(s['record_work'] == dict.fromkeys(record_work.FIELDS, 0)
                                for s in trace['spans']))
