"""Per-lesson sealed history compared with the actual Archive reducer."""
import copy
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from house import history_archive_index as api
from house.public_history import encode

ROOT = Path(__file__).resolve().parents[1]
IDENTITY = dict(house_id='house', journal_head='journal', source_head='source')


def fixture():
    a = dict(id=2, key='shared', claim='Keep each line.', author='Alder', status='observed', reviews=0)
    b = dict(id=3, key='shared', claim='Keep whole batches.', author='Bay', status='contested', reviews=1)
    return {**IDENTITY, 'frames': [
        {'seq': 1, 'archive': 0}, {'seq': 2, 'archive': [a]},
        {'seq': 3, 'archive': [a, b]}, {'seq': 4, 'archive': []},
        {'seq': 5, 'archive': [dict(a)]},
        {'seq': 6, 'archive': [dict(a, reviews=1), b]},
        {'seq': 7, 'archive': [dict(a, reviews=1, author='Renamed')]},
        {'seq': 8, 'archive': [dict(a, reviews=2, status='superseded'), b]}]}


def oracle(projection, cases):
    script = r'''
const fs=require('fs'),vm=require('vm');
const source=fs.readFileSync(process.argv[1],'utf8'),input=JSON.parse(fs.readFileSync(process.argv[2]));
const start=source.indexOf('function archiveLessonChanges('),end=source.indexOf('\nfunction renderArchiveReturn(',start);
if(start<0||end<0)throw Error('Archive oracle missing');
const ctx=vm.createContext({input});vm.runInContext(source.slice(start,end),ctx);
process.stdout.write(JSON.stringify(vm.runInContext('input.cases.map(c=>archiveLessonChanges(c.id,input.full.frames,c.moment))',ctx)));
'''
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/'input.json'
        path.write_text(json.dumps({'full': projection, 'cases': cases}))
        return json.loads(subprocess.check_output(['node', '-e', script, str(ROOT/'site/house.js'), str(path)], timeout=90))


class ArchiveIndexTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Actual Archive JavaScript reducer')
    def test_disappearance_rename_review_and_selected_replacement(self):
        full = fixture()
        cases = [{'id': lesson_id, 'moment': moment} for lesson_id in [2, 3, 99] for moment in full['frames']]
        partial = copy.deepcopy(full['frames'][5]);partial['archive'] = [dict(partial['archive'][0], claim='Selected wording')]
        cases += [{'id': 2, 'moment': partial}, {'id': 3, 'moment': partial},
                  {'id': 2, 'moment': {'seq': 6, 'archive': []}}]
        original = copy.deepcopy(full)
        index = api.build(full)
        got = [api.query(api.trail(index, case['id']), case['moment']) for case in cases]
        self.assertEqual(got, oracle(full, cases))
        self.assertEqual([row[0] for row in index['histories'][2]], [2, 6, 7, 8])
        got[-1].append({'changed': True})
        self.assertEqual(full, original)
        self.assertNotIn('changed', str(index))

    def test_seals_identity_corruption_trailing_members_and_listing(self):
        index = api.build(fixture());files = api.bundle(index);listing = json.loads(files['archive.json'])
        entry = listing['lessons'][0];path = f'history/archive-{entry[1]}.json.gz';body = files[path]
        opened = api.open_trail(listing, entry[0], body, IDENTITY)
        self.assertEqual(opened, api.trail(index, entry[0]))
        self.assertEqual(api.bundle(index), files)
        for changed in [body[:-1], body+b'x', bytes([body[0]^1])+body[1:]]:
            with self.assertRaises(ValueError):api.open_trail(listing, entry[0], changed, IDENTITY)
        with self.assertRaises(ValueError):api.open_trail(listing, entry[0], body, {**IDENTITY, 'source_head': 'wrong'})
        for suffix in [b'trailing', gzip.compress(b'', mtime=0)]:
            changed = copy.deepcopy(listing);extra = body+suffix
            changed['lessons'][0][1] = hashlib.sha256(extra).hexdigest();changed['lessons'][0][2] = len(extra)
            with self.assertRaises(ValueError):api.open_trail(changed, entry[0], extra, IDENTITY)
        for row in [[True, entry[1], entry[2], entry[3]], [entry[0], '../escape', entry[2], entry[3]],
                    [entry[0], entry[1], api.MAX_COMPRESSED+1, entry[3]]]:
            changed = copy.deepcopy(listing);changed['lessons'][0] = row
            with self.assertRaises(ValueError):api.validate_listing(changed, IDENTITY)
        with self.assertRaises(ValueError):api.open_trail(listing, 99, body, IDENTITY)

    def test_bounded_shapes_and_duplicate_identity_refuse(self):
        for mutate in [lambda x:x['frames'].append(x['frames'][-1]),
                       lambda x:x['frames'][1]['archive'].append(x['frames'][1]['archive'][0]),
                       lambda x:x['frames'][1]['archive'][0].update(reviews=True),
                       lambda x:x['frames'][1]['archive'][0].update(claim='x'*16385)]:
            value = copy.deepcopy(fixture());mutate(value)
            with self.assertRaises(ValueError):api.build(value)
        with patch.object(api, 'MAX_ROWS', 1):
            with self.assertRaises(ValueError):api.build(fixture())
        with patch.object(api, 'MAX_BUNDLE', 1):
            with self.assertRaises(ValueError):api.bundle(api.build(fixture()))
        with patch.object(api, 'MAX_LISTING', 1):
            with self.assertRaises(ValueError):api.bundle(api.build(fixture()))
        trail = api.trail(api.build(fixture()), 2)
        changed = copy.deepcopy(trail);changed['rows'][1][0] = changed['rows'][0][0]
        with self.assertRaises(ValueError):api.validate_trail(changed, IDENTITY)
        with self.assertRaises(ValueError):api.query(trail, {'seq': 9, 'archive': []})

    def test_public_dag_adapter_ignores_unrelated_fields_and_matches_direct_bytes(self):
        full = {**fixture(), 'version': 1}
        for moment in full['frames']:
            moment['irrelevant'] = {'very_large': 'x'*100_000}
        wire = api.packed(encode(full, chunked=True))
        with patch('house.history_room_index.MAX_FRAMES', 1):
            files, stats = api.prepare(wire, {})
        self.assertEqual(files, api.bundle(api.build(full)))
        self.assertEqual(stats['frames'], 8)
        self.assertLess(stats['max_cache_bytes'], 100_000)
        malformed = copy.deepcopy(full);malformed['frames'][3]['seq'] = 2
        with self.assertRaises(ValueError):api.prepare(api.packed(encode(malformed, chunked=True)), {})
        with patch.object(api, 'build', wraps=api.build) as builder:
            api.prepare(wire, {})
            self.assertFalse(isinstance(builder.call_args.args[0]['frames'], list))

    def test_archive_checkpoint_reuses_only_verified_frame_revisions(self):
        full = {**fixture(), 'version': 1}
        # The first new frame carries a different lesson, so the checkpoint
        # must carry forward the last signature and emit only the real changes.
        before = {**full, 'journal_head': 'earlier', 'frames': full['frames'][:6]}
        body = api.packed(encode(full, chunked=True))
        prefix = api.packed(encode(before, chunked=True))
        with tempfile.TemporaryDirectory() as folder:
            checkpoint = Path(folder) / 'archive.cache'
            api.prepare(prefix, {}, checkpoint=checkpoint)
            warm, stats = api.prepare(body, {}, checkpoint=checkpoint)
            self.assertEqual(stats['projected_frames'], 2)
            self.assertEqual(warm, api.prepare(body, {})[0])
            changed = copy.deepcopy(full)
            changed['frames'][1]['archive'][0]['claim'] = 'Rewritten past'
            other = api.packed(encode(changed, chunked=True))
            rebuilt, stats = api.prepare(other, {}, checkpoint=checkpoint)
            self.assertEqual(stats['projected_frames'], 8)
            self.assertEqual(rebuilt, api.prepare(other, {})[0])
            checkpoint.write_bytes(b'incomplete')
            repaired, stats = api.prepare(body, {}, checkpoint=checkpoint)
            self.assertEqual(stats['projected_frames'], 8)
            self.assertEqual(repaired, warm)

    def test_reordered_lesson_fields_cannot_reuse_incompatible_trail_seals(self):
        full = {**fixture(), 'version': 1}
        before = {**full, 'frames': full['frames'][:4]}
        changed = copy.deepcopy(full)
        item = changed['frames'][1]['archive'][0]
        changed['frames'][1]['archive'][0] = dict(reversed(list(item.items())))
        original = encode(before, chunked=True)
        updated = encode(changed, chunked=True)
        initial = api.packed(original)
        body = api.packed(updated)
        with tempfile.TemporaryDirectory() as folder:
            checkpoint = Path(folder) / 'archive.cache'
            api.prepare(initial, {}, checkpoint=checkpoint)
            with self.assertRaisesRegex(ValueError, 'tail'):
                api.prepare(body, {}, public_nodes=original['nodes'], checkpoint=checkpoint)
            warm, stats = api.prepare(body, {}, checkpoint=checkpoint)
        from house.history_portion_publish import with_public_nodes
        with self.assertRaisesRegex(ValueError, 'tail'):
            with_public_nodes(json.loads(body), original['nodes'])
        self.assertEqual(stats['projected_frames'], len(changed['frames']))
        self.assertEqual(warm, api.prepare(body, {})[0])

    def test_safe_sequence_numbers_above_the_old_frame_limit(self):
        full = fixture()
        full['frames'] = [{**full['frames'][1], 'seq': 225_001}]
        full['frames'][0]['archive'][0]['id'] = 225_001
        index = api.build(full)
        files = api.bundle(index)
        listing = json.loads(files['archive.json'])
        entry = listing['lessons'][-1]
        trail = api.open_trail(listing, entry[0], files[f'history/archive-{entry[1]}.json.gz'], IDENTITY)
        self.assertEqual(trail['rows'][0][0], 225_001)
        self.assertEqual(trail['lesson_id'], 225_001)
        full['frames'][0]['seq'] = 2**53
        with self.assertRaisesRegex(ValueError, 'frame sequence'):
            api.build(full)

    def test_empty_trail_and_legacy_counts_are_honest(self):
        index = api.build({**IDENTITY, 'frames': [{'seq': 1, 'archive': 9}, {'seq': 2, 'archive': []}]})
        self.assertEqual(api.bundle(index).keys(), {'archive.json'})
        self.assertEqual(api.query(api.trail(index, 1), {'seq': 2, 'archive': []}), [])


if __name__ == '__main__':
    unittest.main()
