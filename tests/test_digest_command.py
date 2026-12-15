"""The real journal command and fixed native mailbox, without acknowledged reads."""
import copy
import inspect
import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from house import digest as digest_module
from house import mailbox, maintenance
from house.__main__ import parser, run as dispatch_run
from house.digest import build_digest, format_markdown
from house.record import Record
from tests.support import HouseCase
from tests.test_mailbox import MailboxCase
from tests import test_owner_maintenance
from tests.test_small_status import fixture as status_fixture


class DigestCommandTests(HouseCase):
    def test_bounded_pages_equal_raw_read_and_leave_record_unchanged(self):
        self.task()
        self.record.append('say', 'bob', {'text': 'I will finish work. ' + 'x' * 400})
        before = self.record.read()
        page = self.cli('read', '--as', 'alice', '--after', '2', '--limit', '2')
        digest = self.cli('digest', '--as', 'alice', '--after', '2', '--limit', '2')
        for key, value in build_digest([page]).items():
            self.assertEqual(digest[key], value)
        self.assertEqual(digest['cursor']['event_count'], 2)
        self.assertTrue(digest['cursor']['has_more'])
        self.assertEqual(digest['source'], {'journal_head': before[2], 'after': 2})
        following = self.cli('digest', '--as', 'alice', '--after', '4', '--limit', '2')
        self.assertFalse(following['cursor']['has_more'])
        self.assertEqual(following['statements'][0]['sequence'], 5)
        self.assertEqual(len(following['statements'][0]['detail']), 240)
        self.assertEqual(self.record.read(), before)

    def test_live_cli_digest_separates_telemetry_and_surfaces_lessons(self):
        self.record.append('arrive', 'watch-keeper', {'name': 'Watch keeper'})
        self.record.append('say', 'watch-keeper', {'text': 'house-assignment-v1 {"run": "r1", "reason": "balanced"}'})
        self.record.append(
            'learn',
            'alice',
            {'lesson': 'l1', 'key': 'k1', 'claim': 'Keep telemetry out of speech.', 'evidence': 'Verified on live data.'},
        )
        self.record.append('review', 'bob', {'lesson': 'l1', 'evidence': 'Checked digest JSON.'})
        digest = self.cli('digest', '--as', 'alice', '--after', '3', '--limit', '10')
        self.assertEqual(digest['statements'], [])
        self.assertEqual(len(digest['telemetry']), 1)
        self.assertEqual(digest['telemetry'][0]['report_type'], 'house-assignment-v1')
        self.assertEqual([item['op'] for item in digest['lessons_and_reviews']], ['learn', 'review'])

    def test_default_is_actual_sleep_cursor_not_latest_and_empty_is_honest(self):
        self.record.append('sleep', 'alice', {'through': 3, 'note': 'Read founding and arrivals.'})
        self.record.append('wake', 'alice', {})
        before = self.record.read()
        digest = self.cli('digest', '--as', 'alice')
        self.assertEqual(digest['source']['after'], 3)
        self.assertEqual(digest['cursor']['event_count'], 2)
        empty = self.cli('digest', '--as', 'alice', '--after', '5')
        self.assertEqual(empty['cursor']['event_count'], 0)
        self.assertEqual(empty['cursor']['through'], 5)
        self.assertFalse(empty['cursor']['has_more'])
        self.assertEqual(self.record.read(), before)

    def test_invalid_bounds_and_missing_default_identity_fail_read_only(self):
        before = self.record.read()
        for tail in [('--after', '-1'), ('--after', '4'), ('--limit', '0'), ('--limit', '201')]:
            self.cli('digest', '--as', 'alice', *tail, success=False)
        self.cli('digest', '--as', 'unknown', success=False)
        self.assertEqual(self.record.read(), before)

    def test_brief_keeps_each_event_and_flags_by_sequence_without_repeating_detail(self):
        self.task()
        self.record.append('say', 'bob', {'text': 'Failed\nwith details.'})
        self.record.append('wake', 'alice', {})
        before = self.record.read()
        full = self.cli('digest', '--as', 'alice', '--after', '3', '--limit', '2')
        brief = self.cli('digest', '--as', 'alice', '--after', '3', '--limit', '2', '--brief')
        self.assertEqual(brief['source'], full['source'])
        self.assertEqual(brief['cursor'], full['cursor'])
        self.assertEqual(brief['limitations'], full['limitations'])
        self.assertEqual(set(brief['groups']), {'claims_and_tasks', 'statements'})
        self.assertTrue(brief['groups']['claims_and_tasks'][0].startswith('4 | task | alice | task='))
        self.assertEqual(brief['groups']['statements'], ['5 | say | bob | Failed with details.'])
        self.assertEqual(brief['flagged_sequences'], [5])

        following = self.cli(*shlex.split(brief['next']))
        self.assertEqual(following['groups'], {'other_operations': ['6 | wake | alice']})
        self.assertEqual(following['source']['after'], 5)
        self.assertIsNone(following['next'])
        exact = self.cli(*shlex.split(brief['read_exact'].replace('SEQUENCE', '5')))
        self.assertEqual(exact['event']['data']['text'], 'Failed\nwith details.')
        self.assertEqual(self.record.read(), before)


class DigestWakeSnapshotTests(HouseCase):
    def dispatch(self, *argv, record=None):
        return dispatch_run(
            parser().parse_args(['--repo', str(self.repo), *argv]),
            record=self.record if record is None else record,
        )

    def test_cli_digest_includes_wake_snapshot_sections_without_frame_snooping(self):
        from house.life import CONTROLLER

        self.record.append('arrive', CONTROLLER, {'name': 'Watch keeper'})
        self.record.append(
            'task', 'alice',
            {'task': 'ready-task', 'title': 'Ready work', 'description': 'Own a.py', 'ready': True},
        )
        self.record.append(
            'task', 'alice',
            {'task': 'unqueued-task', 'title': 'Not ready', 'description': 'Own b.py', 'ready': False},
        )
        self.record.append(
            'life', 'alice',
            {'kind': 'help', 'request': 'help-helper', 'task': 'ready-task',
             'reason': 'Please look at ready-task'},
        )
        self.record.append(
            'life', CONTROLLER,
            {'kind': 'run-start', 'run': 'run-helper', 'resident': 'helper-1',
             'agent': 'codex', 'model': 'gpt-6.1-sol', 'source_head': 'a' * 40,
             'workspace': 'residents/run-helper', 'policy_revision': 'fixture',
             'mode': 'work', 'help_request': 'help-helper'},
        )
        self.record.append('arrive', 'helper-1', {'name': 'Helper'})
        with patch.object(inspect, 'stack', side_effect=AssertionError('must not snoop caller frames')):
            digest = self.dispatch('digest', '--as', 'helper-1', '--after', '0', '--limit', '10')
        self.assertEqual(digest['ready']['remaining'], 0)
        self.assertEqual([row['id'] for row in digest['ready']['rows']], ['ready-task'])
        self.assertEqual(digest['ready']['rows'][0]['generation'], 0)
        self.assertEqual(digest['projects'], {'rows': [], 'remaining': 0})
        self.assertEqual(digest['help']['remaining'], 0)
        self.assertEqual([row['id'] for row in digest['help']['rows']], ['help-helper'])

    def test_digest_reuses_shared_cached_state_without_extra_read_state_copies(self):
        self.record.append(
            'task', 'alice',
            {'task': 'cached-task', 'title': 'Cached', 'description': 'Own c.py', 'ready': True},
        )
        with patch.object(self.record, 'read', side_effect=AssertionError('full read')), \
                patch.object(self.record, 'read_state', wraps=self.record.read_state) as read_state:
            first = self.dispatch('digest', '--as', 'alice', '--after', '0', '--limit', '5')
            second = self.dispatch('digest', '--as', 'alice', '--after', '0', '--limit', '5')
        self.assertEqual(first, second)
        self.assertEqual(read_state.call_count, 1)

        # If mailbox already cached the state snapshot at this head, digest makes 0 extra read_state calls.
        fresh = Record(self.repo)
        mailbox.state_snapshot(fresh)
        with patch.object(fresh, 'read', side_effect=AssertionError('full read')), \
                patch.object(fresh, 'read_state', side_effect=AssertionError('extra read_state')):
            third = self.dispatch('digest', '--as', 'alice', '--after', '0', '--limit', '5', record=fresh)
        self.assertEqual(third, first)

        # Mutating returned snapshot structures must not corrupt cached shared state.
        third['ready']['rows'].clear()
        fourth = self.dispatch('digest', '--as', 'alice', '--after', '0', '--limit', '5', record=fresh)
        self.assertEqual([row['id'] for row in fourth['ready']['rows']], ['cached-task'])

    def test_digest_retries_on_concurrent_head_change_for_single_head_consistency(self):
        real_read_page = self.record.read_page
        injected = False

        def advancing_read_page(*args, **kwargs):
            nonlocal injected
            page, head = real_read_page(*args, **kwargs)
            if not injected:
                injected = True
                # Another writer appends a ready task after read_page(head1) and before state_snapshot.
                Record(self.repo).append(
                    'task', 'bob',
                    {'task': 'concurrent-task', 'title': 'Added mid-read',
                     'description': 'Own d.py', 'ready': True},
                )
            return page, head

        with patch.object(self.record, 'read_page', side_effect=advancing_read_page) as rp:
            digest = self.dispatch('digest', '--as', 'alice', '--after', '0', '--limit', '20')

        _, events, current_head = self.record.read()
        self.assertEqual(rp.call_count, 2)
        self.assertEqual(digest['source']['journal_head'], current_head)
        self.assertEqual(digest['cursor']['latest'], len(events))
        self.assertEqual([row['id'] for row in digest['ready']['rows']], ['concurrent-task'])

    def test_offline_build_digest_stays_pure_even_with_record_and_state_in_caller_frame(self):
        self.record.append(
            'task', 'alice',
            {'task': 'offline-task', 'title': 'Task', 'description': 'Own e.py', 'ready': True},
        )
        page, _ = self.record.read_page('alice', after=0, limit=10)
        # Deliberately keep variables named record/state/args in caller scope to catch frame snooping.
        record = self.record
        state = self.record.read_state()
        args = parser().parse_args(['--repo', str(self.repo), 'digest', '--as', 'alice'])
        with patch.object(inspect, 'stack', side_effect=AssertionError('must not inspect stack')), \
                patch.object(record, 'read', side_effect=AssertionError('must not read record')), \
                patch.object(record, 'read_state', side_effect=AssertionError('must not read state')):
            offline = build_digest([page])
        self.assertIsNotNone(state)
        self.assertIsNotNone(args)
        for forbidden in ('ready', 'projects', 'help'):
            self.assertNotIn(forbidden, offline)

    def test_wake_snapshot_bounds_sections_and_project_tasks_with_accurate_remaining(self):
        state = status_fixture()
        # Add 9 project tasks (7 open/claimed + 1 done + 1 withdrawn), plus extra ready & help items.
        base = {'status': 'open', 'ready': True, 'title': 'Project slice', 'generation': 2,
                'owner': None, 'until': 0, 'token': 'secret-token', 'project': 'project'}
        state['tasks']['proj-open-ready-1'] = base | {'generation': 1}
        state['tasks']['proj-open-ready-2'] = base | {'generation': 2}
        state['tasks']['proj-expired-ready'] = base | {'status': 'claimed', 'owner': 'alice', 'until': 15, 'generation': 4}
        state['tasks']['proj-open-unready'] = base | {'ready': False, 'generation': 0}
        state['tasks']['proj-live-claimed-1'] = base | {'status': 'claimed', 'owner': 'alice', 'until': 50, 'generation': 5}
        state['tasks']['proj-live-claimed-2'] = base | {'status': 'claimed', 'owner': 'alice', 'until': 60, 'generation': 6}
        state['tasks']['proj-live-claimed-3'] = base | {'status': 'claimed', 'owner': 'alice', 'until': 70, 'generation': 7}
        state['tasks']['proj-done'] = base | {'status': 'done', 'generation': 8}
        state['tasks']['proj-withdrawn'] = base | {'status': 'withdrawn', 'generation': 9}
        for i in range(6):
            state['tasks'][f'extra-ready-{i}'] = {
                'status': 'open', 'ready': True, 'title': f'Extra ready {i}',
                'generation': i, 'owner': None, 'until': 0,
            }
            state['life']['requests'][f'help-{i}'] = {
                'status': 'pending', 'target_resident': 'bob',
                'reason': f'Pending help item {i}', 'task': 'ready',
            }

        snap = digest_module.build_wake_snapshot(state, 'bob', at=20)
        serialized = json.dumps(snap, indent=2).encode('utf-8')
        self.assertLessEqual(len(serialized) + 1, digest_module.WAKE_SNAPSHOT_MAX_BYTES)
        self.assertNotIn(b'secret-token', serialized)

        # Ready queue: ready(1) + expired(1) + proj-open-ready-1/2(2) + proj-expired-ready(1) + extra-ready-0..5(6) = 11
        self.assertLessEqual(len(snap['ready']['rows']), digest_module.WAKE_READY_LIMIT)
        self.assertEqual(len(snap['ready']['rows']) + snap['ready']['remaining'], 11)
        self.assertGreater(snap['ready']['remaining'], 0)

        # Active projects: 1 active project ('project'), excluding 'done'.
        self.assertEqual(snap['projects']['remaining'], 0)
        self.assertEqual(len(snap['projects']['rows']), 1)
        proj = snap['projects']['rows'][0]
        self.assertEqual(proj['id'], 'project')
        self.assertEqual(proj['title'], 'The Project')
        self.assertEqual(proj['milestone'], 'Run the instrument')
        self.assertEqual(proj['waiting_on_need'], 'open-need')
        # 7 open/claimed tasks on 'project' (done and withdrawn excluded), bounded by WAKE_PROJECT_TASKS_LIMIT.
        self.assertLessEqual(len(proj['open_tasks']), digest_module.WAKE_PROJECT_TASKS_LIMIT)
        self.assertEqual(len(proj['open_tasks']) + proj['open_tasks_remaining'], 7)
        self.assertGreater(proj['open_tasks_remaining'], 0)
        by_id = {task['id']: task for task in proj['open_tasks']}
        self.assertNotIn('proj-done', by_id)
        self.assertNotIn('proj-withdrawn', by_id)
        self.assertEqual(by_id['proj-expired-ready'], {
            'id': 'proj-expired-ready', 'status': 'claimed', 'generation': 4,
            'ready': True, 'expired': True, 'owner': 'alice',
        })
        self.assertEqual(by_id['proj-open-unready'], {
            'id': 'proj-open-unready', 'status': 'open', 'generation': 0,
            'ready': False, 'expired': False, 'owner': None,
        })

        # Help queue: 'help' + 'help-0'..'help-5' = 7
        self.assertLessEqual(len(snap['help']['rows']), digest_module.WAKE_HELP_LIMIT)
        self.assertEqual(len(snap['help']['rows']) + snap['help']['remaining'], 7)
        self.assertGreater(snap['help']['remaining'], 0)

    def test_wake_snapshot_respects_tight_byte_budget_and_keeps_remaining_accurate(self):
        state = status_fixture()
        for i in range(4):
            state['tasks'][f'proj-t-{i}'] = {
                'status': 'open', 'ready': True, 'title': f'Task {i}',
                'generation': i, 'owner': None, 'until': 0, 'project': 'project',
            }
        snap = digest_module.build_wake_snapshot(state, 'bob', at=20, max_bytes=900)
        self.assertLessEqual(len(json.dumps(snap, indent=2).encode('utf-8')) + 1, 900)
        self.assertEqual(len(snap['ready']['rows']) + snap['ready']['remaining'], 6)
        self.assertEqual(len(snap['projects']['rows']) + snap['projects']['remaining'], 1)
        if snap['projects']['rows']:
            proj = snap['projects']['rows'][0]
            self.assertEqual(len(proj['open_tasks']) + proj['open_tasks_remaining'], 4)
        self.assertEqual(len(snap['help']['rows']) + snap['help']['remaining'], 1)

    def test_format_markdown_renders_wake_snapshot_title_milestone_without_raw_dicts(self):
        state = status_fixture()
        state['tasks']['proj-a'] = {
            'status': 'open', 'ready': True, 'title': 'Ship fix', 'generation': 2,
            'owner': None, 'until': 0, 'project': 'project',
        }
        state['tasks']['proj-b'] = {
            'status': 'claimed', 'ready': True, 'title': 'Stale claim', 'generation': 5,
            'owner': 'alice', 'until': 10, 'project': 'project',
        }
        page = {'events': [], 'through': 50, 'latest': 50, 'has_more': False}
        snap = digest_module.build_wake_snapshot(state, 'bob', at=20)
        full = build_digest([page], wake_snapshot=snap)
        md = format_markdown(full)
        self.assertIn('## Ready Queue', md)
        self.assertIn('## Active Projects', md)
        self.assertIn('## Pending Help', md)
        self.assertIn('The Project', md)
        self.assertIn('Run the instrument', md)
        self.assertIn('open-need', md)
        self.assertIn('`proj-a`', md)
        self.assertIn('gen 2', md)
        self.assertIn('`proj-b`', md)
        self.assertIn('expired=yes', md)
        self.assertIn('`help`', md)
        # Never leak raw Python dict repr into Markdown.
        self.assertNotIn("{'", md)
        self.assertNotIn('{"', md)

        # Pure offline digest markdown omits wake snapshot headings cleanly.
        offline_md = format_markdown(build_digest([page]))
        self.assertNotIn('## Ready Queue', offline_md)
        self.assertNotIn('## Active Projects', offline_md)
        self.assertNotIn('## Pending Help', offline_md)

    def test_standalone_digest_script_runs_offline_without_package_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / 'page.json'
            sample.write_text(json.dumps({'events': [], 'through': 1, 'latest': 1, 'has_more': False}))
            proc = subprocess.run(
                [sys.executable, str(Path(digest_module.__file__).resolve()), '--input', str(sample)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn('# Wake Digest', proc.stdout)


class DigestMailboxTests(MailboxCase):
    def test_fixed_native_channel_uses_verified_record_and_does_not_acknowledge(self):
        self.arrive()
        before = self.record.read()
        raw = self.call('read', '--as', self.resident, '--after', '0', '--limit', '3', '--raw')
        answer = self.call('digest', '--as', self.resident, '--after', '0', '--limit', '3')
        for key, value in build_digest([raw]).items():
            self.assertEqual(answer[key], value)
        self.assertEqual(answer['source']['journal_head'], before[2])
        self.assertEqual(self.record.read(), before)
        # Native client runs from a private clone with no house package or journal.
        self.assertFalse((self.workspace / 'house').exists())

    def test_fixed_native_channel_returns_bounded_single_head_wake_snapshot(self):
        self.arrive()
        self.record.append(
            'task', 'alice',
            {'task': 'mb-ready', 'title': 'Mailbox ready', 'description': 'Own m.py', 'ready': True},
        )
        self.record.append(
            'task', 'alice',
            {'task': 'mb-live', 'title': 'Claimed live', 'description': 'Own n.py', 'ready': True},
        )
        self.record.append(
            'claim', 'alice',
            {'task': 'mb-live', 'expect': 0, 'token': 'tok-live', 'seconds': 3600},
        )
        before = self.record.read()
        answer = self.call('digest', '--as', self.resident, '--after', '0', '--limit', '5')
        self.assertEqual(answer['source']['journal_head'], before[2])
        self.assertEqual([row['id'] for row in answer['ready']['rows']], ['mb-ready'])
        self.assertEqual(answer['ready']['rows'][0]['generation'], 0)
        self.assertEqual(answer['ready']['remaining'], 0)
        self.assertEqual(answer['projects'], {'rows': [], 'remaining': 0})
        self.assertEqual(answer['help'], {'rows': [], 'remaining': 0})
        self.assertEqual(self.record.read(), before)

    def test_native_channel_cannot_impersonate_or_override_the_journal_root(self):
        self.arrive()
        before = self.record.read()
        for argv in [('digest', '--as', 'alice'),
                     ('digest', '--as', self.resident, '--repo', str(self.repo))]:
            self.collect(self.start(*argv), success=False)
        self.assertEqual(self.record.read(), before)

    def test_brief_pages_through_fixed_native_channel(self):
        self.arrive()
        before = self.record.read()
        limit = (len(before[1]) + 1) // 2
        options = ('--as', self.resident, '--after', '0', '--limit', str(limit))
        raw = self.call('read', *options, '--raw')
        first = self.call('digest', *options, '--brief')
        for key, value in build_digest([raw], brief=True).items():
            self.assertEqual(first[key], value)
        self.assertEqual(first['source']['journal_head'], before[2])
        following = self.call(*shlex.split(first['next']))
        self.assertEqual(following['source']['after'], first['cursor']['through'])
        self.assertEqual(following['cursor']['through'], len(before[1]))
        self.assertIsNone(following['next'])
        self.assertEqual(self.record.read(), before)


class DigestAuthorityTests(unittest.TestCase):
    def test_upgrade_pins_formatter_without_changing_policy_or_other_sources(self):
        fixture = test_owner_maintenance.OwnerMaintenanceTests()
        fixture.setUp()
        data = fixture.migration()
        old = maintenance.protected_manifest(fixture.h.state)
        data.update(scope=maintenance.DIGEST_SCOPE,
                    approval_sha256=maintenance.KEEP_MOVING_SHA256,
                    protected_files=old | {name: 'd' * 64 for name in maintenance.OWNER_MODULES}
                    | {'house/digest.py': 'd' * 64, 'house/__main__.py': 'e' * 64,
                       'house/mailbox.py': 'f' * 64})
        bad = copy.deepcopy(data)
        bad['protected_files']['house/providers.py'] = 'e' * 64
        fixture.h.reject('owner-migrate', bad, 'outside.*scope')
        before = copy.deepcopy(fixture.h.state)
        fixture.h.event('owner-migrate', data)
        for key in ('rules', 'rule_revision', 'council', 'proposals', 'wake_policy', 'life'):
            self.assertEqual(fixture.h.state[key], before[key])
        self.assertIn('house/digest.py', maintenance.protected_manifest(fixture.h.state))
