"""Sparse workshop history and historical labels from already-public frames.

Experimental companion only: no journal access, filtering, publisher or client activation.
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
import time
import tracemalloc
import zlib

MAX_INDEX_BYTES = 20_000_000
MAX_COMPRESSED_BYTES = 2_000_000
MAX_RESULT_BYTES = 4_000_000
MAX_FRAMES = 225_000
MAX_TASKS = 8_000
MAX_RECORDS = 100_000
MAX_REVIEW_WORK = 250_000
MAX_SLOTS = 1_000_000
MAX_TEXT_BYTES = 16_384
MAX_LISTING_BYTES = 2048
FIELDS = ('id', 'owner', 'status', 'until', 'generation', 'ready', 'project')
OPS = {'task': 'Created', 'claim': 'Claimed', 'renew': 'Lease renewed',
       'release': 'Released', 'finish': 'Finished'}


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode("utf-8", "backslashreplace")


def _bounded(value, limit, what):
    body = packed(value)
    if len(body) > limit:
        raise ValueError(f'{what} exceeds byte ceiling; partition the publication')
    return body


def _truth(value):
    # Public JSON values, with JavaScript truthiness for empty containers.
    return value is not None and value is not False and value != '' and value != 0


def _scalar(value):
    if type(value) not in (str, bool, int, float, type(None)):
        raise ValueError('Expected scalar public task field')
    if isinstance(value, str) and len(value.encode("utf-8", "surrogatepass")) > MAX_TEXT_BYTES:
        raise ValueError('Text allocation ceiling')
    if type(value) is float and not math.isfinite(value):
        raise ValueError('Nonfinite public task field')


def _metadata(task):
    for key in (*FIELDS, 'title', 'plain'):
        if key in task:
            _scalar(task[key])
    result = {key: task[key] for key in FIELDS if key in task}
    if _truth(task.get('plain')):
        result['title'] = task['plain']
    elif 'title' in task:
        result['title'] = task['title']
    return result


def _readiness(task):
    return ('Declared ready' if task.get('ready') is True else 'Not queued'
            if task.get('ready') is False else 'Readiness unknown (unrecorded)')


def _floor(rows, ordinal):
    return bisect_right(rows, ordinal, key=lambda row: row[0])-1


def _snapshot(entry, ordinal):
    pos = _floor(entry['presence'], ordinal)
    if pos < 0 or entry['presence'][pos][1] < ordinal:
        return None
    return entry['states'][_floor(entry['states'], ordinal)][1]


class Builder:
    """Append-only sparse reducer. Callers must verify any reused public prefix."""
    def __init__(self, identity):
        self.result = {key: identity[key] for key in ('house_id', 'journal_head', 'source_head')}
        self.result.update(version=1, sequences=[], task_order=[], tasks={})
        self.previous = set()
        self.records = 0
        self.budget = 512

    def charge(self, row, overhead=32):
        self.budget += len(packed(row))+overhead
        if self.budget > MAX_INDEX_BYTES:
            raise ValueError('Construction byte ceiling; partition the publication')

    def add(self, frame):
        result, previous, records = self.result, self.previous, self.records
        ordinal = len(result['sequences'])
        charge = self.charge
        seq = frame['seq']
        if (type(seq) is not int or seq < 1 or
                (result['sequences'] and seq <= result['sequences'][-1])):
            raise ValueError('Public frame sequences must strictly increase')
        if ordinal >= MAX_FRAMES:
            raise ValueError('Frame allocation ceiling; partition the publication')
        charge(seq, 1)
        result['sequences'].append(seq)
        tasks = {task['id']: task for task in frame.get('tasks', [])}
        for task_id, task in tasks.items():
            if not isinstance(task_id, str) or not task_id:
                raise ValueError('Expected public task ID')
            if task_id not in result['tasks']:
                if len(result['tasks']) >= MAX_TASKS:
                    raise ValueError('Task allocation ceiling; partition the publication')
                _scalar(task_id)
                charge([task_id, task_id], 64)
                result['task_order'].append(task_id)
                result['tasks'][task_id] = {'states': [], 'presence': [], 'events': []}
            entry = result['tasks'][task_id]
            metadata = _metadata(task)
            if not entry['states'] or entry['states'][-1][1] != metadata:
                charge([ordinal, metadata])
                entry['states'].append([ordinal, metadata])
                records += 1
            if entry['presence'] and entry['presence'][-1][1] == ordinal-1:
                entry['presence'][-1][1] = ordinal
            else:
                charge([ordinal, ordinal])
                entry['presence'].append([ordinal, ordinal])
                records += 1
        event = frame.get('event') or {}
        op = event.get('op')
        ids = ([task_id for task_id in tasks if task_id not in previous] if op == 'task'
               else [event.get('title')] if op in {*OPS, 'ready'} else [])
        for task_id in ids:
            entry = result['tasks'].get(task_id)
            if entry is None:
                continue
            metadata = entry['states'][-1][1]
            actor_id = event.get('actor')
            resident = next((r for r in frame.get('residents', []) if r.get('id') == actor_id), {})
            row = {'seq': seq, 'label': OPS.get(op) or f'Queue updated · {_readiness(metadata)}',
                   'actor': resident.get('name') or actor_id or 'Resident unrecorded'}
            if 'at' in frame:
                row['at'] = frame['at']
            if 'actor' in event:
                row['actorId'] = actor_id
            for child in row.values():
                _scalar(child)
            charge([ordinal, row])
            entry['events'].append([ordinal, row])
            records += 1
        self.previous = set(tasks)
        self.records = records
        if records > MAX_RECORDS:
            raise ValueError('Record allocation ceiling; partition the publication')

    def finish(self, identity):
        self.result.update({key: identity[key] for key in ('house_id', 'journal_head', 'source_head')})
        validate(self.result, identity['journal_head'], identity['source_head'], identity['house_id'])
        return self.result


def build(projection):
    """Stream sparse histories in first-seen task order; never retain input frames."""
    builder = Builder(projection)
    for frame in projection['frames']:
        builder.add(frame)
    return builder.finish(projection)


def allocation_slots(value):
    """Count object properties and list elements, with no expandable references.

    Iterate nested containers without copying their contents onto a work stack.
    This supplements the raw byte ceiling; it is not a process heap estimate.
    """
    slots = 0
    pending = [iter([value])]
    while pending:
        try:
            child = next(pending[-1])
        except StopIteration:
            pending.pop()
            continue
        if isinstance(child, str):
            if len(child.encode("utf-8", "surrogatepass")) > MAX_TEXT_BYTES:
                raise ValueError('Text allocation ceiling')
        elif isinstance(child, (list, dict)):
            slots += len(child)
            if slots > MAX_SLOTS or len(pending) > 8:
                raise ValueError('Container allocation ceiling; partition the publication')
            if isinstance(child, dict):
                for key in child:
                    _scalar(key)
                pending.append(iter(child.values()))
            else:
                pending.append(iter(child))
    return slots


def validate(value, journal_head, source_head, house_id):
    """Validate once after decoding, before any query; fail closed on identity/shape."""
    _bounded(value, MAX_INDEX_BYTES, 'Room index')
    if (not isinstance(value, dict) or set(value) !=
            {'version', 'house_id', 'journal_head', 'source_head', 'sequences', 'task_order', 'tasks'} or
            type(value['version']) is not int or value['version'] != 1 or
            value['house_id'] != house_id or value['journal_head'] != journal_head or value['source_head'] != source_head or
            not all(isinstance(v, str) and v for v in (house_id, journal_head, source_head))):
        raise ValueError('Room index identity mismatch')
    seqs = value['sequences']
    if (not isinstance(seqs, list) or len(seqs) > MAX_FRAMES or
            any(type(s) is not int or s < 1 for s in seqs) or
            any(a >= b for a, b in zip(seqs, seqs[1:]))):
        raise ValueError('Invalid sequence index')
    tasks = value['tasks']
    if not isinstance(tasks, dict) or len(tasks) > MAX_TASKS:
        raise ValueError('Invalid task allocation')
    order = value['task_order']
    if (not isinstance(order, list) or len(order) != len(tasks) or
            any(not isinstance(task_id, str) for task_id in order) or
            len(set(order)) != len(order) or set(order) != set(tasks)):
        raise ValueError('Invalid first-seen task order')
    total = 0
    for task_id, entry in tasks.items():
        if (not isinstance(task_id, str) or not task_id or not isinstance(entry, dict) or
                set(entry) != {'states', 'presence', 'events'}):
            raise ValueError('Invalid task history')
        for key in ('states', 'presence', 'events'):
            rows = entry[key]
            if not isinstance(rows, list):
                raise ValueError('Invalid sparse rows')
            total += len(rows)
            last = -1
            for row in rows:
                if (not isinstance(row, list) or len(row) != 2 or type(row[0]) is not int or
                        not last < row[0] < len(seqs)):
                    raise ValueError('Invalid sparse ordinal')
                if key == 'presence':
                    if type(row[1]) is not int or not row[0] <= row[1] < len(seqs):
                        raise ValueError('Invalid presence interval')
                    if last >= 0 and row[0] <= last+1:
                        raise ValueError('Noncanonical presence intervals')
                    last = row[1]
                else:
                    payload = row[1]
                    if not isinstance(payload, dict):
                        raise ValueError('Invalid sparse payload')
                    if key == 'states':
                        for child in payload.values():
                            _scalar(child)
                        if payload.get('id') != task_id or not set(payload) <= {*FIELDS, 'title'}:
                            raise ValueError('Invalid task metadata')
                    elif (not {'seq', 'label', 'actor'} <= set(payload) <=
                          {'seq', 'label', 'actor', 'actorId', 'at'} or
                          payload['seq'] != seqs[row[0]] or
                          payload['label'] not in {*OPS.values(),
                            'Queue updated · Declared ready', 'Queue updated · Not queued',
                            'Queue updated · Readiness unknown (unrecorded)'}):
                        raise ValueError('Invalid task event')
                    for child in payload.values():
                        _scalar(child)
                    last = row[0]
        if not entry['states'] or not entry['presence']:
            raise ValueError('Task without snapshot')
        if entry['states'][0][0] != entry['presence'][0][0]:
            raise ValueError('Snapshot begins outside presence')
        for ordinal, _ in entry['states']:
            if _snapshot(entry, ordinal) is None:
                raise ValueError('State outside presence')
        if entry['events'] and entry['events'][0][0] < entry['states'][0][0]:
            raise ValueError('Event predates task')
    if total > MAX_RECORDS:
        raise ValueError('Record allocation ceiling; partition the publication')
    allocation_slots(value)
    return value


def _end(value, end):
    if type(end) is not int or not 0 <= end < len(value['sequences']):
        raise ValueError('Unknown frame ordinal')


def task_title_at(value, task_id, ordinal, fallback_moment):
    """Exact taskTitleAt: selected, previous, then caller's current frame, then ID."""
    if not task_id:
        return ''
    _end(value, ordinal)
    entry = value['tasks'].get(task_id)
    if entry:
        for at in (ordinal, ordinal-1):
            snapshot = _snapshot(entry, at)
            if snapshot is not None:
                return deepcopy(snapshot.get('title'))
    for task in fallback_moment.get('tasks', []):
        if task.get('id') == task_id:
            return deepcopy(_metadata(task).get('title'))
    return task_id.replace('-', ' ')


def _reviewers(moment, task_ids):
    # This reducer intentionally uses names at the selected moment; event actors
    # above use the names at their events. No run bodies enter the companion.
    def integer(v):
        return type(v) in (int, float) and math.isfinite(v) and v == int(v)
    if not task_ids:
        return {}
    runs = [r for r in moment.get('runs', []) if not integer(r.get('sequence')) or r['sequence'] <= moment['seq']]
    names = {r.get('id'): r.get('name') for r in moment.get('residents', [])}
    if 'run_task_reviewers' in moment:
        result = {}
        receipts = moment['run_task_reviewers']
        for task in task_ids:
            if task not in receipts:
                continue
            ids = receipts[task]
            if not isinstance(ids, list) or any(not isinstance(item, str) for item in ids):
                raise ValueError('Invalid Workshop reviewer receipt')
            result[task] = list(dict.fromkeys(names.get(item) or item for item in ids))
        return result
    by_run = {}
    for run in runs:
        assignment = run.get('assignment') or {}
        match = re.fullmatch(r'source-review-(.+)', assignment.get('help_request') or '')
        if match and assignment.get('lane') == 'review' and run.get('outcome') == 'success':
            by_run.setdefault(match[1], []).append(run)
    result = {}
    work = 0
    answer_bytes = 0
    for run in runs:
        matches = by_run.get(run.get('id'), [])
        receipts = run.get('finished_tasks', [])
        if not matches or not receipts:
            continue
        work += len(matches) + len(receipts)
        if work > MAX_REVIEW_WORK:
            raise ValueError('Workshop reviewer work exceeds budget')
        reviewers = list(dict.fromkeys(names.get(r.get('resident')) or r.get('resident')
                         for r in matches if r.get('resident') != run.get('resident')))
        if reviewers:
            size = sum(len(packed(name)) + 1 for name in reviewers) + 2
            for done in receipts:
                task = done.get('task')
                if task in task_ids and (not integer(done.get('sequence')) or done['sequence'] <= moment['seq']):
                    answer_bytes += size
                    if answer_bytes > MAX_RESULT_BYTES:
                        raise ValueError('Workshop reviewer answer exceeds byte budget')
                    result[task] = reviewers
    return result


def workshop_tasks(value, end, moment, at):
    """Exact workshopTasks with the selected public frame, no prefix frame scan.

    moment supplies current tasks/reviews, including partial-snapshot overlays.
    Query a validated index. No latest frame or later metadata is consulted.
    """
    _end(value, end)
    if moment.get('seq') != value['sequences'][end]:
        raise ValueError('Moment/index sequence mismatch')
    # The transport bounds run bodies, and _reviewers bounds the join work.
    context = {key: moment.get(key, []) for key in ('tasks', 'residents')}
    _bounded(context, MAX_RESULT_BYTES, 'Selected workshop context')
    visible = {t['id']: t for t in moment.get('tasks', [])}
    records = {}
    for task_id in value['task_order']:
        entry = value['tasks'][task_id]
        state_pos = _floor(entry['states'], end)
        if state_pos < 0:
            continue
        row = deepcopy(entry['states'][state_pos][1])
        presence = entry['presence'][_floor(entry['presence'], end)]
        last_seen = min(end, presence[1])
        event_end = bisect_right(entry['events'], end, key=lambda item: item[0])
        events = entry['events'][:event_end]
        # Only a finish at or after the last snapshot keeps its done state.
        finish = next((e for e in reversed(events) if e[1]['label'] == 'Finished'), None)
        if finish and finish[0] >= last_seen:
            row.update(status='done', finishedSeq=finish[1]['seq'])
        if task_id in visible:
            row = _metadata(visible[task_id])
        if task_id in visible or row.get('status') == 'done':
            row['events'] = deepcopy([event for _, event in events])
            records[task_id] = row
    # A caller may supply an older/partial snapshot not present in this prefix.
    for task_id, task in visible.items():
        if task_id not in records:
            records[task_id] = {**_metadata(task), 'events': []}
    reviewers = _reviewers(moment, records)
    answer = []
    for task_id, row in records.items():
        status = row.get('status')
        until = row.get('until')
        expired = (status == 'claimed' and type(until) in (int, float) and
                   math.isfinite(until) and until <= at)
        row['state'] = ('done' if status == 'done' else 'expired' if expired else 'claimed'
                        if status == 'claimed' else 'unassigned' if status == 'open' else 'unknown')
        row['reviewers'] = deepcopy(reviewers.get(task_id, []))
        answer.append(row)
    _bounded(answer, MAX_RESULT_BYTES, 'Workshop answer')
    return answer


def seal(value):
    validate(value, value['journal_head'], value['source_head'], value['house_id'])
    raw = _bounded(value, MAX_INDEX_BYTES, 'Room index')
    body = gzip.compress(raw, mtime=0)
    if len(body) > MAX_COMPRESSED_BYTES:
        raise ValueError('Compressed index ceiling; partition the publication')
    digest = hashlib.sha256(body).hexdigest()
    listing = {key: value[key] for key in ('house_id', 'journal_head', 'source_head')}
    listing.update(version=1, path=f'history/rooms-{digest}.json.gz', sha256=digest,
                   bytes=len(body), decoded_bytes=len(raw))
    _bounded(listing, MAX_LISTING_BYTES, 'Listing')
    return listing, body


def open_index(listing, body, journal_head, source_head, house_id):
    _bounded(listing, MAX_LISTING_BYTES, 'Listing')
    if (not isinstance(listing, dict) or set(listing) != {'version', 'house_id', 'journal_head', 'source_head',
            'path', 'sha256', 'bytes', 'decoded_bytes'} or type(listing.get('version')) is not int or
            listing['version'] != 1 or listing.get('house_id') != house_id or listing.get('journal_head') != journal_head or
            listing.get('source_head') != source_head or
            not re.fullmatch(r'[0-9a-f]{64}', str(listing.get('sha256'))) or
            listing.get('path') != f"history/rooms-{listing['sha256']}.json.gz" or
            type(listing.get('bytes')) is not int or not 0 < listing['bytes'] <= MAX_COMPRESSED_BYTES or
            type(listing.get('decoded_bytes')) is not int or not 0 < listing['decoded_bytes'] <= MAX_INDEX_BYTES or
            len(body) != listing['bytes'] or hashlib.sha256(body).hexdigest() != listing['sha256']):
        raise ValueError('Room companion identity/size/hash mismatch')
    decoder = zlib.decompressobj(16+zlib.MAX_WBITS)
    try:
        raw = decoder.decompress(body, MAX_INDEX_BYTES+1)
    except zlib.error as exc:
        raise ValueError('Invalid compressed room companion') from exc
    if (len(raw) != listing['decoded_bytes'] or len(raw) > MAX_INDEX_BYTES or
            not decoder.eof or decoder.unused_data or decoder.unconsumed_tail):
        raise ValueError('Invalid decoded room companion size or trailing data')
    return validate(json.loads(raw), journal_head, source_head, house_id)


def write_bundle(value, destination):
    listing, body = seal(value)
    destination = Path(destination)
    destination.mkdir()  # Never replace an existing bundle, even on a retry.
    (destination/'history').mkdir()
    (destination/listing['path']).write_bytes(body)
    (destination/'rooms.json').write_bytes(packed(listing))
    return listing


def javascript_oracle(projection, queries, source):
    """Evaluate actual shipped reducers only, never page startup or network code."""
    runner = r'''
const fs=require('node:fs'), vm=require('node:vm');
const code=fs.readFileSync(process.argv[1],'utf8');
const between=(a,b)=>{const i=code.indexOf(a),j=code.indexOf(b,i);if(i<0||j<0)throw Error('missing reducer');return code.slice(i,j);};
const functions=between('function taskReadinessLabel(', 'function taskProjectLabel(')+
 between('function taskReviewers(', 'let workshopState=')+
 between('function taskTitleAt(', 'function latelySentence(')+
 between('function decodePublicHistory(', 'function refreshView(');
let data=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const queries=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
const ctx=vm.createContext({});vm.runInContext(functions,ctx);
if(!data.frames)data=ctx.decodePublicHistory(data);ctx.data=data;
const results=queries.map(q=>{
 ctx.frame=q.moment||data.frames[q.end];
 return {tasks:ctx.workshopTasks(data.frames,ctx.frame,q.at),
 titles:(q.labels||[]).map(([id,i])=>ctx.taskTitleAt(id,i))};
});process.stdout.write(JSON.stringify(results));
'''
    with tempfile.TemporaryDirectory(prefix='room-index-oracle-') as folder:
        folder = Path(folder)
        (folder/'projection.json').write_bytes(packed(projection))
        (folder/'queries.json').write_bytes(packed(queries))
        run = subprocess.run(['node', '-e', runner, str(source), str(folder/'projection.json'), str(folder/'queries.json')],
                             capture_output=True, check=True, timeout=180)
        return json.loads(run.stdout)


def measure(repository, publication, source, output=None, public_directory=None):
    from house.public_history import decode, join_parts
    if public_directory is None and not re.fullmatch(r'[0-9a-f]{40}', publication):
        raise ValueError('Pin a full local publication identity')
    def blob(path):
        if public_directory is not None:
            candidate = (Path(public_directory)/path).resolve()
            if not candidate.is_relative_to(Path(public_directory).resolve()):
                raise ValueError('Public archive path escapes directory')
            return candidate.read_bytes()
        return subprocess.check_output(['git', '-C', str(repository), 'show', publication+':'+path])
    listing = json.loads(blob('history.json'))
    wire = {**join_parts(listing, lambda path: blob(path)), 'parts': []}
    full = decode(wire)
    frames = full['frames']
    if len(frames) < 50_000:
        raise ValueError('At least 50000 retained public frames required')
    # Track the companion separately from the already-loaded measurement input.
    tracemalloc.start()
    started = time.monotonic()
    value = build(full)
    build_seconds = time.monotonic()-started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    ends = {0, 1, 127, 255, 256, len(frames)//2, len(frames)-2, len(frames)-1}
    previous = {}
    labels = []
    for i, frame in enumerate(frames):
        current = {t['id']: t for t in frame.get('tasks', [])}
        changed = [task_id for task_id, t in current.items() if task_id in previous and
                   (t.get('plain') or t.get('title')) !=
                   (previous[task_id].get('plain') or previous[task_id].get('title'))]
        vanished = list(previous.keys()-current.keys())
        if (changed or vanished) and len(labels) < 16:
            ends.update((max(0, i-1), i, min(len(frames)-1, i+1)))
            labels.append((i, changed+vanished))
        previous = current
    # Include real actor-name changes, independent of task disappearance.
    names = {}
    renames = 0
    for i, moment in enumerate(frames):
        current_names = {r['id']: r.get('name') for r in moment.get('residents', [])}
        if renames < 8 and any(key in names and names[key] != name for key, name in current_names.items()):
            ends.update((max(0, i-1), i, min(len(frames)-1, i+1)))
            renames += 1
        names = current_names
    queries = []
    for end in sorted(ends):
        ids = [t['id'] for t in frames[end].get('tasks', [])][:3]
        ids += [task_id for i, names in labels if abs(i-end) <= 1 for task_id in names][:3]
        ids += ['not-a-real-task']
        queries.append({'end': end, 'at': frames[end].get('at', 0),
                        'labels': [[task_id, end] for task_id in dict.fromkeys(ids)]})
    for end in (0, len(frames)//2, len(frames)-1):
        moment = {**frames[end], 'tasks': [
            {'id': 'partial-only-task', 'title': 'Only in this partial snapshot', 'status': 'open'}]}
        queries.append({'end': end, 'at': frames[end].get('at', 0), 'moment': moment,
                        'labels': [['partial-only-task', end]]})
    expected = javascript_oracle(wire, queries, source)
    started = time.monotonic()
    actual = [{'tasks': workshop_tasks(value, q['end'], q.get('moment', frames[q['end']]), q['at']),
               'titles': [task_title_at(value, task_id, ordinal, q.get('moment', frames[q['end']])) for task_id, ordinal in q['labels']]}
              for q in queries]
    query_seconds = time.monotonic()-started
    for q, wanted, got in zip(queries, expected, actual):
        if wanted != got:
            raise ValueError(f"Actual JavaScript mismatch at ordinal {q['end']}")
    sealed, body = seal(value)
    if open_index(sealed, body, full['journal_head'], full['source_head'], full['house_id']) != value:
        raise ValueError('Companion round trip differs')
    report = {'publication': publication, 'house_id': full['house_id'],
              'public_listing_sha256': hashlib.sha256(blob('history.json')).hexdigest(), 'journal_head': full['journal_head'], 'source_head': full['source_head'],
              'frames': len(frames), 'tasks': len(value['tasks']),
              'records': {key: sum(len(t[key]) for t in value['tasks'].values()) for key in ('states', 'presence', 'events')},
              'equal_queries': len(queries), 'index_bytes': len(packed(value)), 'gzip_bytes': len(body), 'container_slots': allocation_slots(value),
              'listing_bytes': len(packed(sealed)), 'build_seconds': round(build_seconds, 3),
              'build_peak_traced_bytes': peak, 'query_seconds': round(query_seconds, 3),
              'max_answer_bytes': max(len(packed(a)) for a in actual),
              'index_sha256': hashlib.sha256(packed(value)).hexdigest(), 'companion_sha256': sealed['sha256']}
    if output is not None:
        write_bundle(value, output)
    return report


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', type=Path)
    parser.add_argument('--publication')
    parser.add_argument('--public-directory', type=Path)
    parser.add_argument('--source', default=Path('site/house.js'), type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.public_directory is None and (args.repository is None or args.publication is None):
        parser.error('supply --public-directory or both --repository and --publication')
    if args.public_directory is not None and (args.repository is not None or args.publication is not None):
        parser.error('choose a public directory or a pinned repository publication')
    print(json.dumps(measure(args.repository, args.publication, args.source, args.output, args.public_directory), indent=2))
