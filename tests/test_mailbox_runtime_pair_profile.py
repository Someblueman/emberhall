"""Executable archive binding, controlled-pair equality and refusal boundaries."""
import importlib.util
import json
import os
from unittest.mock import patch
from pathlib import Path
import tempfile
import unittest
import zipfile

PATH = Path(__file__).resolve().parents[1] / 'scripts/mailbox_runtime_pair_profile.py'
spec = importlib.util.spec_from_file_location('runtime_pair_profile', PATH)
profile = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profile)


class RuntimePairTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.archive = self.root / 'runtime.pyz'
        with zipfile.ZipFile(self.archive, 'w') as bundle:
            bundle.writestr('house/__init__.py', '# fixture\n')
        self.event = self.root / 'event.json'
        self.payload = dict(events=[dict(op='renovation-install', sequence=123, data=dict(
            runtime_sha256=profile.sha(self.archive.read_bytes()), proposal='fixture',
            protected_files={'house/__init__.py': profile.sha(b'# fixture\n')}))])
        self.save()

    def save(self):
        self.event.write_text(json.dumps(self.payload))

    def test_exact_archive_and_manifest_bind_before_execution(self):
        result = profile.authenticate(self.archive, self.event)
        self.assertEqual(result['sequence'], 123)
        self.assertEqual(result['modules'], self.payload['events'][0]['data']['protected_files'])
        self.assertIn('independently', result['provenance'])

    def test_archive_digest_mismatch_is_refused(self):
        self.archive.write_bytes(b'not executable archive')
        with self.assertRaisesRegex(ValueError, 'digest differs'):
            profile.authenticate(self.archive, self.event)

    def test_partial_module_manifest_is_refused(self):
        with zipfile.ZipFile(self.archive, 'a') as bundle:
            bundle.writestr('house/extra.py', '# unexpected\n')
        self.payload['events'][0]['data']['runtime_sha256'] = profile.sha(self.archive.read_bytes())
        self.save()
        with self.assertRaisesRegex(ValueError, 'coverage differs'):
            profile.authenticate(self.archive, self.event)

    def test_wrong_module_bytes_are_refused(self):
        self.payload['events'][0]['data']['protected_files']['house/__init__.py'] = '0' * 64
        self.save()
        with self.assertRaisesRegex(ValueError, 'module differs'):
            profile.authenticate(self.archive, self.event)

    def test_non_install_event_and_multiple_events_are_refused(self):
        self.payload['events'][0]['op'] = 'say'
        self.save()
        with self.assertRaisesRegex(ValueError, 'installation event'):
            profile.authenticate(self.archive, self.event)
        self.payload['events'] *= 2
        self.save()
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            profile.authenticate(self.archive, self.event)

    def test_duplicate_fields_and_nonfinite_values_are_refused(self):
        for raw in ('{"events":[],"events":[]}', '{"value":NaN}'):
            self.event.write_text(raw)
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                profile.bounded_json(self.event)

    def test_symlink_input_is_refused(self):
        link = self.root / 'link.json'
        link.symlink_to(self.event)
        with self.assertRaisesRegex(ValueError, 'regular JSON'):
            profile.authenticate(self.archive, link)

    def test_existing_house_cannot_be_an_internal_fixture_root(self):
        with self.assertRaisesRegex(ValueError, 'disposable root'):
            profile.fixture_context(self.root, '1' * 32)
        with self.assertRaisesRegex(ValueError, 'disposable root'):
            profile.fixture_context(Path.cwd(), '1' * 32)

    def test_fixture_marker_token_is_required(self):
        with tempfile.TemporaryDirectory(prefix='house-runtime-pair-') as directory:
            root = Path(directory).resolve()
            (root / 'fixture.json').write_text(json.dumps({'token': '1' * 32}))
            with self.assertRaisesRegex(ValueError, 'fixture token'):
                profile.fixture_context(root, '2' * 32)
            self.assertEqual(profile.fixture_context(root, '1' * 32)[0], root)

    def trials(self):
        return [dict(pair=pair, scenario=scenario, mode=mode,
                     initial_journal_head='same-head', events_sha256='same-events', after=10,
                     output_hashes=['same'] * 8,
                     phases=[dict(name=n, workload_sha256='fixed', raises=False) for n in profile.PHASES],
                     responses_equal_expected=True, authority_refused=True,
                     unchanged_journal=True, phase_deadline_pass=True, counter_observer_agrees=True,
                     all_record_work=dict(read_calls=11, ref_checks=41,replay_apply_attempts=0,append_apply_attempts=0),
                     independently_counted_tick_applies=0, observed_record_count=1,
                     coordinator_record_work=dict(read_calls=11, ref_checks=41,replay_apply_attempts=0,append_apply_attempts=0),
                     complete_tick_traces=[dict(dropped=0,trace_faulted=False,
                         root_work=dict(read_calls=11,ref_checks=41,replay_apply_attempts=0,append_apply_attempts=0),
                         failed_phases=['publication'] if scenario=='failed-publication' else [])],
                     median_response_seconds=2. if mode=='baseline' else 1.)
                for pair in range(2) for scenario in ('normal','failed-publication')
                for mode in ('baseline','current')]

    def summary(self, trials):
        return profile.summarize({}, dict(journal_head='same-head', events_sha256='same-events',sequence=10),
                                 trials,dict(pairs=2))

    def test_matched_pair_only_produces_fixture_ratio(self):
        result = self.summary(self.trials())
        self.assertEqual(result['baseline_over_current'],2.)
        self.assertTrue(result['matched_executable_workload'])
        self.assertFalse(result['live_acceptance'])
        self.assertIsNone(result['whole_system_zero_replay'])

    def test_all_record_counts_do_not_hide_missing_or_invalid_observations(self):
        valid = dict(read_calls=1, ref_checks=2, replay_apply_attempts=3, append_apply_attempts=0)
        self.assertEqual(profile.total_record_work([valid, valid]),
                         {k: 2*v for k,v in valid.items()})
        for bad in (None, {}, {**valid, 'read_calls': True}, {**valid, 'ref_checks': -1}):
            self.assertIsNone(profile.total_record_work([valid, bad]))
        self.assertIsNone(profile.total_record_work([]))
        for counts, observed in ((None, 0), (valid, 0), (valid, True)):
            trials = self.trials()
            trials[0].update(all_record_work=counts, independently_counted_tick_applies=observed)
            result = self.summary(trials)
            self.assertFalse(result['controls_pass'])
            self.assertIsNone(result['baseline_over_current'])
            self.assertFalse(result['all_record_zero_apply']['baseline'])

    def test_changed_history_cursor_output_or_workload_withholds_ratio(self):
        for field, value in (('initial_journal_head','changed'), ('events_sha256','changed'),
                             ('after',11), ('output_hashes',['changed']),
                             ('phases',[dict(name='changed',workload_sha256='fixed',raises=False)])):
            trials=self.trials()
            trials[0][field]=value
            with self.subTest(field=field):
                result=self.summary(trials)
                self.assertFalse(result['controls_pass'])
                self.assertFalse(result['matched_executable_workload'])
                self.assertIsNone(result['baseline_over_current'])

    def test_missing_or_duplicate_mode_pair_is_refused(self):
        trials=self.trials()
        with self.assertRaisesRegex(ValueError,'incomplete runtime pair'):
            self.summary(trials[:-1])
        trials[-1]['mode']='baseline'
        with self.assertRaisesRegex(ValueError,'incomplete runtime pair'):
            self.summary(trials)

    def test_authority_or_journal_failure_withholds_ratio(self):
        for field in ('authority_refused','unchanged_journal','responses_equal_expected'):
            trials=self.trials(); trials[0][field]=False
            result=self.summary(trials)
            self.assertFalse(result['controls_pass'])
            self.assertIsNone(result['baseline_over_current'])

    def test_missed_phase_deadline_is_not_future_time_bound(self):
        trials=self.trials(); trials[0]['phase_deadline_pass']=False
        result=self.summary(trials)
        self.assertFalse(result['phase_deadline_pass'])
        self.assertFalse(result['live_acceptance'])
        self.assertIn('no wall-time bound', result['limits'])

    def test_faulty_trace_or_counter_observer_withholds_ratio(self):
        for fault in ('dropped', 'trace_faulted', 'observer', 'unexpected_failure', 'missing_trace'):
            trials=self.trials()
            if fault=='observer':
                trials[0]['counter_observer_agrees']=False
            elif fault=='unexpected_failure':
                trials[0]['complete_tick_traces'][0]['failed_phases']=['inbox']
            elif fault=='missing_trace':
                trials[0]['complete_tick_traces']=[]
            else:
                trials[0]['complete_tick_traces'][0][fault]=1
            with self.subTest(fault=fault):
                result=self.summary(trials)
                self.assertFalse(result['controls_pass'])
                self.assertIsNone(result['baseline_over_current'])

    def test_unavailable_and_nonzero_counters_do_not_become_zero(self):
        for counts in (None,dict(read_calls=11,ref_checks=41,replay_apply_attempts=1,append_apply_attempts=0)):
            trials=self.trials();trials[0]['coordinator_record_work']=counts
            result=self.summary(trials)
            self.assertFalse(result['warm_coordinator_zero_apply'])
            self.assertIsNone(result['whole_system_zero_replay'])

    def test_real_isolated_archives_execute_tick_and_authority_refusal(self):
        # A synthetic manifest is a test control, never canonical authentication.
        source=PATH.parents[1]
        archive=self.root/'actual-fixture.pyz'
        modules={}
        with zipfile.ZipFile(archive,'w') as bundle:
            for file in sorted((source/'house').glob('*.py')):
                name='house/'+file.name
                raw=file.read_bytes(); modules[name]=profile.sha(raw)
                bundle.writestr(name,raw)
        payload=dict(events=[dict(op='renovation-install',sequence=1,data=dict(
            runtime_sha256=profile.sha(archive.read_bytes()),protected_files=modules))])
        event=self.root/'actual-event.json';event.write_text(json.dumps(payload))
        result=profile.profile(archive,event,archive,event,events=0,pairs=2,rounds=1)
        self.assertTrue(result['controls_pass'])
        self.assertTrue(result['matched_executable_workload'])
        self.assertTrue(result['phase_deadline_pass'])
        self.assertTrue(result['warm_coordinator_zero_apply'])
        self.assertEqual(len(result['trials']),8)
        for trial in result['trials']:
            self.assertEqual(trial['independently_counted_tick_applies'],0)
            self.assertTrue(trial['authority_refused'])
            self.assertGreater(trial['cold_record_work']['replay_apply_attempts'],0)
            self.assertEqual(len(trial['trace_batches']),1)
            self.assertEqual(len(trial['requests']),8)
            self.assertEqual(trial['coordinator_record_work'],trial['complete_tick_traces'][0]['root_work'])
            self.assertEqual(trial['all_record_work']['replay_apply_attempts'], 0)
            self.assertTrue(profile.all_record_counter_agrees(trial))

    def test_real_cold_dispatch_counts_new_readers_without_changing_root_scope(self):
        import subprocess
        source = PATH.parents[1]
        archives, envelopes = {}, {}
        for mode in ('baseline', 'current'):
            archive = self.root / (mode + '-scope.pyz')
            modules = {}
            with zipfile.ZipFile(archive, 'w') as bundle:
                for file in sorted((source / 'house').glob('*.py')):
                    name = 'house/' + file.name
                    raw = (subprocess.check_output(['git', 'show', '35ad0bb6:' + name])
                           if mode == 'baseline' and file.name in ('__main__.py', 'mailbox.py')
                           else file.read_bytes())
                    modules[name] = profile.sha(raw)
                    bundle.writestr(name, raw)
            event = self.root / (mode + '-scope.json')
            event.write_text(json.dumps(dict(fixture_only=True, events=[dict(
                op='renovation-install', sequence=1, data=dict(
                    runtime_sha256=profile.sha(archive.read_bytes()), protected_files=modules))])))
            archives[mode], envelopes[mode] = archive, event
        result = profile.profile(archives['baseline'], envelopes['baseline'],
                                 archives['current'], envelopes['current'], events=0, pairs=2, rounds=1)
        self.assertTrue(result['controls_pass'])
        self.assertTrue(result['phase_deadline_pass'])
        self.assertTrue(result['matched_executable_workload'])
        self.assertEqual(result['all_record_zero_apply'], {'baseline': False, 'current': True})
        self.assertFalse(result['live_acceptance'])
        for trial in result['trials']:
            self.assertTrue(trial['authority_refused'])
            self.assertTrue(profile.all_record_counter_agrees(trial))
            self.assertEqual(trial['coordinator_record_work']['replay_apply_attempts'], 0)
            self.assertEqual(trial['coordinator_record_work'], trial['complete_tick_traces'][0]['root_work'])
            if trial['mode'] == 'baseline':
                self.assertGreater(trial['observed_record_count'], 1)
                self.assertGreater(trial['all_record_work']['replay_apply_attempts'], 0)
            else:
                self.assertEqual(trial['all_record_work']['replay_apply_attempts'], 0)

    def test_invalid_current_archive_prevents_all_execution(self):
        event=self.root/'bad-current-event.json'
        payload=json.loads(self.event.read_text())
        payload['events'][0]['data']['runtime_sha256']='0'*64
        event.write_text(json.dumps(payload))
        with patch.object(profile,'run_child') as child, self.assertRaises(ValueError):
            profile.profile(self.archive,self.event,self.archive,event)
        child.assert_not_called()

    def test_existing_output_is_preserved_before_any_archive_execution(self):
        import subprocess
        import sys
        output=self.root/'preserved.json';output.write_text('earlier witness\n')
        result=subprocess.run([sys.executable,str(PATH),'--baseline',str(self.archive),
            '--baseline-event',str(self.event),'--current',str(self.archive),
            '--current-event',str(self.event),'--output',str(output)],capture_output=True,text=True)
        self.assertEqual(result.returncode,2)
        self.assertIn('fresh output',result.stderr)
        self.assertEqual(output.read_text(),'earlier witness\n')

    def test_quiet_room_is_serviced_beside_saturated_room(self):
        import shutil
        source=PATH.parents[1]
        with tempfile.TemporaryDirectory(prefix='house-runtime-pair-') as directory:
            root=Path(directory).resolve(); archive=root/'runtime-current.pyz'
            with zipfile.ZipFile(archive,'w') as bundle:
                for file in sorted((source/'house').glob('*.py')):
                    bundle.writestr('house/'+file.name,file.read_bytes())
            token='7'*32
            config=dict(token=token,events=0,rounds=1,burst=33,rooms=2,
                        installations={'current':{'runtime_sha256':profile.sha(archive.read_bytes())}})
            (root/'fixture.json').write_text(json.dumps(config))
            profile.run_child(PATH,'seed',root,token,'current')
            shutil.copytree(root/'template',root/'trial-0-current-failed-publication')
            result=profile.run_child(PATH,'trial',root,token,'current','failed-publication')
        self.assertFalse(result['phase_deadline_pass'])
        self.assertGreater(result['unanswered_at_tick_end'],0)
        self.assertTrue(result['quiet_room_phase_deadline_pass'])
        self.assertTrue(result['quiet_room_responses_equal_expected'])
        self.assertIsNone(result['authority_refused'])
        self.assertIsNone(result['responses_equal_expected'])
        self.assertTrue(result['unchanged_journal'])
        self.assertEqual(result['coordinator_record_work']['replay_apply_attempts'],0)
        self.assertEqual(result['complete_tick_traces'][0]['failed_phases'],['publication'])

    def test_inherited_git_redirects_cannot_escape_fixture(self):
        with patch.dict(os.environ,{'GIT_DIR':'/outside/metadata','GIT_WORK_TREE':'/outside',
                                  'GIT_CONFIG_COUNT':'1','GIT_CONFIG_KEY_0':'core.worktree',
                                  'GIT_CONFIG_VALUE_0':'/outside','NATIVE_SANDBOX':'keep'}):
            env=profile.fixture_environment()
        self.assertNotIn('GIT_DIR',env)
        self.assertNotIn('GIT_WORK_TREE',env)
        self.assertNotIn('GIT_CONFIG_COUNT',env)
        self.assertEqual(env['GIT_ALLOW_PROTOCOL'],'file')
        self.assertEqual(env['NATIVE_SANDBOX'],'keep')

    def test_invalid_workload_is_refused_before_archive_reads(self):
        for options in (dict(events=-1),dict(pairs=1),dict(rounds=0),dict(events=True),dict(burst=0),dict(burst=41),dict(rooms=0),dict(rooms=4)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                profile.profile(Path('missing'),Path('missing'),Path('missing'),Path('missing'),**options)


if __name__=='__main__':
    unittest.main()
