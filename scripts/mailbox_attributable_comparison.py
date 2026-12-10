#!/usr/bin/env python3
"""Describe bounded saved mailbox observations; never contact or approve a runtime.

Inclusive spans are retained once. Unknown and failed intervals never become
zero work. Input projections need independent provenance review.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import statistics


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


counter = load('mailbox_counter_witness')
occupancy = load('mailbox_queue_occupancy')
require = counter.require


def validate_batches(batches):
    require(isinstance(batches, list) and 1 <= len(batches) <= 16, 'bounded batches required')
    ordered = sorted(batches, key=lambda b: b['wall_start'])
    intervals, services, failures = [], [], []
    seen = set()
    for batch in ordered:
        require(batch.get('format') == 'house-coordinator-phase-v1', 'invalid batch format')
        pid, tick = batch.get('pid'), batch.get('tick')
        require(type(pid) is int and pid > 0 and type(tick) is int and tick > 0,
                'invalid process or tick')
        require((pid, tick) not in seen, 'duplicate tick')
        seen.add((pid, tick))
        require(type(batch.get('dropped')) is int and batch['dropped'] == 0
                and batch.get('trace_faulted') is False, 'incomplete trace')
        ws, we, origin, elapsed = (batch.get(k) for k in
                                  ('wall_start', 'wall_end', 'monotonic_start', 'elapsed'))
        require(all(counter.number(v) for v in (ws, we, origin, elapsed))
                and 0 <= ws <= we and origin >= 0 and elapsed >= 0
                and abs(we-ws-elapsed) <= counter.TOLERANCE, 'invalid batch clock')
        rows = batch.get('spans')
        require(isinstance(rows, list) and 1 <= len(rows) <= counter.MAX_SPANS, 'missing spans')
        depths, tainted = [], []
        for index, span in enumerate(rows):
            require(type(span.get('id')) is int and span['id'] == index
                    and type(span.get('failed')) is bool, 'invalid span identity')
            counter.clock(span, origin, ws)
            require(span['end'] <= elapsed + counter.TOLERANCE, 'span outside tick')
            counter.counters(span.get('record_work'))
            require(span.get('phase') in occupancy.PHASES, 'unknown phase')
            parent = span.get('parent')
            if index == 0:
                require(parent is None and span['phase'] == 'tick', 'missing root')
                depth, failed = 0, span['failed']
            else:
                require(type(parent) is int and 0 <= parent < index, 'invalid parent')
                p = rows[parent]
                require(p['start'] <= span['start'] <= span['end'] <= p['end'],
                        'span outside parent')
                require(all(span['record_work'][k] <= p['record_work'][k]
                            for k in counter.COUNTERS), 'counter containment mismatch')
                depth, failed = depths[parent]+1, tainted[parent] or span['failed']
            depths.append(depth)
            tainted.append(failed)
            if span['failed']:
                failures.append(dict(pid=pid, tick=tick, span=index, phase=span['phase']))
            # A failed ancestor taints every descendant interval. The original
            # phase and counters remain in the supplied projection, not erased.
            phase = 'failed' if failed else span['phase']
            intervals.append((ws+span['start'], ws+span['end'], depth, phase))
            if span['phase'] == 'mailbox.service':
                services.append((pid, tick, span, failed))
        for i, left in enumerate(rows):
            for right in rows[i+1:]:
                if left['parent'] == right['parent']:
                    require(min(left['end'], right['end']) <= max(left['start'], right['start']),
                            'overlapping sibling spans')
            children = [s for s in rows if s['parent'] == i]
            require(all(sum(s['record_work'][k] for s in children) <= left['record_work'][k]
                        for k in counter.COUNTERS), 'child counter totals exceed parent')
    for left, right in zip(ordered, ordered[1:]):
        require(left['pid'] == right['pid'], 'process changed')
        require(left['tick'] < right['tick'] and left['wall_end'] <= right['wall_start'],
                'overlapping or reversed ticks')
        require(abs((right['wall_start']-left['wall_start']) -
                    (right['monotonic_start']-left['monotonic_start'])) <= counter.TOLERANCE,
                'clock discontinuity between ticks')
    return ordered, intervals, services, failures


def partition(start, end, intervals):
    # The existing partitioner reserves "uncovered" for its gaps. Passing
    # tainted spans under "failed" requires a local sweep, not extending its
    # accepted phase vocabulary or pretending a failed phase succeeded.
    points = sorted({start, end} | {max(start, min(end, v))
                                   for a, b, _, _ in intervals for v in (a, b)})
    totals = {}
    for a, b in zip(points, points[1:]):
        if b <= a:
            continue
        active = [(d, p) for l, r, d, p in intervals if l <= a and b <= r]
        phase = max(active, default=(-1, 'uncovered'))[1]
        totals[phase] = totals.get(phase, 0.) + b-a
    require(abs(sum(totals.values())-(end-start)) <= 1e-6, 'invalid partition')
    return dict(seconds=end-start, by_phase_seconds=totals,
                coverage_complete=totals.get('uncovered', 0.) == 0
                    and totals.get('failed', 0.) == 0)


def runtime_identity(installation):
    require(isinstance(installation, dict), 'missing installation identity')
    runtime = installation.get('runtime_sha256')
    require(isinstance(runtime, str) and counter.KEY.fullmatch(runtime), 'invalid runtime hash')
    modules = installation.get('modules')
    require(isinstance(modules, dict) and modules and all(
        isinstance(k, str) and k.startswith('house/') and isinstance(v, str)
        and counter.KEY.fullmatch(v) for k, v in modules.items()), 'invalid module identity')
    sequence = installation.get('sequence')
    require(type(sequence) is int and sequence > 0, 'missing installation event')
    return dict(runtime_sha256=runtime, modules=modules, sequence=sequence,
                limits='Supplied installation identity needs independent canonical verification.')


def analyze(trial):
    require(isinstance(trial, dict), 'invalid trial')
    identity = runtime_identity(trial.get('installation'))
    projection = trial['projection']
    require(type(projection.get('version')) is int and projection['version'] == 1,
            'invalid projection version')
    run, after = projection.get('run'), projection.get('after')
    require(isinstance(run, str) and counter.RUN.fullmatch(run), 'invalid run')
    require(type(after) is int and after >= 0, 'invalid cursor')
    batches, intervals, services, failures = validate_batches(projection['batches'])
    receipts = projection.get('receipts')
    require(isinstance(receipts, list) and 1 <= len(receipts) <= 10, 'bounded receipts required')
    requests, groups, seen = [], {}, set()
    for receipt in receipts:
        key = receipt.get('request_key')
        require(isinstance(key, str) and counter.KEY.fullmatch(key) and key not in seen,
                'duplicate or invalid request')
        seen.add(key)
        require(receipt.get('ok') is True and receipt.get('command') == 'read'
                and all(type(receipt.get(k)) is int for k in
                        ('after', 'limit', 'events', 'through', 'latest'))
                and receipt['after'] == after and receipt['limit'] == 1
                and receipt['events'] == 0 and receipt['through'] == after
                and receipt['latest'] == after and receipt.get('has_more') is False,
                'not an unchanged successful reply')
        q, first, ready, wall = (receipt.get(k) for k in
                                ('queued_at', 'first_seen', 'response_ready_at', 'wall_seconds'))
        require(all(counter.number(v) for v in (q, first, ready, wall))
                and 0 <= q <= first <= ready and wall > 0 and ready-q <= wall,
                'invalid receipt clocks')
        matches = [(pid, tick, s, failed) for pid, tick, s, failed in services
                   if s.get('run') == run and s['wall_start'] <= first <= ready <= s['wall_end']]
        row = dict(request_key=key, queue_seconds=first-q, service_seconds=ready-first,
                   wall_seconds=wall, queue_occupancy=partition(q, first, intervals),
                   service_occupancy=partition(first, ready, intervals),
                   counter_status='unavailable', containing_span=None)
        if len(matches) == 1:
            pid, tick, span, failed = matches[0]
            group_key = '%d:%d:%d' % (pid, tick, span['id'])
            group = groups.setdefault(group_key, dict(pid=pid, tick=tick, span=span['id'],
                record_work=span['record_work'].copy(), failed=failed, request_keys=[]))
            group['request_keys'].append(key)
            row['containing_span'] = group_key
        requests.append(row)
    for name, group in groups.items():
        c = group['record_work']
        n = len(group['request_keys'])
        require(c['read_calls'] >= n, 'fewer reads than matched replies')
        valid = not group['failed'] and c['ref_checks'] >= 1
        group['attribution'] = ('exclusive' if valid and c['read_calls'] == n == 1
                                else 'shared' if valid else 'unavailable')
        group['zero_apply_bound'] = (c['replay_apply_attempts'] == 0
            and c['append_apply_attempts'] == 0) if valid else None
        for row in requests:
            if row['containing_span'] == name:
                row['counter_status'] = group['attribution']
    gaps = [dict(from_tick=a['tick'], to_tick=b['tick'],
                 seconds=b['wall_start']-a['wall_end'],
                 consecutive=b['tick'] == a['tick']+1)
            for a, b in zip(batches, batches[1:])]
    start = min(r['queued_at'] for r in receipts)
    end = max(r['response_ready_at'] for r in receipts)
    window = partition(start, end, intervals)
    own_services = sorted((s for _, _, s, _ in services if s.get('run') == run),
                          key=lambda s: s['wall_start'])
    service_gaps = [dict(start=a['wall_end'], end=b['wall_start'],
                        seconds=b['wall_start']-a['wall_end'])
                   for a, b in zip(own_services, own_services[1:])
                   if a['wall_end'] < end and b['wall_start'] > start]
    all_zero = (all(r['counter_status'] != 'unavailable' for r in requests)
                and all(g['zero_apply_bound'] is True for g in groups.values()))
    return dict(kind='inclusive installed mailbox comparison', version=1,
        installation=identity, run=run, after=after, requests=requests,
        service_spans=list(groups.values()), failed_spans=failures,
        tick_gaps=gaps, own_room_service_gaps=service_gaps, window_occupancy=window,
        unchanged_response_equality=True, containing_spans_zero_apply=all_zero,
        full_window_available=window['coverage_complete'] and not failures
            and all(r['counter_status'] != 'unavailable' for r in requests),
        ticks=[dict(pid=b['pid'], tick=b['tick'], wall_start=b['wall_start'],
                    wall_end=b['wall_end'], record_work=b['spans'][0]['record_work'].copy())
               for b in batches],
        median_wall_seconds=statistics.median(r['wall_seconds'] for r in requests),
        median_queue_seconds=statistics.median(r['queue_seconds'] for r in requests),
        targets=dict(wall_speedup=5, queue_wait_reduction=2), milestone_acceptance=False,
        limits='Inclusive coordinator Record counts only, never added to parents or assigned '
               'to one reply when shared. Failed and uncovered time is unavailable. '
               'No worker counts, causal speedup, authority audit or fairness bound.')


def compare(current, baseline):
    # The old run/cursor/load cannot be made comparable by dropping its fields.
    reasons = []
    for field in ('run', 'after'):
        if current[field] != baseline[field]:
            reasons.append(field + ' differs')
    if len(current['requests']) != len(baseline['requests']):
        reasons.append('sample count differs')
    if not current['full_window_available'] or not baseline['full_window_available']:
        reasons.append('complete fault-free window unavailable')
    reasons.append('matched load and history not established')
    return dict(comparable=False, reasons=reasons, milestone_acceptance=False,
                baseline_runtime_sha256=baseline['installation']['runtime_sha256'],
                current_runtime_sha256=current['installation']['runtime_sha256'],
                descriptive_wall_medians=[baseline['median_wall_seconds'], current['median_wall_seconds']],
                descriptive_queue_medians=[baseline['median_queue_seconds'], current['median_queue_seconds']])


def read(path):
    with path.open('rb') as stream:
        raw = stream.read(counter.LIMIT+1)
    require(len(raw) <= counter.LIMIT, 'input too large')
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    try:
        trial, digest = read(args.trial)
        result = analyze(trial)
        result['trial_sha256'] = digest
        if args.baseline:
            baseline, baseline_digest = read(args.baseline)
            result['comparison'] = compare(result, analyze(baseline))
            result['baseline_sha256'] = baseline_digest
        with args.output.open('x') as stream:
            json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write('\n')
        print(json.dumps({k: result[k] for k in ('containing_spans_zero_apply',
                         'full_window_available', 'milestone_acceptance')}))
    except (OSError, ValueError, TypeError, KeyError, OverflowError, AttributeError):
        parser.exit(2, 'comparison: invalid or unavailable evidence; no acceptance claimed\n')


if __name__ == '__main__':
    main()
