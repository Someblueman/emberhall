"""Private timing is bounded observation, never a second dispatch authority."""
import hashlib
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from house import home, mailbox, record as record_module, service_trace
from scripts.warm_mailbox_coordinator_capture import validate_batches
from tests import test_help_backoff as review_fixtures
from tests import test_home_mailbox_fairness as fixtures


class TraceUnitTests(unittest.TestCase):
    def test_review_depth_counts_only_open_source_reviews(self):
        owner = SimpleNamespace(_service_trace=service_trace.Batch())
        requests = {
            status: {'review_run': 'private-source-id', 'status': status}
            for status in ('pending', 'assigned', 'resolved', 'expired')
        }
        requests['ordinary-help'] = {'status': 'pending'}
        with service_trace.phase(owner, 'source_review'):
            service_trace.review_queue_depth(owner, {'life': {'requests': requests}})
        span, = owner._service_trace.spans
        self.assertEqual(2, span['waiting_reviews'])
        self.assertNotIn('private-source-id', json.dumps(span))

    def test_review_admissions_attach_only_to_the_tick_admission_phase(self):
        owner = SimpleNamespace(_service_trace=service_trace.Batch())
        reviewer = 'a' * 32
        receipt = {'sequence': 7, 'replayed': False, 'request': 'private-request'}
        with service_trace.phase(owner, 'tick'):
            with service_trace.phase(owner, 'source_review'):
                service_trace.review_admission(owner, receipt, reviewer, True)
            with service_trace.phase(owner, 'admission'):
                with service_trace.phase(owner, 'admission.start'):
                    service_trace.review_admission(owner, receipt, reviewer, True)
                    service_trace.review_admission(owner, receipt | {'replayed': True}, reviewer, True)
        observed = [span['review_admissions'] for span in owner._service_trace.spans
                    if 'review_admissions' in span]
        self.assertEqual([[{'sequence': 7, 'run': reviewer, 'readable': True}]], observed)

    def test_review_admission_overflow_marks_trace_incomplete(self):
        batch = service_trace.Batch()
        owner = SimpleNamespace(_service_trace=batch)
        with service_trace.phase(owner, 'tick'), service_trace.phase(owner, 'admission'):
            for sequence in range(1, service_trace.MAX_SPANS + 2):
                service_trace.review_admission(owner, {'sequence': sequence}, 'a' * 32, True)
        self.assertEqual(service_trace.MAX_SPANS, len(batch.spans[1]['review_admissions']))
        self.assertTrue(batch.faulted)

    def test_retention_encoding_and_work_are_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            owner = SimpleNamespace(private=Path(directory))

            @service_trace.traced('tick', batch=True)
            def tick(owner):
                for _ in range(1000):
                    service_trace.call(owner, 'mailbox.service', lambda: None,
                                       trace_run='a' * 32)

            with patch.object(service_trace.Batch, 'save', autospec=True,
                              side_effect=service_trace.Batch.save) as save:
                for _ in range(service_trace.SLOTS + 3):
                    tick(owner)
                self.assertEqual(service_trace.SLOTS + 3, save.call_count)
            paths = list(Path(directory).glob('coordinator-phases-*.json'))
            self.assertEqual(service_trace.SLOTS, len(paths))
            for path in paths:
                self.assertLessEqual(path.stat().st_size, service_trace.MAX_BYTES)
                self.assertEqual(0o600, path.stat().st_mode & 0o777)
                data = json.loads(path.read_text())
                self.assertEqual(service_trace.MAX_SPANS, len(data['spans']))
                self.assertEqual(1001 - service_trace.MAX_SPANS, data['dropped'])
                self.assertGreaterEqual(data['elapsed'], 0)
                self.assertTrue(all('elapsed' in item for item in data['spans']))

    def test_trace_failure_does_not_replace_original_exception(self):
        owner = SimpleNamespace(private=Path('/unused'))
        original = ValueError('private work error')

        @service_trace.traced('tick', batch=True)
        def tick(owner):
            return service_trace.call(owner, 'inbox', lambda: (_ for _ in ()).throw(original))

        for target in ('begin', 'end', 'save'):
            with self.subTest(target=target), patch.object(service_trace.Batch, target,
                                                          side_effect=OSError('trace failure')):
                with self.assertRaises(ValueError) as caught:
                    tick(owner)
                self.assertIs(original, caught.exception)
                self.assertIsNone(owner._service_trace)
        with patch('house.service_trace.Batch', side_effect=OSError('clock failure')):
            with self.assertRaises(ValueError) as caught:
                tick(owner)
            self.assertIs(original, caught.exception)

    def test_span_failure_marks_batch_incomplete_but_runs_work(self):
        owner = SimpleNamespace(_service_trace=service_trace.Batch())
        for target in ('begin', 'end'):
            owner._service_trace.faulted = False
            with patch.object(owner._service_trace, target, side_effect=OSError('clock')):
                self.assertEqual(42, service_trace.call(owner, 'inbox', lambda: 42))
            self.assertTrue(owner._service_trace.faulted)

    def test_symlink_is_not_followed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            victim = root / 'preserve'
            victim.write_text('unchanged')
            (root / 'coordinator-phases-0.json').symlink_to(victim)
            with self.assertRaises(OSError):
                service_trace.Batch().save(root, 0)
            self.assertEqual('unchanged', victim.read_text())

    def test_wall_clock_step_does_not_change_elapsed(self):
        with patch('house.service_trace.time.time', side_effect=[1000, 1001, 900]), \
             patch('house.service_trace.time.monotonic', side_effect=[10, 11, 14]):
            batch = service_trace.Batch()
            item = batch.begin('inbox')
            batch.end(item, False)
        self.assertEqual(3, item['elapsed'])
        self.assertLess(item['wall_end'], item['wall_start'])

    def test_runtime_identity_distinguishes_source_tree_from_executing_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            configured = root / 'runtime.pyz'
            configured.write_bytes(b'disposable archive bytes')
            expected = hashlib.sha256(b'disposable archive bytes').hexdigest()
            # No executing archive (source-tree disposable run): configured hash.
            self.assertEqual((expected, 'configured-runtime'),
                             service_trace.runtime_identity(configured, None))
            # The executing archive resolving to the same file: archive binding.
            self.assertEqual((expected, 'executing-archive'),
                             service_trace.runtime_identity(configured, configured))
            # An executing archive that disagrees is never stamped.
            other = root / 'other.pyz'
            other.write_bytes(b'different archive bytes')
            self.assertEqual((None, None),
                             service_trace.runtime_identity(configured, other))
            # Missing, directory and oversized runtimes are never stamped.
            self.assertEqual((None, None),
                             service_trace.runtime_identity(root / 'absent.pyz', None))
            self.assertEqual((None, None), service_trace.runtime_identity(root, None))
            with patch.object(service_trace, 'RUNTIME_MAX_BYTES', 4):
                self.assertEqual((None, None),
                                 service_trace.runtime_identity(configured, None))

    def test_batch_stamps_only_valid_runtime_provenance(self):
        digest = 'a' * 64
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            batch = service_trace.Batch(runtime_sha256=digest,
                                        runtime_binding='executing-archive')
            batch.save(root, 0)
            data = json.loads((root / 'coordinator-phases-0.json').read_text())
            self.assertEqual(digest, data['runtime_sha256'])
            self.assertEqual('executing-archive', data['runtime_binding'])
            for bad in (('A' * 64, 'executing-archive'), ('a' * 63, 'executing-archive'),
                        (digest, 'unknown-binding'), (digest, None), (None, 'executing-archive')):
                batch = service_trace.Batch(runtime_sha256=bad[0], runtime_binding=bad[1])
                self.assertIsNone(batch.runtime_sha256)
                self.assertIsNone(batch.runtime_binding)
                batch.save(root, 1)
            data = json.loads((root / 'coordinator-phases-1.json').read_text())
            self.assertNotIn('runtime_sha256', data)
            self.assertNotIn('runtime_binding', data)
            batch = service_trace.Batch()
            self.assertIsNone(batch.runtime_sha256)
            self.assertIsNone(batch.runtime_binding)


class ReviewAdmissionTraceTests(unittest.TestCase):
    def test_readability_is_written_only_for_the_accepted_start(self):
        for outcome in ('accepted', 'unreadable', 'rejected', 'unchecked'):
            with self.subTest(outcome=outcome):
                self.check_admission(outcome)

    def check_admission(self, outcome):
        fixture = review_fixtures.HelpBackoffTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        coordinator = fixture.coordinator
        self.addCleanup(coordinator.close)
        if outcome == 'unreadable':
            fixture.start('source')
            fixture.finish('source')
        else:
            fixture.candidate('source')
        fixture.request('review', 'source')
        if outcome != 'unchecked':
            fixture.upgrade()
        initial_sequence = fixture.record.read_state()['sequence']

        @service_trace.traced('tick', batch=True)
        def tick(owner):
            with service_trace.phase(owner, 'admission'):
                return service_trace.call(owner, 'admission.start', owner.start, 'codex', 'review')

        original_life = coordinator.life

        def record_life(kind, run, **data):
            if outcome == 'rejected' and kind == 'run-start':
                raise ValueError('help already taken')
            return original_life(kind, run, **data)

        with patch.object(coordinator, 'life', side_effect=record_life), \
             patch.object(coordinator, 'cooldown'), \
             patch.object(home.home_work, 'room', side_effect=OSError('stop before starting a process')):
            run = tick(coordinator)
        batch_path = coordinator.private / 'coordinator-phases-0.json'
        batch = json.loads(batch_path.read_text())
        admission = next(span for span in batch['spans'] if span['phase'] == 'admission')
        events = fixture.record.read()[1][initial_sequence:]
        starts = [(sequence, event['data']['run']) for sequence, event in enumerate(events, initial_sequence + 1)
                  if event['op'] == 'life' and event['data']['kind'] == 'run-start']
        if outcome in ('accepted', 'unchecked'):
            [(sequence, recorded_run)] = starts
            self.assertEqual(run, recorded_run)
            expected = [{'sequence': sequence, 'run': run, 'readable': True}] if outcome == 'accepted' else []
            self.assertEqual(expected, admission['review_admissions'])
        else:
            self.assertIsNone(run)
            self.assertEqual([], starts)
            self.assertEqual([], admission['review_admissions'])


class CoordinatorTraceTests(fixtures.MailboxFairnessTests):
    # Inherit real dispatch order, authority and non-draining controls. Each
    # candidate tick writes only to its disposable fixture's private directory.
    def quiet_tick(self, **kwargs):
        with patch.object(self.coordinator, 'reap', return_value=[]), \
             patch.object(self.coordinator, 'resolve_completed_help'), \
             patch.object(self.coordinator, 'renovate', return_value=False), \
             patch('house.source_delivery.queue_review'), \
             patch('house.source_delivery.deliver'), \
             patch('house.publication_worker.tick'), \
             patch('house.housekeeping.sweep', return_value={'rooms': [], 'checkouts': []}):
            return self.coordinator.tick(start=False, **kwargs)

    def test_review_phase_records_zero_from_its_only_verified_read(self):
        self.coordinator.publish = False
        self.coordinator.recorded_checked = True
        with patch.object(self.coordinator, 'reap', return_value=[]), \
             patch.object(self.coordinator, 'resolve_completed_help'), \
             patch.object(self.coordinator, 'renovate', return_value=False), \
             patch.object(self.coordinator, 'observe_allowance'), \
             patch.object(self.coordinator, 'disk_low', return_value=False), \
             patch.object(self.coordinator, 'swap_high'), \
             patch('house.staffing.capacity', return_value={'total_limit': 0}), \
             patch('house.source_delivery.enabled', return_value=False):
            self.coordinator.tick(poll=False)
        batch = json.loads((self.private / 'coordinator-phases-0.json').read_text())
        span = next(row for row in batch['spans'] if row['phase'] == 'source_review')
        self.assertEqual(0, span['waiting_reviews'])
        self.assertEqual(1, span['record_work']['read_calls'])

    def test_slow_phase_is_identified_between_real_service_boundaries(self):
        pending = []
        def slow(record):
            pending.append(self.pending_read())
            time.sleep(0.04)  # Deliberately controlled wait, not a live speed claim.
        with patch('house.inbox.poll', side_effect=slow):
            self.quiet_tick()
        self.reply(pending[0])
        data = json.loads((self.coordinator.private / 'coordinator-phases-0.json').read_text())
        spans = data['spans']
        inbox = next(item for item in spans if item['phase'] == 'inbox')
        self.assertGreaterEqual(inbox['elapsed'], 0.04)
        services = [item for item in spans if item['phase'] == 'mailbox.service']
        before = [item for item in services if item['end'] <= inbox['start']]
        after = [item for item in services if item['start'] >= inbox['end']]
        self.assertTrue(before and after)
        self.assertGreaterEqual(after[0]['start'] - before[-1]['end'], 0.04)
        self.assertEqual(self.run, after[0]['run'])
        self.assertLessEqual(inbox['wall_start'], inbox['wall_end'])
        self.assertEqual(0, data['dropped'])
        self.assertNotIn(pending[0], json.dumps(data))  # No receipt IDs or payload.

    def test_write_failure_still_delivers_real_read(self):
        key = self.pending_read()
        with patch.object(service_trace.Batch, 'save', side_effect=OSError('disk full')):
            self.quiet_tick(poll=False)
        self.reply(key)

    def test_two_rooms_keep_order_inside_trace(self):
        first, second = 'a' * 32, 'b' * 32
        self.coordinator.running = dict.fromkeys([first, second])
        with patch('house.mailbox.service') as service:
            self.quiet_tick(poll=False)
        calls = [call.args[2] for call in service.call_args_list]
        self.assertTrue(calls)
        self.assertEqual([first, second] * (len(calls) // 2), calls)
        data = json.loads((self.coordinator.private / 'coordinator-phases-0.json').read_text())
        spans = data['spans']
        self.assertEqual(calls, [s['run'] for s in spans if s['phase'] == 'mailbox.service'])
        for sweep in (s for s in spans if s['phase'] in {'service_mailboxes.cheap', 'service_mailboxes.full'}):
            self.assertEqual([first, second], [s['run'] for s in spans if s['parent'] == sweep['id']])

    def test_help_answers_status_inside_its_phase(self):
        self.task()
        self.record.append("life", "alice", {"kind": "help", "request": "trace-help",
            "reason": "Check withdrawal history", "task": "work"})
        pending = []
        read = self.record.read_events_slice
        head = self.record.ref(record_module.REF)

        def slow_read(start, end=None):
            result = read(start, end)
            pending.append(self.raw(['status']))
            self.assertFalse((self.responses / (pending[-1] + '.json')).exists())
            return result

        @service_trace.traced('tick', batch=True)
        def resolve(owner):
            service_trace.call(owner, 'help', owner.resolve_completed_help)

        with patch.object(self.record, 'read_events_slice', side_effect=slow_read), \
             patch.object(home, 'LIGHT_MAILBOX_INTERVAL', 0), \
             patch.object(self.record, 'locked', side_effect=AssertionError('journal write')):
            resolve(self.coordinator)
        self.assertEqual(len(pending), 1)
        self.reply(pending[0])
        self.assertEqual(self.record.ref(record_module.REF), head)

        batch = json.loads((self.private / 'coordinator-phases-0.json').read_text())
        validate_batches([batch])
        spans = batch['spans']
        reads = [s for s in spans if s['phase'] == 'mailbox.service' and s['record_work']['read_calls']]
        self.assertEqual(len(reads), 1)
        light = spans[reads[0]['parent']]
        self.assertEqual('service_mailboxes.light', light['phase'])
        self.assertEqual('help', spans[light['parent']]['phase'])

    def test_traced_tick_unchanged_read_applies_no_events(self):
        key = self.pending_read()
        mailbox.snapshot(self.record)
        with patch('house.record.apply_event', wraps=record_module.apply_event) as apply:
            self.quiet_tick(poll=False)
        self.reply(key)
        apply.assert_not_called()

    def test_traced_tick_rejects_wrong_identity(self):
        key = self.raw(['say', '--as', 'alice', 'private payload never logged'])
        head = self.record.read()[2]
        self.quiet_tick(poll=False)
        reply = json.loads((self.responses / (key + '.json')).read_text())
        self.assertFalse(reply['ok'])
        self.assertEqual(head, self.record.read()[2])
        traces = ''.join(p.read_text() for p in self.coordinator.private.glob('coordinator-phases-*.json'))
        self.assertNotIn('private payload', traces)
        self.assertNotIn(key, traces)

    def test_disposable_coordinator_stamps_configured_runtime_provenance(self):
        self.quiet_tick(poll=False)
        data = json.loads((self.coordinator.private / 'coordinator-phases-0.json').read_text())
        self.assertEqual('configured-runtime', data.get('runtime_binding'))
        expected = hashlib.sha256(self.coordinator.runtime.read_bytes()).hexdigest()
        self.assertEqual(expected, data.get('runtime_sha256'))

    def test_real_tick_preserves_work_exception_when_persistence_fails(self):
        original = ValueError('controlled coordinator failure')
        with patch.object(self.coordinator, 'reap', return_value=[]), \
             patch.object(self.coordinator, 'resolve_completed_help', side_effect=original), \
             patch.object(service_trace.Batch, 'save', side_effect=OSError('disk full')):
            with self.assertRaises(ValueError) as caught:
                self.coordinator.tick(start=False, poll=False)
        self.assertIs(original, caught.exception)
