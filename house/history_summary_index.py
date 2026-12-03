"""Experimental bounded activity, growth and completion indexes over public frames.

No journal access, filtering, publisher or browser activation. Task labels belong
only to history_room_index; callers use that companion's task_title_at API.
"""
from __future__ import annotations

from bisect import bisect_right
from copy import deepcopy
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import zlib

from .history_changes import _project_changes, _JS_SPACE
from .history_room_index import allocation_slots, packed, _scalar

MAX_INDEX_BYTES = 20_000_000
MAX_COMPRESSED_BYTES = 2_000_000
MAX_RESULT_BYTES = 4_000_000
MAX_ROWS = 100_000
MAX_FRAMES = 225_000
MAX_LISTING_BYTES = 2048
IDENTITY = ('house_id', 'journal_head', 'source_head')
QUIET = {'life', 'renew', 'owner-admissions', 'owner-migrate', 'council-sync'}
_MISSING = object()
CHAPTERS = {'every-promise-two-endings': 0, 'what-a-blended-colour-can-say': 0}


def bounded(value, ceiling, label):
    body = packed(value)
    if len(body) > ceiling:
        raise ValueError(f'{label} byte ceiling; partition the publication')
    return body


def integer(value):
    return type(value) in (int, float) and math.isfinite(value) and value == int(value)


class Builder:
    """Sparse incremental reducer; retains only the last projected boundary frame."""
    def __init__(self, identity):
        self.result = {key: identity[key] for key in IDENTITY}
        self.result.update(version=1, sequences=[], activity=[], growth=[], completions=[])
        self.previous = None
        self.budget, self.rows = 512, 0

    def add_row(self, key, ordinal, payload):
        row = [ordinal, payload]
        self.budget += len(packed(row))+32
        self.rows += 1
        if self.budget > MAX_INDEX_BYTES or self.rows > MAX_ROWS:
            raise ValueError('Construction ceiling; partition the publication')
        self.result[key].append(row)

    def add(self, moment):
        result, previous = self.result, self.previous
        ordinal = len(result['sequences'])
        add = self.add_row
        seq = moment['seq']
        if (type(seq) is not int or seq < 1 or ordinal >= MAX_FRAMES or
                (result['sequences'] and seq <= result['sequences'][-1])):
            raise ValueError('Invalid or oversized frame sequence index')
        result['sequences'].append(seq)
        self.budget += len(str(seq))+1
        event = moment.get('event')
        if isinstance(event, dict) and event.get('op') not in QUIET and event.get('actor') != 'watch-keeper':
            row = {key: event[key] for key in ('op', 'actor', 'title') if key in event}
            row.update(seq=seq, index=ordinal)
            if 'at' in moment:
                row['at'] = moment['at']
            add('activity', ordinal, row)
        if previous is not None:
            before_rooms = {r.get('id'): r for r in previous.get('rooms', [])}
            for room in moment.get('rooms', []):
                old = before_rooms.get(room.get('id'))
                status = room.get('status') or 'open'
                if old is not None and (old.get('status') or 'open') == status:
                    continue
                if old is None and not room.get('planned_at') and not room.get('opened_at') and status != 'construction':
                    continue
                verb = {'construction': 'Building began', 'open': 'Room opened', 'closed': 'Room closed'}.get(status)
                if verb:
                    row = {'kind': 'room', 'verb': verb, 'seq': seq}
                    row.update({key: room[key] for key in ('id', 'name') if key in room})
                    if 'name' in row:
                        row['title'] = row.pop('name')
                    if 'at' in moment:
                        row['at'] = moment['at']
                    add('growth', ordinal, row)
            before_projects = {p.get('id'): p for p in previous.get('shelf', {}).get('projects', [])}
            for project in moment.get('shelf', {}).get('projects', []):
                old = before_projects.get(project.get('id'))
                for change in _project_changes(old, project, seq):
                    row = {**change, 'kind': 'project'}
                    if 'at' in moment:
                        row['at'] = moment['at']
                    add('growth', ordinal, row)
                # A gap or first sighting cannot establish a completion date.
                if (seq == previous['seq']+1 and old is not None and
                        project.get('status') == 'done' and old.get('status') != 'done'):
                    add('completions', ordinal, project.get('idea'))
        self.previous = moment

    def finish(self, identity):
        self.result.update({key: identity[key] for key in IDENTITY})
        return validate(self.result, identity)


def build(projection):
    builder = Builder(projection)
    for frame in projection['frames']:
        builder.add(frame)
    return builder.finish({key: projection[key] for key in IDENTITY})


def validate(value, expected):
    bounded(value, MAX_INDEX_BYTES, 'Summary index')
    if (not isinstance(value, dict) or set(value) !=
            {*IDENTITY, 'version', 'sequences', 'activity', 'growth', 'completions'} or
            type(value['version']) is not int or value['version'] != 1 or
            any(not isinstance(expected.get(key), str) or not expected[key] or value[key] != expected[key]
                for key in IDENTITY)):
        raise ValueError('Summary publication identity mismatch')
    seqs = value['sequences']
    if (not isinstance(seqs, list) or len(seqs) > MAX_FRAMES or
            any(type(s) is not int or s < 1 for s in seqs) or
            any(a >= b for a, b in zip(seqs, seqs[1:]))):
        raise ValueError('Invalid sequence index')
    count = 0
    for key in ('activity', 'growth', 'completions'):
        rows = value[key]
        if not isinstance(rows, list):
            raise ValueError('Invalid summary rows')
        count += len(rows)
        last = -1
        for row in rows:
            if (not isinstance(row, list) or len(row) != 2 or type(row[0]) is not int or
                    not last <= row[0] < len(seqs)):
                raise ValueError('Invalid summary ordinal')
            ordinal, payload = row
            if key == 'completions':
                if not isinstance(payload, (str, type(None))):
                    raise ValueError('Invalid completion idea')
            elif not isinstance(payload, dict) or payload.get('seq') != seqs[ordinal]:
                raise ValueError('Invalid summary record')
            elif key == 'activity':
                if (payload.get('index') != ordinal or ordinal == last or
                        not {'seq', 'index'} <= set(payload) <= {'seq', 'index', 'op', 'actor', 'title', 'at'} or
                        payload.get('op') in QUIET or payload.get('actor') == 'watch-keeper'):
                    raise ValueError('Invalid activity ordinal or fields')
            elif (not {'kind', 'verb', 'seq'} <= set(payload) <=
                    {'kind', 'verb', 'seq', 'at', 'id', 'title', 'status', 'milestone'} or
                    payload['kind'] not in ('room', 'project') or not isinstance(payload['verb'], str)):
                raise ValueError('Invalid growth fields')
            if isinstance(payload, dict):
                for child in payload.values():
                    _scalar(child)
            last = ordinal
    if count > MAX_ROWS:
        raise ValueError('Row allocation ceiling; partition the publication')
    allocation_slots(value)
    return value


def end_ordinal(value, end):
    if type(end) is not int or not 0 <= end < len(value['sequences']):
        raise ValueError('Unknown frame ordinal')


def recent_growth(value, end, end_at):
    end_ordinal(value, end)
    if type(end_at) not in (int, float) or not math.isfinite(end_at):
        raise ValueError('Expected a finite observation time')
    stop = bisect_right(value['growth'], end, key=lambda row: row[0])
    result = []
    for _, row in reversed(value['growth'][:stop]):
        # Missing timestamps have JS undefined comparison behavior: neither
        # outside-window comparison succeeds. Public recorded times are numeric.
        at = row.get('at')
        if 'at' in row:
            number = 0 if at is None else float(at)
            if number < end_at-12*3600 or number > end_at:
                continue
        result.append(deepcopy(row))
    bounded(result, MAX_RESULT_BYTES, 'Growth answer')
    return result


def lately_events(value, end, limit):
    end_ordinal(value, end)
    if type(limit) is not int or not 0 <= limit <= 600:
        raise ValueError('Activity limit must be an integer from zero to 600')
    stop = bisect_right(value['activity'], end, key=lambda row: row[0])
    start = bisect_right(value['activity'], end-600, key=lambda row: row[0])
    result = []
    for _, row in reversed(value['activity'][start:stop]):
        if len(result) >= limit:
            break
        last = result[-1] if result else None
        if last and last.get('actor', _MISSING) == row.get('actor', _MISSING) and last.get('op') == row.get('op') == 'say':
            last['times'] += 1
        else:
            result.append({**deepcopy(row), 'times': 1})
    bounded(result, MAX_RESULT_BYTES, 'Activity answer')
    return result


def collection_url(entry):
    href = entry.get('href')
    if not isinstance(href, str):
        return None
    creation = entry.get('category') == 'creation'
    tool = entry.get('category') == 'house-tool'
    if creation and re.match(r'^projects/[a-z0-9-]+/(?:[a-z0-9-]+/)*(?:[a-z0-9_-]+\.html)?$', href):
        return href
    if tool and entry.get('action') == 'Open' and href == 'chronicle/index.html':
        return href
    if (tool or (creation and entry.get('action') == 'Read guide')) and re.match(
            r'^https://github\.com/Someblueman/emberhall/blob/main/projects/[a-z0-9-]+/README\.md$', href):
        return href
    return None


def completed_catalog(value, end, moment, catalog):
    end_ordinal(value, end)
    if moment.get('seq') != value['sequences'][end]:
        raise ValueError('Selected moment sequence mismatch')
    bounded({'shelf': moment.get('shelf'), 'rooms': moment.get('rooms'), 'catalog': catalog},
            MAX_RESULT_BYTES, 'Gallery context')
    projects = moment.get('shelf', {}).get('projects', [])
    completed = {p.get('idea') for p in projects if p.get('status') == 'done'}
    sequence, chapters = {}, {}
    def remember(idea, seq):
        if idea in completed and integer(seq) and 0 < seq <= moment['seq']:
            sequence[idea] = max(sequence.get(idea, 0), seq)
    for project in projects:
        if project.get('status') == 'done':
            for receipt in project.get('completed', []):
                remember(project.get('idea'), receipt.get('sequence'))
        idea = project.get('idea')
        if idea not in CHAPTERS or project.get('status') not in ('active', 'done'):
            continue
        for receipt in project.get('completed', []):
            seq = receipt.get('sequence')
            if (type(receipt.get('stage')) not in (int, float) or receipt['stage'] != CHAPTERS[idea] or
                    not integer(seq) or not 0 < seq <= moment['seq'] or
                    any(not isinstance(receipt.get(key), str) or not receipt[key].strip(_JS_SPACE)
                        for key in ('evidence', 'milestone'))):
                continue
            if idea in chapters and chapters[idea]['completedChapter']['sequence'] >= seq:
                continue
            completed.add(idea)
            chapters[idea] = {'completedChapter': deepcopy(receipt), 'projectContinues': project['status'] == 'active'}
            sequence[idea] = seq
    for idea in CHAPTERS:
        if idea not in chapters:
            completed.discard(idea)
    stop = bisect_right(value['completions'], end, key=lambda row: row[0])
    for ordinal, idea in value['completions'][:stop]:
        if idea not in chapters:
            remember(idea, value['sequences'][ordinal])
    if any(r and r.get('id') == 'assay' and r.get('status', 'open') in ('open', None)
           for r in moment.get('rooms', [])):
        completed.add('assay-room')
    result = [deepcopy(entry) for entry in (catalog or []) if entry.get('id') in completed and collection_url(entry)]
    result.sort(key=lambda entry: -sequence.get(entry.get('id'), 0))
    for entry in result:
        entry.update(chapters.get(entry.get('id'), {}))
    bounded(result, MAX_RESULT_BYTES, 'Gallery answer')
    return result


def seal(value):
    identity = {key: value[key] for key in IDENTITY}
    validate(value, identity)
    raw = bounded(value, MAX_INDEX_BYTES, 'Summary index')
    body = gzip.compress(raw, mtime=0)
    if len(body) > MAX_COMPRESSED_BYTES:
        raise ValueError('Compressed summary ceiling; partition the publication')
    digest = hashlib.sha256(body).hexdigest()
    listing = {**identity, 'version': 1, 'path': f'history/summary-{digest}.json.gz',
               'sha256': digest, 'bytes': len(body), 'decoded_bytes': len(raw)}
    bounded(listing, MAX_LISTING_BYTES, 'Listing')
    return listing, body


def open_index(listing, body, expected):
    bounded(listing, MAX_LISTING_BYTES, 'Listing')
    if (not isinstance(listing, dict) or set(listing) != {*IDENTITY, 'version', 'path', 'sha256', 'bytes', 'decoded_bytes'} or
            type(listing['version']) is not int or listing['version'] != 1 or
            any(listing[key] != expected.get(key) for key in IDENTITY) or
            not re.fullmatch('[0-9a-f]{64}', str(listing['sha256'])) or
            listing['path'] != f"history/summary-{listing['sha256']}.json.gz" or
            type(listing['bytes']) is not int or not 0 < listing['bytes'] <= MAX_COMPRESSED_BYTES or
            type(listing['decoded_bytes']) is not int or not 0 < listing['decoded_bytes'] <= MAX_INDEX_BYTES or
            len(body) != listing['bytes'] or hashlib.sha256(body).hexdigest() != listing['sha256']):
        raise ValueError('Summary identity, size or hash mismatch')
    inflater = zlib.decompressobj(16+zlib.MAX_WBITS)
    try:
        raw = inflater.decompress(body, MAX_INDEX_BYTES+1)
    except zlib.error as error:
        raise ValueError('Invalid summary gzip') from error
    if (len(raw) != listing['decoded_bytes'] or len(raw) > MAX_INDEX_BYTES or not inflater.eof or
            inflater.unused_data or inflater.unconsumed_tail):
        raise ValueError('Summary inflation limit or trailing bytes')
    return validate(json.loads(raw), expected)


def write_bundle(value, destination):
    listing, body = seal(value)
    destination = Path(destination)
    destination.mkdir()  # A retry must never replace an existing bundle.
    (destination/'history').mkdir()
    (destination/listing['path']).write_bytes(body)
    (destination/'summary.json').write_bytes(packed(listing))
    return listing


def javascript_oracle(projection, queries, source):
    """Run the actual shipped reducers and decoder, without browser startup."""
    runner = r'''
const fs=require('node:fs'),vm=require('node:vm');
const code=fs.readFileSync(process.argv[1],'utf8');
const between=(a,b)=>{const i=code.indexOf(a),j=code.indexOf(b,i);if(i<0||j<0)throw Error('missing reducer');return code.slice(i,j);};
const functions=between('function titleFor(', 'const p =')+
 between('const QUIET_OPS=', 'function taskTitleAt(')+
 between('function projectProgressChanges(', 'function buildCatchupDigest(')+
 between('function recentGrowth(', 'function renderChoiceProgress(')+
 between('function collectionUrl(', 'function loadCatalog(')+
 between('function completedCatalog(', 'let galleryState=')+
 code.slice(code.indexOf('function roomStatus('),code.indexOf('\n',code.indexOf('function roomStatus(')))+
 between('function decodePublicHistory(', 'function refreshView(');
const ctx=vm.createContext({});vm.runInContext(functions,ctx);
let projection=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
if(!projection.frames)projection=ctx.decodePublicHistory(projection);ctx.data=projection;
const queries=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
const answers=queries.map(q=>{ctx.index=q.end;ctx.frame=q.moment||projection.frames[q.end];ctx.catalog=q.catalog||[];
 return {activity:ctx.latelyEvents(q.limit),growth:ctx.recentGrowth(projection.frames,q.end,q.at),catalog:ctx.completedCatalog()};});
process.stdout.write(JSON.stringify(answers));
'''
    with tempfile.TemporaryDirectory(prefix='summary-oracle-') as folder:
        folder = Path(folder)
        (folder/'projection.json').write_bytes(packed(projection))
        (folder/'queries.json').write_bytes(packed(queries))
        result = subprocess.run(['node', '-e', runner, str(source), str(folder/'projection.json'), str(folder/'queries.json')],
                                capture_output=True, check=True, timeout=180)
        return json.loads(result.stdout)


def answers(value, frames, queries):
    return [{'activity': lately_events(value, q['end'], q['limit']),
             'growth': recent_growth(value, q['end'], q['at']),
             'catalog': completed_catalog(value, q['end'], q.get('moment', frames[q['end']]), q.get('catalog', []))}
            for q in queries]


def measure(public_directory, source, catalog_path=None, output=None):
    import time
    import tracemalloc
    from .public_history import decode, join_parts
    root = Path(public_directory).resolve()
    def blob(path):
        target = (root/path).resolve()
        if not target.is_relative_to(root):
            raise ValueError('Archive path escapes public directory')
        return target.read_bytes()
    listing = blob('history.json')
    wire = {**join_parts(json.loads(listing), blob), 'parts': []}
    full = decode(wire)
    frames = full['frames']
    if len(frames) < 50_000:
        raise ValueError('Require at least 50000 retained real public frames')
    tracemalloc.start()
    started = time.monotonic()
    value = build(full)
    seconds = time.monotonic()-started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    catalog_body = Path(catalog_path).read_bytes() if catalog_path is not None else blob('projects.json')
    catalog = json.loads(catalog_body).get('projects', [])
    ends = {0, 1, 255, 256, 599, 600, len(frames)//2, len(frames)-2, len(frames)-1}
    for key in ('growth', 'completions'):
        rows = value[key]
        chosen = [*rows[:8], *rows[len(rows)//2:len(rows)//2+4], *rows[-8:]]
        for ordinal, _ in chosen:
            ends.update((max(0, ordinal-1), ordinal, min(len(frames)-1, ordinal+1)))
    queries = [{'end': end, 'at': frames[end]['at']+offset, 'limit': limit, 'catalog': catalog}
               for end in sorted(ends) for offset, limit in ((0, 8), (12*3600, 50), (12*3600+1, 0))]
    # Partial moment overlays still use only retained prefix completion evidence.
    for end in (0, len(frames)//2, len(frames)-1):
        queries.append({'end': end, 'at': frames[end]['at'], 'limit': 8, 'catalog': catalog,
                        'moment': {**frames[end], 'shelf': {'projects': []}}})
    expected = javascript_oracle(wire, queries, source)
    started = time.monotonic()
    actual = answers(value, frames, queries)
    query_seconds = time.monotonic()-started
    for query, wanted, got in zip(queries, expected, actual):
        if wanted != got:
            raise ValueError(f"Actual JavaScript mismatch at ordinal {query['end']}")
    sealed, body = seal(value)
    if open_index(sealed, body, {key: full[key] for key in IDENTITY}) != value:
        raise ValueError('Summary round trip differs')
    if output is not None:
        write_bundle(value, output)
    return {'reducer_source_sha256': hashlib.sha256(Path(source).read_bytes()).hexdigest(), 'catalog_sha256': hashlib.sha256(catalog_body).hexdigest(), 'public_listing_sha256': hashlib.sha256(listing).hexdigest(),
            'identity': {key: full[key] for key in IDENTITY}, 'frames': len(frames),
            'rows': {key: len(value[key]) for key in ('activity', 'growth', 'completions')},
            'equal_queries': len(queries), 'index_bytes': len(packed(value)), 'gzip_bytes': len(body),
            'listing_bytes': len(packed(sealed)), 'container_slots': allocation_slots(value),
            'build_seconds': round(seconds, 3), 'build_peak_traced_bytes': peak,
            'query_seconds': round(query_seconds, 3), 'max_answer_bytes': max(len(packed(a)) for a in actual),
            'index_sha256': hashlib.sha256(packed(value)).hexdigest(), 'companion_sha256': sealed['sha256']}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public-directory', required=True, type=Path)
    parser.add_argument('--source', default=Path('site/house.js'), type=Path)
    parser.add_argument('--catalog', type=Path, help='explicit already-public manifest when the retained tree omits projects.json')
    parser.add_argument('--output', type=Path, help='new local bundle directory; never publishes')
    args = parser.parse_args()
    print(json.dumps(measure(args.public_directory, args.source, args.catalog, args.output), indent=2))
