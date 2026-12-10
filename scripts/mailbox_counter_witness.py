#!/usr/bin/env python3
"""Validate saved, payload-free mailbox counter projections. Never calls the house."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re

COUNTERS = {'read_calls', 'ref_checks', 'replay_apply_attempts', 'append_apply_attempts'}
KEY = re.compile(r'[0-9a-f]{64}\Z')
RUN = re.compile(r'[0-9a-f]{32}\Z')
LIMIT = 4_000_000
MAX_SPANS = 512
TOLERANCE = .001  # Unix float precision plus bounded clock comparison tolerance.


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def counters(value):
    require(isinstance(value, dict) and set(value) == COUNTERS,
            'missing counter observation')
    require(all(type(v) is int and 0 <= v < 2**63 for v in value.values()),
            'invalid counter observation')


def clock(item, origin, wall):
    values = [item.get(k) for k in ('start', 'end', 'wall_start', 'wall_end', 'elapsed')]
    require(all(number(v) for v in values), 'missing finite span clocks')
    start, end, ws, we, elapsed = values
    require(0 <= start <= end and ws <= we and elapsed >= 0, 'reversed span clocks')
    require(max(abs(end-start-elapsed), abs(we-ws-elapsed),
                abs(ws-wall-start), abs(we-wall-end)) <= TOLERANCE,
            'clock discontinuity')


def analyze(data):
    require(isinstance(data, dict) and type(data.get('version')) is int
            and data['version'] == 1, 'invalid projection')
    run, after = data.get('run'), data.get('after')
    require(isinstance(run, str) and RUN.fullmatch(run), 'invalid run identity')
    require(type(after) is int and after >= 0, 'invalid cursor')
    receipts, batches = data.get('receipts'), data.get('batches')
    require(isinstance(receipts, list) and 1 <= len(receipts) <= 10,
            'require one to ten receipts')
    require(isinstance(batches, list) and 1 <= len(batches) <= 16,
            'require completed bounded batches')
    spans, batch_ids, identities = [], set(), set()
    for batch in batches:
        require(isinstance(batch, dict) and batch.get('format') == 'house-coordinator-phase-v1',
                'invalid trace format')
        pid, tick = batch.get('pid'), batch.get('tick')
        require(type(pid) is int and pid > 0 and type(tick) is int and tick > 0,
                'invalid process or tick identity')
        require((pid, tick) not in batch_ids, 'duplicate batch')
        batch_ids.add((pid, tick))
        require(batch.get('dropped') == 0 and type(batch.get('dropped')) is int
                and batch.get('trace_faulted') is False, 'incomplete trace')
        ws, we, elapsed, origin = [batch.get(k) for k in
                                  ('wall_start', 'wall_end', 'elapsed', 'monotonic_start')]
        require(all(number(v) for v in (ws, we, elapsed, origin)) and 0 <= ws <= we
                and origin >= 0 and elapsed >= 0 and abs(we-ws-elapsed) <= TOLERANCE,
                'invalid batch clocks')
        rows = batch.get('spans')
        require(isinstance(rows, list) and 1 <= len(rows) <= MAX_SPANS, 'missing spans')
        for index, span in enumerate(rows):
            require(isinstance(span, dict) and type(span.get('id')) is int
                    and span['id'] == index and span.get('failed') is False,
                    'incomplete or failed span')
            clock(span, origin, ws)
            require(span['end'] <= elapsed + TOLERANCE, 'span outside batch')
            counters(span.get('record_work'))
            parent = span.get('parent')
            if index == 0:
                require(parent is None and span.get('phase') == 'tick', 'missing root tick')
            else:
                require(type(parent) is int and 0 <= parent < index, 'invalid parent')
                p = rows[parent]
                require(p['start'] <= span['start'] <= span['end'] <= p['end'],
                        'span outside parent')
                require(all(span['record_work'][k] <= p['record_work'][k] for k in COUNTERS),
                        'counter containment mismatch')
            if span.get('phase') == 'mailbox.service' and span.get('run') == run:
                spans.append((pid, tick, span))
    # Refuse ambiguous process restarts or overlapping completed tick intervals.
    ordered = sorted(batches, key=lambda b: b['wall_start'])
    require(len({b['pid'] for b in ordered}) == 1, 'process changed')
    for left, right in zip(ordered, ordered[1:]):
        require(left['wall_end'] <= right['wall_start'] and left['tick'] < right['tick'],
                'overlapping or reversed ticks')
        require(abs((right['wall_start']-left['wall_start']) -
                    (right['monotonic_start']-left['monotonic_start'])) <= TOLERANCE,
                'clock discontinuity between ticks')
    output, used = [], set()
    for receipt in receipts:
        require(isinstance(receipt, dict), 'invalid receipt')
        key = receipt.get('request_key')
        require(isinstance(key, str) and KEY.fullmatch(key) and key not in identities,
                'duplicate or invalid request identity')
        identities.add(key)
        require(all(type(receipt.get(k)) is int for k in
                    ('after', 'limit', 'events', 'through', 'latest')),
                'invalid receipt integer fields')
        require(receipt.get('ok') is True and receipt.get('command') == 'read'
                and receipt.get('after') == after and receipt.get('limit') == 1
                and receipt.get('events') == 0 and type(receipt.get('events')) is int
                and receipt.get('through') == after and receipt.get('latest') == after
                and receipt.get('has_more') is False, 'not a successful unchanged read')
        q, first, ready, wall = [receipt.get(k) for k in
                               ('queued_at', 'first_seen', 'response_ready_at', 'wall_seconds')]
        require(all(number(v) for v in (q, first, ready, wall))
                and 0 <= q <= first <= ready and wall > 0 and ready-q <= wall,
                'invalid receipt clocks')
        matches = [(pid, tick, s) for pid, tick, s in spans
                   if s['wall_start'] <= first <= ready <= s['wall_end']]
        require(len(matches) == 1, 'request has no unique complete service span')
        pid, tick, span = matches[0]
        identity = (pid, tick, span['id'])
        require(identity not in used, 'multiple requests share a service span')
        used.add(identity)
        c = span['record_work']
        require(c['read_calls'] == 1 and c['ref_checks'] >= 1,
                'unaccounted request or absent reference check')
        output.append(dict(request_key=key, pid=pid, tick=tick, span=span['id'],
                           record_work=c, queue_seconds=first-q,
                           service_seconds=ready-first, wall_seconds=wall))
    # Every read observed in supplied own-room spans must have its exact receipt.
    observed = {(pid, tick, s['id']) for pid, tick, s in spans
                if s['record_work']['read_calls'] != 0}
    require(observed == used, 'unaccounted service reads')
    zero = all(r['record_work']['replay_apply_attempts'] == 0
               and r['record_work']['append_apply_attempts'] == 0 for r in output)
    return {'kind': 'matched coordinator Record counter witness', 'version': 1,
            'requests': output, 'unchanged_coordinator_zero_apply': zero,
            'milestone_acceptance': False,
            'limits': 'Inclusive service-span counts, never summed with parents. Coordinator Record only; '
                      'no worker/process-wide count, historical speedup or fairness guarantee. '
                      'Saved projections require independent provenance review.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.input.open('rb') as stream:
            raw = stream.read(LIMIT + 1)
        require(len(raw) <= LIMIT, 'input too large')
        result = analyze(json.loads(raw))
        result['projection_sha256'] = hashlib.sha256(raw).hexdigest()
        with args.output.open('x') as stream:
            json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write('\n')
        print(json.dumps({'requests': len(result['requests']),
                          'unchanged_coordinator_zero_apply': result['unchanged_coordinator_zero_apply'],
                          'milestone_acceptance': False}))
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        parser.exit(2, 'counter witness: invalid evidence or unavailable new output; no acceptance claimed\n')


if __name__ == '__main__':
    main()
