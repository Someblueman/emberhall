"""Exact joins and honest gaps for the offline worker observer consumer."""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('worker_witness', ROOT / 'scripts/mailbox_worker_witness.py')
witness = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(witness)
RUNTIME = 'e' * 64


def fixture(request_key='b'*64, pid=24, started=100.):
    run = 'a'*32
    argv = ['council', '--as', 'fixture-resident', 'status']
    requestid = 'mailbox-' + run + '-' + request_key
    jobid = hashlib.sha256(requestid.encode()).hexdigest()
    result = {'ok': True, 'result': {'private': 'DO-NOT-OUTPUT'}}
    job = dict(id=jobid, run=run, argv=argv, requestid=requestid, status='done',
               runtime_sha256=RUNTIME, pgid=pid, started_at=started)
    response = dict(id=request_key, sha256=hashlib.sha256(
        json.dumps(argv, separators=(',', ':')).encode()).hexdigest(), **result)
    counts = dict(read_calls=2, ref_checks=4, replay_apply_attempts=70000,
                  append_apply_attempts=0)
    observation = dict(format='house-worker-record-work-v1', job=jobid, pid=pid,
                       started_at=started, runtime_sha256=RUNTIME,
                       runtime_verified=True, action_ok=True, record_work=counts)
    row = dict(request=dict(version=1, id=request_key, argv=argv), response=response,
               job=job, result=result, observation=observation)
    return dict(version=1, run=run, attempts=[row])


class WorkerWitnessTests(unittest.TestCase):
    def test_nonzero_cold_replay_survives_and_private_payload_is_not_exported(self):
        data = fixture(); before = copy.deepcopy(data)
        out = witness.analyze(data, RUNTIME)
        self.assertEqual(70000, out['attempts'][0]['record_work']['replay_apply_attempts'])
        self.assertEqual((1, 0), (out['observed'], out['unavailable']))
        self.assertFalse(out['all_selected_workers_observed_zero_apply'])
        self.assertIsNone(out['whole_system_zero_replay'])
        self.assertFalse(out['milestone_acceptance'])
        self.assertNotIn('DO-NOT-OUTPUT', json.dumps(out))
        self.assertEqual(before, data)
        out['attempts'][0]['record_work']['read_calls'] = 99
        self.assertEqual(before, data)

    def test_zero_is_only_for_all_selected_successful_observed_attempts(self):
        data = fixture(); data['attempts'][0]['observation']['record_work']['replay_apply_attempts'] = 0
        self.assertTrue(witness.analyze(data, RUNTIME)['all_selected_workers_observed_zero_apply'])
        data['attempts'].append(fixture('c'*64, 25)['attempts'][0])
        data['attempts'][1]['observation'] = None
        out = witness.analyze(data, RUNTIME)
        self.assertEqual((1, 1), (out['observed'], out['unavailable']))
        self.assertFalse(out['all_selected_workers_observed_zero_apply'])

    def test_missing_null_and_malformed_observations_remain_unknown(self):
        for observation in [None, {}, {'format': 'unknown'}]:
            with self.subTest(observation=observation):
                data = fixture(); data['attempts'][0]['observation'] = observation
                self.assertEqual(1, witness.analyze(data, RUNTIME)['unavailable'])
        for counts in [None, {}, dict(read_calls=True, ref_checks=4, replay_apply_attempts=0,
                                     append_apply_attempts=0)]:
            data = fixture(); data['attempts'][0]['observation']['record_work'] = counts
            self.assertEqual(1, witness.analyze(data, RUNTIME)['unavailable'])

    def test_stale_runtime_pid_launch_and_action_flags_are_unavailable(self):
        for field, value in [('job', 'c'*64), ('pid', 99), ('pid', True),
                             ('started_at', 101.), ('started_at', True),
                             ('runtime_sha256', 'c'*64), ('runtime_verified', False),
                             ('runtime_verified', 1), ('action_ok', False),
                             ('format', 'other')]:
            with self.subTest(field=field, value=value):
                data = fixture(); data['attempts'][0]['observation'][field] = value
                out = witness.analyze(data, RUNTIME)
                self.assertEqual(0, out['observed'])
                self.assertNotIn('record_work', out['attempts'][0])

    def test_invalid_counter_range_schema_and_types_never_become_zero(self):
        for value in [-1, 2**63, True, 1.0, '0']:
            data = fixture(); data['attempts'][0]['observation']['record_work']['read_calls'] = value
            self.assertEqual(1, witness.analyze(data, RUNTIME)['unavailable'])
        data = fixture(); data['attempts'][0]['observation']['record_work']['extra'] = 0
        self.assertEqual(1, witness.analyze(data, RUNTIME)['unavailable'])

    def test_failed_incomplete_duplicate_and_absent_results_are_unavailable(self):
        for status in ['queued', 'running']:
            data = fixture(); row = data['attempts'][0]
            row['job']['status'] = status; row['result'] = row['response'] = None
            self.assertEqual(1, witness.analyze(data, RUNTIME)['unavailable'])
        for result in [None, {}, {'ok': False, 'error': 'PRIVATE-ERROR'}]:
            data = fixture(); data['attempts'][0]['result'] = result
            out = witness.analyze(data, RUNTIME)
            self.assertEqual(1, out['unavailable'])
            self.assertNotIn('PRIVATE-ERROR', json.dumps(out))
        data = fixture(); data['attempts'][0]['job']['duplicate_of'] = 'c'*64
        self.assertEqual(1, witness.analyze(data, RUNTIME)['unavailable'])
        data = fixture(); row = data['attempts'][0]
        row['result']['result'] = row['response']['result'] = {'status': 'in-progress'}
        self.assertEqual(1, witness.analyze(data, RUNTIME)['unavailable'])

    def test_boolean_job_process_identity_cannot_equal_numeric_observation(self):
        data = fixture(pid=1); data['attempts'][0]['job']['pgid'] = True
        self.assertEqual(1, witness.analyze(data, RUNTIME)['unavailable'])

    def test_request_run_job_hash_argument_and_installation_mismatches_refuse(self):
        for field, value in [('id', 'c'*64), ('run', 'c'*32), ('requestid', 'other'),
                             ('argv', ['council', 'status']), ('runtime_sha256', 'c'*64)]:
            data = fixture(); data['attempts'][0]['job'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError): witness.analyze(data, RUNTIME)
        data = fixture(); data['attempts'][0]['request']['argv'] = ['read']
        with self.assertRaises(ValueError): witness.analyze(data, RUNTIME)

    def test_changed_response_identity_fingerprint_and_body_refuse(self):
        for field, value in [('id', 'c'*64), ('sha256', 'c'*64), ('ok', 1),
                             ('result', {'private': 'DIFFERENT'})]:
            data = fixture(); data['attempts'][0]['response'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError): witness.analyze(data, RUNTIME)
        # Python equality treats True and 1 alike; the byte-level result join must not.
        data = fixture(); data['attempts'][0]['response']['result'] = True
        data['attempts'][0]['result']['result'] = 1
        with self.assertRaises(ValueError): witness.analyze(data, RUNTIME)

    def test_duplicate_request_and_worker_instance_refuse_double_counting(self):
        data = fixture(); data['attempts'].append(copy.deepcopy(data['attempts'][0]))
        with self.assertRaises(ValueError): witness.analyze(data, RUNTIME)
        data = fixture(); data['attempts'].append(fixture('c'*64)['attempts'][0])
        with self.assertRaises(ValueError): witness.analyze(data, RUNTIME)
        data['attempts'][1]['observation']['started_at'] = data['attempts'][1]['job']['started_at'] = 101.
        self.assertEqual(2, witness.analyze(data, RUNTIME)['observed'])

    def test_projection_limits_and_nonfinite_values_refuse(self):
        for data in [None, {}, dict(version=True, run='a'*32, attempts=[]),
                     dict(version=1, run='a'*32, attempts=[]),
                     dict(version=1, run='a'*32, attempts=fixture()['attempts']*33)]:
            with self.subTest(data=str(data)[:50]), self.assertRaises(ValueError): witness.analyze(data, RUNTIME)
        data = fixture(); data['attempts'][0]['observation']['started_at'] = float('nan')
        with self.assertRaises(ValueError): witness.analyze(data, RUNTIME)

    def test_cli_roundtrip_preserves_input_and_existing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); source, target = root/'input.json', root/'out.json'
            source.write_text(json.dumps(fixture()))
            raw = source.read_bytes()
            command = [sys.executable, str(ROOT/'scripts/mailbox_worker_witness.py'),
                       str(source), '--runtime-sha256', RUNTIME, '--output', str(target)]
            run = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(0, run.returncode, run.stderr)
            report = json.loads(target.read_text())
            self.assertEqual(hashlib.sha256(raw).hexdigest(), report['input_sha256'])
            self.assertNotIn('DO-NOT-OUTPUT', target.read_text())
            old = target.read_bytes()
            self.assertEqual(2, subprocess.run(command, capture_output=True).returncode)
            self.assertEqual(old, target.read_bytes()); self.assertEqual(raw, source.read_bytes())

    def test_loader_refuses_symlink_fifo_oversize_duplicate_and_nonfinite_json(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); source = root/'input'
            for raw in ['{"a":1,"a":2}', '{"a":NaN}', 'x'*(witness.LIMIT+1)]:
                source.write_text(raw)
                with self.assertRaises(ValueError): witness.load(source)
            link = root/'link'; link.symlink_to(source)
            with self.assertRaises(OSError): witness.load(link)
            fifo = root/'fifo'; os.mkfifo(fifo)
            with self.assertRaises(ValueError): witness.load(fifo)

    def test_cli_never_replaces_symlink_target_or_echoes_invalid_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); source, target, link = root/'input', root/'target', root/'link'
            source.write_text(json.dumps(fixture())); target.write_text('preserve')
            link.symlink_to(target)
            command = [sys.executable, str(ROOT/'scripts/mailbox_worker_witness.py'),
                       str(source), '--runtime-sha256', RUNTIME, '--output', str(link)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(2, result.returncode)
            self.assertEqual('preserve', target.read_text())
            self.assertTrue(link.is_symlink())
            source.write_text('{"PRIVATE-ERROR-BODY":NaN}')
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(2, result.returncode)
            self.assertNotIn('PRIVATE-ERROR-BODY', result.stdout+result.stderr)

    def test_real_worker_schema_and_reader_agree_on_nonzero_replay(self):
        # Reuse disposable fixture construction, never a canonical journal.
        from tests.test_mailbox_worker_work import WorkerWorkTests
        from house import mailbox_jobs
        context = WorkerWorkTests('test_cold_worker_counts_match_actual_interpreter_calls')
        context.setUp(); self.addCleanup(context.doCleanups)
        data = fixture(); row = data['attempts'][0]; data['run'] = context.run
        argv = ['council', '--as', context.resident, 'status']
        requestid = 'mailbox-' + context.run + '-' + row['request']['id']
        job = mailbox_jobs.enqueue(context.record, context.run, argv, requestid)
        context.path = context.private/'jobs'/job
        context.item = mailbox_jobs.read(context.path/'job.json')
        context.item.update(status='running', pgid=os.getpid(), started_at=100.)
        mailbox_jobs.write(context.path/'job.json', context.item)
        context.job = job
        self.assertEqual(0, context.invoke())
        result, observation = context.values()
        mailbox_jobs.complete(context.record, context.item, result)
        accepted = mailbox_jobs.worker_work(context.record, job)
        self.assertEqual(observation, accepted)
        row.update(job=mailbox_jobs.read(context.path/'job.json'), result=result, observation=accepted)
        row['request']['argv'] = argv
        row['response'] = dict(id=row['request']['id'], ok=True, result=result['result'],
            sha256=hashlib.sha256(json.dumps(argv, separators=(',', ':')).encode()).hexdigest())
        out = witness.analyze(data, context.item['runtime_sha256'])
        self.assertEqual(1, out['observed'])
        self.assertGreater(out['attempts'][0]['record_work']['replay_apply_attempts'], 0)
        self.assertFalse(out['all_selected_workers_observed_zero_apply'])

    def test_actual_fixture_client_worker_and_response_join_without_adaptation(self):
        from tests.test_mailbox_jobs import JobTests
        from house import mailbox, mailbox_jobs
        context = JobTests('test_jobs_use_pinned_code_and_client_ignores_workspace_module_shadows')
        context.setUp(); self.addCleanup(context.doCleanups)
        context.arrive()
        process = context.start('council', '--as', context.resident,
                                '--request', 'witness-fixture', 'status')
        deadline = time.monotonic()+10
        while not mailbox_jobs.jobs(context.record):
            self.assertLess(time.monotonic(), deadline)
            mailbox.service(context.record, context.private, context.run)
            time.sleep(.01)
        jobs = mailbox_jobs.jobs(context.record)
        self.assertEqual(1, len(jobs))
        job = jobs[0]
        request_key = job['requestid'].rsplit('-', 1)[1]
        request = json.loads((context.requests/(request_key+'.json')).read_text())
        # Launch and finish the real worker without the host-wide recovery `ps`
        # inventory, which the native sandbox forbids. Recovery is not under test.
        processes = {}
        self.assertTrue(mailbox_jobs.start(context.record, job, 'worker', processes))
        child = processes[job['id']]
        self.addCleanup(lambda: child.kill() if child.poll() is None else None)
        self.assertEqual(0, child.wait(timeout=15))
        path = context.private/'jobs'/job['id']
        mailbox_jobs.complete(context.record, job, mailbox_jobs.read(path/'result.json'))
        mailbox.service(context.record, context.private, context.run)
        output, errors = process.communicate(timeout=5)
        self.assertEqual(0, process.returncode, (output, errors))
        row = dict(request=request,
                   response=json.loads((context.responses/(request_key+'.json')).read_text()),
                   job=job, result=mailbox_jobs.read(path/'result.json'),
                   observation=mailbox_jobs.read(path/'record-work.json'))
        # Every input object is the real saved fixture object; no invented result fields.
        data = dict(version=1, run=context.run, attempts=[row])
        out = witness.analyze(data, job['runtime_sha256'])
        self.assertEqual(1, out['observed'])
        self.assertEqual(mailbox_jobs.worker_work(context.record, job['id'])['record_work'],
                         out['attempts'][0]['record_work'])
        self.assertGreater(out['attempts'][0]['record_work']['replay_apply_attempts'], 0)
