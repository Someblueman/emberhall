"""Real mailbox reads in controlled coordinator phases, not live latency claims."""
import json
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch

from house import home
from tests import test_mailbox as fixtures


class MailboxFairnessTests(fixtures.MailboxCase):
    def setUp(self):
        super().setUp()
        self.arrive()
        self.coordinator = home.Coordinator(self.record, self.runtime, publish=True)
        # The run is accepted and launched in the real fixture journal. Phase
        # tests replace process reaping; they never supervise this test's PID.
        self.coordinator.running[self.run] = object()
        self.addCleanup(self.coordinator.running.clear)

    def pending_read(self):
        return self.raw(['read', '--as', self.resident, '--limit', '1'])

    def reply(self, key):
        path = self.responses / (key + '.json')
        self.assertTrue(path.exists(), 'read was deferred past the next background phase')
        response = json.loads(path.read_text())
        self.assertTrue(response['ok'], response)
        return response

    def test_reads_arriving_in_background_phases_finish_before_next_phase(self):
        phases, pending = [], []

        def phase(name, result=None):
            def run(*args, **kwargs):
                if pending:
                    self.reply(pending[-1])
                phases.append(name)
                pending.append(self.pending_read())
                # This indivisible job has not returned yet. Dispatch stays
                # serialized, rather than secretly running a second writer.
                self.assertFalse((self.responses / (pending[-1] + '.json')).exists())
                if fail and name in {'review', 'delivery', 'inbox', 'publication', 'cleanup'}:
                    raise ValueError('controlled background failure')
                return result
            return run

        for fail in (False, True):
            phases.clear()
            pending.clear()
            self.coordinator.next_poll = self.coordinator.next_housekeeping = 0
            with patch.object(self.coordinator, 'reap', return_value=[]), \
                 patch.object(self.coordinator, 'resolve_completed_help', phase('help')), \
                 patch.object(self.coordinator, 'renovate', phase('renovation', False)), \
                 patch('house.source_delivery.queue_review', phase('review')), \
                 patch('house.source_delivery.deliver', phase('delivery')), \
                 patch('house.inbox.poll', phase('inbox')), \
                 patch('house.publication_worker.tick', phase('publication')), \
                 patch('house.housekeeping.sweep', phase('cleanup', {'rooms': [], 'checkouts': []})):
                self.coordinator.tick()
            self.reply(pending[-1])
            self.assertEqual(phases, ['help', 'renovation', 'review', 'delivery', 'inbox',
                                      'publication', 'cleanup'])

    def test_failed_admission_still_services_existing_resident(self):
        self.record.append('task', 'alice', {'task': 'ready-work', 'title': 'Work',
            'description': 'Independent fixture work', 'ready': True})
        pending = []

        def start(*args, **kwargs):
            pending.append(self.pending_read())
            return None

        demand = {'wanted_starts': 1, 'explore_generation': None, 'pending_help': [],
                  'uncovered_tasks': 1, 'uncovered_task_ids': ['ready-work'],
                  'ready_tasks': ['ready-work']}
        for selection in ({'helper_model': 'gpt-6.1-sol'}, None):
            with self.subTest(helper=selection is not None):
                pending.clear()
                with patch.object(self.coordinator, 'reap', return_value=[]), \
                     patch.object(self.coordinator, 'resolve_completed_help'), \
                     patch.object(self.coordinator, 'renovate', return_value=False), \
                     patch.object(self.coordinator, 'home_focus', return_value=None), \
                     patch('house.source_delivery.queue_review'), \
                     patch('house.home.workload', return_value=demand), \
                     patch('house.home.review_demand', side_effect=lambda state, demand, *args: demand), \
                     patch('house.staffing.select', return_value=selection), \
                     patch('house.project_work.first', return_value={'task': 'ready-work', 'task_generation': 0}), \
                     patch('house.home.choose_provider', return_value='codex'), \
                     patch.object(self.coordinator, 'start', side_effect=start), \
                     patch('house.publication_worker.tick'):
                    self.coordinator.tick(poll=False)
                self.assertEqual(len(pending), 1)
                self.reply(pending[0])

    def test_one_pass_does_not_drain_an_unbounded_request_queue(self):
        keys = [self.pending_read() for _ in range(40)]
        with patch('house.mailbox_jobs.tick') as worker:
            self.coordinator.service_mailboxes()
        self.assertEqual(sum((self.responses / (key + '.json')).exists() for key in keys), 32)
        worker.assert_not_called()
        self.coordinator.service_mailboxes()
        for key in keys:
            self.reply(key)

    def test_disabled_poll_still_replies_without_running_poll_jobs(self):
        key = self.pending_read()
        with patch.object(self.coordinator, 'reap', return_value=[]), \
             patch.object(self.coordinator, 'resolve_completed_help'), \
             patch('house.inbox.poll') as inbox, \
             patch('house.housekeeping.sweep') as cleanup, \
             patch('house.publication_worker.tick'):
            self.coordinator.tick(start=False, poll=False)
        self.reply(key)
        inbox.assert_not_called()
        cleanup.assert_not_called()

    def test_removed_runs_are_not_serviced_by_interphase_pass(self):
        self.coordinator.running.clear()
        with patch('house.mailbox.service') as service:
            self.coordinator.service_mailboxes()
        service.assert_not_called()

    def test_action_worker_poll_is_followed_by_read_service(self):
        for name in ('stdout.jsonl', 'stderr.log'):
            (self.coordinator.private / self.run / name).write_text('')
        self.coordinator.running[self.run] = SimpleNamespace(
            process=Mock(poll=Mock(return_value=None)), last_activity=time.monotonic(),
            sizes=(0, 0))
        pending = []
        with patch('house.mailbox_jobs.tick', side_effect=lambda record: pending.append(self.pending_read())):
            self.assertEqual(self.coordinator.reap(), [])
        self.reply(pending[0])

    def test_each_room_gets_one_turn_even_when_first_has_more_mail(self):
        self.coordinator.running.clear()
        self.coordinator.running.update(dict.fromkeys(['first', 'second', 'third']))
        with patch('house.mailbox.service', return_value=32) as service:
            self.coordinator.service_mailboxes()
        self.assertEqual([call.args[2] for call in service.call_args_list],
                         ['first', 'second', 'third'])

    def test_interphase_service_keeps_the_fixed_resident_identity(self):
        key = self.raw(['say', '--as', 'alice', 'Wrong resident'])
        head = self.record.read()[2]
        self.coordinator.service_mailboxes()
        response = json.loads((self.responses / (key + '.json')).read_text())
        self.assertFalse(response['ok'])
        self.assertEqual(head, self.record.read()[2])

    def test_finished_run_cannot_send_a_late_mutation(self):
        key = self.raw(['say', '--as', self.resident, 'Too late'])
        self.record.append('life', 'watch-keeper', {'kind': 'run-finish', 'run': self.run,
            'outcome': 'success', 'exit_code': 0, 'elapsed_seconds': 1, 'usage': {}})
        head = self.record.read()[2]
        self.coordinator.service_mailboxes()
        self.assertFalse((self.responses / (key + '.json')).exists())
        self.assertEqual(head, self.record.read()[2])
