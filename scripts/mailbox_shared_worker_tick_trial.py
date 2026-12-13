#!/usr/bin/env python3
"""Measure a real mailbox worker inside a disposable coordinator tick."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mailbox_worker_process_fixture as fixture

RUN = 'f' * 32
RESIDENT = 'fixture-worker-resident'


def attribute(tick, worker, profile):
    """Combine only disjoint process observations from one enclosed attempt."""
    start, end = tick['window_ns']
    launch, terminal = worker['window_ns']
    fixture.require(all(type(clock) is int for clock in (start, launch, terminal, end))
                    and 0 <= start <= launch < terminal <= end,
                    'worker launch-to-terminal interval is outside the coordinator tick')
    fixture.require(tick['attempt'] == worker['attempt'],
                    'worker and coordinator disagree on the exact attempt')
    fixture.require(worker['witness_observed'] == 1
                    and fixture.valid_worker_counts(worker['all_readers'], worker['primary'], profile)
                    and worker['all_readers']['pid'] == worker['attempt']['pid'],
                    'worker observation is missing or disagrees with independent apply counts')
    fixture.require(profile.all_reader_control(tick['counters']),
                    'coordinator observation is missing or disagrees with independent apply counts')
    return profile.total_record_work([tick['counters']['all_record_work'],
                                      worker['all_readers']['work']])


def capture(root, archive, envelope):
    profile, _, witness = fixture.load_profiles()
    identity = profile.authenticate(archive, envelope)
    fixture.require(not any(n == 'house' or n.startswith('house.') for n in sys.modules),
                    'coordinator must start in an isolated process')
    sys.path.insert(0, str(archive))
    from house import home, mailbox, mailbox_jobs, record as record_module, record_work

    fixture.require(str(home.__file__).startswith(str(archive) + '/'),
                    'coordinator imported outside authenticated archive')
    observer = profile.RecordObserver(record_module.Record, record_work).start()
    try:
        record = record_module.Record(root / 'repo')
        state, events, head = record.read()
        fixture.require(state.get('life', {}).get('runs', {}).get(RUN, {}).get('resident') == RESIDENT
                        and not (record.common / 'house-home').exists(),
                        'capture requires a fresh disposable worker journal')
        events_sha256 = fixture.sha(profile.canonical(events))
        coordinator = home.Coordinator(record, archive)
        coordinator.running[RUN] = home.Running(SimpleNamespace(poll=lambda: None),
                                                RUN, time.monotonic(), (0, 0))
        run_directory = coordinator.private / RUN
        run_directory.mkdir()
        for name in ('stdout.jsonl', 'stderr.log'):
            (run_directory / name).touch()
        box = coordinator.private / 'residents' / RUN / '.house-mailbox'
        (box / 'requests').mkdir(parents=True)
        (box / 'responses').mkdir()
        requests = {}
        for name, argv in [
            ('worker', ['council', '--as', RESIDENT, 'status']),
            ('read', ['read', '--as', RESIDENT, '--after', str(state['sequence']), '--limit', '1']),
            ('authority', ['say', '--as', 'another-resident', 'Must be refused']),
        ]:
            key = mailbox.alias_id('shared-worker-tick-' + name)
            request = dict(version=1, id=key, argv=argv)
            (box / 'requests' / (key + '.json')).write_text(json.dumps(request))
            requests[name] = request

        requestid = f"mailbox-{RUN}-{requests['worker']['id']}"
        job = fixture.sha(requestid.encode())
        job_path = coordinator.private / 'jobs' / job
        worker_environment = fixture.worker_environment(root)
        original_apply = record_module.apply_event
        original_launch = mailbox_jobs.launch
        original_tick = mailbox_jobs.tick
        applies = 0
        lifetime = {}

        def counted_apply(*args, **kwargs):
            nonlocal applies
            applies += 1
            return original_apply(*args, **kwargs)

        def observed_launch(target, item, lock, processes):
            fixture.require(item['id'] == job and not lifetime, 'unexpected worker launch')
            launch = time.monotonic_ns()
            started = original_launch(target, item, lock, processes)
            if started:
                child = processes[job]
                attempt = dict(requestid=item['requestid'], job=item['id'], run=item['run'],
                               runtime_sha256=item['runtime_sha256'], pid=child.pid,
                               started_at=item['started_at'])
                lifetime.update(launch=launch, attempt=attempt)
            return started

        def join_worker(target, **options):
            if options.get('inspection_runs') is not None:
                # Mid-tick polls launch only inspections; the trial's worker job waits for reap.
                original_tick(target, **options)
                return
            original_tick(target, **options)
            fixture.require(lifetime, 'coordinator did not launch the requested worker')
            child = target._mailbox_processes[job]
            try:
                coordinator.service_mailboxes(poll_workers=False)
                code = child.wait(timeout=30)
                lifetime['terminal'] = time.monotonic_ns()
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=5)
            fixture.require(code == 0, 'worker process did not exit successfully')
            # Record the real durable result after joining our own child. The
            # production reaper uses a host-wide process scan, unavailable here.
            item = mailbox_jobs.read(job_path / 'job.json')
            result = mailbox_jobs.read(job_path / 'result.json')
            mailbox_jobs.complete(target, item, result)
            target._mailbox_processes.pop(job)

        with (patch.dict(os.environ, worker_environment, clear=True),
              patch.object(mailbox_jobs, 'BOOT', fixture.WORKER_BOOT),
              patch.object(mailbox_jobs, 'launch', observed_launch),
              patch.object(mailbox_jobs, 'tick', join_worker),
              patch.object(record_module, 'apply_event', counted_apply)):
            before = record_work.snapshot(record)
            observer.begin_tick()
            start = time.monotonic_ns()
            outcome = coordinator.tick(start=False, poll=False)
            end = time.monotonic_ns()
            all_readers = observer.finish_tick()
        total = all_readers['work']
        counters = dict(
            all_record_work=all_readers['work'],
            coordinator_record_work=record_work.difference(before, record_work.snapshot(record)),
            all_record_instances=all_readers['instances'],
            new_tick_record_instances=all_readers['new_instances'],
            all_record_observer_faults=all_readers['faults'],
            all_record_observer_agrees=(total is not None and applies ==
                                        total['replay_apply_attempts'] + total['append_apply_attempts']),
            independently_counted_tick_applies=applies,
        )
        fixture.require(outcome == dict(started=[], finished=[], active=[RUN])
                        and record.read()[2] == head, 'tick changed the frozen journal or resident set')
        replies = {name: mailbox_jobs.read(box / 'responses' / (req['id'] + '.json'))
                   for name, req in requests.items()}
        fixture.require(replies['read']['ok'] is True and replies['authority']['ok'] is False
                        and replies['authority']['error'] == 'ValueError: this mailbox belongs to another resident',
                        'ordinary read or authority refusal failed')
        item = mailbox_jobs.read(job_path / 'job.json')
        result = mailbox_jobs.read(job_path / 'result.json')
        observation = mailbox_jobs.worker_work(record, job, RUN, identity['runtime_sha256'])
        projection = dict(request=requests['worker'], response=replies['worker'],
                          job=item, result=result, observation=observation)
        verdict = witness.analyze(dict(version=1, run=RUN, attempts=[projection]),
                                  identity['runtime_sha256'])
        worker_attempt = None if observation is None else dict(
            requestid=item['requestid'], job=observation['job'], run=item['run'],
            runtime_sha256=observation['runtime_sha256'], pid=observation['pid'],
            started_at=observation['started_at'],
        )
        return dict(
            journal_head=head, events_sha256=events_sha256, replies=replies,
            runtime_sha256=identity['runtime_sha256'],
            tick=dict(window_ns=[start, end], attempt=lifetime['attempt'], counters=counters),
            worker=dict(window_ns=[lifetime['launch'], lifetime['terminal']], attempt=worker_attempt,
                        witness_observed=verdict['observed'],
                        primary=observation['record_work'] if observation else None,
                        all_readers=mailbox_jobs.read(root / 'all-readers.json')),
        )
    finally:
        observer.stop()


@fixture.isolated_git_environment
def trial(work, events, cold_revision, warm_revision):
    profile, _, _ = fixture.load_profiles()
    work.mkdir()
    archives = fixture.build_fixture_archives(work, cold_revision, warm_revision)
    seed = fixture.seed_worker_journal(work / 'seed', RUN, RESIDENT, events)
    sides = {}
    for side, runtime in archives.items():
        root = work / side
        shutil.copytree(work / 'seed' / 'repo', root / 'repo')
        command = [sys.executable, '-I', str(Path(__file__).resolve()), '--capture',
                   str(root), str(runtime['archive']), str(runtime['event'])]
        process = subprocess.run(command, capture_output=True, timeout=90, check=False)
        fixture.require(process.returncode == 0, side + ' capture failed: ' +
                        process.stderr.decode()[-1400:])
        sides[side] = json.loads(process.stdout)

    cold, warm = (sides[s] for s in ('cold', 'warm'))
    fixture.require(cold['journal_head'] == warm['journal_head'] == seed['journal_head'],
                    'journal inputs differ')
    fixture.require(cold['events_sha256'] == warm['events_sha256'] == seed['exact_events_sha256'],
                    'replayed event bytes differ from the frozen journal')
    replies = profile.canonical(cold['replies'])
    fixture.require(replies == profile.canonical(warm['replies']), 'cold and warm replies differ')
    # The same request replayed in the second process is still a different
    # attempt. Its actual worker interval lies beyond the first tick.
    try:
        attribute(cold['tick'], warm['worker'], profile)
    except ValueError as error:
        refusal = str(error)
        fixture.require(refusal == 'worker launch-to-terminal interval is outside the coordinator tick',
                        'separate-window control did not fail on its interval')
    else:
        raise ValueError('separate-window control passed attribution')
    totals = {side: attribute(row['tick'], row['worker'], profile)
              for side, row in sides.items()}
    revisions = {side: fixture.git('rev-parse', revision + '^{commit}')
                 for side, revision in (('cold', cold_revision), ('warm', warm_revision))}
    return dict(fixture_only=True, seed=seed, exact_reply_parity=True,
                reply_sha256=fixture.sha(replies), source_revisions=revisions,
                separate_window_refusal=refusal, sides=sides, combined_counts=totals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events', type=int, default=10, choices=range(1, 101), metavar='1..100')
    parser.add_argument('--cold-revision', default='35ad0bb6')
    parser.add_argument('--warm-revision', default='HEAD')
    parser.add_argument('--capture', nargs=3, type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if args.capture:
            result = capture(*args.capture)
        else:
            with tempfile.TemporaryDirectory(prefix='house-shared-worker-tick-') as directory:
                result = trial(Path(directory) / 'trial', args.events, args.cold_revision,
                               args.warm_revision)
        print(json.dumps(result, sort_keys=True, allow_nan=False))
        return 0
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f'Refused: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
