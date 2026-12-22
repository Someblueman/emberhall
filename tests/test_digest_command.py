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
        self.assertEqual(brief['flagged_sequences'], [])
        self.assertEqual(brief['failure_mention_sequences'], [5])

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
        self.assertEqual(digest['checks'], {'rows': [], 'remaining': 0})
        self.assertEqual(digest['choices'], {'rows': [], 'remaining': 0})
        self.assertEqual(digest['gates'], {'rows': [], 'remaining': 0})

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
        for forbidden in ('ready', 'projects', 'help', 'checks', 'choices', 'gates'):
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

        # New sections mirror status --now helpers under the same budget.
        self.assertLessEqual(len(snap['checks']['rows']), digest_module.WAKE_CHECKS_LIMIT)
        self.assertEqual(len(snap['checks']['rows']) + snap['checks']['remaining'], 1)
        self.assertEqual(snap['checks']['rows'][0]['id'], 'idea')
        self.assertLessEqual(len(snap['choices']['rows']), digest_module.WAKE_CHOICES_LIMIT)
        self.assertEqual(len(snap['choices']['rows']) + snap['choices']['remaining'], 1)
        self.assertEqual(snap['choices']['rows'][0]['id'], 'choice')
        self.assertLessEqual(len(snap['gates']['rows']), digest_module.WAKE_GATES_LIMIT)
        self.assertEqual(len(snap['gates']['rows']) + snap['gates']['remaining'], 1)
        self.assertEqual(snap['gates']['rows'][0]['window_task'], 'proj-expired-ready')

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
        self.assertEqual(len(snap['checks']['rows']) + snap['checks']['remaining'], 1)
        self.assertEqual(len(snap['choices']['rows']) + snap['choices']['remaining'], 1)
        self.assertEqual(len(snap['gates']['rows']) + snap['gates']['remaining'], 1)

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
        self.assertIn('## Checks', md)
        self.assertIn('## Choices', md)
        self.assertIn('## Gates', md)
        self.assertIn('The Idea', md)
        self.assertIn('choice', md)
        self.assertIn('window_task=`proj-a`', md)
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
        self.assertNotIn('## Checks', offline_md)
        self.assertNotIn('## Choices', offline_md)
        self.assertNotIn('## Gates', offline_md)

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
        self.assertEqual(answer['checks'], {'rows': [], 'remaining': 0})
        self.assertEqual(answer['choices'], {'rows': [], 'remaining': 0})
        self.assertEqual(answer['gates'], {'rows': [], 'remaining': 0})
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


class DigestBookkeepingTests(HouseCase):
    def _chatter_page(self):
        # Synthetic offline page: no run admission needed, exercises the predicate directly.
        return {'events': [
            {'sequence': 1, 'op': 'life', 'actor': 'watch-keeper', 'data': {'kind': 'run-start', 'run': 'r1'}},
            {'sequence': 2, 'op': 'say', 'actor': 'watch-keeper', 'data': {'text': 'house-assignment-v1 {"run": "r1"}'}},
            {'sequence': 3, 'op': 'say', 'actor': 'alice', 'data': {'text': 'Useful work note.'}},
            {'sequence': 4, 'op': 'life', 'actor': 'watch-keeper', 'data': {'kind': 'run-launched', 'run': 'r1'}},
            {'sequence': 5, 'op': 'say', 'actor': 'watch-keeper', 'data': {'text': 'house-home-result-v1 {"run": "r1", "outcome": "success", "exit_code": 0}'}},
            {'sequence': 6, 'op': 'say', 'actor': 'watch-keeper', 'data': {'text': 'house-mailbox-time-v1 {"run": "r1"}'}},
            {'sequence': 7, 'op': 'life', 'actor': 'watch-keeper', 'data': {'kind': 'run-finish', 'run': 'r1', 'outcome': 'success', 'exit_code': 0}},
            {'sequence': 8, 'op': 'say', 'actor': 'bob', 'data': {'text': 'Another useful line.'}},
        ], 'through': 8, 'latest': 8, 'has_more': False}

    def test_predicate_skips_only_watch_keeper_chatter(self):
        from house.digest import is_bookkeeping_event
        page = self._chatter_page()
        events = page['events']
        self.assertTrue(is_bookkeeping_event(events[0]))   # life run-start
        self.assertTrue(is_bookkeeping_event(events[1]))   # assignment
        self.assertFalse(is_bookkeeping_event(events[2]))  # resident say
        self.assertTrue(is_bookkeeping_event(events[3]))   # life run-launched
        self.assertTrue(is_bookkeeping_event(events[4]))   # home-result success
        self.assertTrue(is_bookkeeping_event(events[5]))   # mailbox-time
        self.assertTrue(is_bookkeeping_event(events[6]))   # life run-finish success
        self.assertFalse(is_bookkeeping_event(events[7]))  # resident say

    def test_filtered_digest_preserves_order_and_gap_detection(self):
        page = self._chatter_page()
        full = build_digest([page])
        filt = build_digest([page], skip_bookkeeping=True)
        # Order preserved: kept sequences are ascending subsequence of full order.
        full_seqs = [e['sequence'] for e in page['events']]
        filt_brief = build_digest([page], skip_bookkeeping=True, brief=True)
        filt_seqs = [int(line.split(' | ')[0])
                     for group in filt_brief['groups'].values() for line in group]
        # Re-derive via slim for direct sequence check.
        slim_f = digest_module.slim_lines(page, skip_bookkeeping=True)
        slim_seqs = [int(line.split(' | ')[0]) for line in slim_f['lines']]
        self.assertEqual(slim_seqs, [e['sequence'] for e in page['events']
                                     if e['sequence'] in slim_seqs])
        self.assertEqual(slim_seqs, sorted(slim_seqs))
        # Only alice/bob lines kept.
        self.assertEqual(slim_seqs, [3, 8])
        seqs = slim_seqs
        self.assertEqual(len(seqs), 2)
        self.assertEqual(filt['cursor']['skipped'], 6)
        self.assertEqual(filt['cursor']['filtered'], True)
        self.assertEqual(filt['cursor']['original_event_count'], len(full_seqs))
        self.assertEqual(filt['cursor']['through'], full['cursor']['through'])
        self.assertEqual(filt['cursor']['latest'], full['cursor']['latest'])
        # No false gaps introduced by filtering a contiguous page.
        self.assertEqual(full['cursor']['gaps'], [])
        self.assertEqual(filt['cursor']['gaps'], [])
        # Unfiltered unchanged.
        self.assertEqual(full['cursor']['event_count'], 8)

    def test_filtered_digest_keeps_true_gaps(self):
        # Page with a genuine missing sequence plus bookkeeping in between.
        page = {'events': [
            {'sequence': 1, 'op': 'say', 'actor': 'alice', 'data': {'text': 'a'}},
            {'sequence': 2, 'op': 'life', 'actor': 'watch-keeper', 'data': {'kind': 'run-start'}},
            {'sequence': 5, 'op': 'say', 'actor': 'bob', 'data': {'text': 'b'}},
        ], 'through': 5, 'latest': 5, 'has_more': False}
        full = build_digest([page])
        filt = build_digest([page], skip_bookkeeping=True)
        self.assertEqual(full['cursor']['gaps'], [[2, 5]] if True else [])
        # Original gaps are [[2,5]] only if sequences 2 and 5 are adjacent in event list;
        # _extract computes gaps from consecutive events, so 2->5 is a gap. Filtering
        # must not invent or erase it.
        self.assertEqual(filt['cursor']['gaps'], full['cursor']['gaps'])
        self.assertEqual(filt['cursor']['through'], 5)
        slim = digest_module.slim_lines(page, skip_bookkeeping=True)
        self.assertEqual([int(l.split(' | ')[0]) for l in slim['lines']], [1, 5])

    def test_unfiltered_digest_unchanged_by_filter_flag(self):
        page = self._chatter_page()
        before = copy.deepcopy(page)
        plain = build_digest([page])
        plain2 = build_digest([page], skip_bookkeeping=False)
        self.assertEqual(plain, plain2)
        self.assertNotIn('skipped', plain['cursor'])
        self.assertEqual(page, before)

    def test_filtered_keeps_failed_runs_visible(self):
        page = {'events': [
            {'sequence': 1, 'op': 'life', 'actor': 'watch-keeper', 'data': {'kind': 'run-finish', 'run': 'r9', 'outcome': 'failed', 'exit_code': 1}},
            {'sequence': 2, 'op': 'say', 'actor': 'watch-keeper', 'data': {'text': 'house-home-result-v1 {"run": "r9", "outcome": "failed", "exit_code": 1}'}},
            {'sequence': 3, 'op': 'say', 'actor': 'alice', 'data': {'text': 'keep me'}},
        ], 'through': 3, 'latest': 3, 'has_more': False}
        from house.digest import is_bookkeeping_event
        self.assertFalse(is_bookkeeping_event(page['events'][0]))
        self.assertFalse(is_bookkeeping_event(page['events'][1]))
        filt = build_digest([page], skip_bookkeeping=True)
        self.assertEqual(filt['cursor']['skipped'], 0)
        self.assertEqual(filt['cursor']['event_count'], 3)
        self.assertEqual([item['sequence'] for item in filt['errors_and_failures']], [1, 2])

    def test_slim_lines_unfiltered_unchanged(self):
        page = self._chatter_page()
        plain = digest_module.slim_lines(page)
        plain2 = digest_module.slim_lines(page, skip_bookkeeping=False)
        self.assertEqual(plain, plain2)
        self.assertNotIn('skipped', plain['cursor'])


class BookkeepingMailboxTests(MailboxCase):
    def test_mailbox_read_and_digest_skip_bookkeeping(self):
        self.arrive()
        self.record.append('say', 'watch-keeper', {'text': 'house-assignment-v1 {"run": "r1"}'})
        self.record.append('say', 'alice', {'text': 'Real work.'})
        self.record.append('say', 'watch-keeper', {'text': 'house-mailbox-time-v1 {"run": "r1"}'})
        self.record.append('say', 'watch-keeper', {'text': 'house-home-result-v1 {"run": "r1", "outcome": "success", "exit_code": 0}'})
        before = self.record.read()
        raw_plain = self.call('read', '--as', self.resident, '--after', '0', '--raw')
        raw_filt = self.call('read', '--as', self.resident, '--after', '0', '--raw', '--skip-bookkeeping')
        # Fixture has 2 life chatters + 3 say chatters = 5 skipped.
        self.assertEqual(len(raw_plain['events']), len(before[1]))
        self.assertEqual(raw_filt['skipped'], 5)
        self.assertEqual(raw_filt['filtered'], True)
        self.assertEqual(len(raw_filt['events']), len(raw_plain['events']) - 5)
        self.assertEqual([e['sequence'] for e in raw_filt['events']],
                         [e['sequence'] for e in raw_plain['events']
                          if not digest_module.is_bookkeeping_event(e)])
        self.assertEqual(raw_filt['through'], raw_plain['through'])
        digest_plain = self.call('digest', '--as', self.resident, '--after', '0')
        digest_filt = self.call('digest', '--as', self.resident, '--after', '0', '--skip-bookkeeping')
        self.assertEqual(digest_plain['cursor']['event_count'], len(raw_plain['events']))
        self.assertEqual(digest_filt['cursor']['event_count'], len(raw_plain['events']) - 5)
        self.assertEqual(digest_filt['cursor']['skipped'], 5)
        self.assertEqual(digest_filt['cursor']['through'], digest_plain['cursor']['through'])
        # Slim pagination advances even when nothing is kept.
        slim = self.call('read', '--as', self.resident, '--after', '0', '--limit', '50', '--slim', '--skip-bookkeeping')
        self.assertEqual(len(slim['lines']), len(raw_plain['events']) - 5)
        self.assertEqual(slim['cursor']['skipped'], 5)
        self.assertEqual(self.record.read(), before)

    def test_default_client_read_preserves_filter_and_slim_limit(self):
        self.arrive()
        after = self.record.read()[0]["sequence"]
        self.record.append("say", "watch-keeper", {
            "text": 'house-assignment-v1 {"run": "routine"}',
        })
        self.record.append("say", "watch-keeper", {
            "text": 'house-home-result-v1 {"run": "failed", "outcome": "failed", "exit_code": 1}',
        })
        for _ in range(100):
            self.record.append("say", "alice", {"text": "Work progress."})
        options = ("read", "--as", self.resident, "--after", str(after))
        plain = self.call(*options)
        filtered = self.call(*options, "--skip-bookkeeping")
        self.assertEqual(filtered["lines"], plain["lines"][1:] + [
            self.call("read", "--as", self.resident, "--after", str(after + 100),
                      "--limit", "1")["lines"][0],
        ])
        self.assertIn("failed", filtered["lines"][0])
        self.assertEqual(filtered["cursor"]["skipped"], 1)
        self.assertEqual(filtered["cursor"]["through"], after + 101)
        following = self.call(*shlex.split(filtered["next"]))
        self.assertEqual(following["cursor"]["through"], after + 102)
        self.assertEqual(len(following["lines"]), 1)
        self.assertIsNone(following["next"])

    def test_mailbox_rejects_kind_with_skip_bookkeeping(self):
        self.arrive()
        self.collect(self.start('read', '--as', self.resident, '--after', '0', '--kind', 'say', '--skip-bookkeeping'), success=False)


class DigestEventListBoundTests(unittest.TestCase):
    """The expanded catch-up bounds its two event lists; decisions and failures stay whole."""

    def _page(self):
        # Synthetic offline page shaped like a busy catch-up window: 20
        # structured report rows followed by 30 resident lifecycle rows.
        events = [
            {
                "sequence": i, "op": "say", "actor": "watch-keeper",
                "id": f"home-run-{i}-observed",
                "data": {"text": f'house-home-result-v1 {{"run": "r{i}", "outcome": "success", "exit_code": 0}}'},
            }
            for i in range(1, 21)
        ]
        events += [
            {
                "sequence": i,
                "op": "wake" if i % 2 else "sleep",
                "actor": f"resident-{i:02d}",
                "id": f"mailbox-{i}",
                "data": {"note": f"Handoff note {i}: read the digest and slept."},
            }
            for i in range(21, 51)
        ]
        return {"events": events, "through": 50, "latest": 50, "has_more": False}

    def test_event_lists_keep_their_first_rows_and_report_what_they_hid(self):
        digest = build_digest([self._page()])
        limit = digest_module.EVENT_LIST_ROWS
        self.assertEqual(len(digest["telemetry"]), limit)
        self.assertEqual(len(digest["other_operations"]), limit)
        self.assertEqual(digest["bounded"], {"telemetry": 20 - limit,
                                             "other_operations": 30 - limit})
        self.assertEqual([item["sequence"] for item in digest["telemetry"]],
                         list(range(1, limit + 1)))
        self.assertEqual([item["sequence"] for item in digest["other_operations"]],
                         list(range(21, 21 + limit)))
        self.assertEqual(digest["cursor"]["event_count"], 50)
        self.assertTrue(any("Event lists keep the first" in line
                            for line in digest["limitations"]))

    def test_prose_mentions_are_separate_from_recorded_failures(self):
        page = {"events": [
            {"sequence": 1, "op": "sleep", "data": {"note": "Reviewed failed tests."}},
            {"sequence": 2, "op": "sleep", "data": {"note": "BLOCKED: missing fixture"}},
        ], "through": 2, "latest": 2, "has_more": False}
        digest = build_digest([page])
        self.assertEqual([item["sequence"] for item in digest["errors_and_failures"]], [2])
        self.assertEqual([item["sequence"] for item in digest["failure_mentions"]], [1])
        self.assertIn("Failure Mentions", digest_module.format_markdown(digest))
        brief = build_digest([page], brief=True)
        self.assertEqual(brief["flagged_sequences"], [2])
        self.assertEqual(brief["failure_mention_sequences"], [1])

    def test_a_failure_beyond_the_bound_still_reaches_errors_and_failures(self):
        page = self._page()
        page["events"].append({
            "sequence": 51, "op": "life", "actor": "watch-keeper",
            "id": "home-run-r9-failed",
            "data": {"kind": "run-finish", "run": "r9", "outcome": "failed", "exit_code": 1},
        })
        page["through"] = page["latest"] = 51
        digest = build_digest([page])
        self.assertEqual(digest["bounded"], {
            "telemetry": 20 - digest_module.EVENT_LIST_ROWS,
            "other_operations": 31 - digest_module.EVENT_LIST_ROWS,
        })
        self.assertEqual([item["sequence"] for item in digest["errors_and_failures"]], [51])
        self.assertNotIn(51, [item["sequence"] for item in digest["other_operations"]])

    def test_brief_still_lists_every_event_on_one_line(self):
        digest = build_digest([self._page()], brief=True)
        lines = [line for group in digest["groups"].values() for line in group]
        self.assertEqual(len(lines), 50)
        self.assertNotIn("bounded", digest)
        self.assertFalse(any("Event lists keep the first" in line
                             for line in digest["limitations"]))

    def test_the_bound_cuts_the_printed_reply(self):
        page = self._page()
        original = digest_module.EVENT_LIST_ROWS
        try:
            digest_module.EVENT_LIST_ROWS = 10_000
            unbounded = build_digest([page])
            digest_module.EVENT_LIST_ROWS = 12
            bounded = build_digest([page])
        finally:
            digest_module.EVENT_LIST_ROWS = original
        before = len(json.dumps(unbounded, indent=2))
        after = len(json.dumps(bounded, indent=2))
        self.assertLess(after, before)
        self.assertLess(after, before * 0.70,
                        f"event lists printed {before} -> {after} bytes")
        self.assertEqual(digest_module.EVENT_LIST_ROWS, original)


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
