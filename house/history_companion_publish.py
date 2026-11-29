"""Dormant producer adapter for the two public history query companions.

Consumes only an existing filtered version-4 archive. It does not read the
journal, write public refs, change a publisher gate, or activate browser code.
"""
from __future__ import annotations

from collections import OrderedDict
import hashlib
import json
import math
from pathlib import Path
import re
import time

from . import history_room_index as rooms, history_summary_index as summaries
from .history_portions import MAX_VISIT, validate_listing
from .public_history import join_parts

MAX_SOURCE_BYTES = 128_000_000
MAX_PART_BYTES = 16_000_000
MAX_SOURCE_NODES = 1_000_000
MAX_SOURCE_SLOTS = 10_000_000
MAX_FRAME_SLOTS = 100_000
MAX_FRAME_BYTES = 4_000_000
MAX_VIEW_NODES = 20_000
MAX_CACHE_SLOTS = 100_000
MAX_CACHE_BYTES = 4_000_000
MAX_STEPS = 1_000_000
MAX_DEPTH = 64
MAX_BUNDLE_BYTES = 2_000_000
PART_PATH = re.compile(r'history/part-[0-9]{4,}-[0-9a-f]{16}\.json\Z')
SCALAR = 'scalar'
MISSING = object()


def fields(*names):
    return {name: SCALAR for name in names}


TASK = fields(*rooms.FIELDS, 'title', 'plain')
RESIDENT = fields('id', 'name')
EVENT = fields('op', 'actor', 'title')
ROOM = fields('id', 'name', 'status', 'planned_at', 'opened_at')
PROJECT = {**fields('id', 'idea', 'title', 'status'),
           'milestones': ('list', fields('milestone')),
           'completed': ('list', fields('stage', 'sequence', 'milestone'))}
FRAME = {**fields('seq', 'at'), 'tasks': ('list', TASK), 'residents': ('list', RESIDENT),
         'event': EVENT, 'rooms': ('list', ROOM), 'shelf': {'projects': ('list', PROJECT)}}


def reference(value, limit):
    if (not isinstance(value, dict) or set(value) != {'ref'} or
            type(value['ref']) is not int or not 0 <= value['ref'] < limit):
        raise ValueError('Invalid public archive reference')
    return value['ref']


class PublicViews:
    """Keep the public DAG, but decode only fields consumed by the two builders.

    No full historical frame list is materialized. At most the latest projected
    value of each frame field is reused between yields; each pass is independent.
    """
    def __init__(self, history_body, parts, public_nodes=None):
        if not isinstance(history_body, bytes) or len(history_body) > MAX_PART_BYTES:
            raise ValueError('Public listing byte ceiling')
        wire = json.loads(history_body)
        if not isinstance(wire, dict) or wire.get('version') != 4:
            raise ValueError('Companion adapter requires version-4 public history')
        if not isinstance(wire.get('parts'), list) or any(
                not isinstance(entry, dict) or type(entry.get('nodes')) is not int or entry['nodes'] < 1 or
                not re.fullmatch(r'[0-9a-f]{64}', str(entry.get('sha256'))) for entry in wire['parts']):
            raise ValueError('Invalid public sealed-part descriptor')
        used_bytes = len(history_body)
        if used_bytes > MAX_SOURCE_BYTES:
            raise ValueError('Public archive total byte ceiling')
        def load(path):
            nonlocal used_bytes
            if not isinstance(path, str) or not PART_PATH.fullmatch(path):
                raise ValueError('Unsafe public part path')
            body = parts(path) if callable(parts) else parts[path]
            if not isinstance(body, bytes) or len(body) > MAX_PART_BYTES:
                raise ValueError('Public part byte ceiling')
            used_bytes += len(body)
            if used_bytes > MAX_SOURCE_BYTES:
                raise ValueError('Public archive total byte ceiling')
            return body
        if public_nodes is None:
            joined = join_parts(wire, load)
        else:
            # Reuse only nodes proven identical to the existing public seals,
            # never arbitrary cached journal/state objects. The caller keeps
            # its publisher lock and treats these borrowed nodes as immutable.
            if not isinstance(public_nodes, list) or len(public_nodes) > MAX_SOURCE_NODES:
                raise ValueError('Invalid cached public node table')
            offset = 0
            for entry in wire['parts']:
                if not PART_PATH.fullmatch(str(entry.get('path'))):
                    raise ValueError('Unsafe cached public part path')
                count = entry['nodes']
                if offset+count > len(public_nodes):
                    raise ValueError('Cached public part is incomplete')
                body = json.dumps(public_nodes[offset:offset+count], separators=(',', ':'), allow_nan=False).encode()
                used_bytes += len(body)
                if len(body) > MAX_PART_BYTES or used_bytes > MAX_SOURCE_BYTES:
                    raise ValueError('Cached public source byte ceiling')
                if hashlib.sha256(body).hexdigest() != entry['sha256']:
                    raise ValueError('Cached nodes differ from public seal')
                offset += count
            overlap = len(public_nodes)-offset
            if overlap > len(wire['nodes']) or public_nodes[offset:] != wire['nodes'][:overlap]:
                raise ValueError('Cached public tail differs')
            joined = {'nodes': [*public_nodes, *wire['nodes'][overlap:]], 'root': wire['root']}
        self.nodes = joined['nodes']
        if len(self.nodes) > MAX_SOURCE_NODES:
            raise ValueError('Public node allocation ceiling')
        slots = 0
        for i, node in enumerate(self.nodes):
            concat = isinstance(node, list) and len(node) == 1 and isinstance(node[0], list)
            if concat:
                children = node[0]
                if not children or any(type(r) is not int or not 0 <= r < i or not isinstance(self.nodes[r], list) for r in children):
                    raise ValueError('Invalid public concatenation')
                slots += len(children)+1
            elif isinstance(node, (list, dict)):
                slots += len(node)
                for value in (node.values() if isinstance(node, dict) else node):
                    if isinstance(value, dict):
                        reference(value, i)
                    elif isinstance(value, list):
                        raise ValueError('Inline public archive container')
                    elif type(value) is float and not math.isfinite(value):
                        raise ValueError('Nonfinite public archive scalar')
            else:
                raise ValueError('Invalid public archive node')
            if slots > MAX_SOURCE_SLOTS:
                raise ValueError('Public source slot ceiling')
        root = self.nodes[reference(joined['root'], len(self.nodes))]
        if not isinstance(root, dict) or type(root.get('version')) is not int or root['version'] != 1:
            raise ValueError('Invalid public projection root')
        self.identity = {key: root.get(key) for key in summaries.IDENTITY}
        if any(not isinstance(v, str) or not v for v in self.identity.values()):
            raise ValueError('Missing public projection identity')
        if 'frames' not in root:
            raise ValueError('Missing public frame list')
        self.frame_reference = reference(root['frames'], len(self.nodes))
        self.stats = {'source_bytes': used_bytes, 'source_nodes': len(self.nodes), 'source_slots': slots,
                      'passes': 0, 'decoded_nodes': 0, 'reused_fields': 0, 'max_frame_slots': 0,
                      'max_frame_bytes': 0, 'max_view_nodes': 0}
        self.cache = OrderedDict()
        self.cache_slots = self.cache_bytes = 0
        self.stats.update(cache_hits=0, cache_evictions=0, max_cache_slots=0, max_cache_bytes=0)
        self.frame_count = 0
        self.steps = 0
        for value in self.elements(self.frame_reference):
            ref = reference(value, len(self.nodes))
            frame = self.nodes[ref]
            self.frame_count += 1
            if (self.frame_count > rooms.MAX_FRAMES or not isinstance(frame, dict) or
                    type(frame.get('seq')) is not int or frame['seq'] != self.frame_count):
                raise ValueError('Expected a bounded complete contiguous public prefix')
        if not self.frame_count:
            raise ValueError('Empty public history')

    def step(self):
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise ValueError('Public view traversal step ceiling')

    def elements(self, ref):
        if not isinstance(self.nodes[ref], list):
            raise ValueError('Expected public list')
        pending = [iter([ref])]
        while pending:
            try:
                item = next(pending[-1])
                self.step()
            except StopIteration:
                pending.pop()
                continue
            node = self.nodes[item]
            if len(node) == 1 and isinstance(node[0], list):
                if len(pending) >= MAX_DEPTH:
                    raise ValueError('Public concatenation depth ceiling')
                pending.append(iter(node[0]))
            else:
                yield from node

    def view(self, encoded, spec, memo, allocation):
        self.step()
        if not isinstance(encoded, dict):
            rooms._scalar(encoded)
            return encoded
        ref = reference(encoded, len(self.nodes))
        key = (ref, id(spec))
        if key in memo:
            return memo[key]
        if len(memo) >= MAX_VIEW_NODES:
            raise ValueError('Projected view node ceiling')
        if key in self.cache:
            cached, _, _ = self.cache[key]
            self.cache.move_to_end(key)
            self.stats['cache_hits'] += 1
            memo[key] = cached
            return cached
        node = self.nodes[ref]
        if isinstance(spec, dict) and isinstance(node, dict):
            result = {}
            for name, child in node.items():
                if name in spec:
                    result[name] = self.view(child, spec[name], memo, allocation)
                    allocation[0] += 1
        elif isinstance(spec, tuple) and isinstance(node, list):
            result = []
            for child in self.elements(ref):
                allocation[0] += 1
                if allocation[0] > MAX_FRAME_SLOTS:
                    raise ValueError('Projected frame allocation ceiling')
                result.append(self.view(child, spec[1], memo, allocation))
        else:
            raise ValueError('Public field has unexpected container shape')
        if allocation[0] > MAX_FRAME_SLOTS:
            raise ValueError('Projected frame allocation ceiling')
        memo[key] = result
        # Charge each cached value's complete reachable tree, including children
        # held through parents after child entries are evicted. Shared subtrees
        # are conservatively charged repeatedly rather than escaping the bound.
        cost_slots = rooms.allocation_slots(result)+1
        cost_bytes = len(rooms.packed(result))
        if cost_slots <= MAX_CACHE_SLOTS and cost_bytes <= MAX_CACHE_BYTES:
            while self.cache and (self.cache_slots+cost_slots > MAX_CACHE_SLOTS or self.cache_bytes+cost_bytes > MAX_CACHE_BYTES):
                _, (_, old_slots, old_bytes) = self.cache.popitem(last=False)
                self.cache_slots -= old_slots
                self.cache_bytes -= old_bytes
                self.stats['cache_evictions'] += 1
            self.cache[key] = (result, cost_slots, cost_bytes)
            self.cache_slots += cost_slots
            self.cache_bytes += cost_bytes
            self.stats['max_cache_slots'] = max(self.stats['max_cache_slots'], self.cache_slots)
            self.stats['max_cache_bytes'] = max(self.stats['max_cache_bytes'], self.cache_bytes)
        self.stats['decoded_nodes'] += 1
        return result

    def frames(self):
        self.stats['passes'] += 1
        previous_encoded, previous_values, previous_metrics = {}, {}, {}
        self.steps = 0
        # Root list traversal is separately fenced; per-frame decoding gets its
        # own step budget so a growing valid prefix is not one enormous budget.
        refs = self.elements(self.frame_reference)
        for encoded in refs:
            self.steps = 0
            frame = self.nodes[reference(encoded, len(self.nodes))]
            current, metrics, memo, allocation = {}, {}, {}, [0]
            for key, spec in FRAME.items():
                if key not in frame:
                    continue
                if previous_encoded.get(key, MISSING) == frame[key]:
                    current[key] = previous_values[key]
                    self.stats['reused_fields'] += 1
                    metrics[key] = previous_metrics[key]
                else:
                    current[key] = self.view(frame[key], spec, memo, allocation)
                    metrics[key] = (rooms.allocation_slots(current[key]), len(rooms.packed(current[key])))
            # JSON object punctuation and independently encoded field values
            # give the exact byte length. Reuse metrics for unchanged fields
            # instead of reserializing/walking the whole selected context.
            count = len(current)+sum(item[0] for item in metrics.values())
            body_bytes = 2+max(0, len(current)-1)+sum(
                len(rooms.packed(key))+1+metrics[key][1] for key in current)
            if count > MAX_FRAME_SLOTS or body_bytes > MAX_FRAME_BYTES:
                raise ValueError('Projected frame context ceiling')
            self.stats['max_frame_slots'] = max(self.stats['max_frame_slots'], count)
            self.stats['max_frame_bytes'] = max(self.stats['max_frame_bytes'], body_bytes)
            self.stats['max_view_nodes'] = max(self.stats['max_view_nodes'], len(memo))
            previous_encoded = {key: frame[key] for key in current}
            previous_values = current
            previous_metrics = metrics
            yield current


def prepare(history_body, parts, *, portion_listing=None, extra_transfer_bytes=0, public_nodes=None, expected_identity=None):
    """Return a complete tree fragment only after both companions verify.

    The caller owns publication atomicity. Merge returned bytes into one new
    public tree; never install an early listing independently of its companion.
    """
    if type(extra_transfer_bytes) is not int or extra_transfer_bytes < 0:
        raise ValueError('Invalid additional transfer allowance')
    archive = PublicViews(history_body, parts, public_nodes)
    if expected_identity is not None and any(archive.identity[key] != expected_identity.get(key) for key in summaries.IDENTITY):
        raise ValueError('Expected publication identity differs')
    try:
        room = rooms.build({**archive.identity, 'frames': archive.frames()})
        summary = summaries.build({**archive.identity, 'frames': archive.frames()})
    except (KeyError, TypeError, IndexError, AttributeError) as error:
        raise ValueError('Malformed public frame fields') from error
    room_listing, room_body = rooms.seal(room)
    summary_listing, summary_body = summaries.seal(summary)
    rooms.open_index(room_listing, room_body, archive.identity['journal_head'], archive.identity['source_head'], archive.identity['house_id'])
    summaries.open_index(summary_listing, summary_body, archive.identity)
    files = {room_listing['path']: room_body, summary_listing['path']: summary_body,
             'rooms.json': rooms.packed(room_listing), 'summary.json': rooms.packed(summary_listing)}
    total = sum(map(len, files.values()))
    if total > MAX_BUNDLE_BYTES:
        raise ValueError('Combined companion byte ceiling; partition the publication')
    stats = {**archive.stats, 'frames': archive.frame_count, 'companion_bytes': total}
    if portion_listing is not None:
        identity = {**archive.identity, 'total_frames': archive.frame_count,
                    'first_sequence': 1, 'last_sequence': archive.frame_count}
        portions = validate_listing(portion_listing, identity)
        cold = total+len(rooms.packed(portion_listing))+portion_listing['metadata']['bytes']+max(p['bytes'] for p in portions)+extra_transfer_bytes
        if cold > MAX_VISIT:
            raise ValueError('Complete cold visit byte ceiling')
        stats['max_cold_visit_bytes'] = cold
    return files, stats


def measure(public_directory, *, portion_listing=None):
    root = Path(public_directory).resolve()
    def load(path):
        target = (root/path).resolve()
        if not target.is_relative_to(root):
            raise ValueError('Public path escapes directory')
        return target.read_bytes()
    started = time.monotonic()
    files, stats = prepare(load('history.json'), load, portion_listing=portion_listing)
    if stats['frames'] < 50_000:
        raise ValueError('Measurement requires at least50000 retained real public frames')
    import resource, sys
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    stats['adapter_peak_process_rss_bytes'] = peak if sys.platform == 'darwin' else peak*1024
    # Direct full decoding is an oracle only, outside the streaming adapter.
    from .public_history import decode
    full_wire = {**join_parts(json.loads(load('history.json')), load), 'parts': []}
    full = decode(full_wire)
    cached_files, cached_stats = prepare(load('history.json'), lambda path: (_ for _ in ()).throw(AssertionError('cache must not reread parts')),
                                         portion_listing=portion_listing, public_nodes=full_wire['nodes'])
    if cached_files != files:
        raise ValueError('Cached public-node adapter differs')
    stats['cached_public_nodes_equal'] = True
    expected_room = rooms.seal(rooms.build(full))
    expected_summary = summaries.seal(summaries.build(full))
    if (files['rooms.json'] != rooms.packed(expected_room[0]) or
            files[expected_room[0]['path']] != expected_room[1] or
            files['summary.json'] != rooms.packed(expected_summary[0]) or
            files[expected_summary[0]['path']] != expected_summary[1]):
        raise ValueError('Projected adapter differs from complete public decoder')
    return {**stats, 'seconds_with_direct_oracle': round(time.monotonic()-started, 3),
            'public_listing_sha256': hashlib.sha256(load('history.json')).hexdigest(),
            'files': {path: {'bytes': len(body), 'sha256': hashlib.sha256(body).hexdigest()} for path, body in files.items()}}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public-directory', required=True, type=Path)
    parser.add_argument('--portion-listing', type=Path)
    args = parser.parse_args()
    portion = json.loads(args.portion_listing.read_bytes()) if args.portion_listing else None
    print(json.dumps(measure(args.public_directory, portion_listing=portion), indent=2))
