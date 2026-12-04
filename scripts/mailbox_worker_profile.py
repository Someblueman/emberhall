#!/usr/bin/env python3
"""Isolate queued worker maintenance in a disposable synthetic journal.

Runs real parsing, status and runtime-byte checks; stubs only process launch.
Never opens a supplied repository, canonical journal or private live job files.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from house import mailbox_jobs, record_work
from house.life import CONTROLLER
from house.record import Record


class Meter:
    """Exclusive nested elapsed times: each child is subtracted from its parent."""
    def __init__(self):
        self.stack = []
        self.seconds = {}
        self.calls = {}

    def wrap(self, name, function):
        def measured(*args, **kwargs):
            frame = [time.perf_counter(), 0.]
            self.stack.append(frame)
            try:
                return function(*args, **kwargs)
            finally:
                elapsed = time.perf_counter() - frame[0]
                self.stack.pop()
                self.seconds[name] = self.seconds.get(name, 0.) + elapsed-frame[1]
                self.calls[name] = self.calls.get(name, 0)+1
                if self.stack:
                    self.stack[-1][1] += elapsed
        return measured


def profile(events=100, queued=1, samples=3, control='active', full_read_control=False):
    if (type(events) is not int or not 0 <= events <= 5000 or type(queued) is not int
            or not 1 <= queued <= 16 or type(samples) is not int or not 1 <= samples <= 10
            or control not in {'active', 'stopped', 'runtime-changed'}
            or type(full_read_control) is not bool):
        raise ValueError('invalid bounded fixture settings')
    source_hashes = {name:hashlib.sha256(Path(name).read_bytes()).hexdigest() for name in
                    ('house/mailbox_jobs.py','house/record.py','house/files.py')}
    with tempfile.TemporaryDirectory(prefix='house-worker-profile-') as temporary:
        root = Path(temporary); repo = root/'journal'; repo.mkdir()
        subprocess.run(['git','init','-q',str(repo)], check=True, capture_output=True)
        record = Record(repo); record.found('Synthetic worker profile', 'Fixture rules')
        record.append('arrive', CONTROLLER, {'name':'Watch keeper'})
        run = 'a'*32
        record.append('life', CONTROLLER, dict(kind='run-start', run=run, resident='profiler',
            agent='codex', model='gpt-6.1-sol', source_head='0'*40, workspace='residents/'+run,
            policy_revision='synthetic-fixture', mode='work'))
        record.append('life', CONTROLLER, dict(kind='run-launched', run=run, pgid=os.getpid()))
        record.append('arrive', 'profiler', {'name':'Fixture'})
        for i in range(events):
            record.append('say', 'profiler', {'text':'Synthetic event '+str(i)})
        private = record.common/'house-home'; private.mkdir(exist_ok=True)
        runtime = private/'fixture-runtime.pyz'; runtime.write_bytes(b'Never executed fixture bytes\n')
        record._mailbox_runtime = runtime
        # Legacy fixture workspace location, validated by production path checks.
        (private/'residents'/run).mkdir(parents=True)
        for i in range(queued):
            mailbox_jobs.enqueue(record, run, ['council','--as','profiler','status'],
                                 'synthetic-job-'+str(i))
        if control == 'stopped':
            record.append('life', CONTROLLER, dict(kind='run-finish', run=run, outcome='success',
                exit_code=0, usage={}, elapsed_seconds=1.))
        elif control == 'runtime-changed':
            runtime.write_bytes(b'Changed fixture bytes\n')
        # Synchronize and warm the cache outside measurement, preserving a
        # repeatable unchanged tick workload for the active control.
        state = record.read()[0]
        mailbox_jobs.jobs(record)
        rows = []
        for _ in range(samples):
            meter = Meter(); launches = []
            def no_launch(record, item, name, processes, limit=None):
                launches.append(name)
                return False
            before = record_work.snapshot(record)
            with ExitStack() as stack:
                stack.enter_context(patch.object(record, 'read', meter.wrap('record_read', record.read)))
                if hasattr(record, 'read_state'):
                    selected = (lambda: record.read()[0]) if full_read_control else record.read_state
                    stack.enter_context(patch.object(record, 'read_state',
                        meter.wrap('record_read_state', selected)))
                for name in ('jobs','lane'):
                    stack.enter_context(patch.object(mailbox_jobs, name,
                        meter.wrap(name, getattr(mailbox_jobs, name))))
                stack.enter_context(patch.object(mailbox_jobs,'start',meter.wrap('launch_stub',no_launch)))
                meter.wrap('tick_other', mailbox_jobs.tick)(record)
            delta = record_work.difference(before, record_work.snapshot(record))
            if delta is None:
                raise ValueError('fixture counters unavailable')
            rows.append(dict(exclusive_seconds=meter.seconds, calls=meter.calls,
                             record_work=delta, launch_attempts=len(launches)))
        jobs = mailbox_jobs.jobs(record)
        errors = []
        for item in jobs:
            if item['status'] == 'done':
                response = mailbox_jobs.result(record,item['id'])
                errors.append(response.get('error'))
        return dict(kind='synthetic queued worker maintenance', version=1, events=events,
            history_events=state['sequence'], queued=queued, samples=samples, control=control,
            rows=rows, median_seconds=statistics.median(sum(r['exclusive_seconds'].values()) for r in rows),
            projection_mode=('full-read-control' if full_read_control else
                             'state-only' if hasattr(record, 'read_state') else 'legacy-full-read'),
            terminal_errors=errors, milestone_acceptance=False,
            source_sha256=source_hashes,
            limits='Disposable synthetic history and queued jobs; worker launch stubbed false. '
                   'Small fixture runtime, no running workers, concurrent load or live causation. '
                   'Exclusive elapsed attribution includes instrumentation overhead; no installed speed claim.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events',type=int,default=100)
    parser.add_argument('--queued',type=int,default=1)
    parser.add_argument('--samples',type=int,default=3)
    parser.add_argument('--control',choices=('active','stopped','runtime-changed'),default='active')
    parser.add_argument('--full-read-control',action='store_true',
                        help='fixture only: implement state-only requests with the full public read')
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError('output exists')
        result = profile(args.events,args.queued,args.samples,args.control,args.full_read_control)
        with args.output.open('x') as stream:
            json.dump(result,stream,indent=2,sort_keys=True,allow_nan=False);stream.write('\n')
        print(json.dumps({k:result[k] for k in ('events','queued','control','median_seconds','milestone_acceptance')}))
    except (OSError,ValueError,subprocess.SubprocessError):
        parser.exit(2,'worker profile: invalid fixture or unavailable new output; no acceptance claimed\n')


if __name__ == '__main__': main()
