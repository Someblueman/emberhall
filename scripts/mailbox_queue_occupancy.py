#!/usr/bin/env python3
"""Partition saved mailbox queue waits into exclusive coordinator occupancy."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

SPEC = importlib.util.spec_from_file_location('mailbox_counter_witness',
    Path(__file__).with_name('mailbox_counter_witness.py'))
counter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(counter)
PHASES = frozenset(('tick', 'reap', 'help', 'mailbox.service', 'service_mailboxes',
    'service_mailboxes.cheap', 'service_mailboxes.full', 'service_mailboxes.light',
    'admission', 'admission.start', 'action_workers', 'renovation', 'allowance', 'source_review',
    'poll_and_publication_target', 'source_delivery', 'inbox', 'publication', 'housekeeping'))


def partition(start, end, intervals):
    """Intervals: (start, end, depth, fixed phase). Return exact disjoint slices.

    Callers validate ancestry and sibling disjointness before this sweep. Empty
    gaps remain gaps. Bounds are on a single monotonic-derived correlation axis.
    """
    counter.require(counter.number(start) and counter.number(end) and start <= end,
                    'invalid interval')
    points = {start, end}
    selected = []
    for left, right, depth, phase in intervals:
        counter.require(counter.number(left) and counter.number(right) and left <= right
                        and type(depth) is int and depth >= 0 and phase in PHASES,
                        'invalid occupancy interval')
        if right <= start or left >= end:
            continue
        left, right = max(left, start), min(right, end)
        points.update((left, right))
        selected.append((left, right, depth, phase))
    points = sorted(points)
    pieces = []
    for left, right in zip(points, points[1:]):
        if left == right:
            continue
        active = [(depth, phase) for a, b, depth, phase in selected if a <= left and right <= b]
        if active:
            deepest = max(d for d, _ in active)
            names = [phase for d, phase in active if d == deepest]
            counter.require(len(names) == 1, 'ambiguous deepest occupancy')
            name = names[0]
        else:
            name = 'uncovered'
        if pieces and pieces[-1]['phase'] == name and pieces[-1]['end'] == left:
            pieces[-1]['end'] = right
        else:
            pieces.append(dict(start=left, end=right, phase=name))
    totals = {}
    for piece in pieces:
        piece['seconds'] = piece['end'] - piece['start']
        totals[piece['phase']] = totals.get(piece['phase'], 0.) + piece['seconds']
    counter.require(abs(sum(totals.values()) - (end-start)) <= 1e-7,
                    'occupancy does not partition interval')
    return dict(seconds=end-start, by_phase_seconds=totals, pieces=pieces)


def analyze(projection):
    matched = counter.analyze(projection)
    intervals = []
    for batch in projection['batches']:
        rows = batch['spans']
        depth = []
        for span in rows:
            counter.require(span.get('phase') in PHASES, 'unknown phase')
            parent = span['parent']
            depth.append(0 if parent is None else depth[parent]+1)
            # Use monotonic durations after validating the wall/monotonic clocks.
            intervals.append((batch['wall_start']+span['start'],
                              batch['wall_start']+span['end'], depth[-1], span['phase']))
        for i, left in enumerate(rows):
            for right in rows[i+1:]:
                if left['parent'] == right['parent']:
                    counter.require(min(left['end'], right['end']) <=
                                    max(left['start'], right['start']),
                                    'overlapping sibling spans')
    results = []
    for receipt in projection['receipts']:
        occupancy = partition(receipt['queued_at'], receipt['first_seen'], intervals)
        occupancy['request_key'] = receipt['request_key']
        results.append(occupancy)
    return dict(kind='exclusive coordinator queue occupancy', version=1, requests=results,
                matched_counter_requests=len(matched['requests']), milestone_acceptance=False,
                clock_tolerance_seconds=counter.TOLERANCE,
                limits='Monotonic span durations correlated to receipt wall clocks within tolerance. '
                       'Deepest phase only; uncovered intervals remain unknown. '
                       'Elapsed occupancy is not CPU time, cause, or a fairness bound.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path, help='retained installed counter trial JSON')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.trial.open('rb') as stream:
            raw = stream.read(counter.LIMIT+1)
        counter.require(len(raw) <= counter.LIMIT, 'input too large')
        trial = json.loads(raw)
        result = analyze(trial['projection'])
        result['trial_sha256'] = hashlib.sha256(raw).hexdigest()
        with args.output.open('x') as stream:
            json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write('\n')
        print(json.dumps({'requests': len(result['requests']), 'milestone_acceptance': False,
                          'max_queue_seconds': max(r['seconds'] for r in result['requests'])}))
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        parser.exit(2, 'queue occupancy: invalid evidence or unavailable new output; no acceptance claimed\n')


if __name__ == '__main__':
    main()
