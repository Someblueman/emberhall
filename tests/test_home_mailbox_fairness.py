"""Real mailbox reads in controlled coordinator phases, not live latency claims."""
import json
import subprocess
from threading import Event
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zipfile

from house import home, housekeeping, mailbox, mailbox_archive, mailbox_jobs, providers
from house.record import REF
from tests import test_mailbox as fixtures


class SwapProbeTests(unittest.TestCase):
    def test_swap_units_and_malformed_output(self):
        for output, expected in (
            ('total = 30720.00M  used = 29310.62M  free = 1409.38M  (encrypted)', int(29310.62 * 2**20)),
            (' total=16GiB\n used = 8.25 GiB\n free=7.75GiB', 33 * 2**28),
            ('total = 32.00M  unused = 8.00M', None),
            ('used = 29500.10 MB/s', None),
            ('used = unknown', None),
        ):
            with self.subTest(output=output), patch.object(home.subprocess, 'run',
                    return_value=SimpleNamespace(stdout=output)) as run:
                self.assertEqual(home.swap_used(), expected)
                self.assertEqual(run.call_args.args[0], ['sysctl', '-n', 'vm.swapusage'])

    def test_unavailable_sysctl(self):
        for error in (FileNotFoundError(), subprocess.CalledProcessError(1, 'sysctl'),
                      subprocess.TimeoutExpired('sysctl', 5)):
            with patch.object(home.subprocess, 'run', side_effect=error):
                self.assertIsNone(home.swap_used())

    def test_daemon_rss_matches_only_the_basename(self):
        processes = ' 9999999 unrelated-fseventsd\n 3145728 /usr/libexec/fseventsd\n 123 fseventsd\n'
        with patch.object(home.subprocess, 'run', return_value=SimpleNamespace(stdout=processes)) as run:
            self.assertEqual(home.fseventsd_rss(), home.FSEVENTSD_NOTE_BYTES)
            self.assertEqual(run.call_args.args[0], ['ps', '-axo', 'rss=,comm='])


class MailboxFairnessTests(fixtures.MailboxCase):
    def setUp(self):
        super().setUp()
        self.arrive()
        self.coordinator = home.Coordinator(self.record, self.runtime, publish=True)
        # The run is accepted and launched in the real fixture journal. Phase
        # tests replace process reaping; they never supervise this test's PID.
        self.coordinator.running[self.run] = home.Running(
            Mock(poll=Mock(return_value=None)), self.run, time.monotonic(), (0, 0))
        self.addCleanup(self.coordinator.running.clear)

    def pending_read(self):
        return self.raw(['read', '--as', self.resident, '--limit', '1'])

    def reply(self, key):
        path = self.responses / (key + '.json')
        self.assertTrue(path.exists(), 'read was deferred past the next background phase')
        response = json.loads(path.read_text())
        self.assertTrue(response['ok'], response)
        return response

    def second_room(self):
        run, resident = 'second-run', 'second-resident'
        self.coordinator.life('run-start', run, resident=resident, agent='codex', model='gpt-6.1-sol',
                              source_head=self.base, workspace='residents/' + run,
                              policy_revision='synthetic-test-policy', mode='work')
        self.coordinator.life('run-launched', run, pgid=2)
        self.record.append('arrive', resident, {'name': 'Second fixture'})
        workspace = fixtures.room(self.record, self.private, run, self.base)
        fixtures.client(self.record, workspace, resident, self.runtime)
        self.coordinator.running[run] = home.Running(
            Mock(poll=Mock(return_value=None)), run, time.monotonic(), (0, 0))
        return run, workspace

    def test_cheap_sweep_respects_room_order_and_prioritizes_other_rooms(self):
        self.raw(['status'])
        self.raw(['status'])
        heavy, blocked = (path.stem for path in self.requests.iterdir())
        self.raw(['say', '--as', self.resident, 'Ordinary mail'], key=heavy)

        _, workspace = self.second_room()
        other = mailbox.alias_id('other-room')
        (workspace / '.house-mailbox/requests' / (other + '.json')).write_text(
            json.dumps({'version': 1, 'id': other, 'argv': ['status']}))

        with patch.object(mailbox, 'process', wraps=mailbox.process) as process:
            self.coordinator.service_mailboxes(poll_workers=False)
        self.assertEqual([call.args[4] for call in process.call_args_list], [other, heavy, blocked])
        self.reply(heavy)
        self.reply(blocked)
        response = workspace / '.house-mailbox/responses' / (other + '.json')
        self.assertTrue(json.loads(response.read_text())['ok'])

    def test_tick_answers_another_room_while_lens_is_running(self):
        other, workspace = self.second_room()
        entered, release = self.root / "lens-entered", self.root / "lens-release"
        runtime = self.private / "slow-lens.pyz"
        with zipfile.ZipFile(self.runtime) as base, zipfile.ZipFile(runtime, "w") as fixture:
            for name in base.namelist():
                source = base.read(name)
                if name == "house/hearth_lens.py":
                    source += ("\n\ntrace = build_trace\n"
                               "def build_trace(*args, **kwargs):\n"
                               "    from pathlib import Path\n"
                               "    import time\n"
                               f"    Path({str(entered)!r}).touch()\n"
                               "    deadline = time.monotonic() + 15\n"
                               f"    while not Path({str(release)!r}).exists():\n"
                               "        if time.monotonic() > deadline:\n"
                               "            raise ValueError('test did not release lens')\n"
                               "        time.sleep(0.02)\n"
                               "    return trace(*args, **kwargs)\n").encode()
                fixture.writestr(name, source)
        self.record._mailbox_runtime = runtime
        for run in (self.run, other):
            self.coordinator.running[run] = home.Running(
                Mock(poll=Mock(return_value=None)), run, time.monotonic(), ())
        self.coordinator.publish = False
        self.coordinator.next_housekeeping = float("inf")
        lens = self.raw(["lens", "--resident", self.resident])
        with patch.object(home, "transcript_activity", return_value=((), None)):
            self.coordinator.tick(start=False, poll=False)
            worker, = self.record._mailbox_processes.values()
            try:
                deadline = time.monotonic() + 5
                while not entered.exists():
                    self.assertIsNone(worker.poll())
                    self.assertLess(time.monotonic(), deadline, "lens worker did not start")
                    time.sleep(0.02)
                status = mailbox.alias_id("status-during-lens")
                (workspace / ".house-mailbox/requests" / (status + ".json")).write_text(
                    json.dumps({"version": 1, "id": status, "argv": ["status"]}))
                self.coordinator.tick(start=False, poll=False)
                response = workspace / ".house-mailbox/responses" / (status + ".json")
                self.assertTrue(json.loads(response.read_text())["ok"])
                self.assertIsNone(worker.poll())
                self.assertFalse((self.responses / (lens + ".json")).exists())
            finally:
                release.touch()
                self.assertEqual(0, worker.wait(timeout=10))
            with patch.object(mailbox_jobs, "group_members", return_value=[]), \
                 patch.object(mailbox_jobs, "group_stopped", return_value=True):
                self.coordinator.tick(start=False, poll=False)
        self.reply(lens)

    def test_light_sweep_only_serves_status_read_and_digest(self):
        head = self.record.ref(REF)
        key = mailbox.alias_id('light-sweep')
        path = self.requests / (key + '.json')
        with patch.object(home, 'LIGHT_MAILBOX_INTERVAL', 0), patch.object(mailbox_jobs, 'tick') as tick:
            for command in ('status', 'read', 'digest'):
                argv = [command] if command == 'status' else [command, '--as', self.resident, '--limit', '1']
                with self.subTest(command=command):
                    request = self.raw(argv)
                    self.coordinator.service_light_mailboxes()
                    self.reply(request)
            for argv in (['task', '--as', self.resident, 'task-id', '--title', 'Title', '--description', 'Description'],
                         ['verify'], ['wait', '--as', self.resident, '--after', '0', '--seconds', '1']):
                with self.subTest(command=argv[0]):
                    self.raw(argv, key=key)
                    self.coordinator.service_light_mailboxes()
                    self.assertTrue(path.exists())
                    self.assertFalse((self.responses / path.name).exists())
                    path.unlink()
            path.write_text(json.dumps({'version': 2, 'id': key, 'calls': [
                {'label': 'read', 'argv': ['read', '--as', self.resident, '--limit', '1']}]}))
            self.coordinator.service_light_mailboxes()
            self.assertTrue(path.exists())
            self.assertFalse((self.responses / path.name).exists())
        tick.assert_not_called()
        self.assertEqual(self.record.ref(REF), head)

    def test_light_sweeps_are_spaced(self):
        with patch.object(home.time, 'monotonic', return_value=100) as now:
            self.coordinator.service_light_mailboxes()
            key = self.raw(['status'])
            now.return_value = 101
            self.coordinator.service_light_mailboxes()
            self.assertFalse((self.responses / (key + '.json')).exists())
            now.return_value = 102
            self.coordinator.service_light_mailboxes()
        self.reply(key)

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

    def test_low_disk_keeps_the_publication_target_and_defers_launch(self):
        self.coordinator.next_poll = self.coordinator.next_housekeeping = float('inf')
        with patch.object(self.coordinator, 'reap', return_value=[]), \
             patch.object(self.coordinator, 'resolve_completed_help'), \
             patch.object(self.coordinator, 'live_install_due', return_value=False), \
             patch('house.providers.housekeeping_changed', return_value=True), \
             patch('house.home.shutil.disk_usage') as disk_usage, \
             patch('house.home.swap_used', return_value=None), \
             patch('house.home.fseventsd_rss', return_value=0), \
             patch('house.publication_worker.tick') as publish:
            for free in (home.LOW_DISK_BYTES - 1, home.LOW_DISK_BYTES):
                self.coordinator.next_publish_check = 0
                disk_usage.return_value = SimpleNamespace(free=free)
                pending = self.pending_read()
                self.coordinator.tick(start=False)
                self.reply(pending)
                options = publish.call_args.kwargs
                self.assertEqual(options['wanted'][0], self.record.ref(REF))
                self.assertEqual(options.get('launch_new', True), free == home.LOW_DISK_BYTES)

    def test_high_swap_is_noted_once_per_crossing_and_never_pauses(self):
        self.coordinator.next_poll = self.coordinator.next_housekeeping = float('inf')
        demand = {'wanted_starts': 1, 'pending_help': []}
        limit = home.HIGH_SWAP_BYTES
        with patch.object(self.coordinator, 'reap', return_value=[]), \
             patch.object(self.coordinator, 'resolve_completed_help'), \
             patch.object(self.coordinator, 'renovate', return_value=False), \
             patch.object(self.coordinator, 'live_install_due', return_value=False), \
             patch.object(self.coordinator, 'start', return_value=None) as start, \
             patch('house.source_delivery.queue_review'), \
             patch('house.home.workload', return_value=demand), \
             patch('house.home.review_demand', return_value=demand), \
             patch('house.staffing.select', return_value={'helper_model': 'gpt-6.1-sol'}), \
             patch('house.providers.housekeeping_changed', return_value=True), \
             patch('house.home.sys.platform', 'darwin'), \
             patch('house.home.shutil.disk_usage', return_value=SimpleNamespace(free=home.LOW_DISK_BYTES)), \
             patch('house.home.swap_used', side_effect=[limit, limit, limit - 2**30, 0]), \
             patch('house.home.fseventsd_rss', return_value=0), \
             patch('house.publication_worker.tick') as publish:
            for high in (True, True, False, False):
                start.reset_mock()
                self.coordinator.next_publish_check = 0
                self.coordinator.tick()
                self.assertTrue(start.called)
                self.assertTrue(publish.call_args.kwargs.get('launch_new', True))
                self.assertIn(self.run, self.coordinator.running)
                self.assertEqual((self.coordinator.private / 'high-swap.json').exists(), high)
        notes = [event['data']['text'] for event in self.record.read()[1]
                 if event['op'] == 'say' and 'swap' in event['data']['text'].lower()]
        self.assertEqual(len(notes), 2)
        self.assertIn('8.0 GB of swap is in use, at or above 8 GB', notes[0])
        self.assertIn('Residents keep working', notes[0])
        self.assertNotIn('paused', notes[0])
        self.assertIn('Swap use is back to 7.0 GB, below 8 GB', notes[1])

    def test_fseventsd_only_notifies_on_crossing(self):
        limit = home.FSEVENTSD_NOTE_BYTES
        with patch('house.home.sys.platform', 'darwin'), \
             patch('house.providers.housekeeping_changed', return_value=True), \
             patch('house.home.swap_used', return_value=0), \
             patch('house.home.fseventsd_rss', side_effect=[0, limit, limit, None, limit, limit - 1, limit]):
            for _ in range(7):
                self.assertFalse(self.coordinator.swap_high())
        notes = [event['data']['text'] for event in self.record.read()[1]
                 if event['op'] == 'say' and 'fseventsd' in event['data']['text']]
        self.assertEqual(len(notes), 2)
        for note in notes:
            self.assertIn('fseventsd holds 3.0 GB of RAM', note)
            self.assertIn('sudo killall fseventsd or rebooting', note)

    def test_swap_check_requires_migration_and_macos(self):
        with patch('house.home.swap_used') as used, patch('house.home.fseventsd_rss') as rss:
            for platform, migrated in (('darwin', False), ('linux', True)):
                with patch('house.home.sys.platform', platform), \
                     patch('house.providers.housekeeping_changed', return_value=migrated):
                    self.assertFalse(self.coordinator.swap_high())
            used.assert_not_called()
            rss.assert_not_called()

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

    def test_closed_record_packing_does_not_block_mailbox_replies(self):
        private = self.coordinator.private
        run, key = "a" * 32, "a" * 64
        folder = private / run
        (folder / "mailbox").mkdir(parents=True)
        receipt_path = folder / "mailbox" / (key + ".json")
        receipt_path.write_text(json.dumps({"queued_at": 1.0, "response_ready_at": 2.0,
            "request": {"argv": ["read"]}, "response": {"ok": True}}))
        log = folder / "stdout.jsonl"
        log.write_text('{"type":"fixture"}\n')
        original_receipt = mailbox.lookup_receipt(private, run, key)
        original_files = {f"mailbox/{receipt_path.name}": receipt_path.read_bytes(),
                          "logs/stdout.jsonl": log.read_bytes()}

        state = self.record.read_state()
        state["life"]["runs"][run] = {"status": "completed", "ended_at": 1.0}
        state["maintenance"] = {"migrations": {providers.HOUSEKEEPING: {}}}
        sweep = housekeeping.sweep
        migrate = mailbox_archive.migrate_closed_run
        packing, release = Event(), Event()

        def sweep_with_old_run(record, *args, **kwargs):
            with patch.object(record, "read_state", return_value=state):
                return sweep(record, *args, **kwargs)

        def pause_packing(*args, **kwargs):
            packing.set()
            if not release.wait(10):
                raise TimeoutError("test never released archive packing")
            return migrate(*args, **kwargs)

        with patch.object(self.coordinator, 'reap', return_value=[]), \
             patch.object(self.coordinator, 'resolve_completed_help'), \
             patch('house.publication_worker.tick'), \
             patch('house.housekeeping._git_upkeep', return_value={}), \
             patch('house.housekeeping.sweep', side_effect=sweep_with_old_run), \
             patch('house.mailbox_archive.migrate_closed_run', side_effect=pause_packing) as archive:
            self.coordinator.next_poll = float("inf")
            try:
                self.coordinator.tick(start=False)
                self.assertTrue(packing.wait(5), "archive worker did not start")
                worker = self.coordinator.record_sweep_worker
                self.assertTrue(worker.is_alive())
                read = self.pending_read()
                write = self.raw(["say", "--as", self.resident, "Fixture reply during packing"])
                self.coordinator.next_housekeeping = 0
                self.coordinator.tick(start=False)
                self.reply(read)
                self.reply(write)
                self.assertIs(self.coordinator.record_sweep_worker, worker)
                self.assertTrue(worker.is_alive())
                self.assertTrue(receipt_path.exists())
            finally:
                release.set()
                if self.coordinator.record_sweep_worker is not None:
                    self.coordinator.record_sweep_worker.join(10)

        self.assertFalse(worker.is_alive())
        archive.assert_called_once_with(folder)
        self.assertFalse(receipt_path.exists())
        self.assertEqual(mailbox.lookup_receipt(private, run, key), original_receipt)
        restored = private / "restored"
        mailbox_archive.restore(mailbox_archive.archive_dir_for(folder), restored)
        self.assertEqual({name: (restored / name).read_bytes() for name in original_files}, original_files)
        summary = json.loads((private / housekeeping.UPKEEP_FILE).read_text())
        self.assertEqual(summary["records"], 1)

    def test_removed_runs_are_not_serviced_by_interphase_pass(self):
        self.coordinator.running.clear()
        with patch('house.mailbox.service') as service:
            self.coordinator.service_mailboxes()
        service.assert_not_called()

    def test_action_worker_poll_is_followed_by_read_service(self):
        for name in ('stdout.jsonl', 'stderr.log'):
            (self.coordinator.private / self.run / name).write_text('')
        self.coordinator.running[self.run] = home.Running(
            Mock(poll=Mock(return_value=None)), self.run, time.monotonic(), (0, 0))
        pending = []
        with patch('house.mailbox_jobs.tick', side_effect=lambda record: pending.append(self.pending_read())):
            self.assertEqual(self.coordinator.reap(), [])
        self.reply(pending[0])

    def queued_action(self, command='council', *options):
        if not options:
            options = ('status',)
        key = self.raw([command, '--as', self.resident, *options])
        self.coordinator.service_mailboxes(poll_workers=False)
        job = next(item for item in mailbox_jobs.jobs(self.record)
                   if item["requestid"] == "mailbox-" + self.run + "-" + key)
        return key, job, self.private / "jobs" / job["id"]

    def test_mailbox_checkpoint_collects_without_launching_queued_worker(self):
        key, finished, path = self.queued_action()
        finished.update(status="running", retained="finished-reader")
        mailbox_jobs.write(path / "job.json", finished)
        mailbox_jobs.write(path / "result.json", {"ok": True, "result": {"finished": True}})
        _, _, queued = self.queued_action()
        with patch.object(mailbox_jobs, "start", return_value=True) as start, \
             patch.object(mailbox_jobs, "retained_read", return_value=False):
            self.coordinator.service_mailboxes()
        self.assertEqual({"finished": True}, self.reply(key)["result"])
        self.assertEqual("done", mailbox_jobs.read(path / "job.json")["status"])
        start.assert_not_called()
        self.assertEqual("queued", mailbox_jobs.read(queued / "job.json")["status"])

    def queued_journal_read(self, *argv):
        key = self.raw(list(argv))
        self.coordinator.service_mailboxes(poll_workers=False)
        job = next(item for item in mailbox_jobs.jobs(self.record)
                   if item["requestid"] == "mailbox-" + self.run + "-" + key)
        return key, job, self.private / "jobs" / job["id"]

    def test_light_checkpoint_launches_only_inspections(self):
        _, inspection, _ = self.queued_action('integrate', 'contribution', '--inspect')
        _, _, worker = self.queued_action()
        _, _, checkpoint = self.queued_action('checkpoint', '--task', 'task', '--token', 'token')
        # read-site shares the inspection lane but writes a room counter, so it waits for reap.
        _, _, site = self.queued_action('read-site', 'index.html')
        with patch.object(mailbox_jobs, 'start', return_value=True) as start:
            self.coordinator.service_light_mailboxes()
        start.assert_called_once()
        self.assertEqual('queued', mailbox_jobs.read(site / 'job.json')['status'])
        self.assertEqual((inspection['id'], 'inspection'), (start.call_args.args[1]['id'], start.call_args.args[2]))
        self.assertEqual(mailbox_jobs.LEGACY_INSPECTION_SLOTS, start.call_args.kwargs['limit'])
        for path in (worker, checkpoint):
            self.assertEqual('queued', mailbox_jobs.read(path / 'job.json')['status'])

    def test_light_checkpoint_launches_journal_read_inspections_mid_tick(self):
        _, lens_job, _ = self.queued_journal_read('lens', '--resident', self.resident)
        _, receipt_job, _ = self.queued_journal_read('receipt', 'missing-request')
        _, _, view = self.queued_action('view', 'page.html')
        _, _, site = self.queued_action('read-site', 'index.html')
        _, _, worker = self.queued_action()
        _, _, checkpoint = self.queued_action('checkpoint', '--task', 'task', '--token', 'token')
        with patch.object(mailbox_jobs, 'start', return_value=True) as start:
            self.coordinator.service_light_mailboxes()
        launched = [(call.args[1]['id'], call.args[2], call.kwargs['limit']) for call in start.call_args_list]
        self.assertEqual(
            [
                (lens_job['id'], 'inspection', mailbox_jobs.LEGACY_INSPECTION_SLOTS),
                (receipt_job['id'], 'inspection', mailbox_jobs.LEGACY_INSPECTION_SLOTS),
            ],
            launched,
        )
        for path in (view, site, worker, checkpoint):
            self.assertEqual('queued', mailbox_jobs.read(path / 'job.json')['status'])

    def test_light_checkpoint_holds_journal_reads_for_exited_resident_and_install_pause(self):
        _, _, lens_path = self.queued_journal_read('lens', '--resident', self.resident)
        _, _, receipt_path = self.queued_journal_read('receipt', 'missing-request')
        with patch.object(self.coordinator, 'live_install_due', return_value=True), \
             patch.object(mailbox_jobs, 'start', return_value=True) as start:
            self.coordinator.service_light_mailboxes()
        start.assert_not_called()
        for path in (lens_path, receipt_path):
            self.assertEqual('queued', mailbox_jobs.read(path / 'job.json')['status'])

        self.coordinator.next_action_poll = 0
        self.coordinator.running[self.run].process.poll.return_value = 0
        with patch.object(mailbox_jobs, 'start', return_value=True) as start:
            self.coordinator.service_light_mailboxes()
        start.assert_not_called()
        for path in (lens_path, receipt_path):
            self.assertEqual('queued', mailbox_jobs.read(path / 'job.json')['status'])

    def test_light_checkpoint_completes_real_lens_and_receipt_without_room_writes(self):
        saved = self.record.append('say', self.resident, {'text': 'mid-tick witness'}, 'mid-tick-say-receipt')
        before_room = sorted(
            str(path.relative_to(self.workspace))
            for path in self.workspace.rglob('*')
            if '.house-mailbox' not in path.parts
        )
        lens_key, lens_job, lens_path = self.queued_journal_read('lens', '--resident', self.resident)
        receipt_key, receipt_job, receipt_path = self.queued_journal_read('receipt', 'mid-tick-say-receipt')
        self.coordinator.service_light_mailboxes()
        workers = [self.record._mailbox_processes[job['id']] for job in (lens_job, receipt_job)]
        for worker in workers:
            self.assertEqual(0, worker.wait(timeout=15))
        self.coordinator.next_action_poll = 0
        with patch.object(mailbox_jobs, 'group_members', return_value=[]), \
             patch.object(mailbox_jobs, 'group_stopped', return_value=True):
            self.coordinator.service_light_mailboxes()
        self.assertEqual('done', mailbox_jobs.read(lens_path / 'job.json')['status'])
        self.assertEqual('done', mailbox_jobs.read(receipt_path / 'job.json')['status'])
        self.coordinator.service_mailboxes(poll_workers=False)
        lens_reply = self.reply(lens_key)['result']
        receipt_reply = self.reply(receipt_key)['result']
        self.assertEqual(saved['sequence'], receipt_reply['sequence'])
        self.assertTrue(any(row['sequence'] == saved['sequence'] for row in lens_reply['events']))
        after_room = sorted(
            str(path.relative_to(self.workspace))
            for path in self.workspace.rglob('*')
            if '.house-mailbox' not in path.parts
        )
        self.assertEqual(before_room, after_room)

    def test_light_checkpoint_collects_but_does_not_launch_during_install_pause(self):
        key, finished, path = self.queued_action()
        finished.update(status="running", retained="finished-reader")
        mailbox_jobs.write(path / "job.json", finished)
        mailbox_jobs.write(path / "result.json", {"ok": True, "result": {"finished": True}})
        _, _, queued = self.queued_action('integrate', 'contribution', '--inspect')
        with patch.object(self.coordinator, "live_install_due", return_value=True), \
             patch.object(mailbox_jobs, "start") as start:
            self.coordinator.service_light_mailboxes()
            self.coordinator.service_mailboxes(poll_workers=False)
        self.reply(key)
        start.assert_not_called()
        self.assertEqual("queued", mailbox_jobs.read(queued / "job.json")["status"])

    def test_mailbox_checkpoint_skips_workers_while_stopping(self):
        self.queued_action('integrate', 'contribution', '--inspect')
        self.coordinator.stopping = True
        with patch.object(mailbox_jobs, "tick") as tick:
            self.coordinator.service_light_mailboxes()
            self.coordinator.service_mailboxes()
        tick.assert_not_called()

    def test_mailbox_checkpoint_leaves_exited_resident_for_reap(self):
        _, _, path = self.queued_action('integrate', 'contribution', '--inspect')
        self.coordinator.running[self.run].process.poll.return_value = 0
        with patch.object(mailbox_jobs, "start") as start:
            self.coordinator.service_light_mailboxes()
        start.assert_not_called()
        self.assertEqual("queued", mailbox_jobs.read(path / "job.json")["status"])

    def test_worker_poll_throttle_is_shared_across_checkpoints(self):
        self.queued_action('integrate', 'contribution', '--inspect')
        with patch.object(mailbox_jobs, "tick") as tick, \
             patch.object(home.time, "monotonic", return_value=0) as now:
            self.coordinator.service_light_mailboxes()
            self.coordinator.service_mailboxes()
            tick.assert_called_once()
            for step in range(1, 5):
                now.return_value = step * home.ACTION_POLL_SECONDS
                self.coordinator.service_mailboxes()
                self.coordinator.service_light_mailboxes()
        self.assertEqual(5, tick.call_count)

    def test_each_mailbox_pass_visits_every_room_in_order(self):
        self.coordinator.running.clear()
        self.coordinator.running.update(dict.fromkeys(['first', 'second', 'third']))
        with patch('house.mailbox.service', return_value=32) as service:
            self.coordinator.service_mailboxes()
        self.assertEqual([call.args[2] for call in service.call_args_list],
                         ['first', 'second', 'third'] * 2)
        self.assertEqual([call.kwargs.get('commands') for call in service.call_args_list],
                         [mailbox.CHEAP_COMMANDS] * 3 + [None] * 3)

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
