#!/usr/bin/env python3
"""Join saved mailbox receipts and private worker observations, entirely offline.

The expected archive digest must come from an independently checked installation.
Matching supplied bytes establishes consistency, never their authenticity.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat

LIMIT = 4_000_000
KEY = re.compile(r'[0-9a-f]{64}\Z')
RUN = re.compile(r'[0-9a-f]{32}\Z')
FIELDS = {'read_calls', 'ref_checks', 'replay_apply_attempts', 'append_apply_attempts'}
OBSERVATION = {'format', 'job', 'pid', 'started_at', 'runtime_sha256',
               'runtime_verified', 'action_ok', 'record_work'}
# The observer measures only these action workers, not ordinary read dispatch.
ACTIONS = {'council', 'integrate', 'runtime-test', 'runtime-refresh', 'checkpoint',
           'review-complete', 'view', 'read-site', 'reedbank'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def key(value):
    return isinstance(value, str) and KEY.fullmatch(value) is not None


def clock(value):
    try:
        return type(value) in (int, float) and math.isfinite(value) and value >= 0
    except OverflowError:
        return False


def observation_reason(value, job, result, runtime_sha256):
    if value is None:
        return 'missing observation'
    if not isinstance(value, dict) or set(value) != OBSERVATION:
        return 'invalid observation schema'
    if len(json.dumps(value, allow_nan=False).encode()) > 4096:
        return 'oversized observation'
    if value['format'] != 'house-worker-record-work-v1':
        return 'unknown observation format'
    if (value['job'] != job['id'] or type(value['pid']) is not int
            or value['pid'] <= 0 or type(job.get('pgid')) is not int
            or value['pid'] != job.get('pgid')
            or not clock(value['started_at'])
            or type(job.get('started_at')) not in (int, float)
            or value['started_at'] != job['started_at']):
        return 'stale or mismatched worker attempt'
    if (value['runtime_sha256'] != runtime_sha256
            or value['runtime_sha256'] != job.get('runtime_sha256')
            or value['runtime_verified'] is not True):
        return 'unverified or mismatched worker runtime'
    if value['action_ok'] is not True or result.get('ok') is not True:
        return 'unsuccessful worker observation'
    counts = value['record_work']
    if counts is None:
        return 'unavailable counters'
    if (not isinstance(counts, dict) or set(counts) != FIELDS
            or any(type(v) is not int or not 0 <= v <= 2**63-1 for v in counts.values())):
        return 'invalid counters'
    return None


def analyze(data, runtime_sha256):
    require(key(runtime_sha256), 'invalid expected runtime digest')
    # Also applies to imported callers, who do not pass through the JSON loader.
    try:
        require(len(json.dumps(data, allow_nan=False).encode()) <= LIMIT, 'input too large')
    except (TypeError, OverflowError, RecursionError):
        raise ValueError('invalid JSON data') from None
    require(isinstance(data, dict) and set(data) == {'version', 'run', 'attempts'}
            and type(data['version']) is int and data['version'] == 1,
            'invalid worker projection')
    run = data['run']
    require(isinstance(run, str) and RUN.fullmatch(run), 'invalid run identity')
    attempts = data['attempts']
    require(isinstance(attempts, list) and 1 <= len(attempts) <= 32,
            'require one to thirty-two attempts')
    seen, processes, rows = set(), set(), []
    for item in attempts:
        require(isinstance(item, dict)
                and set(item) == {'request', 'response', 'job', 'result', 'observation'},
                'invalid attempt envelope')
        request, response, job, result = (item[k] for k in
                                         ('request', 'response', 'job', 'result'))
        require(isinstance(request, dict) and set(request) == {'version', 'id', 'argv'}
                and type(request['version']) is int and request['version'] == 1
                and key(request['id']), 'invalid saved request')
        request_key, argv = request['id'], request['argv']
        require(request_key not in seen, 'duplicate request')
        seen.add(request_key)
        require(isinstance(argv, list) and 1 <= len(argv) <= 128
                and all(isinstance(a, str) and len(a) <= 100_000 for a in argv)
                and argv[0] in ACTIONS, 'not a bounded worker action')
        fingerprint = hashlib.sha256(json.dumps(argv, separators=(',', ':')).encode()).hexdigest()
        requestid = 'mailbox-' + run + '-' + request_key
        jobid = hashlib.sha256(requestid.encode()).hexdigest()
        require(isinstance(job, dict) and job.get('id') == jobid
                and job.get('run') == run and job.get('requestid') == requestid
                and job.get('argv') == argv, 'job does not match exact request')
        require(key(job.get('runtime_sha256'))
                and job['runtime_sha256'] == runtime_sha256,
                'job runtime differs from expected installation')
        row = dict(request_key=request_key, job=jobid, status='unavailable')
        # An unfinished action may have no response or result. Retain that gap.
        if job.get('status') != 'done':
            require(job.get('status') in {'queued', 'running'}, 'invalid job status')
            row['reason'] = 'worker not complete'
        elif not isinstance(result, dict) or type(result.get('ok')) is not bool:
            row['reason'] = 'missing or malformed worker result'
        elif result['ok'] is not True:
            row['reason'] = 'worker action failed'
        elif (job.get('duplicate_of') is not None
              or (isinstance(result.get('result'), dict)
                  and result['result'].get('status') == 'in-progress')):
            row['reason'] = 'duplicate response did not execute a worker'
        else:
            require(set(result) == {'ok', 'result'}, 'invalid successful worker result')
            require(isinstance(response, dict) and set(response) == {'id', 'sha256', 'ok', 'result'}
                    and response['id'] == request_key and response['sha256'] == fingerprint
                    and response['ok'] is True
                    and digest(response['result']) == digest(result['result']),
                    'receipt does not match worker result')
            reason = observation_reason(item['observation'], job, result, runtime_sha256)
            if reason:
                row['reason'] = reason
            else:
                observation = item['observation']
                identity = (observation['pid'], observation['started_at'])
                require(identity not in processes, 'worker attempt counted twice')
                processes.add(identity)
                row.update(status='observed', pid=observation['pid'],
                           started_at=observation['started_at'],
                           record_work=observation['record_work'].copy())
        rows.append(row)
    observed = [r for r in rows if r['status'] == 'observed']
    complete = len(observed) == len(rows)
    return dict(version=1, kind='matched saved worker Record observations',
                run=run, runtime_sha256=runtime_sha256, attempts=rows,
                observed=len(observed), unavailable=len(rows)-len(observed),
                all_selected_workers_observed_zero_apply=(complete and all(
                    r['record_work']['replay_apply_attempts'] == 0
                    and r['record_work']['append_apply_attempts'] == 0 for r in observed)),
                whole_system_zero_replay=None, milestone_acceptance=False,
                limits='Supplied-byte consistency only; independently verify installation and '
                       'private capture provenance. Inclusive worker Record lifetime counts; '
                       'never add to coordinator or nested counts. No latency, speedup, '
                       'fairness, authority-mutation audit or whole-system coverage claim.')


def unique_pairs(pairs):
    value = {}
    for name, item in pairs:
        require(name not in value, 'duplicate JSON field')
        value[name] = item
    return value


def load(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_size <= LIMIT,
                'input must be a bounded regular file')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            raw = stream.read(LIMIT+1)
        after = os.fstat(fd)
        identity = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
        require(identity(before) == identity(after) and len(raw) <= LIMIT,
                'input changed or exceeds bound')
    finally:
        os.close(fd)
    def invalid_constant(value):
        raise ValueError('nonfinite JSON constant')
    return json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=invalid_constant), raw


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('--runtime-sha256', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        data, raw = load(args.input)
        report = analyze(data, args.runtime_sha256)
        report['input_sha256'] = hashlib.sha256(raw).hexdigest()
        with args.output.open('x') as stream:
            json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write('\n')
        print(json.dumps({k: report[k] for k in ('observed', 'unavailable',
                         'all_selected_workers_observed_zero_apply', 'milestone_acceptance')}))
        return 0
    except (OSError, ValueError, TypeError, RecursionError):
        # Do not echo untrusted payloads, file paths or result bodies.
        parser.exit(2, 'worker witness: invalid evidence or unavailable output; original files preserved\n')


if __name__ == '__main__':
    raise SystemExit(main())
