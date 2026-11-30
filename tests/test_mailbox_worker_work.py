"""Disposable journals and real worker entry/gate; never canonical history."""
import hashlib
import json
import os
import subprocess
import sys
import time
from unittest.mock import patch

from house import mailbox_jobs, record as record_module
from house.record import Record, ANCHOR, REF
from tests.test_mailbox import MailboxCase


class WorkerWorkTests(MailboxCase):
    def setUp(self):
        super().setUp()
        self.record.append('arrive', self.resident, {'name': 'Fixture worker'})
        self.record._mailbox_runtime = self.runtime
        self.job = mailbox_jobs.enqueue(self.record, self.run,
            ['council', '--as', self.resident, 'status'], 'fixture-work-observation')
        self.path = self.private / 'jobs' / self.job
        self.item = mailbox_jobs.read(self.path / 'job.json')
        self.item.update(status='running', pgid=os.getpid(), started_at=time.time())
        mailbox_jobs.write(self.path / 'job.json', self.item)

    def invoke(self):
        reader, writer = os.pipe()
        os.write(writer, b'go')
        os.close(writer)
        try:
            with patch.dict(os.environ):
                return mailbox_jobs.main(['--repo', str(self.repo), '--job', self.job,
                                          '--gate', str(reader)])
        finally:
            try:
                os.close(reader)
            except OSError:
                pass

    def values(self):
        return (mailbox_jobs.read(self.path / 'result.json'),
                mailbox_jobs.read(self.path / 'record-work.json'))

    def test_cold_worker_counts_match_actual_interpreter_calls(self):
        before = self.record.read()
        with patch('house.record.apply_event', wraps=record_module.apply_event) as actual:
            self.assertEqual(0, self.invoke())
        response, work = self.values()
        self.assertEqual({'ok', 'result'}, set(response))
        self.assertTrue(response['ok'], response)
        counts = work['record_work']
        self.assertEqual(len(before[1]), actual.call_count)
        self.assertEqual(actual.call_count, counts['replay_apply_attempts'])
        self.assertEqual(0, counts['append_apply_attempts'])
        self.assertGreater(counts['read_calls'], 0)
        self.assertGreaterEqual(counts['ref_checks'], 2 * counts['read_calls'])
        self.assertEqual(before, self.record.read())
        self.assertTrue(work['runtime_verified'])
        self.assertTrue(work['action_ok'])
        self.assertEqual(self.job, work['job'])
        self.assertEqual(os.getpid(), work['pid'])
        self.assertEqual(self.item['started_at'], work['started_at'])
        self.assertEqual(hashlib.sha256(self.runtime.read_bytes()).hexdigest(),
                         work['runtime_sha256'])
        self.assertLess((self.path / 'record-work.json').stat().st_size, 4096)
        self.assertEqual({'format', 'job', 'pid', 'started_at', 'runtime_sha256', 'runtime_verified',
                          'action_ok', 'record_work'}, set(work))

    def test_real_pinned_subprocess_emits_its_own_cold_observation(self):
        reader, writer = os.pipe()
        process = subprocess.Popen([sys.executable, '-I', '-c', mailbox_jobs.BOOT,
            str(self.runtime), '--repo', str(self.repo), '--job', self.job,
            '--gate', str(reader)], pass_fds=(reader,), stdout=subprocess.PIPE,
            stderr=subprocess.PIPE)
        try:
            self.item['pgid'] = process.pid
            mailbox_jobs.write(self.path / 'job.json', self.item)
            os.write(writer, b'go')
        finally:
            os.close(reader)
            os.close(writer)
        output, errors = process.communicate(timeout=20)
        self.assertEqual(0, process.returncode, (output, errors))
        response, work = self.values()
        self.assertTrue(response['ok'], response)
        self.assertEqual(process.pid, work['pid'])
        self.assertEqual(len(self.record.read()[1]),
                         work['record_work']['replay_apply_attempts'])
        self.assertTrue(work['runtime_verified'])

    def test_changed_anchor_is_still_refused_and_not_reported_as_success(self):
        anchor = self.record.ref(ANCHOR)
        self.record.git('update-ref', ANCHOR, self.record.ref(REF))
        try:
            self.assertEqual(0, self.invoke())
            response, work = self.values()
            self.assertFalse(response['ok'])
            self.assertIn('foundation anchor mismatch', response['error'])
            self.assertFalse(work['action_ok'])
            self.assertTrue(work['runtime_verified'])
        finally:
            self.record.git('update-ref', ANCHOR, anchor)

    def test_runtime_hash_refusal_still_prevents_execution(self):
        self.runtime.write_bytes(self.runtime.read_bytes() + b'changed')
        with patch('house.mailbox_jobs.execute') as execute:
            self.assertEqual(0, self.invoke())
        execute.assert_not_called()
        response, work = self.values()
        self.assertFalse(response['ok'])
        self.assertIn('trusted action runtime bytes changed', response['error'])
        self.assertFalse(work['runtime_verified'])
        self.assertFalse(work['action_ok'])
        self.assertEqual(0, work['record_work']['replay_apply_attempts'])

    def test_counter_fault_is_null_and_preserves_success(self):
        with patch('house.mailbox_jobs.record_work.snapshot', return_value=None):
            self.assertEqual(0, self.invoke())
        response, work = self.values()
        self.assertTrue(response['ok'], response)
        self.assertIsNone(work['record_work'])

    def test_observer_exception_cannot_replace_the_original_action_error(self):
        with patch('house.mailbox_jobs.execute', side_effect=ValueError('original refusal')):
            with patch('house.mailbox_jobs.record_work.snapshot', side_effect=RuntimeError('observer')):
                self.assertEqual(0, self.invoke())
        response = mailbox_jobs.read(self.path / 'result.json')
        self.assertEqual({'ok': False, 'error': 'ValueError: original refusal'}, response)
        self.assertFalse((self.path / 'record-work.json').exists())

    def test_private_diagnostic_write_failure_cannot_reject_a_valid_action(self):
        write_json = mailbox_jobs.write_json
        def refuse_diagnostic(parent, name, value, limit):
            if name == 'record-work.json':
                raise OSError('no diagnostic space')
            return write_json(parent, name, value, limit)
        with patch('house.mailbox_jobs.write_json', side_effect=refuse_diagnostic):
            self.assertEqual(0, self.invoke())
        self.assertTrue(mailbox_jobs.read(self.path / 'result.json')['ok'])
        self.assertFalse((self.path / 'record-work.json').exists())

    def test_no_diagnostic_for_wrong_process_owner(self):
        self.item['pgid'] = os.getpid() + 100000
        mailbox_jobs.write(self.path / 'job.json', self.item)
        self.assertEqual(2, self.invoke())
        self.assertFalse((self.path / 'result.json').exists())
        self.assertFalse((self.path / 'record-work.json').exists())

    def test_diagnostic_identity_validation_refuses_payload_or_wrong_path(self):
        for field in ['id', 'runtime_sha256']:
            item = dict(self.item, **{field: 'private argument must not be exported'})
            mailbox_jobs.save_worker_work(Record(self.repo), self.path, item,
                                          {'ok': True}, True)
            self.assertFalse((self.path / 'record-work.json').exists())
        other = self.path.parent / ('f' * 64)
        other.mkdir()
        mailbox_jobs.save_worker_work(Record(self.repo), other, self.item,
                                      {'ok': True}, True)
        self.assertFalse((other / 'record-work.json').exists())

    def test_saturated_or_malformed_counter_is_unavailable(self):
        from house import record_work
        for state in [(record_work.LIMIT, 0, 0, 0), ('broken',), None]:
            observed = Record(self.repo)
            observed._record_work = state
            if isinstance(state, tuple) and len(state) == 4:
                record_work.bump(observed, 0)
            mailbox_jobs.save_worker_work(observed, self.path, self.item, {'ok': True}, True)
            self.assertIsNone(mailbox_jobs.read(self.path / 'record-work.json')['record_work'])

    def test_diagnostic_symlink_cannot_touch_another_file_or_reject_action(self):
        target = self.root / 'unrelated.txt'
        target.write_text('preserve me')
        (self.path / 'record-work.json').symlink_to(target)
        self.assertEqual(0, self.invoke())
        self.assertTrue(mailbox_jobs.read(self.path / 'result.json')['ok'])
        self.assertEqual('preserve me', target.read_text())
        self.assertTrue((self.path / 'record-work.json').is_symlink())

    def test_invalid_attempt_identity_or_boolean_never_becomes_evidence(self):
        for started in [None, True, -1, float('nan'), float('inf'), 'private text']:
            item = dict(self.item, started_at=started)
            mailbox_jobs.save_worker_work(Record(self.repo), self.path, item, {'ok': True}, True)
            self.assertFalse((self.path / 'record-work.json').exists())
        mailbox_jobs.save_worker_work(Record(self.repo), self.path, self.item,
                                      {'ok': 'private text'}, True)
        self.assertFalse((self.path / 'record-work.json').exists())

    def completed_observation(self):
        self.assertEqual(0, self.invoke())
        response, work = self.values()
        mailbox_jobs.complete(self.record, self.item, response)
        return work

    def test_reader_returns_only_the_exact_completed_worker_attempt(self):
        work = self.completed_observation()
        self.assertEqual(work, mailbox_jobs.worker_work(self.record, self.job))
        for field, value in [('pgid', self.item['pgid'] + 1),
                             ('started_at', self.item['started_at'] + 1),
                             ('runtime_sha256', 'a' * 64), ('status', 'running')]:
            changed = dict(self.item, **{field: value})
            mailbox_jobs.write(self.path / 'job.json', changed)
            self.assertIsNone(mailbox_jobs.worker_work(self.record, self.job))
        mailbox_jobs.write(self.path / 'job.json', self.item)
        self.assertEqual(work, mailbox_jobs.worker_work(self.record, self.job))

    def test_reader_rejects_missing_null_extra_boolean_and_overflow_counts(self):
        work = self.completed_observation()
        from house import record_work
        invalid = [None, {}, dict(work['record_work'], read_calls=True),
                   dict(work['record_work'], read_calls=-1),
                   dict(work['record_work'], read_calls=record_work.LIMIT + 1),
                   dict(work['record_work'], extra=0)]
        for counts in invalid:
            mailbox_jobs.write(self.path / 'record-work.json', dict(work, record_work=counts))
            self.assertIsNone(mailbox_jobs.worker_work(self.record, self.job))
        (self.path / 'record-work.json').unlink()
        self.assertIsNone(mailbox_jobs.worker_work(self.record, self.job))

    def test_reader_rejects_wrong_schema_failed_response_and_unverified_runtime(self):
        work = self.completed_observation()
        for change in [dict(extra='unexpected'), dict(job='b' * 64),
                       dict(pid=True), dict(started_at=True), dict(runtime_verified=False),
                       dict(action_ok=False), dict(format='another format')]:
            mailbox_jobs.write(self.path / 'record-work.json', dict(work, **change))
            self.assertIsNone(mailbox_jobs.worker_work(self.record, self.job))
        mailbox_jobs.write(self.path / 'record-work.json', work)
        mailbox_jobs.write(self.path / 'result.json', {'ok': False, 'error': 'refused'})
        self.assertIsNone(mailbox_jobs.worker_work(self.record, self.job))

    def test_reader_refuses_oversize_or_symlinked_diagnostics_and_invalid_job_path(self):
        self.completed_observation()
        path = self.path / 'record-work.json'
        path.write_text(' ' * 4097)
        self.assertIsNone(mailbox_jobs.worker_work(self.record, self.job))
        path.unlink()
        target = self.root / 'private.txt'
        target.write_text('private')
        path.symlink_to(target)
        self.assertIsNone(mailbox_jobs.worker_work(self.record, self.job))
        for job in ['../private', 'a' * 65, None]:
            self.assertIsNone(mailbox_jobs.worker_work(self.record, job))

    def test_reader_refuses_metadata_or_result_changed_during_collection(self):
        self.completed_observation()
        original_read = mailbox_jobs.read
        for changed_name in ['job.json', 'result.json']:
            calls = []
            def changed(path):
                value = original_read(path)
                if path.name == changed_name:
                    calls.append(path)
                    if len(calls) == 2:
                        return dict(value, **({'pgid': value['pgid'] + 1}
                            if changed_name == 'job.json' else {'ok': False}))
                return value
            with patch('house.mailbox_jobs.read', side_effect=changed):
                self.assertIsNone(mailbox_jobs.worker_work(self.record, self.job))
