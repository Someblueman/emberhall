"""Dormant, per-lesson public revision companions; no journal or publisher access."""
from __future__ import annotations

from bisect import bisect_left
from copy import deepcopy
import gzip
import hashlib
import json
import marshal
from pathlib import Path
import re
import zlib

from .history_companion_publish import (
    MAX_SEQUENCE, MISSING, PublicViews, SCALAR, fields, prefix_fingerprints,
    producer_revision, read_private_state, save_private_state,
)
from .history_room_index import allocation_slots, packed

IDENTITY = ('house_id', 'journal_head', 'source_head')
FIELDS = ('id', 'key', 'claim', 'author', 'status', 'reviews')
SPEC = ('list', fields(*FIELDS))
LEGACY_MAX_SEQUENCE = 225_000
MAX_LESSONS = 8_000
MAX_ROWS = 100_000
MAX_INDEX = 8_000_000
MAX_LESSON = 1_000_000
MAX_COMPRESSED = 256_000
MAX_LISTING = 500_000
MAX_BUNDLE = 8_000_000
MAX_SLOTS = 1_000_000


def bounded(value, ceiling):
    if allocation_slots(value) > MAX_SLOTS:
        raise ValueError('Archive allocation ceiling')
    raw = packed(value)
    if len(raw) > ceiling:
        raise ValueError('Archive byte ceiling; partition the publication')
    return raw


def identity(value, expected=None):
    if not isinstance(value, dict):
        raise ValueError('Invalid archive publication identity')
    result = {key: value.get(key) for key in IDENTITY}
    if any(not isinstance(v, str) or not v or len(v) > 512 or len(v.encode('utf-8', 'surrogatepass')) > 512 for v in result.values()):
        raise ValueError('Invalid archive publication identity')
    if expected is not None and any(result[key] != expected.get(key) for key in IDENTITY):
        raise ValueError('Archive publication mismatch')
    return result


def integer(value, low=1, high=MAX_SEQUENCE):
    return type(value) is int and low <= value <= high


def lesson(value, lesson_id=None):
    if not isinstance(value, dict) or set(value) != set(FIELDS):
        raise ValueError('Malformed public lesson')
    if not integer(value['id']) or (lesson_id is not None and value['id'] != lesson_id):
        raise ValueError('Invalid public lesson identity')
    if not integer(value['reviews'], 0, 1_000_000):
        raise ValueError('Invalid public review count')
    if any(not isinstance(value[key], str) or len(value[key]) > 16_384 or len(value[key].encode('utf-8', 'surrogatepass')) > 16_384 for key in FIELDS[1:-1]):
        raise ValueError('Invalid public lesson text')
    return value


def signature(value):
    return tuple(value[key] for key in FIELDS[1:])


def build(projection, prefix=None):
    ident = identity(projection)
    histories, previous = {}, {}
    last = count = row_count = 0
    byte_count = 512
    if prefix is not None:
        last = count = prefix['last_sequence']
        histories = prefix['histories']
        for key, rows in histories.items():
            previous[key] = signature(rows[-1][1])
            row_count += len(rows)
            byte_count += sum(len(packed(row))+2 for row in rows)
    archive_ref = MISSING
    for moment in projection['frames']:
        seq = moment.get('seq')
        if not integer(seq) or seq <= last:
            raise ValueError('Invalid archive frame sequence')
        count += 1
        last = seq
        archive = moment.get('archive')
        # Public projection fields are immutable. Unchanged DAG fields need no
        # repeated scan or signature allocation, including numeric legacy counts.
        if archive is archive_ref:
            continue
        archive_ref = archive
        if not isinstance(archive, list):
            continue
        if len(archive) > MAX_LESSONS or allocation_slots(archive) > 100_000:
            raise ValueError('Archive selected-context ceiling')
        seen = set()
        context_bytes = 2
        for item in archive:
            if isinstance(item, dict) and 'id' not in item:
                continue  # Legacy lessons have no stable public trail identity.
            lesson(item)
            context_bytes += len(packed(item))+1
            if context_bytes > 4_000_000:
                raise ValueError('Archive selected-context byte ceiling')
            key = item['id']
            if key in seen:
                raise ValueError('Duplicate public lesson identity')
            seen.add(key)
            mark = signature(item)
            if previous.get(key) == mark:
                continue
            row = [seq, deepcopy(item)]
            byte_count += len(packed(row))+2
            row_count += 1
            if byte_count > MAX_INDEX or row_count > MAX_ROWS:
                raise ValueError('Archive sparse-index ceiling')
            if key not in histories and len(histories) >= MAX_LESSONS:
                raise ValueError('Archive lesson-count ceiling')
            histories.setdefault(key, []).append(row)
            previous[key] = mark
    if not count:
        raise ValueError('An archive needs a public frame')
    result = {**ident, 'version': 1, 'last_sequence': last, 'total_frames': count,
              'histories': histories}
    bounded(result, MAX_INDEX)
    return result


def validate_trail(value, expected):
    identity(value, expected)
    if (not isinstance(value, dict) or set(value) != {*IDENTITY, 'version', 'lesson_id', 'last_sequence', 'rows'} or
            type(value['version']) is not int or value['version'] != 1 or
            not integer(value['lesson_id']) or not integer(value['last_sequence']) or
            not isinstance(value['rows'], list) or len(value['rows']) > MAX_ROWS):
        raise ValueError('Invalid lesson trail')
    bounded(value, MAX_LESSON)
    previous_seq, previous_signature = 0, None
    for row in value['rows']:
        if not isinstance(row, list) or len(row) != 2 or not integer(row[0], 1, value['last_sequence']) or row[0] <= previous_seq:
            raise ValueError('Invalid lesson revision order')
        current = signature(lesson(row[1], value['lesson_id']))
        if current == previous_signature:
            raise ValueError('Repeated unchanged lesson revision')
        previous_seq, previous_signature = row[0], current
    return value


def trail(index, lesson_id):
    if not integer(lesson_id):
        raise ValueError('Invalid lesson identity')
    result = {**identity(index), 'version': 1, 'lesson_id': lesson_id,
              'last_sequence': index['last_sequence'], 'rows': deepcopy(index['histories'].get(lesson_id, []))}
    return validate_trail(result, index)


def query(value, moment):
    """Selected moment must come from the exact, separately verified reader.

    Replacing the selected snapshot is significant: its producer row must be
    excluded before applying the caller's selected archive overlay.
    """
    seq = moment.get('seq')
    if not integer(seq, 1, value['last_sequence']):
        raise ValueError('Selected moment exceeds this publication')
    rows = value['rows']
    end = bisect_left(rows, seq, key=lambda row: row[0])
    result = [{'sequence': row[0], 'lesson': deepcopy(row[1])} for row in rows[:end]]
    archive = moment.get('archive')
    if isinstance(archive, list) and (len(archive) > MAX_LESSONS or allocation_slots(archive) > 100_000):
        raise ValueError('Archive selected-context ceiling')
    selected = next((item for item in archive if isinstance(item, dict) and item.get('id') == value['lesson_id']), None) if isinstance(archive, list) else None
    if selected is not None:
        lesson(selected, value['lesson_id'])
        if not result or signature(result[-1]['lesson']) != signature(selected):
            result.append({'sequence': seq, 'lesson': deepcopy(selected)})
    bounded(result, MAX_LESSON)
    return result


def seal(value):
    validate_trail(value, value)
    raw = bounded(value, MAX_LESSON)
    body = gzip.compress(raw, mtime=0)
    if len(body) > MAX_COMPRESSED:
        raise ValueError('Compressed lesson ceiling')
    digest = hashlib.sha256(body).hexdigest()
    return [value['lesson_id'], digest, len(body), len(raw)], body


def validate_listing(value, expected):
    identity(value, expected)
    if (set(value) != {*IDENTITY, 'version', 'last_sequence', 'total_frames', 'lessons'} or
            type(value['version']) is not int or value['version'] != 1 or
            not integer(value['last_sequence']) or not integer(value['total_frames']) or
            value['total_frames'] > value['last_sequence'] or not isinstance(value['lessons'], list) or
            len(value['lessons']) > MAX_LESSONS):
        raise ValueError('Invalid archive listing')
    bounded(value, MAX_LISTING)
    previous = 0
    for entry in value['lessons']:
        if (not isinstance(entry, list) or len(entry) != 4 or not integer(entry[0]) or entry[0] <= previous or
                not isinstance(entry[1], str) or not re.fullmatch('[a-f0-9]{64}', entry[1]) or
                not integer(entry[2], 1, MAX_COMPRESSED) or not integer(entry[3], 1, MAX_LESSON)):
            raise ValueError('Invalid archive seal descriptor')
        previous = entry[0]
    return value


def open_trail(listing, lesson_id, body, expected):
    if not integer(lesson_id):
        raise ValueError('Invalid lesson identity')
    validate_listing(listing, expected)
    pos = bisect_left(listing['lessons'], lesson_id, key=lambda row: row[0])
    if pos == len(listing['lessons']) or listing['lessons'][pos][0] != lesson_id:
        raise ValueError('Lesson is absent from this publication')
    entry = listing['lessons'][pos]
    if not isinstance(body, bytes) or len(body) != entry[2] or hashlib.sha256(body).hexdigest() != entry[1]:
        raise ValueError('Lesson seal hash or size differs')
    inflater = zlib.decompressobj(16+zlib.MAX_WBITS)
    try:
        raw = inflater.decompress(body, entry[3]+1)
    except zlib.error as error:
        raise ValueError('Invalid lesson gzip') from error
    if len(raw) != entry[3] or not inflater.eof or inflater.unused_data or inflater.unconsumed_tail:
        raise ValueError('Lesson inflation size or trailing bytes')
    value = validate_trail(json.loads(raw), expected)
    if value['lesson_id'] != lesson_id or value['last_sequence'] != listing['last_sequence']:
        raise ValueError('Lesson envelope differs from listing')
    return value


def bundle(index):
    listing = {**identity(index), 'version': 1, 'last_sequence': index['last_sequence'],
               'total_frames': index['total_frames'], 'lessons': []}
    files, total = {}, 0
    for lesson_id in sorted(index['histories']):
        entry, body = seal(trail(index, lesson_id))
        total += len(body)
        if total > MAX_BUNDLE:
            raise ValueError('Archive bundle ceiling')
        listing['lessons'].append(entry)
        files[f'history/archive-{entry[1]}.json.gz'] = body
    validate_listing(listing, index)
    files['archive.json'] = bounded(listing, MAX_LISTING)
    if total + len(files['archive.json']) > MAX_BUNDLE:
        raise ValueError('Archive bundle ceiling')
    return files


def prepare(history_body, parts, *, public_nodes=None, views=None, checkpoint=None):
    """Decode only sequence and lesson fields after the last verified frame."""
    if views is None:
        views = PublicViews(history_body, parts, public_nodes, segmented=True)
    prefix = None
    start = 0
    if checkpoint is not None:
        from .history_cache import cache_key

        integrity_key = cache_key(checkpoint.parent)
        revision = hashlib.sha256(producer_revision().encode()+__loader__.get_data(__file__)).digest()
        saved = read_private_state(checkpoint, MAX_INDEX+2048, key=integrity_key)
        if saved is not None and saved.startswith(revision):
            try:
                fingerprint, candidate = marshal.loads(saved[len(revision):])
                count = candidate['last_sequence']
                if (candidate['house_id'] == views.identity['house_id']
                        and integer(count, 1, views.frame_count) and candidate['total_frames'] == count
                        and isinstance(fingerprint, bytes) and len(fingerprint) == 32):
                    boundary, _ = prefix_fingerprints(views, count)
                    if boundary == fingerprint:
                        start, prefix = count, candidate
            except (EOFError, KeyError, TypeError, ValueError, RecursionError):
                pass  # A malformed or unrelated checkpoint cannot seed reuse.

    def moments():
        views.stats['passes'] += 1
        previous, archive = MISSING, None
        for ordinal in range(start, views.frame_count):
            views.steps = 0
            node = views.nodes[views.frame_refs[ordinal]]
            seq = views.view(node.get('seq'), SCALAR, {}, [0])
            current = node.get('archive', MISSING)
            if current != previous:
                memo = {}
                archive = views.view(current, SPEC, memo, [0]) if current is not MISSING else None
                slots, body_bytes = allocation_slots(archive), len(packed(archive))
                views.stats['max_frame_slots'] = max(views.stats['max_frame_slots'], slots)
                views.stats['max_frame_bytes'] = max(views.stats['max_frame_bytes'], body_bytes)
                views.stats['max_view_nodes'] = max(views.stats['max_view_nodes'], len(memo))
                if slots > 100_000 or body_bytes > 4_000_000:
                    raise ValueError('Archive projected-context ceiling')
                previous = current
            else:
                views.stats['reused_fields'] += 1
            yield {'seq': seq, 'archive': archive}
    index = build({**views.identity, 'frames': moments()}, prefix)
    if index['total_frames'] != index['last_sequence']:
        raise ValueError('Archive publication must be a complete contiguous prefix')
    files = bundle(index)
    if checkpoint is not None:
        _, fingerprint = prefix_fingerprints(views, start)
        saved = revision + marshal.dumps((fingerprint, index))
        if len(saved) <= MAX_INDEX+2048:
            save_private_state(checkpoint, saved, key=integrity_key)
    stats = {**views.stats, 'frames': index['total_frames'], 'projected_frames': views.frame_count-start,
             'lessons': len(index['histories']),
             'revisions': sum(map(len, index['histories'].values())), 'bytes': sum(map(len, files.values())),
             'max_trail_bytes': max((len(body) for name, body in files.items() if name != 'archive.json'), default=0)}
    return files, stats


def javascript_oracle(projection, cases, source):
    """Execute the actual local decoder and Archive reducer without page startup."""
    import subprocess
    import tempfile
    runner = r'''
const fs=require('fs'),vm=require('vm');
const source=fs.readFileSync(process.argv[1],'utf8'),input=JSON.parse(fs.readFileSync(process.argv[2]));
const between=(a,b)=>{const i=source.indexOf(a),j=source.indexOf(b,i);if(i<0||j<0)throw Error('Archive oracle missing');return source.slice(i,j);};
const ctx=vm.createContext({});
vm.runInContext(between('function archiveLessonChanges(', 'function renderArchiveReturn(')+between('function decodePublicHistory(', 'function refreshView('),ctx);
const full=input.full.frames?input.full:ctx.decodePublicHistory(input.full);
const answer=input.cases.map(c=>ctx.archiveLessonChanges(c.id,full.frames,c.moment||full.frames[c.end]));
process.stdout.write(JSON.stringify(answer));
'''
    with tempfile.TemporaryDirectory(prefix='archive-oracle-') as folder:
        path = Path(folder)/'input.json'
        path.write_bytes(packed({'full': projection, 'cases': cases}))
        return json.loads(subprocess.check_output(['node', '-e', runner, str(source), str(path)], timeout=180))


def measure(public_directory, source):
    """Full decoding is confined to this independent measurement oracle."""
    import time
    from .public_history import decode, join_parts
    root = Path(public_directory).resolve()
    def load(name):
        path = (root/name).resolve()
        if not path.is_relative_to(root):
            raise ValueError('Public path escapes directory')
        return path.read_bytes()
    started = time.monotonic()
    files, stats = prepare(load('history.json'), load)
    if stats['frames'] < 50_000:
        raise ValueError('Measurement requires at least50000 retained public frames')
    wire = {**join_parts(json.loads(load('history.json')), load), 'parts': []}
    full = decode(wire)
    direct = build(full)
    if files != bundle(direct):
        raise AssertionError('Selective archive output differs from full decoder')
    keys = sorted(direct['histories'])
    cases = []
    for key in [keys[0], keys[len(keys)//2], keys[-1]] if keys else []:
        for end in [0, len(full['frames'])//2, len(full['frames'])-1]:
            cases.append({'id': key, 'end': end})
    changed = [key for key in keys if len(direct['histories'][key]) > 1][:8]
    for key in changed:
        for seq, _ in direct['histories'][key][:3]:
            for end in [max(0,seq-2),seq-1,min(len(full['frames'])-1,seq)]:
                cases.append({'id': key, 'end': end})
    expected = javascript_oracle(wire, cases, source)
    actual = [query(trail(direct, case['id']), full['frames'][case['end']]) for case in cases]
    if actual != expected:
        raise AssertionError('Archive answers differ from shipped JavaScript')
    listing = json.loads(files['archive.json'])
    return {**stats, 'queries': len(cases), 'listing_bytes': len(files['archive.json']),
            'cold_lesson_bytes': len(files['archive.json'])+stats['max_trail_bytes'],
            'source_sha256': hashlib.sha256(load('history.json')).hexdigest(),
            'listing_sha256': hashlib.sha256(files['archive.json']).hexdigest(),
            'seconds_with_full_oracles': round(time.monotonic()-started, 3)}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public-directory', type=Path, required=True)
    parser.add_argument('--source', type=Path, default=Path('site/house.js'))
    args = parser.parse_args()
    print(json.dumps(measure(args.public_directory, args.source), indent=2))
