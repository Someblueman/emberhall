"""Compare sparse room history with the actual renderer, including awkward snapshots."""
import copy
import gzip
import hashlib
import itertools
import json
from pathlib import Path
import random
import shutil
import tempfile
import unittest
from unittest.mock import patch

from house.history_room_index import (build, javascript_oracle, open_index, packed, seal,
                                     task_title_at, validate, workshop_tasks, write_bundle)

SOURCE = Path(__file__).resolve().parents[1]/'site/house.js'


def fixture(count=90):
    rng = random.Random(241)
    frames = []
    tasks = {}
    for i in range(count):
        op = rng.choice(['task', 'claim', 'renew', 'release', 'ready', 'finish', 'say'])
        task_id = f't-{rng.randrange(4)}'
        if op == 'task':
            tasks[task_id] = {'id': task_id, 'title': f'Title {i}', 'status': 'open', 'generation': i}
        if op == 'finish':
            tasks.pop(task_id, None)
        if task_id in tasks:
            t = tasks[task_id]
            t.update(owner='a' if op in ('claim', 'renew') else None,
                     status='claimed' if op in ('claim', 'renew') else 'open',
                     until=i+5, ready=rng.choice([True, False, None]), generation=i)
            if i % 7 == 0:
                t['plain'] = f'Words at {i}'
        frames.append({'seq': 2*i+1, 'at': i, 'tasks': copy.deepcopy(list(tasks.values())),
                       'residents': [{'id': 'a', 'name': 'Earlier name' if i < 45 else 'Later name'}],
                       'event': {'op': op, 'title': 'A human creation title' if op == 'task' else task_id, 'actor': 'a'}})
    return {'house_id': 'h', 'journal_head': 'j', 'source_head': 's', 'frames': frames}


@unittest.skipUnless(shutil.which('node'), 'Node runs the actual shipped reducers')
class ReducerEqualityTests(unittest.TestCase):
    def compare(self, full, queries):
        value = build(full)
        expected = javascript_oracle(full, queries, SOURCE)
        actual = []
        for q in queries:
            moment = q.get('moment', full['frames'][q['end']])
            actual.append({'tasks': workshop_tasks(value, q['end'], moment, q['at']),
                           'titles': [task_title_at(value, task_id, ordinal, moment)
                                      for task_id, ordinal in q.get('labels', [])]})
        self.assertEqual(actual, expected)
        return value, actual

    def test_every_frame_actor_rename_wording_disappearance_and_expiry(self):
        full = fixture()
        queries = [{'end': i, 'at': at, 'labels': [[task_id, j] for task_id in ['t-0', 't-1', 'unknown-id', '']
                                                 for j in {0, max(0, i-1), i}]}
                   for i in range(90) for at in (i, i+50)]
        self.compare(full, queries)

    def test_exhaustive_short_disappearance_finish_and_reappearance(self):
        for pattern in itertools.product(range(4), repeat=4):
            full = fixture(0)
            for i, kind in enumerate(pattern):
                task = {'id': 't', 'title': f'word {i}', 'status': 'open'}
                full['frames'].append({'seq': i+1, 'at': i, 'tasks': [task] if kind in (1, 3) else [],
                                       'event': {'op': 'finish' if kind in (2, 3) else 'task',
                                                 'title': 't' if kind in (2, 3) else 'Human title'}})
            # Batch all patterns into one oracle execution below.
            if pattern == (0, 0, 0, 0):
                combined, queries = fixture(0), []
            offset = len(combined['frames'])
            # Unique IDs fence each pattern's records while still testing prefix semantics.
            task_id = 't-'+''.join(map(str, pattern))
            for f in full['frames']:
                f['seq'] += offset
                for t in f['tasks']:
                    t['id'] = task_id
                if f['event']['title'] == 't':
                    f['event']['title'] = task_id
                combined['frames'].append(f)
            queries.extend({'end': offset+i, 'at': i, 'labels': [[task_id, offset+i]]} for i in range(4))
        self.compare(combined, queries)

    def test_partial_overlay_review_scope_and_missing_values(self):
        full = fixture(5)
        full['frames'][0]['tasks'] = [{'id': 'gone', 'title': 'Old words', 'status': 'claimed', 'until': 3,
                                      'ready': False, 'generation': 9}]
        full['frames'][0]['event'] = {'op': 'task', 'title': 'Human words'}
        for i in range(1, 5):
            full['frames'][i]['tasks'] = []
            full['frames'][i]['event'] = {'op': 'finish' if i == 1 else 'say', 'title': 'gone', 'actor': 'a'}
        moment = copy.deepcopy(full['frames'][4])
        moment['tasks'] = [{'id': 'unknown', 'plain': '', 'title': None, 'ready': None},
                           {'id': 'gone', 'title': 'Partial words', 'status': 'open'}]
        moment['runs'] = [
            {'id': 'build', 'resident': 'author', 'finished_tasks': [{'task': 'gone', 'sequence': 3}]},
            {'resident': 'a', 'outcome': 'success', 'sequence': 7,
             'assignment': {'lane': 'review', 'help_request': 'source-review-build'}},
            {'resident': 'future', 'outcome': 'success', 'sequence': 99,
             'assignment': {'lane': 'review', 'help_request': 'source-review-build'}},
            {'resident': 'author', 'outcome': 'success',
             'assignment': {'lane': 'review', 'help_request': 'source-review-build'}}]
        self.compare(full, [{'end': 4, 'at': 8, 'moment': moment,
                             'labels': [['gone', 0], ['gone', 1], ['gone', 4], ['unknown', 3]]}])

    def test_finish_receipt_survives_absence_without_future_wording(self):
        full = {'house_id': 'h', 'journal_head': 'j', 'source_head': 's', 'frames': [
            {'seq': 5, 'tasks': [{'id': 't', 'title': 'Earlier words', 'ready': True}],
             'event': {'op': 'task', 'title': 'Readable title', 'actor': 'a'},
             'residents': [{'id': 'a', 'name': 'Old name'}]},
            {'seq': 8, 'tasks': [], 'event': {'op': 'finish', 'title': 't', 'actor': 'a'},
             'residents': [{'id': 'a', 'name': 'New name'}]},
            {'seq': 13, 'tasks': [], 'event': {}},
            {'seq': 19, 'tasks': [{'id': 't', 'title': 'Future words', 'ready': False}], 'event': {}},
        ]}
        value, answers = self.compare(full, [{'end': i, 'at': 100, 'labels': [['t', i]]} for i in range(4)])
        self.assertEqual(answers[2]['tasks'][0]['title'], 'Earlier words')
        self.assertEqual([e['actor'] for e in answers[2]['tasks'][0]['events']], ['Old name', 'New name'])
        self.assertEqual(answers[2]['tasks'][0]['finishedSeq'], 8)
        self.assertNotIn('finishedSeq', answers[3]['tasks'][0])
        self.assertEqual(answers[2]['titles'], ['t'])  # Only immediate previous frame is searched.


class RoomIndexBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.full = fixture()
        self.value = build(self.full)

    def test_identity_integrity_bounded_inflate_and_determinism(self):
        listing, body = seal(self.value)
        self.assertEqual((listing, body), seal(build(self.full)))
        self.assertEqual(open_index(listing, body, 'j', 's', 'h'), self.value)
        for j, s in [('wrong', 's'), ('j', 'wrong')]:
            with self.assertRaises(ValueError):
                open_index(listing, body, j, s, 'h')
        with self.assertRaises(ValueError):
            open_index(listing, body, 'j', 's', 'another-house')
        with self.assertRaises(ValueError):
            open_index(listing, body[:-1]+b'x', 'j', 's', 'h')
        for extra in (b'x', gzip.compress(b'{}')):
            bad = body+extra
            changed = {**listing, 'bytes': len(bad), 'sha256': hashlib.sha256(bad).hexdigest()}
            changed['path'] = f"history/rooms-{changed['sha256']}.json.gz"
            with self.assertRaises(ValueError):
                open_index(changed, bad, 'j', 's', 'h')
        with patch('house.history_room_index.MAX_INDEX_BYTES', 100):
            with self.assertRaises(ValueError):
                open_index(listing, body, 'j', 's', 'h')

    def test_allocation_ceilings_refuse_without_truncating(self):
        for name, limit in [('MAX_FRAMES', 4), ('MAX_TASKS', 1), ('MAX_RECORDS', 1),
                            ('MAX_TEXT_BYTES', 3), ('MAX_SLOTS', 10), ('MAX_INDEX_BYTES', 100)]:
            with self.subTest(name=name), patch('house.history_room_index.'+name, limit):
                with self.assertRaises(ValueError):
                    build(self.full)
        with patch('house.history_room_index.MAX_COMPRESSED_BYTES', 10):
            with self.assertRaises(ValueError):
                seal(self.value)
        with patch('house.history_room_index.MAX_RESULT_BYTES', 10):
            with self.assertRaises(ValueError):
                workshop_tasks(self.value, 89, self.full['frames'][89], 90)

    def test_corrupt_rows_and_ordinals_refuse(self):
        for change in [lambda v: v['sequences'].reverse(),
                       lambda v: v['tasks'][next(iter(v['tasks']))]['states'][0].__setitem__(0, -1),
                       lambda v: v['tasks'][next(iter(v['tasks']))]['presence'][0].__setitem__(1, 1000),
                       lambda v: v.__setitem__('version', True)]:
            bad = copy.deepcopy(self.value)
            change(bad)
            with self.assertRaises(ValueError):
                validate(bad, 'j', 's', 'h')
        with self.assertRaises(ValueError):
            workshop_tasks(self.value, 0, {'seq': 999}, 0)
        for end in (-1, True, 90):
            with self.assertRaises(ValueError):
                task_title_at(self.value, 't', end, {})

    def test_queries_do_not_mutate_companion_and_bundle_never_replaces(self):
        original = packed(self.value)
        result = workshop_tasks(self.value, 89, self.full['frames'][89], 90)
        result[0]['events'].append({'forged': True})
        result[0]['title'] = 'changed'
        self.assertEqual(packed(self.value), original)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)/'bundle'
            listing = write_bundle(self.value, target)
            self.assertEqual(json.loads((target/'rooms.json').read_bytes()), listing)
            with self.assertRaises(FileExistsError):
                write_bundle(self.value, target)

    def test_sparse_unchanged_frames_and_gap_labels(self):
        full = fixture(0)
        task = {'id': 't', 'title': 'Repeated', 'status': 'open'}
        full['frames'] = [{'seq': i*3+1, 'tasks': [task], 'event': {}} for i in range(50_000)]
        value = build(full)
        self.assertEqual(value['tasks']['t'], {'states': [[0, task]], 'presence': [[0, 49_999]], 'events': []})
        self.assertEqual(task_title_at(value, 't', 49_999, {}), 'Repeated')
        self.assertLess(len(packed(value)), 400_000)

    def test_unrelated_frame_bodies_do_not_consume_workshop_budget(self):
        moment = copy.deepcopy(self.full['frames'][-1])
        moment['unrelated_room_body'] = 'x'*4_000_001
        self.assertEqual(workshop_tasks(self.value, 89, moment, 90),
                         workshop_tasks(self.value, 89, self.full['frames'][-1], 90))


@unittest.skipUnless(shutil.which('node'), 'Node runs the actual shipped reducers')
class NumericTaskOrderTests(unittest.TestCase):
    compare = ReducerEqualityTests.compare
    def test_numeric_ids_survive_javascript_object_key_reordering(self):
        full = fixture(0)
        tasks = [{'id': key, 'title': key, 'status': 'open'} for key in ['10', '2', '1']]
        full['frames'] = [{'seq': 1, 'tasks': tasks, 'event': {'op': 'task'}}]
        value, result = self.compare(full, [{'end': 0, 'at': 0}])
        self.assertEqual(value['task_order'], ['10', '2', '1'])
        # JSON objects may reorder integer-like keys in a future JS reader.
        value['tasks'] = dict(reversed(list(value['tasks'].items())))
        self.assertEqual(workshop_tasks(value, 0, full['frames'][0], 0), result[0]['tasks'])
