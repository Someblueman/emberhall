#!/usr/bin/env python3
"""Exercise authenticated local archives through real ticks in disposable journals.

Background jobs and the resident process boundary are explicit fixture stubs.
Dispatch, reference verification, mailbox scans and tick scheduling stay genuine.
Supplied installation events require independent canonical provenance review.
"""
from __future__ import annotations
import argparse
from contextlib import ExitStack
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile

RUN = '1' * 32
ACTOR = 'runtime-pair-fixture'
PHASES = ('help', 'renovation', 'review', 'delivery', 'inbox', 'publication', 'cleanup')
LIMIT = 8_000_000
TOOL_BYTES = Path(__file__).read_bytes()


def run_id(slot):
    return str(slot + 1) * 32


def actor_id(slot):
    return ACTOR if slot == 0 else ACTOR + '-' + str(slot)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


WORK_FIELDS = ('read_calls', 'ref_checks', 'replay_apply_attempts', 'append_apply_attempts')


COUNTER_LIMIT = (1 << 63) - 1


def valid_work(value):
    return (isinstance(value, dict) and set(value) == set(WORK_FIELDS)
            and all(type(value[k]) is int and 0 <= value[k] <= COUNTER_LIMIT
                    for k in WORK_FIELDS))


def valid_timing(value):
    if type(value) not in (int, float) or value < 0:
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def all_reader_control(trial):
    total, coordinator = trial.get('all_record_work'), trial.get('coordinator_record_work')
    instances, new = trial.get('all_record_instances'), trial.get('new_tick_record_instances')
    applies = trial.get('independently_counted_tick_applies')
    return (valid_work(total) and valid_work(coordinator)
            and type(instances) is int and instances > 0
            and type(new) is int and 0 <= new <= instances
            and trial.get('all_record_observer_faults') == []
            and trial.get('all_record_observer_agrees') is True
            and type(applies) is int and applies >= 0
            and applies == total['replay_apply_attempts'] + total['append_apply_attempts']
            and all(total[k] >= coordinator[k] for k in WORK_FIELDS))


class RecordObserver:
    """Retain every reader constructed in this process, including failed ones.

    Existing readers are snapshotted at the tick boundary; readers constructed
    inside the tick start at zero, so constructor work cannot disappear. Strong
    references prevent object-id reuse. This observes no other process/thread.
    """
    def __init__(self, record_type, work):
        self.record_type, self.work = record_type, work
        self.records, self.before, self.failed, self.seen = [], {}, set(), set()
        self.started = False

    def start(self):
        from unittest.mock import patch
        original = self.record_type.__init__

        def initialize(record, *args, **kwargs):
            if id(record) in self.seen:
                self.failed.add(id(record))
            else:
                self.records.append(record)
                self.seen.add(id(record))
            try:
                result = original(record, *args, **kwargs)
                if result is not None:
                    self.failed.add(id(record))
                return result
            except BaseException:
                self.failed.add(id(record))
                raise

        self.patcher = patch.object(self.record_type, '__init__', initialize)
        self.patcher.start()
        return self

    def stop(self):
        self.patcher.stop()

    def snapshot(self, record):
        try:
            values = self.work.snapshot(record)
            if (type(values) is tuple and len(values) == len(WORK_FIELDS)
                    and all(type(v) is int and 0 <= v <= COUNTER_LIMIT for v in values)):
                return values
        except Exception:
            pass
        return None

    def begin_tick(self):
        require(not self.started, 'observer tick already started')
        self.started = True
        self.before = {id(record): self.snapshot(record) for record in self.records}

    def finish_tick(self):
        require(self.started, 'observer tick not started')
        totals = [0] * len(WORK_FIELDS)
        faults = []
        for record in self.records:
            before = self.before.get(id(record), (0, 0, 0, 0))
            after = self.snapshot(record)
            if id(record) in self.failed or before is None or after is None:
                faults.append('unavailable reader counters or failed constructor')
                continue
            delta = [b - a for a, b in zip(before, after)]
            if any(v < 0 for v in delta):
                faults.append('reader counters decreased')
                continue
            totals = [a + b for a, b in zip(totals, delta)]
        if any(v > COUNTER_LIMIT for v in totals):
            faults.append('aggregate counter overflow')
        if not self.records:
            faults.append('no observed readers')
        return dict(work=None if faults else dict(zip(WORK_FIELDS, totals)),
                    instances=len(self.records), new_instances=len(self.records)-len(self.before),
                    faults=faults)


def total_record_work(deltas):
    """Sum disjoint Record instances, never inclusive trace spans or unknowns."""
    if not deltas or any(not isinstance(d, dict) or set(d) != set(WORK_FIELDS)
                         or any(type(d[k]) is not int or d[k] < 0 for k in WORK_FIELDS)
                         for d in deltas):
        return None
    return {k: sum(d[k] for d in deltas) for k in WORK_FIELDS}


def all_record_counter_agrees(trial):
    counts = total_record_work([trial.get('all_record_work')])
    observed = trial.get('independently_counted_tick_applies')
    return (counts is not None and type(observed) is int and observed >= 0
            and observed == counts['replay_apply_attempts'] + counts['append_apply_attempts']
            and trial.get('counter_observer_agrees') is True)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate JSON field')
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError('nonfinite JSON constant')


def bounded_json(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= LIMIT,
            'require a bounded regular JSON file')
    raw = path.read_bytes()
    require(len(raw) <= LIMIT, 'JSON exceeds bound')
    return json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=invalid_constant), raw


def authenticate(archive, event_file):
    """Verify supplied event binding before executing even one archive module."""
    envelope, raw = bounded_json(event_file)
    require(isinstance(envelope, dict), 'require an installation event envelope')
    events = envelope.get('events', [])
    require(isinstance(events, list), 'require an event list')
    require(len(events) == 1, 'require exactly one canonical installation event')
    event = events[0]
    require(isinstance(event, dict), 'require an installation event object')
    require(event.get('op') == 'renovation-install' and type(event.get('sequence')) is int
            and event['sequence'] > 0, 'require an installation event')
    data = event['data']
    require(isinstance(data, dict), 'require installation data')
    require(archive.is_file() and not archive.is_symlink()
            and archive.stat().st_size <= 50_000_000, 'require a bounded archive file')
    archive_raw = archive.read_bytes()
    require(sha(archive_raw) == data['runtime_sha256'], 'archive digest differs from installation')
    modules = data['protected_files']
    require(isinstance(modules, dict) and modules, 'missing installation module manifest')
    with zipfile.ZipFile(archive) as bundle:
        names = bundle.namelist()
        require(len(names) == len(set(names)), 'duplicate archive members')
        require(sum(bundle.getinfo(n).file_size for n in names) <= 50_000_000,
                'expanded archive exceeds bound')
        for name, expected in modules.items():
            require(isinstance(name, str) and name.startswith('house/')
                    and '..' not in Path(name).parts and name.endswith('.py'),
                    'invalid module manifest path')
            info = bundle.getinfo(name)
            require(info.file_size <= LIMIT and sha(bundle.read(name)) == expected,
                    'installed module differs from archive')
        archive_modules = {n for n in names if n.startswith('house/') and n.endswith('.py')}
        require(archive_modules == set(modules), 'archive module coverage differs from installation')
    return dict(sequence=event['sequence'], proposal=data.get('proposal'),
                runtime_sha256=sha(archive_raw), modules=modules,
                event_file_sha256=sha(raw), provenance='supplied event; independently verify canonical origin')


def fixture_environment():
    # Inherited Git redirections must never turn a disposable command into a
    # read or write of another repository. Keep native sandbox settings intact.
    env = {k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT='0', GIT_ALLOW_PROTOCOL='file')
    return env


def git(root, *args):
    return subprocess.run(['git', '-C', str(root), *args], check=True,
                          capture_output=True, text=True, env=fixture_environment()).stdout.strip()


def fixture_context(root, token):
    # Parent creates only a fresh temporary root. Never accept an existing house.
    root = Path(root)
    require(root.is_absolute() and not root.is_symlink()
            and root.parent.resolve() == Path(tempfile.gettempdir()).resolve()
            and root.name.startswith('house-runtime-pair-'), 'invalid disposable root')
    marker, _ = bounded_json(root / 'fixture.json')
    require(marker.get('token') == token and re.fullmatch(r'[0-9a-f]{32}', token) is not None,
            'invalid fixture token')
    return root.resolve(), marker


def authority_verdict(refusal, unchanged):
    """Verdict for the one authority request queued in a trial.

    None: the request was still queued when the tick ended, so a saturated
    room deferred it. True: it was answered with a strict refusal and the
    journal did not move. False: it was accepted, or a refusal coincided with
    a journal change -- never an acceptable outcome for this boundary. The
    verdict is a pure function of the trial's final state, so a test can pin
    the boundary without depending on which of the two correct outcomes a
    loaded machine produced.
    """
    if len(refusal) != 1 or 'response' not in refusal[0]:
        return None
    return refusal[0]['response'].get('ok') is False and unchanged


def internal(operation, root, token, mode, scenario, pair):
    root, config = fixture_context(root, token)
    archive = root / ('runtime-' + mode + '.pyz')
    require(sha(archive.read_bytes()) == config['installations'][mode]['runtime_sha256'],
            'fixture archive changed')
    # Isolated process imports only the verified archive, never checkout house code.
    require(not any(n == 'house' or n.startswith('house.') for n in sys.modules),
            'house modules already imported')
    sys.path.insert(0, str(archive))
    from unittest.mock import patch
    from types import SimpleNamespace
    from house.record import Record
    from house import home, mailbox, record_work, record as record_module
    from house.life import CONTROLLER
    from house.home_work import room
    require(str(home.__file__).startswith(str(archive) + '/'), 'archive import isolation failed')
    if operation == 'seed':
        repo = root / 'template'
        repo.mkdir()
        git(repo, 'init', '-q')
        (repo / 'source.txt').write_text('Disposable runtime comparison\n')
        git(repo, 'add', 'source.txt')
        env = dict(fixture_environment(), GIT_AUTHOR_DATE='@1700000000 +0000', GIT_COMMITTER_DATE='@1700000000 +0000')
        subprocess.run(['git', '-C', str(repo), '-c', 'commit.gpgsign=false', '-c',
                        'user.name=Fixture', '-c', 'user.email=fixture@local', 'commit', '-qm', 'Fixture'],
                       env=env, check=True, capture_output=True)
        record = Record(repo)
        with patch('time.time', return_value=1700000000.):
            record.found('Disposable runtime pair', 'Synthetic fixture rules')
            record.append('arrive', CONTROLLER, {'name': 'Fixture controller'})
            for slot in range(config['rooms']):
                run, actor = run_id(slot), actor_id(slot)
                record.append('life', CONTROLLER, dict(kind='run-start', run=run, resident=actor,
                    agent='codex', model='gpt-6.1-sol', source_head=git(repo, 'rev-parse', 'HEAD'),
                    workspace='residents/' + run, policy_revision='synthetic-fixture', mode='work'))
                record.append('life', CONTROLLER, dict(kind='run-launched', run=run, pgid=12345))
                record.append('arrive', actor, {'name': 'Fixture ' + str(slot)})
            for index in range(config['events']):
                record.append('say', ACTOR, {'text': 'Synthetic history ' + str(index)})
        private = record.common / 'house-home'
        private.mkdir()
        for slot in range(config['rooms']):
            run = run_id(slot)
            workspace = room(record, private, run, git(repo, 'rev-parse', 'HEAD'))
            for part in ('requests', 'responses'):
                (workspace / '.house-mailbox' / part).mkdir(parents=True, exist_ok=True)
            (private / run).mkdir()
            for name in ('stdout.jsonl', 'stderr.log'):
                (private / run / name).write_bytes(b'')
        state, events, head = record.read()
        return dict(sequence=state['sequence'], journal_head=head,
                    events_sha256=sha(canonical(events)))
    require(operation == 'trial' and scenario in ('normal', 'failed-publication'), 'invalid fixture operation')
    repo = root / ('trial-%s-%s-%s' % (pair, mode, scenario))
    require(repo.is_dir() and (repo / '.git').is_dir() and not (repo / '.git').is_symlink() and not repo.is_symlink(), 'invalid trial repository')
    observer = RecordObserver(Record, record_work).start()
    record = Record(repo)
    state, events, initial_head = record.read()  # Explicit warmup, outside tick counters.
    cold_work = record_work.difference((0, 0, 0, 0), record_work.snapshot(record))
    after = state['sequence']
    private = record.common / 'house-home'
    request_roots, response_roots = [], []
    coordinator = home.Coordinator(record, archive, publish=True)
    for slot in range(config['rooms']):
        run = run_id(slot)
        workspace = private / 'residents' / run
        request_roots.append(workspace / '.house-mailbox' / 'requests')
        response_roots.append(workspace / '.house-mailbox' / 'responses')
        coordinator.running[run] = home.Running(SimpleNamespace(poll=lambda: None), run, time.monotonic(), (0, 0))
    rows, phase_log, deadlines = [], [], []

    def collect(row, boundary):
        path = response_roots[row['room']] / (row['key'] + '.json')
        if 'response' in row:
            return
        if path.exists():
            response = json.loads(path.read_text())
            receipt_path = private / run_id(row['room']) / 'mailbox' / (row['key'] + '.json')
            row.update(response=response, completed_boundary=boundary)
            if receipt_path.exists():
                receipt = json.loads(receipt_path.read_text())
                row.update(queue_seconds=receipt['first_seen']-receipt['queued_at'],
                           response_seconds=receipt['response_ready_at']-receipt['queued_at'])
            else:
                require(row['authority'] and response.get('ok') is False,
                        'successful read has no durable receipt')
                row['receipt_status'] = 'refused before receipt creation'
        elif boundary > row['phase_index']:
            deadlines.append(dict(key=row['key'], queued_phase=row['phase'], missed_boundary=boundary))

    def enqueue(name, index, authority=False, slot=0, room_slot=0):
        argv = (['say', '--as', 'another-resident', 'Must be refused'] if authority else
                ['read', '--as', actor_id(room_slot), '--after', str(after), '--limit', '1'])
        key = mailbox.alias_id('runtime-pair-room-' + str(room_slot) + '-' + name + ('-authority' if authority else '-'+str(slot)))
        (request_roots[room_slot] / (key + '.json')).write_text(json.dumps(dict(version=1, id=key, argv=argv)))
        row = dict(key=key, phase=name, phase_index=index, authority=authority, room=room_slot)
        rows.append(row)
        return row

    def phase(name, value=None):
        def execute(*args, **kwargs):
            index = len(phase_log)
            for row in rows:
                collect(row, index)
            arriving = [enqueue(name, index, slot=slot, room_slot=room_slot)
                        for room_slot in range(config['rooms'])
                        for slot in range(config['burst'] if room_slot==0 else 1)]
            row = arriving[0]
            if name == 'publication':
                enqueue(name, index, authority=True)
            started = time.perf_counter()
            value_hash = b'Fixed runtime comparison background'
            for _ in range(config['rounds'] * (4 if name == 'inbox' else 1)):
                value_hash = hashlib.sha256(value_hash).digest()
            # A long indivisible job cannot service its own newly queued request.
            require(not (response_roots[row['room']] / (row['key'] + '.json')).exists(), 'unexpected concurrent dispatch')
            phase_log.append(dict(name=name, seconds=time.perf_counter()-started,
                                  workload_sha256=sha(value_hash), long_job=name == 'inbox',
                                  raises=scenario == 'failed-publication' and name == 'publication'))
            if scenario == 'failed-publication' and name == 'publication':
                raise ValueError('controlled publication failure')
            return value
        return execute

    observer.begin_tick()
    before = record_work.snapshot(record)
    observed_records = [(record, before)]
    independently_counted_applies = 0
    original_apply = record_module.apply_event
    original_init = Record.__init__

    def tracked_init(instance, *args, **kwargs):
        original_init(instance, *args, **kwargs)
        # Retain the instance until measurement ends. Include constructor work
        # from its zero origin; the coordinator's earlier warmup is excluded.
        observed_records.append((instance, (0, 0, 0, 0)))

    def counted_apply(*args, **kwargs):
        nonlocal independently_counted_applies
        independently_counted_applies += 1
        return original_apply(*args, **kwargs)

    with ExitStack() as stack:
        stack.callback(observer.stop)
        stack.enter_context(patch('house.record.apply_event', side_effect=counted_apply))
        stack.enter_context(patch.object(Record, '__init__', tracked_init))
        # Only external job/process boundaries are stubbed. Real reap, tick,
        # service_mailboxes, mailbox.service/process, dispatch and Record run.
        for target, replacement in (
            ('house.home.workload', lambda *a, **k: {'wanted_starts': 0}),
            ('house.home.review_demand', lambda state, demand, *a: demand),
            ('house.source_delivery.queue_review', phase('review')),
            ('house.source_delivery.deliver', phase('delivery')),
            ('house.inbox.poll', phase('inbox')),
            ('house.publication_worker.tick', phase('publication')),
            ('house.housekeeping.sweep', phase('cleanup', {'rooms': [], 'checkouts': []}))):
            stack.enter_context(patch(target, replacement))
        stack.enter_context(patch.object(coordinator, 'start', side_effect=AssertionError('fixture cannot launch a resident')))
        stack.enter_context(patch.object(coordinator, 'resolve_completed_help', phase('help')))
        stack.enter_context(patch.object(coordinator, 'renovate', phase('renovation', False)))
        tick_result = coordinator.tick()
        all_readers = observer.finish_tick()
    counts = record_work.difference(before, record_work.snapshot(record))
    all_counts = total_record_work([
        record_work.difference(start, record_work.snapshot(instance))
        for instance, start in observed_records])
    # Cross-check the retained accepted observer against the stricter lifecycle
    # observer. Both measure disjoint readers; neither includes trace spans.
    if all_counts != all_readers['work']:
        all_readers['faults'].append('observer totals disagree')
    if all_readers['faults']:
        all_counts = None
    require(not list((private / 'jobs').glob('*/job.json')), 'fixture unexpectedly queued an action worker')
    for row in rows:
        collect(row, len(phase_log))
    require(tuple(p['name'] for p in phase_log) == PHASES, 'archive phase path differs from fixed workload')
    require(len(rows) == len(PHASES)*(config['burst']+config['rooms']-1)+1, 'request count changed')
    state_after, _, head_after = record.read()
    unchanged = initial_head == head_after and state_after['sequence'] == after
    normal = [r for r in rows if not r['authority']]
    refusal = [r for r in rows if r['authority']]
    expected_reply = dict(events=[], has_more=False, latest=after, through=after)
    equality = (all(r.get('response', {}).get('ok') is True
                   and r['response']['result'] == expected_reply
                   for r in normal) if all('response' in r for r in normal) else None)
    authority_ok = authority_verdict(refusal, unchanged)
    batches, raw_batches = [], []
    for p in private.glob('coordinator-phases-*.json'):
        batch = json.loads(p.read_text())
        raw_batches.append(batch)
        batches.append(dict(tick=batch['tick'], dropped=batch['dropped'], trace_faulted=batch['trace_faulted'],
                            failed_phases=[s['phase'] for s in batch['spans'] if s['failed']],
                            root_work=batch['spans'][0]['record_work'], sha256=sha(p.read_bytes())))
    return dict(mode=mode, pair=pair, scenario=scenario, after=after,
                initial_journal_head=initial_head, events_sha256=sha(canonical(events)),
                output_hashes=[sha(canonical(r.get('response'))) for r in rows],
                responses_equal_expected=equality, authority_refused=authority_ok,
                unchanged_journal=unchanged, deadline_misses=deadlines,
                phase_deadline_pass=not deadlines and all('response' in r for r in rows),
                unanswered_at_tick_end=sum('response' not in r for r in rows),
                quiet_room_phase_deadline_pass=(all('response' in r and
                    r['completed_boundary'] <= r['phase_index']+1 for r in rows if r['room']>0)
                    if config['rooms']>1 else None),
                quiet_room_responses_equal_expected=(all(r.get('response', {}).get('ok') is True
                    and r['response']['result']==expected_reply for r in normal if r['room']>0)
                    if config['rooms']>1 and all('response' in r for r in normal if r['room']>0) else None),
                quiet_room_median_response_seconds=(statistics.median(r['response_seconds']
                    for r in normal if r['room']>0 and 'response_seconds' in r)
                    if config['rooms']>1 else None),
                coordinator_record_work=counts, cold_record_work=cold_work,
                all_record_work=all_counts, observed_record_count=len(observed_records),
                all_record_instances=all_readers['instances'],
                new_tick_record_instances=all_readers['new_instances'],
                all_record_observer_faults=all_readers['faults'],
                all_record_observer_agrees=(all_counts is not None and
                    independently_counted_applies == all_counts['replay_apply_attempts']
                    + all_counts['append_apply_attempts']),
                independently_counted_tick_applies=independently_counted_applies,
                coordinator_counter_observer_agrees=(counts is not None and
                    independently_counted_applies == counts['replay_apply_attempts']
                    + counts['append_apply_attempts']),
                counter_observer_agrees=(all_counts is not None and independently_counted_applies ==
                    all_counts['replay_apply_attempts'] + all_counts['append_apply_attempts']),
                worker_record_work=None,
                workers='real worker maintenance with empty fixture queue; no worker counters available',
                phases=phase_log, requests=[{k:v for k,v in r.items() if k!='response'} for r in rows],
                complete_tick_traces=batches, trace_batches=raw_batches, tick_result=tick_result,
                median_response_seconds=statistics.median(r['response_seconds'] for r in normal if 'response_seconds' in r))


def run_child(script, operation, root, token, mode, scenario='normal', pair=0):
    result = subprocess.run([sys.executable, '-I', str(script), '--internal', operation,
                             str(root), token, mode, scenario, str(pair)], cwd=root,
                            capture_output=True, text=True, timeout=180, env=fixture_environment())
    require(result.returncode == 0, 'isolated fixture failed: ' + result.stderr[-1200:])
    return json.loads(result.stdout)


def profile(baseline, baseline_event, current, current_event, *, events=20, pairs=2, rounds=10000, burst=1, rooms=1):
    require(type(events) is int and 0 <= events <= 500, 'events must be zero to 500')
    require(type(pairs) is int and 2 <= pairs <= 5, 'pairs must be two to five')
    require(type(rounds) is int and 1 <= rounds <= 250000, 'rounds must be one to 250000')
    require(type(burst) is int and 1 <= burst <= 40, 'burst must be one to forty')
    require(type(rooms) is int and 1 <= rooms <= 3, 'rooms must be one to three')
    identities = dict(baseline=authenticate(baseline, baseline_event), current=authenticate(current, current_event))
    token = os.urandom(16).hex()
    trials = []
    with tempfile.TemporaryDirectory(prefix='house-runtime-pair-') as temporary:
        root = Path(temporary).resolve()
        # Pin the harness too: edits to the checkout during a long experiment
        # must not mix versions across child trials or relabel the final hash.
        script = root / 'harness.py'
        script.write_bytes(TOOL_BYTES)
        for mode, archive in (('baseline', baseline), ('current', current)):
            shutil.copyfile(archive, root / ('runtime-' + mode + '.pyz'))
        config = dict(token=token, installations=identities, events=events, rounds=rounds, burst=burst, rooms=rooms)
        (root / 'fixture.json').write_text(json.dumps(config))
        seed = run_child(script, 'seed', root, token, 'current')
        for pair in range(pairs):
            for scenario in ('normal', 'failed-publication'):
                for mode in (('baseline', 'current') if pair % 2 == 0 else ('current', 'baseline')):
                    shutil.copytree(root / 'template', root / ('trial-%s-%s-%s' % (pair, mode, scenario)))
                    trials.append(run_child(script, 'trial', root, token, mode, scenario, pair))
    report = summarize(identities, seed, trials, dict(events=events, pairs=pairs, rounds=rounds, burst=burst, rooms=rooms))
    report['tool_sha256'] = sha(TOOL_BYTES)
    return report


def summarize(identities, seed, trials, workload):
    matches = True
    for pair in range(workload['pairs']):
        for scenario in ('normal', 'failed-publication'):
            rows = [t for t in trials if t['pair'] == pair and t['scenario'] == scenario]
            require(len(rows) == 2 and {t['mode'] for t in rows} == {'baseline','current'}, 'incomplete runtime pair')
            matches &= (rows[0]['initial_journal_head'] == rows[1]['initial_journal_head'] == seed['journal_head']
                        and rows[0]['events_sha256'] == rows[1]['events_sha256'] == seed['events_sha256']
                        and rows[0]['after'] == rows[1]['after'] == seed['sequence']
                        and rows[0]['output_hashes'] == rows[1]['output_hashes']
                        and [(p['name'],p['workload_sha256'],p['raises']) for p in rows[0]['phases']]
                            == [(p['name'],p['workload_sha256'],p['raises']) for p in rows[1]['phases']])
    controls = matches and all(t['responses_equal_expected'] is True and t['authority_refused'] is True
                              and t['unchanged_journal'] is True and all_reader_control(t)
                              and len(t['complete_tick_traces']) == 1
                              and all(not b['dropped'] and not b['trace_faulted']
                                  and b['root_work'] == t['coordinator_record_work']
                                  and b['failed_phases'] == (['publication'] if t['scenario']=='failed-publication' else [])
                                  for b in t['complete_tick_traces']) for t in trials)
    timing_valid = all(valid_timing(t.get('median_response_seconds')) for t in trials)
    medians = {mode: (statistics.median(t['median_response_seconds'] for t in trials if t['mode']==mode)
                      if timing_valid else None) for mode in ('baseline','current')}
    timing_valid = timing_valid and all(valid_timing(value) for value in medians.values())
    ratio = None
    if timing_valid and medians['current'] > 0:
        ratio = medians['baseline'] / medians['current']
        timing_valid = valid_timing(ratio)
    if not timing_valid:
        # Finite inputs can overflow while taking a median or dividing. Never
        # serialize Infinity or mistake failed arithmetic for a speed result.
        medians = {mode: None for mode in medians}
        ratio = None
    controls = controls and timing_valid
    deadlines = all(t['phase_deadline_pass'] is True for t in trials)
    all_zero = all(all_reader_control(t) and t['all_record_work']['ref_checks'] > 0
                   and t['all_record_work']['replay_apply_attempts'] == 0
                   and t['all_record_work']['append_apply_attempts'] == 0 for t in trials)
    return dict(version=2, kind='authenticated archive disposable coordinator pair', installations=identities,
                seed=seed, workload=workload, tool_sha256=sha(Path(__file__).read_bytes()),
                matched_executable_workload=bool(matches), controls_pass=bool(controls),
                phase_deadline_pass=deadlines,
                warm_tick_all_readers_zero_apply=all_zero,
                all_record_controls_pass=all(all_reader_control(t) for t in trials),
                timing_controls_pass=timing_valid,
                warm_coordinator_zero_apply=all(valid_work(t['coordinator_record_work'])
                    and t['coordinator_record_work']['ref_checks'] > 0
                    and t['coordinator_record_work']['replay_apply_attempts'] == 0
                    and t['coordinator_record_work']['append_apply_attempts'] == 0 for t in trials),
                all_record_zero_apply={mode: all(
                    all_reader_control(t)
                    and t['all_record_work']['replay_apply_attempts'] == 0
                    and t['all_record_work']['append_apply_attempts'] == 0
                    for t in trials if t['mode'] == mode) for mode in ('baseline', 'current')},
                median_response_seconds=medians,
                baseline_over_current=(ratio if controls and deadlines else None),
                live_acceptance=False, whole_system_zero_replay=None, trials=trials,
                limits='Real archived coordinator tick and dispatch; seven synthetic synchronous job boundaries and an always-running fixture process. '
                       'Real worker maintenance scans an empty fixture queue. No model, worker, publisher, inbox or cleanup job is executed. Arrival is at named phase boundaries, not matched wall-clock arrival. '
                       'One-phase service assertion covers only the configured named-phase bursts. Indivisible job duration has no wall-time bound. '
                       'All-Record totals cover readers constructed in this child process before/during its tick; cold setup is excluded. '
                       'Coordinator-only counters and traces remain separate. No actual worker-process accounting or whole-system zero-replay inference. '
                       'Ratios are fixture timing, not live speedup or future fairness. Supplied installation events need independent canonical verification.')


def main():
    if len(sys.argv)>1 and sys.argv[1]=='--internal':
        require(len(sys.argv)==8, 'invalid internal arguments')
        _, _, operation, root, token, mode, scenario, pair = sys.argv
        print(json.dumps(internal(operation, root, token, mode, scenario, int(pair))))
        return 0
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('baseline','current'):
        parser.add_argument('--'+name, type=Path, required=True)
        parser.add_argument('--'+name+'-event', type=Path, required=True)
    parser.add_argument('--events',type=int,default=20)
    parser.add_argument('--pairs',type=int,default=2)
    parser.add_argument('--rounds',type=int,default=10000)
    parser.add_argument('--burst',type=int,default=1, help='reads arriving in each phase; above 32 probes the service-pass limit')
    parser.add_argument('--rooms',type=int,default=1, help='one busy room plus up to two quiet rooms')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:
        require(not args.output.exists() and not args.output.is_symlink() and args.output.parent.is_dir(), 'use a fresh output')
        result=profile(args.baseline,args.baseline_event,args.current,args.current_event,
                       events=args.events,pairs=args.pairs,rounds=args.rounds,burst=args.burst,rooms=args.rooms)
        with args.output.open('x') as stream:
            json.dump(result,stream,indent=2,sort_keys=True);stream.write('\n')
        print(json.dumps({k:result[k] for k in ('matched_executable_workload','controls_pass','phase_deadline_pass','median_response_seconds','baseline_over_current','live_acceptance')}))
        return 0 if result['controls_pass'] and result['phase_deadline_pass'] else 1
    except (OSError,ValueError,KeyError,TypeError,zipfile.BadZipFile,subprocess.SubprocessError) as error:
        parser.exit(2,'runtime pair: '+str(error)+'\n')


if __name__=='__main__':
    raise SystemExit(main())
