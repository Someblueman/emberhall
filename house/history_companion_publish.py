"""Dormant producer adapter for the two public history query companions.

Consumes only an existing filtered version-4 archive. It does not read the
journal, write public refs, change a publisher gate, or activate browser code.
"""
from __future__ import annotations

from collections import OrderedDict
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import time

from . import history_room_index as rooms, history_summary_index as summaries, history_changes as changes
from .history_portions import MAX_VISIT, validate_listing
from .public_history import join_parts, sealed_node_bytes

MAX_SOURCE_BYTES = 320_000_000
MAX_PART_BYTES = 16_000_000
MAX_PART_NODES = 200_000
MAX_PART_SLOTS = 2_000_000
MAX_SEQUENCE = 2**53 - 1
MAX_SOURCE_NODES = 1_500_000
MAX_SOURCE_SLOTS = 20_000_000
# Keep the materialized source and derived run/portion tables within the
# published worker's measured memory envelope.
MAX_RANGED_SOURCE_BYTES = 320_000_000
MAX_RANGED_SOURCE_NODES = 1_500_000
MAX_RANGED_SOURCE_SLOTS = 20_000_000
# The current publisher uses disk-backed sealed parts and compact frame blocks.
# Keep the original aggregates for adapters that still join the source in memory.
MAX_STREAMED_SOURCE_BYTES = 1_200_000_000
MAX_STREAMED_SOURCE_NODES = 5_000_000
MAX_STREAMED_SOURCE_SLOTS = 75_000_000
MAX_STREAMED_PARTS = 512
MAX_FRAME_SLOTS = 100_000
MAX_FRAME_BYTES = 4_000_000
MAX_VIEW_NODES = 20_000
MAX_CACHE_SLOTS = 100_000
MAX_CACHE_BYTES = 4_000_000
MAX_STEPS = 1_000_000
MAX_DEPTH = 64
MAX_BUNDLE_BYTES = 3_000_000
PART_SEAL = re.compile(r'[0-9a-f]{64}\Z')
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
    def __init__(self, history_body, parts, public_nodes=None, *, segmented=False, source_cache=None):
        if not isinstance(history_body, bytes) or len(history_body) > MAX_PART_BYTES:
            raise ValueError('Public listing byte ceiling')
        wire = json.loads(history_body)
        if not isinstance(wire, dict) or wire.get('version') != 4:
            raise ValueError('Companion adapter requires version-4 public history')
        if not isinstance(wire.get('parts'), list) or any(
                not isinstance(entry, dict) or type(entry.get('nodes')) is not int or entry['nodes'] < 1 or
                not isinstance(entry.get('sha256'), str) or not PART_SEAL.fullmatch(entry['sha256']) for entry in wire['parts']):
            raise ValueError('Invalid public sealed-part descriptor')
        if not isinstance(wire.get('nodes'), list):
            raise ValueError('Invalid public node table')
        segmented = segmented or source_cache is not None
        byte_limit = MAX_RANGED_SOURCE_BYTES if segmented else MAX_SOURCE_BYTES
        node_limit = MAX_RANGED_SOURCE_NODES if segmented else MAX_SOURCE_NODES
        used_bytes = len(history_body)
        if used_bytes > byte_limit:
            raise ValueError('Public archive total byte ceiling')
        if len(wire['nodes']) + sum(part['nodes'] for part in wire['parts']) > node_limit:
            raise ValueError('Public node allocation ceiling')
        if segmented and (len(wire['nodes']) > MAX_PART_NODES or
                          any(entry['nodes'] > MAX_PART_NODES for entry in wire['parts'])):
            raise ValueError('Public part node ceiling')

        def part_size(body):
            nonlocal used_bytes
            if not isinstance(body, bytes) or len(body) > MAX_PART_BYTES:
                raise ValueError('Public part byte ceiling')
            used_bytes += len(body)
            if used_bytes > byte_limit:
                raise ValueError('Public archive total byte ceiling')
            return body

        def load(path):
            if not isinstance(path, str) or not PART_PATH.fullmatch(path):
                raise ValueError('Unsafe public part path')
            return part_size(parts(path) if callable(parts) else parts[path])

        if public_nodes is None:
            joined = join_parts(wire, load)
        else:
            # The publisher lends immutable nodes. Prove their serialized
            # bytes against the seals before reusing any derived state.
            if not isinstance(public_nodes, list) or len(public_nodes) > node_limit:
                raise ValueError('Invalid cached public node table')
            offset = 0
            for entry in wire['parts']:
                if not PART_PATH.fullmatch(str(entry.get('path'))):
                    raise ValueError('Unsafe cached public part path')
                count = entry['nodes']
                if offset+count > len(public_nodes):
                    raise ValueError('Cached public part is incomplete')
                body = part_size(sealed_node_bytes(public_nodes[offset:offset+count]))
                if hashlib.sha256(body).hexdigest() != entry['sha256']:
                    raise ValueError('Cached nodes differ from public seal')
                offset += count
            overlap = len(public_nodes)-offset
            if (overlap > len(wire['nodes'])
                    or sealed_node_bytes(public_nodes[offset:]) != sealed_node_bytes(wire['nodes'][:overlap])):
                raise ValueError('Cached public tail differs')
            joined = {'nodes': [*public_nodes, *wire['nodes'][overlap:]], 'root': wire['root']}
        self.nodes = joined['nodes']
        self.wire = {**joined, 'version': 4, 'parts': []}
        self.hashes = []
        self.fingerprints = {}
        slots = reused = max_nodes = max_slots = 0
        if segmented:
            offset = 0
            chain = None
            if source_cache is not None:
                chain = hashlib.sha256(producer_revision().encode()).digest()
            for entry in wire['parts']:
                count = entry['nodes']
                if source_cache is not None:
                    # Part nodes may refer to earlier parts. Reuse their
                    # fingerprints only in the same chain of raw seals.
                    chain = hashlib.sha256(chain + bytes.fromhex(entry['sha256'])).digest()
                    part_slots, hit = validate_sealed_part(
                        self.nodes, offset, count, chain, source_cache / entry['sha256'], self.hashes)
                    reused += hit
                else:
                    part_slots = validate_nodes(self.nodes, offset, offset+count, MAX_PART_SLOTS)
                offset += count
                slots += part_slots
                if slots > MAX_RANGED_SOURCE_SLOTS:
                    raise ValueError('Public archive total slot ceiling')
                max_nodes, max_slots = max(max_nodes, count), max(max_slots, part_slots)
            count = len(self.nodes) - offset
            tail_hashes = self.hashes if source_cache is not None else None
            tail_slots = validate_nodes(self.nodes, offset, len(self.nodes), MAX_PART_SLOTS, tail_hashes)
            slots += tail_slots
            if slots > MAX_RANGED_SOURCE_SLOTS:
                raise ValueError('Public archive total slot ceiling')
            max_nodes, max_slots = max(max_nodes, count), max(max_slots, tail_slots)
        else:
            slots = validate_nodes(self.nodes, 0, len(self.nodes), MAX_SOURCE_SLOTS)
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
                      'reused_source_parts': reused, 'max_part_nodes': max_nodes, 'max_part_slots': max_slots,
                      'passes': 0, 'decoded_nodes': 0, 'reused_fields': 0, 'max_frame_slots': 0,
                      'max_frame_bytes': 0, 'max_view_nodes': 0}
        self.cache = OrderedDict()
        self.cache_slots = self.cache_bytes = 0
        self.stats.update(cache_hits=0, cache_evictions=0, max_cache_slots=0, max_cache_bytes=0)
        self.frame_refs = []
        self.steps = 0
        ceiling = MAX_SEQUENCE if segmented else rooms.MAX_FRAMES
        for seq, value in enumerate(self.elements(self.frame_reference), 1):
            ref = reference(value, len(self.nodes))
            frame = self.nodes[ref]
            if (seq > ceiling or not isinstance(frame, dict) or
                    type(frame.get('seq')) is not int or frame['seq'] != seq):
                raise ValueError('Expected a bounded complete contiguous public prefix')
            self.frame_refs.append(ref)
        self.frame_count = len(self.frame_refs)
        if not self.frame_count:
            raise ValueError('Empty public history')
        if source_cache is not None:
            prune_source_cache(source_cache, {entry['sha256'] for entry in wire['parts']})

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

    def frames(self, start=0):
        if type(start) is not int or not 0 <= start <= self.frame_count:
            raise ValueError('Invalid public frame start')
        self.stats['passes'] += 1
        previous_encoded, previous_values, previous_metrics = {}, {}, {}
        self.steps = 0
        for ordinal in range(start, self.frame_count):
            self.steps = 0
            frame = self.nodes[self.frame_refs[ordinal]]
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



MAX_REUSE_BYTES = 28_000_000
MAX_REUSE_SLOTS = 3_000_000


def state_slots(value):
    # The state wraps validated indexes and their boundary context, so it needs
    # more nesting levels than one standalone room-index value.
    slots = 0
    pending = [(iter([value]), 0)]
    while pending:
        try:
            child = next(pending[-1][0])
        except StopIteration:
            pending.pop()
            continue
        if isinstance(child, (list, dict)):
            slots += len(child)
            depth = pending[-1][1]+1
            if slots > MAX_REUSE_SLOTS or depth > 20:
                raise ValueError('Incremental producer state allocation ceiling')
            pending.append((iter(child.values() if isinstance(child, dict) else child), depth))
    return slots


def read_private_state(path, limit, *, key=None):
    """Return a checksummed payload from a bounded, publisher-owned file."""
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, 'rb') as cached:
            info = os.fstat(cached.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit+32:
                return None
            data = cached.read(limit+33)
        from .history_cache import valid

        scope = f"file:{path.parent.name}/{path.name}".encode()
        if len(data) <= limit+32 and valid(data[32:], data[:32], key, scope):
            return data[32:]
    except OSError:
        pass
    return None


def save_private_state(path, body, *, key=None):
    from .history_cache import seal
    from .history_portion_publish import atomic_write
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        scope = f"file:{path.parent.name}/{path.name}".encode()
        atomic_write(path, seal(body, key, scope)+body)
    except OSError:
        pass  # A missing or unwritable derived cache is safe to rebuild.


def prune_source_cache(folder, seals):
    # The publisher owns this private directory under its publication lock.
    # Prune only the digest-named receipts, after validating the entire source.
    try:
        for path in folder.iterdir():
            if PART_SEAL.fullmatch(path.name) and path.name not in seals:
                path.unlink(missing_ok=True)
    except OSError:
        pass  # A cache maintenance failure must not block publication.


def source_node_slots(node):
    if isinstance(node, list) and len(node) == 1 and isinstance(node[0], list):
        return len(node[0])+1
    return len(node)


def validate_sealed_part(nodes, offset, count, chain, path, hashes):
    size = 40 + 32*count
    state = read_private_state(path, size)
    if state is not None and len(state) == size and state.startswith(chain):
        slots = int.from_bytes(state[32:40], 'big')
        if slots <= MAX_PART_SLOTS:
            hashes.extend(state[i:i+32] for i in range(40, size, 32))
            return slots, True
    slots = validate_nodes(nodes, offset, offset+count, MAX_PART_SLOTS, hashes)
    save_private_state(path, chain + slots.to_bytes(8, 'big') + b''.join(hashes[offset:]))
    return slots, False


def validate_nodes(nodes, first, stop, ceiling, hashes=None):
    slots = 0
    for i in range(first, stop):
        node = nodes[i]
        concat = isinstance(node, list) and len(node) == 1 and isinstance(node[0], list)
        if concat:
            children = node[0]
            if not children or any(type(r) is not int or not 0 <= r < i or not isinstance(nodes[r], list) for r in children):
                raise ValueError('Invalid public concatenation')
        elif isinstance(node, (list, dict)):
            for value in (node.values() if isinstance(node, dict) else node):
                if isinstance(value, dict):
                    reference(value, i)
                elif isinstance(value, list):
                    raise ValueError('Inline public archive container')
                elif type(value) is float and not math.isfinite(value):
                    raise ValueError('Nonfinite public archive scalar')
        else:
            raise ValueError('Invalid public archive node')
        slots += source_node_slots(node)
        if slots > ceiling:
            raise ValueError('Public source slot ceiling')
        if hashes is not None:
            hashes.append(node_fingerprint(node, hashes))
    return slots


def node_fingerprint(node, hashes):
    # Use referenced content and preserve key order. Projections keep that
    # order when sealing JSON, so reordering input must invalidate reuse.
    def atom(value):
        if isinstance(value, dict):
            return b'r'+hashes[value['ref']]
        return b's'+rooms.packed(value)

    digest = hashlib.sha256()
    if isinstance(node, dict):
        digest.update(b'd')
        for key, child in node.items():
            key_body = rooms.packed(key)
            value = atom(child)
            digest.update(len(key_body).to_bytes(8, 'big')+key_body)
            digest.update(len(value).to_bytes(8, 'big')+value)
    elif len(node) == 1 and isinstance(node[0], list):
        digest.update(b'c')
        for ref in node[0]:
            digest.update(hashes[ref])
    else:
        digest.update(b'l')
        for child in node:
            value = atom(child)
            digest.update(len(value).to_bytes(8, 'big')+value)
    return digest.digest()


def prefix_fingerprints(archive, boundary):
    """Hash public frame identities without expanding their views."""
    if hasattr(archive, "prefix_digest"):
        return archive.prefix_digest(boundary), archive.prefix_digest(archive.frame_count)
    hashes, marks = archive.hashes, archive.fingerprints
    if not hashes:
        for node in archive.nodes:
            hashes.append(node_fingerprint(node, hashes))
    if not marks:
        marks[0] = hashlib.sha256(b'emberhall-public-prefix-v1'+rooms.packed(archive.identity['house_id'])).digest()
    targets = (boundary, archive.frame_count) if boundary <= archive.frame_count else (archive.frame_count,)
    for target in targets:
        if target not in marks:
            start = max(count for count in marks if count < target)
            chain = marks[start]
            for i in range(start, target):
                chain = hashlib.sha256(chain+hashes[archive.frame_refs[i]]).digest()
            marks[target] = chain
    return marks.get(boundary), marks[archive.frame_count]


def producer_revision():
    """Bind private derived state to the actual four reducer source bodies.

    SourceFileLoader and zipimport both expose get_data; the selected runtime
    archive is immutable. This is a cache key, never installation approval.
    """
    digest = hashlib.sha256(b'emberhall-incremental-producer-v1')
    for module in (sys.modules[__name__], rooms, summaries, changes):
        body = module.__loader__.get_data(module.__file__)
        digest.update(hashlib.sha256(body).digest())
    return digest.hexdigest()


class IncrementalProducer:
    """Optional in-process cache for all three exact public companion reducers.

    A cache miss, corruption or changed prefix rebuilds from the verified public
    archive. Checkpoints are trusted producer cache data, never an authority
    supplied by a page or public file.
    Only bounded sparse outputs, reducer counters and one projected boundary
    frame survive a call. Failed preparations never replace the last good cache.
    The caller still owns atomic publication and runtime installation.
    """
    def __init__(self, checkpoint=None):
        self._body = b''
        self._digest = b''
        self._revision = producer_revision()
        if checkpoint is not None:
            if not isinstance(checkpoint, bytes) or not 65 < len(checkpoint) <= MAX_REUSE_BYTES+65:
                raise ValueError('Incremental checkpoint byte ceiling or shape')
            header, body = checkpoint[:64], checkpoint[65:]
            digest = hashlib.sha256(body).hexdigest().encode()
            if checkpoint[64:65] != b'\n' or header != digest:
                raise ValueError('Corrupt incremental checkpoint')
            self._body, self._digest = body, bytes.fromhex(header.decode())
            value, _ = self._restore()
            if value is None:
                raise ValueError('Invalid incremental checkpoint')

    def checkpoint(self):
        """Export bounded trusted-producer state for a caller-owned private cache.

        The checksum detects corruption, not hostile rewriting. Never import a
        web-supplied checkpoint. The publisher must own private storage, its
        lock and atomic replacement, exactly as for its other derived caches.
        """
        value, _ = self._restore()
        if value is None:
            raise ValueError('No valid incremental checkpoint')
        return self._digest.hex().encode()+b'\n'+self._body

    def _restore(self):
        if not self._body:
            return None, 'empty'
        if (not isinstance(self._body, bytes) or len(self._body) > MAX_REUSE_BYTES or
                hashlib.sha256(self._body).digest() != self._digest):
            return None, 'corrupt-or-oversized'
        try:
            value = json.loads(self._body)
            if (state_slots(value) > MAX_REUSE_SLOTS or type(value['version']) is not int or value['version'] != 1 or
                    type(value['count']) is not int or not 0 < value['count'] <= rooms.MAX_FRAMES):
                return None, 'invalid-state'
            if set(value) != {'version', 'revision', 'count', 'prefix', 'builders'} or value['revision'] != self._revision or not re.fullmatch(r'[0-9a-f]{64}', value['prefix']):
                return None, 'invalid-state'
            saved = value['builders']
            if not isinstance(saved, list) or len(saved) != 3:
                return None, 'invalid-state'
            expected = ({'result', 'previous', 'records', 'budget'},
                        {'result', 'previous', 'rows', 'budget'},
                        {'result', 'previous', 'seen_rooms'})
            for item, keys in zip(saved, expected):
                if not isinstance(item, dict) or set(item) != keys or len(item['result']['sequences']) != value['count']:
                    return None, 'invalid-state'
                for key in keys & {'records', 'rows', 'budget'}:
                    if type(item[key]) is not int or not 0 <= item[key] <= MAX_REUSE_BYTES:
                        return None, 'invalid-state'
            identity = {key: saved[0]['result'][key] for key in summaries.IDENTITY}
            rooms.validate(saved[0]['result'], identity['journal_head'], identity['source_head'], identity['house_id'])
            summaries.validate(saved[1]['result'], identity)
            changes.validate(saved[2]['result'], identity['journal_head'], identity['source_head'])
            if any(item['result']['sequences'] != list(range(1, value['count']+1)) for item in saved):
                return None, 'invalid-state'
            if (not isinstance(saved[0]['previous'], list) or
                    any(not isinstance(task, str) for task in saved[0]['previous']) or
                    any(not isinstance(item['previous'], dict) or item['previous'].get('seq') != value['count'] for item in saved[1:])):
                return None, 'invalid-state'
            seen = saved[2]['seen_rooms']
            if not isinstance(seen, list) or len(seen) > MAX_SOURCE_SLOTS:
                return None, 'invalid-state'
            for key, row in seen:
                rooms._scalar(key)
                if (not isinstance(row, list) or len(row) != 2 or not isinstance(row[0], str) or
                        type(row[1]) is not int or not 0 <= row[1] < value['count']):
                    return None, 'invalid-state'
            return value, 'candidate'
        except (ValueError, TypeError, KeyError, IndexError, RecursionError):
            return None, 'invalid-state'

    def prepare(self, history_body, parts, *, portion_listing=None, extra_transfer_bytes=0,
                public_nodes=None, expected_identity=None):
        if type(extra_transfer_bytes) is not int or extra_transfer_bytes < 0:
            raise ValueError('Invalid additional transfer allowance')
        archive = PublicViews(history_body, parts, public_nodes)
        if expected_identity is not None and any(archive.identity[key] != expected_identity.get(key) for key in summaries.IDENTITY):
            raise ValueError('Expected publication identity differs')
        state, reason = self._restore()
        count = state['count'] if state is not None else 0
        boundary, fingerprint = prefix_fingerprints(archive, count)
        reused = state is not None and count <= archive.frame_count and boundary.hex() == state['prefix']
        if state is not None and not reused:
            reason = 'changed-or-truncated-prefix'
        builders = [rooms.Builder(archive.identity), summaries.Builder(archive.identity), changes.Builder(archive.identity)]
        if reused:
            for builder, saved in zip(builders, state['builders']):
                builder.__dict__.update(saved)
            builders[0].previous = set(builders[0].previous)
            builders[2].seen_rooms = dict(builders[2].seen_rooms)
            reason = 'verified-prefix'
        else:
            count = 0
        try:
            for frame in archive.frames(count):
                for builder in builders:
                    builder.add(frame)
            values = [builder.finish(archive.identity) for builder in builders]
        except (KeyError, TypeError, IndexError, AttributeError) as error:
            raise ValueError('Malformed public frame fields') from error
        files = {}
        for name, module, value in zip(('rooms', 'summary', 'changes'), (rooms, summaries, changes), values):
            listing, body = module.seal(value)
            if name == 'rooms':
                module.open_index(listing, body, archive.identity['journal_head'], archive.identity['source_head'], archive.identity['house_id'])
            elif name == 'summary':
                module.open_index(listing, body, archive.identity)
            else:
                module.open_index(listing, body, archive.identity['journal_head'], archive.identity['source_head'])
            files[name+'.json'] = module.packed(listing)
            files[listing['path']] = body
        total = sum(map(len, files.values()))
        change_listing = json.loads(files['changes.json'])
        if total-len(files['changes.json'])-len(files[change_listing['path']]) > MAX_BUNDLE_BYTES:
            raise ValueError('Combined companion byte ceiling; partition the publication')
        stats = {**archive.stats, 'frames': archive.frame_count, 'companion_bytes': total,
                 'reused_frames': count, 'projected_frames': archive.frame_count-count, 'reuse': reason}
        if portion_listing is not None:
            identity = {**archive.identity, 'total_frames': archive.frame_count,
                        'first_sequence': 1, 'last_sequence': archive.frame_count}
            portions = validate_listing(portion_listing, identity)
            cold = total+len(rooms.packed(portion_listing))+portion_listing['metadata']['bytes']+max(p['bytes'] for p in portions)+extra_transfer_bytes
            if cold > MAX_VISIT:
                raise ValueError('Complete cold visit byte ceiling')
            stats['max_cold_visit_bytes'] = cold
        # JSON is also the transactional copy boundary: never mutate a cached
        # builder or its last frame while preparing a possibly refused update.
        saved = [dict(builder.__dict__) for builder in builders]
        saved[0]['previous'] = sorted(saved[0]['previous'])
        saved[2]['seen_rooms'] = [[key, list(value)] for key, value in saved[2]['seen_rooms'].items()]
        envelope = {'version': 1, 'revision': self._revision, 'count': archive.frame_count, 'prefix': fingerprint.hex(), 'builders': saved}
        body = rooms.packed(envelope)
        if len(body) > MAX_REUSE_BYTES or state_slots(envelope) > MAX_REUSE_SLOTS:
            raise ValueError('Incremental producer state ceiling')
        self._body, self._digest = body, hashlib.sha256(body).digest()
        stats['state_bytes'] = len(body)
        return files, stats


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
