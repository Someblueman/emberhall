"""Compare public summary indexes with the actual existing JavaScript reducers."""
import copy
import gzip
import hashlib
from pathlib import Path
import random
import shutil
import tempfile
import unittest
from unittest.mock import patch

from house.history_summary_index import (answers, build, javascript_oracle, lately_events,
                                        open_index, packed, recent_growth, seal, validate, write_bundle)

SOURCE = Path(__file__).resolve().parents[1]/'site/house.js'
IDENTITY = {'house_id': 'house', 'journal_head': 'journal', 'source_head': 'source'}


def fixture(count=650):
    rng = random.Random(708)
    frames = []
    projects = {}
    for i in range(count):
        project_id = str(i % 5)
        project = projects.setdefault(project_id, {'id': project_id, 'idea': 'idea-'+project_id,
                                                  'title': 'Project '+project_id, 'status': 'active'})
        if i % 4 == 0:
            project.update(status=rng.choice(['done', 'active', 'dropped']), title='Words '+str(i))
        # Include timestamp reversals: a time-sorted index alone would be wrong.
        at = i*100 if i % 9 else max(0, i-10)*100
        frames.append({'seq': i+1+(10 if i > 310 else 0), 'at': at,
                       'event': {'op': rng.choice(['say', 'say', 'life', 'claim', 'renew', 'finish']),
                                 'actor': rng.choice(['a', 'a', 'b', 'watch-keeper']), 'title': 'task'},
                       'rooms': [{'id': 'room', 'name': 'Room '+str(i), 'planned_at': 1,
                                  'status': rng.choice(['construction', 'open', 'closed'])}],
                       'shelf': {'projects': copy.deepcopy(list(projects.values()))}})
    return {**IDENTITY, 'frames': frames}


def catalog():
    return [{'id': 'idea-'+str(i), 'title': str(i), 'category': 'creation',
             'href': 'projects/work-'+str(i)+'/', 'summary': 'A real work'} for i in range(5)]


@unittest.skipUnless(shutil.which('node'), 'Node runs the actual shipped reducers')
class SummaryEqualityTests(unittest.TestCase):
    def compare(self, full, queries):
        index = build(full)
        self.assertEqual(answers(index, full['frames'], queries), javascript_oracle(full, queries, SOURCE))
        return index

    def test_windows_gaps_order_renames_and_completion_dates(self):
        full = fixture()
        ends = [0, 1, 255, 256, 309, 310, 311, 598, 599, 600, 649]
        queries = [{'end': i, 'at': full['frames'][i]['at']+offset, 'limit': limit, 'catalog': catalog()}
                   for i in ends for offset in (0, 43200, 43201) for limit in (0, 1, 8, 600)]
        self.compare(full, queries)

    def test_speech_collapse_quiet_events_and_exact_600_frame_limit(self):
        full = fixture(0)
        full['frames'] = [{'seq': i+1, 'at': i, 'event': {'op': 'life', 'actor': 'a'}} for i in range(605)]
        for i, actor, op in [(4, 'b', 'claim'), (5, 'b', 'say'), (6, 'b', 'say'),
                             (602, 'a', 'say'), (603, 'a', 'say'), (604, 'a', 'say')]:
            full['frames'][i]['event'] = {'op': op, 'actor': actor, 'title': str(i)}
        value = self.compare(full, [{'end': 604, 'at': 604, 'limit': limit} for limit in (0, 1, 2, 3, 600)])
        result = lately_events(value, 604, 3)
        self.assertEqual([r['times'] for r in result], [3, 2])
        self.assertEqual([r['index'] for r in result], [604, 6])

    def test_chapter_admission_receipts_urls_and_partial_scope(self):
        full = fixture(10)
        idea = 'every-promise-two-endings'
        receipt = {'stage': 0, 'sequence': 4, 'milestone': 'An opening chapter', 'evidence': 'A real record'}
        for i, frame in enumerate(full['frames']):
            frame['shelf']['projects'].append({'id': 'chapter', 'idea': idea, 'title': 'Two endings',
                'status': 'active' if i < 7 else 'done', 'milestones': [{'milestone': 'An opening chapter'}],
                'completed': [receipt] if i >= 3 else []})
        entries = catalog()+[{'id': idea, 'category': 'creation', 'href': 'projects/two-endings/'},
                            {'id': 'assay-room', 'category': 'house-tool', 'action': 'Open', 'href': 'chronicle/index.html'},
                            {'id': 'idea-1', 'category': 'creation', 'href': 'javascript:alert(1)'}]
        queries = [{'end': i, 'at': full['frames'][i]['at'], 'limit': 8, 'catalog': entries} for i in range(10)]
        partial = copy.deepcopy(full['frames'][-1])
        partial['rooms'].append({'id': 'assay'})
        partial['shelf']['projects'][-1]['completed'].append({**receipt, 'sequence': 999})
        queries.append({'end': 9, 'at': 900, 'limit': 8, 'catalog': entries, 'moment': partial})
        self.compare(full, queries)

    def test_empty_event_missing_time_and_receipt_boundary(self):
        full = {**IDENTITY, 'frames': [
            {'seq': 1, 'at': 0, 'event': {}, 'rooms': []},
            {'seq': 2, 'event': {}, 'rooms': [{'id': 'new', 'name': 'New', 'status': 'construction'}]},
            {'seq': 3, 'at': 43200, 'event': {'op': 'say', 'actor': 'a'}, 'rooms': []},
        ]}
        self.compare(full, [{'end': i, 'at': 43200, 'limit': 8} for i in range(3)])

    def test_missing_actor_is_distinct_from_explicit_null(self):
        full = {**IDENTITY, 'frames': [
            {'seq': 1, 'at': 1, 'event': {'op': 'say'}},
            {'seq': 2, 'at': 2, 'event': {'op': 'say', 'actor': None}},
            {'seq': 3, 'at': 3, 'event': {'op': 'say'}},
        ]}
        value = self.compare(full, [{'end': 2, 'at': 3, 'limit': 8}])
        self.assertEqual(len(lately_events(value, 2, 8)), 3)

    def test_chapter_refuses_blank_boolean_and_future_receipts(self):
        full = fixture(0)
        idea = 'what-a-blended-colour-can-say'
        valid = {'stage': 0, 'sequence': 1, 'evidence': 'Witness', 'milestone': 'First legend'}
        cases = [valid, {**valid, 'evidence': '\ufeff'}, {**valid, 'milestone': '  '},
                 {**valid, 'stage': False}, {**valid, 'sequence': 999}, {**valid, 'sequence': -1}]
        for i, receipt in enumerate(cases):
            full['frames'].append({'seq': i+1, 'at': i, 'shelf': {'projects': [
                {'id': 'p', 'idea': idea, 'title': 'Colour', 'status': 'done', 'completed': [receipt]}]}})
        entry = {'id': idea, 'category': 'creation', 'href': 'projects/colour/'}
        self.compare(full, [{'end': i, 'at': i, 'limit': 8, 'catalog': [entry]} for i in range(len(cases))])

    def test_first_sighting_gap_and_missing_event_cannot_invent_history(self):
        full = {**IDENTITY, 'frames': [
            {'seq': 1, 'at': 0, 'rooms': [{'id': 'legacy', 'name': 'Legacy'}],
             'shelf': {'projects': [{'id': 'p', 'idea': 'idea-0', 'title': 'One', 'status': 'done'}]}},
            {'seq': 9, 'at': 43200, 'shelf': {'projects': [{'id': 'p', 'idea': 'idea-0', 'title': 'One', 'status': 'active'}]}},
            {'seq': 12, 'at': 43201, 'shelf': {'projects': [{'id': 'p', 'idea': 'idea-0', 'title': 'One', 'status': 'done'}]}},
        ]}
        self.compare(full, [{'end': i, 'at': full['frames'][i]['at'], 'limit': 8, 'catalog': catalog()} for i in range(3)])


class SummaryBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.full = fixture(30)
        self.value = build(self.full)

    def test_identity_hash_bounded_inflate_and_round_trip(self):
        listing, body = seal(self.value)
        self.assertEqual((listing, body), seal(build(self.full)))
        self.assertEqual(open_index(listing, body, IDENTITY), self.value)
        for key in IDENTITY:
            with self.assertRaises(ValueError):
                open_index(listing, body, {**IDENTITY, key: 'wrong'})
        for extra in (b'x', gzip.compress(b'{}')):
            changed_body = body+extra
            digest = hashlib.sha256(changed_body).hexdigest()
            changed = {**listing, 'bytes': len(changed_body), 'sha256': digest,
                       'path': f'history/summary-{digest}.json.gz'}
            with self.assertRaises(ValueError):
                open_index(changed, changed_body, IDENTITY)
        with self.assertRaises(ValueError):
            open_index(listing, body[:-1], IDENTITY)

    def test_refusal_ceilings_and_invalid_ordinals(self):
        for name in ('MAX_INDEX_BYTES', 'MAX_ROWS', 'MAX_FRAMES'):
            with patch('house.history_summary_index.'+name, 1), self.assertRaises(ValueError):
                build(self.full)
        with patch('house.history_summary_index.MAX_COMPRESSED_BYTES', 1), self.assertRaises(ValueError):
            seal(self.value)
        with patch('house.history_summary_index.MAX_RESULT_BYTES', 1), self.assertRaises(ValueError):
            recent_growth(self.value, 29, 2900)
        for end in (-1, True, 30):
            with self.assertRaises(ValueError):
                lately_events(self.value, end, 8)
        for limit in (-1, 601, True):
            with self.assertRaises(ValueError):
                lately_events(self.value, 29, limit)
        bad = copy.deepcopy(self.value)
        bad['activity'][0][0] = 999
        with self.assertRaises(ValueError):
            validate(bad, IDENTITY)

    def test_answers_do_not_mutate_and_unchanged_frames_are_sparse(self):
        original = packed(self.value)
        result = lately_events(self.value, 29, 8)
        result[0]['times'] = 999
        self.assertEqual(packed(self.value), original)
        moment = {'seq': 1, 'at': 0, 'rooms': [], 'event': {'op': 'life'}}
        full = {**IDENTITY, 'frames': [{**moment, 'seq': i+1} for i in range(50_000)]}
        value = build(full)
        self.assertEqual([len(value[key]) for key in ('activity', 'growth', 'completions')], [0, 0, 0])
        self.assertLess(len(packed(value)), 400_000)

    def test_local_bundle_preserves_existing_directory_and_inflation_is_bounded(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)/'bundle'
            listing = write_bundle(self.value, target)
            self.assertEqual(open_index(listing, (target/listing['path']).read_bytes(), IDENTITY), self.value)
            with self.assertRaises(FileExistsError):
                write_bundle(self.value, target)
        body = gzip.compress(b'x'*1001)
        digest = hashlib.sha256(body).hexdigest()
        listing = {**IDENTITY, 'version': 1, 'path': f'history/summary-{digest}.json.gz',
                   'sha256': digest, 'bytes': len(body), 'decoded_bytes': 100}
        with patch('house.history_summary_index.MAX_INDEX_BYTES', 100), self.assertRaises(ValueError):
            open_index(listing, body, IDENTITY)
        with patch('house.history_room_index.MAX_SLOTS', 10), self.assertRaises(ValueError):
            build(self.full)
