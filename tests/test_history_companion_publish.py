"""Dormant companion producer: exact outputs without full historical frames."""
import copy
import hashlib
import json
import os
import random
import time
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from house import history_room_index as rooms, history_summary_index as summaries
from house.history_companion_publish import PublicViews, prefix_fingerprints, prepare, reference, IncrementalProducer
from house import history_changes as changes
from house.history_portions import MAX_VISIT
from house.public_history import Encoder, encode
from tests.test_history_room_index import fixture as room_fixture
from tests.test_history_summary_index import fixture as summary_fixture


def fixture(count=40):
    full = room_fixture(count)
    full['version'] = 1
    growth = summary_fixture(count)
    for i, (task, change) in enumerate(zip(full['frames'], growth['frames'])):
        task.update(seq=i+1, rooms=change['rooms'], shelf=change['shelf'])
    return full


def wire(full):
    return rooms.packed(encode(full, chunked=True))


def expected(full):
    files = {}
    for name, module in [('rooms.json', rooms), ('summary.json', summaries)]:
        listing, body = module.seal(module.build(full))
        files[name] = rooms.packed(listing)
        files[listing['path']] = body
    return files


class CompanionPublisherTests(unittest.TestCase):
    def test_selective_adapter_is_byte_exact_and_deterministic(self):
        full = fixture()
        body = wire(full)
        files, stats = prepare(body, {})
        self.assertEqual(files, expected(full))
        self.assertEqual(files, prepare(body, {})[0])
        self.assertEqual(stats['frames'], 40)
        self.assertEqual(stats['passes'], 2)
        self.assertGreater(stats['reused_fields'], 0)
        self.assertLess(stats['max_frame_slots'], 2000)

    def test_unused_room_history_and_run_bodies_are_not_materialized(self):
        full = fixture(5)
        for moment in full['frames']:
            moment['runs'] = [{'unused': 'x'*100_000}]
            moment['rooms'][0]['history'] = [{'unused': 'y'*100_000}]
        files, stats = prepare(wire(full), {})
        self.assertEqual(files, expected(full))
        self.assertLess(stats['max_frame_bytes'], 10_000)
        self.assertLess(stats['max_view_nodes'], 100)

    def test_partial_prefix_wrong_container_and_reference_refuse(self):
        full = fixture(5)
        for change in (lambda p: p['frames'][2].__setitem__('seq', 99),
                       lambda p: p['frames'][0].__setitem__('tasks', {'unexpected': 'container'}),
                       lambda p: p.__setitem__('house_id', None)):
            value = copy.deepcopy(full)
            change(value)
            with self.assertRaises(ValueError):
                prepare(wire(value), {})
        malformed = json.loads(wire(full))
        malformed['root'] = {'ref': len(malformed['nodes'])+1}
        with self.assertRaises(ValueError):
            prepare(rooms.packed(malformed), {})
        for value in ({'ref': True}, {'ref': -1}, {'ref': 0, 'other': 1}):
            with self.assertRaises(ValueError):
                reference(value, 1)

    def test_source_view_and_combined_byte_ceilings_refuse(self):
        body = wire(fixture())
        for name in ('MAX_PART_BYTES', 'MAX_SOURCE_BYTES', 'MAX_SOURCE_NODES', 'MAX_SOURCE_SLOTS',
                     'MAX_FRAME_SLOTS', 'MAX_FRAME_BYTES', 'MAX_VIEW_NODES', 'MAX_STEPS', 'MAX_BUNDLE_BYTES'):
            with self.subTest(name=name), patch('house.history_companion_publish.'+name, 1):
                with self.assertRaises(ValueError):
                    prepare(body, {})
        with self.assertRaises(ValueError):
            prepare(body, {}, extra_transfer_bytes=-1)

    def test_expanding_empty_concat_has_a_work_bound(self):
        # A tiny list DAG can describe exponentially many empty list visits.
        value = json.loads(wire(fixture(1)))
        nodes = value['nodes']
        empty = len(nodes)
        nodes.append([])
        for _ in range(24):
            nodes.append([[empty, empty]])
            empty += 1
        root = copy.deepcopy(nodes[value['root']['ref']])
        root['frames'] = {'ref': empty}
        nodes.append(root)
        value['root'] = {'ref': len(nodes)-1}
        with patch('house.history_companion_publish.MAX_STEPS', 1000), self.assertRaises(ValueError):
            PublicViews(rooms.packed(value), {})

    def test_frame_traversal_charges_empty_expansions_between_valid_frames(self):
        encoder = Encoder(chunked=True)
        empty = encoder.sequence([])
        for _ in range(6):
            empty = encoder.concat([empty, empty])
        segments = []
        for seq in range(1, 4):
            segments.extend([empty, encoder.sequence([encoder.intern({'seq': seq})])])
        root = encoder.intern({**{key: fixture(3)[key] for key in summaries.IDENTITY},
                               'version': 1, 'frames': encoder.concat(segments)})
        body = rooms.packed({'version': 4, 'parts': [], 'root': root, 'nodes': encoder.nodes})
        self.assertEqual(PublicViews(body, {}, segmented=True).frame_count, 3)
        with patch('house.history_companion_publish.MAX_STEPS', 150):
            with self.assertRaisesRegex(ValueError, 'traversal step ceiling'):
                PublicViews(body, {}, segmented=True)

    def test_optional_portion_budget_binds_identity_and_all_companions(self):
        from house.history_portions import Archive
        full = fixture()
        value = encode(full, chunked=True)
        files = {}
        listing = Archive(value).export(files.__setitem__)
        prepared, stats = prepare(rooms.packed(value), {}, portion_listing=listing, extra_transfer_bytes=100)
        self.assertGreater(stats['max_cold_visit_bytes'], sum(map(len, prepared.values())))
        wrong = copy.deepcopy(listing)
        wrong['identity']['journal_head'] = 'wrong'
        with self.assertRaises(ValueError):
            prepare(rooms.packed(value), {}, portion_listing=wrong)
        with self.assertRaises(ValueError):
            prepare(rooms.packed(value), {}, portion_listing=listing, extra_transfer_bytes=MAX_VISIT)

    def test_reserved_portions_keep_a_large_cold_visit_under_the_ceiling(self):
        # A history whose companion bundle is large beside heavy portions
        # exceeds the cold-visit ceiling unless portions reserve the bundle.
        # Portions split finer and the complete visit fits MAX_VISIT.
        from house.history_portions import Archive, json_bytes

        rng = random.Random(20261203)
        full = fixture(320)
        for i, frame in enumerate(full['frames']):
            frame['note'] = {'pad': rng.randbytes(8_000).hex(), 'id': i}
            frame['tasks'] = [{'id': f't{j}', 'title': rng.randbytes(9).hex()} for j in range(195)]
        value = json.loads(wire(full))
        body = wire(full)
        bundle, _ = prepare(body, {})
        total = sum(len(item) for item in bundle.values())

        loose = Archive(value)
        loose_files = {}
        loose_listing = loose.export(loose_files.__setitem__)
        loose_sizes = [entry['bytes'] for entry in loose_listing['portions']]
        cold = total + len(json_bytes(loose_listing)) + loose_listing['metadata']['bytes'] + max(loose_sizes)
        ceiling = cold - 1
        with patch('house.history_portions.MAX_VISIT', ceiling), \
                patch('house.history_companion_publish.MAX_VISIT', ceiling):
            with self.assertRaisesRegex(ValueError, 'Complete cold visit byte ceiling'):
                prepare(body, {}, portion_listing=loose_listing)

            reserved = Archive(value)
            reserved_files = {}
            reserved_listing = reserved.export(reserved_files.__setitem__, overhead=total)
            _, stats = prepare(body, {}, portion_listing=reserved_listing)
        self.assertLessEqual(stats['max_cold_visit_bytes'], ceiling)
        self.assertLess(max(e['bytes'] for e in reserved_listing['portions']), max(loose_sizes))

        with self.assertRaises(ValueError):
            Archive(value).export(lambda path, data: None, overhead=-1)
        with self.assertRaises(ValueError):
            Archive(value).export(lambda path, data: None, overhead=MAX_VISIT)

    def test_sealed_parts_integrity_path_and_cumulative_bounds(self):
        full = fixture()
        value = json.loads(wire(full))
        split = len(value['nodes'])//2
        part = rooms.packed(value['nodes'][:split])
        digest = hashlib.sha256(part).hexdigest()
        path = 'history/part-0000-'+digest[:16]+'.json'
        value['parts'] = [{'path': path, 'sha256': digest, 'nodes': split}]
        value['nodes'] = value['nodes'][split:]
        body = rooms.packed(value)
        self.assertEqual(prepare(body, {path: part})[0], expected(full))
        with self.assertRaises(ValueError):
            prepare(body, {path: part+b'x'})
        wrong = copy.deepcopy(value)
        wrong['parts'][0]['path'] = '../outside.json'
        with self.assertRaises(ValueError):
            prepare(rooms.packed(wrong), {'../outside.json': part})
        with patch('house.history_companion_publish.MAX_SOURCE_BYTES', len(body)+len(part)-1), self.assertRaises(ValueError):
            prepare(body, {path: part})

    def test_segmented_source_fences_individual_parts_and_reuses_sealed_validation(self):
        module = 'house.history_companion_publish.'
        full = fixture()
        value = json.loads(wire(full))
        nodes = value['nodes']
        split = len(nodes)//3
        bodies = {}
        for start in (0, split):
            chunk = json.dumps(nodes[start:start+split], separators=(',', ':')).encode()
            digest = hashlib.sha256(chunk).hexdigest()
            path = f'history/part-{len(bodies):04d}-{digest[:16]}.json'
            bodies[path] = chunk
            value['parts'].append({'path': path, 'sha256': digest, 'nodes': split})
        value['nodes'] = nodes[2*split:]
        body = rooms.packed(value)
        with tempfile.TemporaryDirectory() as folder:
            cache = Path(folder)
            original = PublicViews(body, bodies)
            fingerprint = prefix_fingerprints(original, 20)
            ceiling = max(len(body), *map(len, bodies.values()))
            with patch(module+'MAX_SOURCE_BYTES', ceiling), patch(module+'MAX_PART_BYTES', ceiling), \
                    patch.object(rooms, 'MAX_FRAMES', 1):
                with self.assertRaisesRegex(ValueError, 'total byte'):
                    PublicViews(body, bodies)
                cold = PublicViews(body, bodies, source_cache=cache)
                warm = PublicViews(body, None, nodes, source_cache=cache)
                self.assertEqual(warm.stats['reused_source_parts'], 2)
                self.assertEqual(cold.stats['reused_source_parts'], 0)
                self.assertEqual(warm.frame_count, len(full['frames']))
                self.assertEqual(prefix_fingerprints(warm, 20), fingerprint)
                self.assertEqual(prefix_fingerprints(cold, 20), fingerprint)
                corrupted = copy.deepcopy(nodes)
                corrupted[0] = ['a different sealed node']
                with self.assertRaisesRegex(ValueError, 'differ from public seal'):
                    PublicViews(body, None, corrupted, source_cache=cache)
                (cache / value['parts'][0]['sha256']).write_bytes(b'corrupt receipt')
                repaired = PublicViews(body, bodies, source_cache=cache)
                self.assertEqual(repaired.stats['reused_source_parts'], 1)
                self.assertEqual(prefix_fingerprints(repaired, 20), fingerprint)
            for name in ('MAX_PART_BYTES', 'MAX_PART_NODES', 'MAX_PART_SLOTS'):
                with self.subTest(name=name), patch(module+name, 1), self.assertRaises(ValueError):
                    PublicViews(body, bodies, source_cache=cache)
            for name, bound in (
                ('MAX_RANGED_SOURCE_BYTES', original.stats['source_bytes']-1),
                ('MAX_RANGED_SOURCE_NODES', original.stats['source_nodes']-1),
                ('MAX_RANGED_SOURCE_SLOTS', original.stats['source_slots']-1),
            ):
                with self.subTest(name=name), patch(module+name, bound):
                    with self.assertRaisesRegex(ValueError, 'total|allocation ceiling'):
                        PublicViews(body, None, nodes, source_cache=cache)

            stale = set(cache.iterdir())
            unrelated = cache / 'notes'
            unrelated.write_text('keep')
            inline = wire(full)
            broken = json.loads(inline)
            broken['root'] = {'ref': len(broken['nodes'])}
            with self.assertRaises(ValueError):
                PublicViews(rooms.packed(broken), {}, source_cache=cache)
            self.assertTrue(stale <= set(cache.iterdir()))
            PublicViews(inline, {}, source_cache=cache)
            self.assertEqual(set(cache.iterdir()), {unrelated})

    def test_projection_cache_is_optional_and_evicts_without_changing_bytes(self):
        body = wire(fixture(150))
        wanted = prepare(body, {})[0]
        with patch('house.history_companion_publish.MAX_CACHE_SLOTS', 30), patch('house.history_companion_publish.MAX_CACHE_BYTES', 1000):
            got, stats = prepare(body, {})
        self.assertEqual(got, wanted)
        self.assertLessEqual(stats['max_cache_slots'], 30)
        self.assertLessEqual(stats['max_cache_bytes'], 1000)
        self.assertGreater(stats['cache_evictions'], 0)

    def test_incremental_field_metrics_equal_full_projected_context_counts(self):
        full = fixture(100)
        views = PublicViews(wire(full), {})
        frames = list(views.frames())
        self.assertEqual(views.stats['max_frame_bytes'], max(len(rooms.packed(f)) for f in frames))
        self.assertEqual(views.stats['max_frame_slots'], max(rooms.allocation_slots(f) for f in frames))

    def test_verified_public_node_cache_avoids_part_reads_and_rejects_changes(self):
        full = fixture()
        complete = json.loads(wire(full))
        split = len(complete['nodes'])//2
        part = json.dumps(complete['nodes'][:split], separators=(',', ':')).encode()
        digest = hashlib.sha256(part).hexdigest()
        value = {**complete, 'parts': [{'path': 'history/part-0000-'+digest[:16]+'.json',
                                       'sha256': digest, 'nodes': split}],
                 'nodes': complete['nodes'][split:]}
        def no_read(path):
            self.fail('verified public cache must avoid a second part load')
        got, _ = prepare(rooms.packed(value), no_read, public_nodes=complete['nodes'])
        self.assertEqual(got, expected(full))
        bad = copy.deepcopy(complete['nodes'])
        bad[0] = {'changed': 'not the public seal'}
        with self.assertRaises(ValueError):
            prepare(rooms.packed(value), no_read, public_nodes=bad)
        with self.assertRaises(ValueError):
            prepare(rooms.packed(value), no_read, public_nodes=complete['nodes'][:split-1])

    def test_expected_identity_and_malformed_scalar_containers_refuse(self):
        full = fixture(5)
        with self.assertRaises(ValueError):
            prepare(wire(full), {}, expected_identity={'house_id': 'wrong'})
        full['frames'][0]['tasks'] = 'not a task list'
        with self.assertRaises(ValueError):
            prepare(wire(full), {})
        with self.assertRaises(ValueError):
            prepare(b'[]', {})


class IncrementalCompanionTests(unittest.TestCase):
    def expected(self, full):
        files = expected(full)
        listing, body = changes.seal(changes.build(full))
        files['changes.json'] = changes.packed(listing)
        files[listing['path']] = body
        return files

    def test_append_boundaries_and_identity_only_changes_match_cold_bytes(self):
        # Includes removals/reappearances, task events, old room signatures,
        # project transitions, actor names and a previous-frame finish title.
        full = fixture(180)
        producer = IncrementalProducer()
        for end in (1, 2, 31, 32, 33, 64, 100, 180):
            current = {**full, 'frames': full['frames'][:end], 'journal_head': 'head-'+str(end)}
            files, stats = producer.prepare(wire(current), {})
            self.assertEqual(files, self.expected(current))
            self.assertEqual(stats['projected_frames'], end-stats['reused_frames'])
            if end != 1:
                self.assertGreater(stats['reused_frames'], 0)
        current = {**current, 'source_head': 'changed-source-only'}
        files, stats = producer.prepare(wire(current), {})
        self.assertEqual(files, self.expected(current))
        self.assertEqual(stats['projected_frames'], 0)
        self.assertEqual(stats['reused_frames'], 180)

    def test_changed_prefix_same_labels_truncation_and_other_house_rebuild(self):
        base = fixture(50)
        for edit in ('task', 'unprojected', 'truncated', 'house'):
            producer = IncrementalProducer()
            producer.prepare(wire(base), {})
            current = copy.deepcopy(base)
            if edit == 'task':
                next(frame for frame in current['frames'] if frame['tasks'])['tasks'][0]['plain'] = 'Different old wording'
            elif edit == 'unprojected':
                current['frames'][1]['runs'] = [{'unused': 'also binds exact public content'}]
            elif edit == 'truncated':
                current['frames'] = current['frames'][:40]
            else:
                current['house_id'] = 'another-house'
            files, stats = producer.prepare(wire(current), {})
            self.assertEqual(files, self.expected(current))
            self.assertEqual(stats['reused_frames'], 0)
            self.assertEqual(stats['reuse'], 'changed-or-truncated-prefix')

    def test_corruption_refusal_and_state_bounds_leave_last_good_cache(self):
        from house.history_portions import Archive
        full = fixture(40)
        producer = IncrementalProducer()
        good, _ = producer.prepare(wire(full), {})
        saved = (producer._body, producer._digest)
        producer._body += b'corrupt'
        files, stats = producer.prepare(wire(full), {})
        self.assertEqual(files, good)
        self.assertEqual(stats['reused_frames'], 0)
        self.assertEqual(stats['reuse'], 'corrupt-or-oversized')
        for ceiling in ('MAX_REUSE_BYTES', 'MAX_REUSE_SLOTS'):
            before = (producer._body, producer._digest)
            with patch('house.history_companion_publish.'+ceiling, 1), self.assertRaises(ValueError):
                producer.prepare(wire(full), {})
            self.assertEqual((producer._body, producer._digest), before)
        self.assertEqual((producer._body, producer._digest), saved)
        listing = Archive(encode(full, chunked=True)).export(lambda *args: None)
        with self.assertRaises(ValueError):
            producer.prepare(wire(full), {}, portion_listing=listing, extra_transfer_bytes=MAX_VISIT)
        self.assertEqual((producer._body, producer._digest), saved)
        self.assertEqual(producer.prepare(wire(full), {})[1]['projected_frames'], 0)

    def test_actual_sealed_parts_and_cached_public_nodes_bind_reuse(self):
        full = fixture(60)
        value = json.loads(wire(full))
        split = len(value['nodes'])//2
        part = json.dumps(value['nodes'][:split], separators=(',', ':')).encode()
        digest = hashlib.sha256(part).hexdigest()
        path = 'history/part-0000-'+digest[:16]+'.json'
        sealed = {**value, 'parts': [{'path': path, 'sha256': digest, 'nodes': split}],
                  'nodes': value['nodes'][split:]}
        producer = IncrementalProducer()
        files, _ = producer.prepare(rooms.packed(sealed), {path: part})
        self.assertEqual(files, self.expected(full))
        got, stats = producer.prepare(rooms.packed(sealed), {}, public_nodes=value['nodes'])
        self.assertEqual(got, files)
        self.assertEqual(stats['reused_frames'], 60)
        before = producer._body
        with self.assertRaises(ValueError):
            producer.prepare(rooms.packed(sealed), {path: part+b'corrupt'})
        self.assertEqual(producer._body, before)

    def test_combined_visit_cost_includes_changes_and_preserves_limits(self):
        from house.history_portions import Archive
        full = fixture(40)
        value = encode(full, chunked=True)
        listing = Archive(value).export(lambda *args: None)
        producer = IncrementalProducer()
        files, stats = producer.prepare(rooms.packed(value), {}, portion_listing=listing, extra_transfer_bytes=50)
        portions = listing['portions']
        expected_cost = sum(map(len, files.values()))+len(rooms.packed(listing))+listing['metadata']['bytes']+max(p['bytes'] for p in portions)+50
        self.assertEqual(stats['max_cold_visit_bytes'], expected_cost)
        with patch('house.history_companion_publish.MAX_VISIT', expected_cost-1), self.assertRaises(ValueError):
            producer.prepare(rooms.packed(value), {}, portion_listing=listing, extra_transfer_bytes=50)


    def test_boundary_finish_disappearance_and_reappearance_match_prior_context(self):
        full = fixture(12)
        # A finish takes its displayed name from the preceding moment; room
        # catch-up also remembers a room last observed before an absent boundary.
        task = {'id': 'edge', 'title': 'Internal', 'plain': 'Previous wording', 'status': 'claimed'}
        room = {'id': 'edge-room', 'name': 'Earlier name', 'status': 'open', 'opened_at': 1}
        full['frames'][4]['tasks'] = [task]
        full['frames'][4]['rooms'] = [room]
        full['frames'][5]['tasks'] = []
        full['frames'][5]['rooms'] = []
        full['frames'][5]['event'] = {'op': 'finish', 'title': 'edge', 'actor': 'someone'}
        full['frames'][6]['tasks'] = [{**task, 'plain': 'Returned wording', 'status': 'done'}]
        full['frames'][6]['rooms'] = [{**room, 'name': 'Returned name'}]
        producer = IncrementalProducer()
        for end in (5, 6, 7, 12):
            current = {**full, 'frames': full['frames'][:end]}
            got, _ = producer.prepare(wire(current), {})
            self.assertEqual(got, self.expected(current))

    def test_refused_append_does_not_damage_prior_context(self):
        full = fixture(45)
        producer = IncrementalProducer()
        before = {**full, 'frames': full['frames'][:40]}
        producer.prepare(wire(before), {})
        saved = (producer._body, producer._digest)
        invalid = copy.deepcopy(full)
        invalid['frames'][43]['tasks'] = {'wrong': 'container'}
        with self.assertRaises(ValueError):
            producer.prepare(wire(invalid), {})
        self.assertEqual((producer._body, producer._digest), saved)
        got, stats = producer.prepare(wire(full), {})
        self.assertEqual(got, self.expected(full))
        self.assertEqual(stats['reused_frames'], 40)
        self.assertEqual(stats['projected_frames'], 5)


    def test_scalar_room_identifiers_survive_cache_round_trip(self):
        full = fixture(12)
        for frame in full['frames']:
            for index, room in enumerate(frame['rooms']):
                room['id'] = index+10
        producer = IncrementalProducer()
        producer.prepare(wire({**full, 'frames': full['frames'][:6]}), {})
        files, stats = producer.prepare(wire(full), {})
        self.assertEqual(files, self.expected(full))
        self.assertEqual(stats['reused_frames'], 6)


    def test_checkpoint_cross_process_copy_and_invalid_cache_refusals(self):
        full = fixture(45)
        producer = IncrementalProducer()
        producer.prepare(wire({**full, 'frames': full['frames'][:40]}), {})
        checkpoint = producer.checkpoint()
        restored = IncrementalProducer(checkpoint)
        got, stats = restored.prepare(wire(full), {})
        self.assertEqual(got, self.expected(full))
        self.assertEqual(stats['reused_frames'], 40)
        for bad in (checkpoint[:-1], checkpoint+b'x', b'x'+checkpoint[1:], b''):
            with self.assertRaises(ValueError):
                IncrementalProducer(bad)
        # Even a checksum-valid malformed cache has no arbitrary class fields,
        # unsafe deserialization, oversized counters or mismatched index labels.
        for mutate in (lambda value: value['builders'][0].__setitem__('unknown', 1),
                       lambda value: value['builders'][1].__setitem__('budget', -1),
                       lambda value: value['builders'][2]['result'].__setitem__('journal_head', 'wrong'),
                       lambda value: value['builders'][2].__setitem__('seen_rooms', [[[], [1, 2]]])):
            value = json.loads(checkpoint[65:])
            mutate(value)
            body = rooms.packed(value)
            with self.assertRaises(ValueError):
                IncrementalProducer(hashlib.sha256(body).hexdigest().encode()+b'\n'+body)


    @unittest.skipUnless(os.environ.get('HOUSE_HISTORY_INCREMENTAL_BEFORE') and os.environ.get('HOUSE_HISTORY_INCREMENTAL_AFTER'),
                         'Set two retained public directories for real-prefix acceptance')
    def test_retained_61303_to_61324_append_checkpoint_and_source_only(self):
        from house.public_history import join_parts
        from house.history_portions import Archive
        producer = IncrementalProducer()
        report = []
        for variable, count in (('HOUSE_HISTORY_INCREMENTAL_BEFORE', 61303), ('HOUSE_HISTORY_INCREMENTAL_AFTER', 61324)):
            root = Path(os.environ[variable])
            body = (root/'history.json').read_bytes()
            def load(path):
                return (root/path).read_bytes()
            started = time.monotonic()
            files, stats = producer.prepare(body, load)
            elapsed = time.monotonic()-started
            started = time.monotonic()
            oracle, _ = prepare(body, load)
            views = PublicViews(body, load)
            meta, packed = changes.seal(changes.build({**views.identity, 'frames': views.frames()}))
            oracle['changes.json'] = changes.packed(meta)
            oracle[meta['path']] = packed
            cold_seconds = time.monotonic()-started
            self.assertEqual(files, oracle)
            self.assertEqual(stats['frames'], count)
            self.assertEqual(stats['projected_frames'], count if count == 61303 else 21)
            report.append({'frames': count, 'seconds': round(elapsed, 3),
                           'cold_seconds': round(cold_seconds, 3), 'exact': True,
                           'reused_frames': stats['reused_frames'], 'state_bytes': stats['state_bytes'],
                           'public_sha256': hashlib.sha256(body).hexdigest()})
            # Each next call uses the serialized JSON copy a fresh process can
            # import, not a surviving reducer object with hidden mutable state.
            producer = IncrementalProducer(producer.checkpoint())
        wire_value = json.loads(body)
        joined = join_parts(wire_value, load)
        offset = sum(part['nodes'] for part in wire_value['parts'])
        root_ref = wire_value['root']['ref']
        rebound_root = {**joined['nodes'][root_ref], 'source_head': 'f'*40}
        wire_value['nodes'][root_ref-offset] = rebound_root
        joined['nodes'][root_ref] = rebound_root
        rebound = json.dumps(wire_value, separators=(',', ':')).encode()
        started = time.monotonic()
        got, stats = producer.prepare(rebound, load, public_nodes=joined['nodes'])
        elapsed = time.monotonic()-started
        import gzip
        expected_files = {}
        for name, module in (('rooms', rooms), ('summary', summaries), ('changes', changes)):
            meta = json.loads(files[name+'.json'])
            value = json.loads(gzip.decompress(files[meta['path']]))
            value['source_head'] = 'f'*40
            meta, packed = module.seal(value)
            expected_files[name+'.json'] = module.packed(meta)
            expected_files[meta['path']] = packed
        self.assertEqual(got, expected_files)
        self.assertEqual(stats['projected_frames'], 0)
        portions = Archive({**joined, 'version': 4, 'parts': []}).export(lambda *args: None)
        final, budget = producer.prepare(rebound, load, public_nodes=joined['nodes'], portion_listing=portions)
        self.assertEqual(final, got)
        self.assertLessEqual(budget['max_cold_visit_bytes'], MAX_VISIT)
        report.append({'phase': 'source-only', 'seconds': round(elapsed, 3), 'exact': True,
                       'projected_frames': 0, 'max_cold_visit_bytes': budget['max_cold_visit_bytes']})
        print(json.dumps({'incremental_acceptance': report}, sort_keys=True))


    def test_reducer_source_revision_change_invalidates_checkpoint(self):
        full = fixture(8)
        producer = IncrementalProducer()
        producer.prepare(wire(full), {})
        checkpoint = producer.checkpoint()
        with patch('house.history_companion_publish.producer_revision', return_value='new-reducer-revision'):
            with self.assertRaises(ValueError):
                IncrementalProducer(checkpoint)


    def test_source_revision_and_checkpoint_work_from_a_zip_import(self):
        import subprocess
        import sys
        import zipfile
        from house.history_companion_publish import producer_revision
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary)/'producer.zip'
            with zipfile.ZipFile(package, 'w') as archive:
                for name in ('__init__.py', 'history_companion_publish.py', 'history_room_index.py',
                             'history_summary_index.py', 'history_changes.py', 'history_portions.py', 'public_history.py'):
                    archive.write(root/'house'/name, 'house/'+name)
            code = ("import sys;sys.path.insert(0,sys.argv[1]);"
                    "from house.history_companion_publish import producer_revision;print(producer_revision())")
            result = subprocess.run([sys.executable, '-I', '-c', code, str(package)],
                                    cwd=temporary, capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.strip(), producer_revision())
