"""Dormant companion producer: exact outputs without full historical frames."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from house import history_room_index as rooms, history_summary_index as summaries
from house.history_companion_publish import PublicViews, prepare, reference
from house.public_history import encode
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
            prepare(rooms.packed(value), {}, portion_listing=listing, extra_transfer_bytes=4_000_000)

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
