"""Exercise watch admission against disposable verified Git journals."""
import datetime as dt
import os
from pathlib import Path
import time
from unittest.mock import patch

from house import watch
from tests.support import HouseCase


def instant(day, hour):
    return dt.datetime(2035, 1, day, hour, tzinfo=dt.timezone.utc).timestamp()


class WatchAdmissionWindowTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.test',
                        '-c', 'commit.gpgsign=false', 'commit', '--allow-empty', '-m', 'fixture')
        self.record.append('arrive', watch.ACTOR, {'name': 'Watch keeper'})
        self.previous_tz = os.environ.get('TZ')
        self.addCleanup(self.set_zone, self.previous_tz)

    @staticmethod
    def set_zone(zone):
        if zone is None:
            os.environ.pop('TZ', None)
        else:
            os.environ['TZ'] = zone
        time.tzset()

    def start(self, name, at, module=watch):
        with patch.object(module.time, 'time', return_value=at):
            return module.admit(self.record, name, 10, self.record.root / 'prompt', 'inert')

    def test_wall_clock_rollback_interleaves_civil_days(self):
        self.set_zone('UTC0')
        with patch.object(watch, 'MAX_STARTS', 1), patch.object(watch, '_EVENT_WINDOW', 2):
            self.assertEqual(self.start('today', instant(2, 1))['kind'], 'start')
            self.assertEqual(self.start('yesterday', instant(1, 23))['kind'], 'start')
            self.assertEqual(self.start('denied', instant(2, 2))['reason'], 'daily-limit')

    def test_timezone_change_interleaves_civil_days(self):
        with patch.object(watch, 'MAX_STARTS', 1), patch.object(watch, '_EVENT_WINDOW', 2):
            self.set_zone('UTC-14')
            self.assertEqual(self.start('east', instant(1, 10))['kind'], 'start')
            self.set_zone('UTC+12')
            self.assertEqual(self.start('west', instant(1, 13))['kind'], 'start')
            self.set_zone('UTC0')
            self.assertEqual(self.start('denied', instant(2, 0))['reason'], 'daily-limit')

    def test_real_git_admission_and_reap_read_counts(self):
        import types

        baseline = os.environ.get('WATCH_BASELINE_SOURCE')
        module = watch
        if baseline:
            module = types.ModuleType('house.watch_baseline')
            module.__package__ = 'house'
            exec(compile(Path(baseline).read_bytes(), baseline, 'exec'), module.__dict__)
        self.set_zone('UTC0')
        with patch.object(watch, '_EVENT_WINDOW', 16):
            for position in range(32):
                self.record.append('say', 'alice', {'text': f'Old event {position}'})
            self.record = type(self.record)(self.repo)
            with patch.object(self.record, 'read', wraps=self.record.read) as full, \
                    patch.object(self.record, 'read_events_slice',
                                 wraps=self.record.read_events_slice) as window, \
                    patch.object(self.record, 'read_event',
                                 wraps=self.record.read_event) as event:
                self.assertEqual(self.start('measured', instant(2, 1), module)['kind'], 'start')
                launch = full.call_count
                launch_windows = window.call_count
                retained_at_launch = self.record._replay['events'] is not None
                module.preserve_work(self.record, 'measured')
                reap = full.call_count - launch
                retained_at_reap = self.record._replay['events'] is not None
                if baseline:
                    self.assertEqual((launch, reap), (1, 1))
                else:
                    self.assertEqual((launch, reap), (0, 0))
                    self.assertFalse(retained_at_launch)
                    self.assertFalse(retained_at_reap)
                    self.assertEqual([call.args for call in window.call_args_list],
                                     [(0, 0), (20, 36), (21, 37), (5, 21), (0, 5)])
                    self.assertEqual(event.call_count, 0)
                print(f'full reads launch={launch} reap={reap}, '
                      f'admission windows={launch_windows}, reap windows={window.call_count - launch_windows}, '
                      f'point reads={event.call_count}, '
                      f'retained events launch={retained_at_launch} reap={retained_at_reap}')


    def test_legacy_rescue_outcomes_after_receipt_backed_starts(self):
        self.set_zone('UTC0')
        for kind in ('rescue', 'rescue-blocked'):
            with self.subTest(kind=kind):
                run = f'mixed-{kind}'
                start = self.start(run, instant(2, 1))
                self.assertEqual(start['kind'], 'start')
                self.record.append('say', watch.ACTOR,
                                   watch.message(kind, run),
                                   request=f'legacy-{run}')
                for position in range(5):
                    self.record.append('say', 'alice', {'text': f'Tail {position}'})
                with patch.object(watch, '_EVENT_WINDOW', 2), \
                        patch.object(watch, 'save_rescue', return_value=None) as save, \
                        patch.object(self.record, 'read', wraps=self.record.read) as full, \
                        patch.object(self.record, 'read_events_slice',
                                     wraps=self.record.read_events_slice) as window:
                    watch.preserve_work(self.record, run)
                save.assert_not_called()
                full.assert_not_called()
                self.assertEqual(len(window.call_args_list), 3)
                self.assertIn(f'watch-{run}-start', self.record.read_state()['receipts'])
