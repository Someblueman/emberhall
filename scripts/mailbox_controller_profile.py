#!/usr/bin/env python3
"""Paired disposable mailbox experiment; never opens the canonical journal.

The baseline EMULATES discarded Record injection and end-of-batch service.
It is not a historical executable or a live coordinator measurement.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from house import mailbox, record as record_module
from house.__main__ import run as dispatch
from house.record import Record
from house.work_metrics import seconds

ACTOR = 'synthetic-controller-resident'
EPOCH = 1700000000.0
COMMANDS = (
    ('read', '--as', ACTOR, '--after', '0', '--limit', '5'),
    ('status', '--tasks'), ('rules',), ('lesson', 'sample', '--as', ACTOR),
    ('say', '--as', ACTOR, 'Synthetic controlled write'),
)


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def runtime_identity(archive: Path | None, modules: dict) -> dict:
    if archive is None:
        return {'provided': False, 'matches_source': False}
    with zipfile.ZipFile(archive) as bundle:
        members = {name: sha(bundle.read(name)) for name in bundle.namelist()
                   if name.startswith('house/') and name.endswith('.py')}
    return {'provided': True, 'archive_sha256': sha(archive.read_bytes()),
            'module_count': len(members), 'matches_source': members == modules}


def workload(rounds: int) -> str:
    value = b'Emberhall fixed background work'
    for _ in range(rounds):
        value = hashlib.sha256(value).digest()
    return value.hex()


def summarize(rows: list[dict]) -> dict:
    if not rows:
        raise ValueError('no completed requests')
    for row in rows:
        if not row['queued_at'] <= row['response_ready_at'] <= row['observed_at']:
            raise ValueError('receipt clock order violated')
    return {
        'median_response_seconds': statistics.median(
            r['response_ready_at'] - r['queued_at'] for r in rows),
        'mailbox_seconds': seconds([(r['queued_at'], r['response_ready_at']) for r in rows]),
        'median_observed_wall_seconds': statistics.median(
            r['observed_at'] - r['queued_at'] for r in rows),
    }


def trial(template: Path, destination: Path, mode: str, rounds: int) -> dict:
    if mode not in ('baseline', 'current'):
        raise ValueError('unknown experiment mode')
    shutil.copytree(template, destination)
    record = Record(destination)
    room = destination / 'synthetic-room'; room.mkdir()
    receipts = destination / 'synthetic-receipts'; receipts.mkdir()
    # Both controllers start verified and warm. Only the baseline dispatch
    # deliberately discards this Record, reproducing the old call shape.
    mailbox.snapshot(record)
    pending, rows, jobs = [], [], []
    original = record_module.apply_event
    applied = 0

    def apply(state, event, **kwargs):
        nonlocal applied
        applied += 1
        return original(state, event, **kwargs)

    def selected(args, *, record):
        # Freeze only command semantics, never receipt/elapsed clocks. Both
        # modes produce the same mutation event and read metadata timestamps.
        with patch('time.time', return_value=EPOCH), patch.dict(os.environ, {
                'GIT_AUTHOR_DATE': '@1700000000 +0000',
                'GIT_COMMITTER_DATE': '@1700000000 +0000'}):
            return dispatch(args, **({'record': record} if mode == 'current' else {}))

    def serve():
        nonlocal applied
        while pending:
            index, request, queued = pending.pop(0)
            key = request['id']; before = applied
            started = time.time()
            with mailbox.directory(receipts) as fd:
                response = mailbox.process(record, room, ACTOR, 'controlled-run', key,
                                           request, fd, queued_at=queued)
            observed = time.time()
            if not response or not response.get('ok'):
                detail = (response.get('error') if isinstance(response, dict) else None) or 'empty response'
                raise ValueError(
                    f"controlled request failed ({mode} #{index} {request['argv'][0]}): {detail}"
                )
            saved = json.loads((receipts / (key + '.json')).read_bytes())
            rows.append({'request': index, 'command': request['argv'][0],
                         'queued_at': saved['queued_at'], 'dispatch_started_at': started,
                         'response_ready_at': saved['response_ready_at'], 'observed_at': observed,
                         'apply_event_count': applied - before,
                         'output_sha256': sha(json.dumps(response['result'], sort_keys=True).encode())})

    with patch('house.record.apply_event', side_effect=apply), \
            patch('house.mailbox.dispatch', side_effect=selected):
        for index, argv in enumerate(COMMANDS):
            start = time.perf_counter()
            digest = workload(rounds)
            jobs.append({'phase': index, 'seconds': time.perf_counter() - start, 'sha256': digest})
            # Identical named arrival boundary in each mode, after one fixed
            # indivisible background job. No claim of identical wall arrivals.
            key = mailbox.alias_id(f'controlled-request-{index}')
            pending.append((index, {'version': 1, 'id': key, 'argv': list(argv)}, time.time()))
            if mode == 'current':
                serve()
        serve()
    return {'mode': mode, 'requests': rows, 'background_jobs': jobs, **summarize(rows)}


def profile(events: int = 100, pairs: int = 3, rounds: int = 10000,
            runtime_archive: Path | None = None) -> dict:
    if type(events) is not int or not 0 <= events <= 5000:
        raise ValueError('events must be an integer from zero to 5000')
    if type(pairs) is not int or not 2 <= pairs <= 10:
        raise ValueError('pairs must be an integer from two to ten')
    if type(rounds) is not int or not 0 <= rounds <= 1000000:
        raise ValueError('background rounds must be zero to one million')
    source = Path(__file__).resolve().parents[1]
    identities = {str(p.relative_to(source)): sha(p.read_bytes())
                  for p in sorted((source / 'house').glob('*.py'))}
    runtime = runtime_identity(runtime_archive, identities)
    trials = []
    outputs_equal = True
    with tempfile.TemporaryDirectory(prefix='house-controlled-mailbox-') as temporary:
        root = Path(temporary); template = root / 'template'; template.mkdir()
        subprocess.run(['git', 'init', '-q', str(template)], check=True, capture_output=True)
        record = Record(template)
        with patch('time.time', return_value=EPOCH):
            record.found('Synthetic controller profile', 'Synthetic rules')
            record.append('arrive', ACTOR, {'name': 'Synthetic fixture'})
            record.append('learn', ACTOR, {'lesson': 'sample', 'key': 'sample',
                'claim': 'Synthetic claim', 'evidence': 'Synthetic evidence'})
            for index in range(events):
                record.append('say', ACTOR, {'text': f'Synthetic history {index}'})
        initial_events = record.read()[0]['sequence']
        for pair in range(pairs):
            order = ('baseline', 'current') if pair % 2 == 0 else ('current', 'baseline')
            current_pair = []
            for mode in order:
                result = trial(template, root / f'{pair}-{mode}', mode, rounds)
                result['pair'] = pair; trials.append(result); current_pair.append(result)
            if ([r['output_sha256'] for r in current_pair[0]['requests']] !=
                    [r['output_sha256'] for r in current_pair[1]['requests']]):
                outputs_equal = False
    summaries = {mode: {field: statistics.median(t[field] for t in trials if t['mode'] == mode)
                        for field in ('median_response_seconds', 'mailbox_seconds', 'median_observed_wall_seconds')}
                 for mode in ('baseline', 'current')}
    ratios = {field: summaries['baseline'][field] / summaries['current'][field]
              for field in summaries['current']}
    count_checks = all(
        r['apply_event_count'] == (1 if r['command'] == 'say' else 0)
        for t in trials if t['mode'] == 'current' for r in t['requests'])
    return {'kind': 'controlled disposable controller emulation', 'version': 1,
            'protocol': {'events': initial_events, 'pairs': pairs, 'background_sha256_rounds': rounds,
                         'commands': [list(c) for c in COMMANDS], 'arrival': 'after each fixed background phase',
                         'baseline': 'emulated cold dispatch; service only after all five jobs',
                         'current': 'warm dispatch; service after each job',
                         'clock': 'real Unix receipt timestamps; semantics alone fixed to fixture epoch',
                         'observation': 'controller reads completed receipt immediately; no client process or polling'},
            'source_modules_sha256': identities, 'tool_sha256': sha(Path(__file__).read_bytes()),
            'runtime_identity': runtime,
            'outputs_equal': outputs_equal, 'warm_read_zero_write_one': count_checks,
            'summaries': summaries, 'baseline_over_current': ratios,
            'controlled_thresholds': {'controls_pass': outputs_equal and count_checks,
                                     'fivefold_response': outputs_equal and count_checks and ratios['median_response_seconds'] >= 5,
                                     'halved_mailbox_seconds': outputs_equal and count_checks and ratios['mailbox_seconds'] >= 2},
            'installed_acceptance': False,
            'limits': 'Not historical runtime or live evidence. Phase arrivals favor interleaving; indivisible job waits, actual client startup/polling and other scheduler paths are unmeasured. Ratios cover this fixed mixed workload only.',
            'trials': trials}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events', type=int, default=100)
    parser.add_argument('--pairs', type=int, default=3)
    parser.add_argument('--rounds', type=int, default=10000)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--runtime-archive', type=Path,
                        help='optional pinned archive: hash and compare without executing it')
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink() or not args.output.parent.is_dir():
        parser.error('use a new output in an existing directory')
    try:
        report = profile(args.events, args.pairs, args.rounds, args.runtime_archive)
        with args.output.open('x') as output:
            json.dump(report, output, indent=2, sort_keys=True); output.write('\n')
        print(json.dumps({key: report[key] for key in ('outputs_equal', 'warm_read_zero_write_one',
                           'summaries', 'baseline_over_current', 'controlled_thresholds', 'installed_acceptance')}))
        return 0 if report['warm_read_zero_write_one'] and report['outputs_equal'] else 1
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(2, f'controller profile: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
