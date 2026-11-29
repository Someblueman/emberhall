"""Dormant Archive publication against the exact inspected producer contract."""
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

import house
from house import publish as publisher
from house.public_history import join_parts
from tests import test_publish_history_companions as companion_tests


class ArchivePublicationTests(companion_tests.CompanionPublicationTests):
    @classmethod
    def setUpClass(cls):
        source = os.environ.get('HOUSE_HISTORY_ARCHIVE_SOURCE')
        if source:
            path = Path(source)
            if hashlib.sha256(path.read_bytes()).hexdigest() != 'f279caa7da37805debdb2db0c99462e23543bd752b57a436ec92d3057d3ecea9':
                raise ValueError('Inspected Archive source hash differs')
            spec = importlib.util.spec_from_file_location('house.history_archive_index', path)
            cls.api = importlib.util.module_from_spec(spec)
            previous = sys.modules.get('house.history_archive_index')
            sys.modules['house.history_archive_index'] = cls.api
            def restore():
                if previous is None: sys.modules.pop('house.history_archive_index', None)
                else: sys.modules['house.history_archive_index'] = previous
            cls.addClassCleanup(restore)
            spec.loader.exec_module(cls.api)
        else:
            try:
                cls.api = importlib.import_module('house.history_archive_index')
            except ModuleNotFoundError:
                raise unittest.SkipTest('Integrate Archive producer or select its inspected finish artifact')

    def setUp(self):
        super().setUp()
        attribute = patch.object(house, 'history_archive_index', self.api, create=True)
        attribute.start(); self.addCleanup(attribute.stop)
        self.record.append('learn', 'alice', {'lesson': 'repair', 'key': 'output',
                           'claim': 'Flush output', 'evidence': 'A witnessed repair'})

    def archive_requesting(self):
        real = publisher.committed_blob
        def read(record, head, path, **kwargs):
            return (b'fetch("history-portions.json");fetch("archive.json")'
                    if path == 'site/house.js' else real(record, head, path, **kwargs))
        return patch.object(publisher, 'committed_blob', side_effect=read)

    def archive_listing(self):
        return json.loads(self.shown('archive.json'))

    def verify_archive(self, listing):
        # Cached old directories have their own complete identity.
        expected = {key: listing[key] for key in self.api.IDENTITY}
        self.api.validate_listing(listing, expected)
        for entry in listing['lessons']:
            self.api.open_trail({**listing, 'lessons': [entry]}, entry[0],
                                self.shown(f'history/archive-{entry[1]}.json.gz'), expected)

    def test_archive_stays_dormant_for_portion_only_client(self):
        with self.requesting(), patch.object(self.api, 'prepare', side_effect=AssertionError('dormant')):
            result = publisher.publish(self.record)
        self.assertFalse(self.record.git('ls-tree', result['commit'], '--', 'archive.json'))

    def test_archive_same_head_migration_exact_seals_and_complete_visit_cost(self):
        with self.requesting():
            before = publisher.publish(self.record)['commit']
        from house import history_companion_publish as companions
        real = companions.prepare
        calls = []
        def prepare(*args, **kwargs):
            calls.append(kwargs['extra_transfer_bytes'])
            return real(*args, **kwargs)
        with self.archive_requesting(), patch.object(companions, 'prepare', side_effect=prepare):
            result = publisher.publish(self.record)
            self.assertTrue(result['changed'])
            listing = self.archive_listing()
            self.assertTrue(listing['lessons'])
            self.verify_archive(listing)
            head = json.loads(self.shown('head.json'))
            self.assertEqual(head['history_archive_version'], 1)
            self.assertEqual(head['seq'], listing['total_frames'])
            expected = self.api.prepare(self.shown('history.json'), lambda path: self.shown(path))[0]
            for path, body in expected.items():
                self.assertEqual(self.shown(path), body)
            change = self.bundle()['changes']
            self.assertEqual(calls[0], len(self.shown('changes.json')) + change['compressed_bytes'] +
                             len(self.shown('archive.json')) + max(entry[2] for entry in listing['lessons']))
            with patch.object(self.api, 'prepare', side_effect=AssertionError('unchanged')):
                self.assertFalse(publisher.publish(self.record)['changed'])
        old = json.loads(self.shown('head.json', before))
        self.assertEqual(old['journal_head'], head['journal_head'])
        self.assertEqual(old['source_head'], head['source_head'])

    def test_archive_failure_wrong_identity_and_wrong_count_keep_previous_ref(self):
        with self.archive_requesting():
            previous = publisher.publish(self.record)['commit']
        real = self.api.prepare
        for field, value in [('house_id', 'different house'), ('last_sequence', 9999)]:
            def malformed(*args, **kwargs):
                files, stats = real(*args, **kwargs)
                listing = json.loads(files['archive.json']); listing[field] = value
                return {**files, 'archive.json': self.api.packed(listing)}, stats
            self.record.append('say', 'alice', {'text': 'New public moment'})
            with self.archive_requesting(), patch.object(self.api, 'prepare', side_effect=malformed):
                with self.assertRaises(ValueError): publisher.publish(self.record)
            self.assertEqual(self.record.ref('refs/heads/' + publisher.BRANCH), previous)
        with self.archive_requesting(), patch.object(self.api, 'prepare', side_effect=ValueError('refused')):
            with self.assertRaisesRegex(ValueError, 'refused'): publisher.publish(self.record)
        self.assertEqual(self.record.ref('refs/heads/' + publisher.BRANCH), previous)
        self.verify_archive(self.archive_listing())

    def test_archive_retains_two_complete_directories_and_expires_older_one(self):
        listings = []
        with self.archive_requesting():
            for number in range(3):
                self.record.append('say', 'alice', {'text': f'New publication {number}'})
                publisher.publish(self.record)
                listings.append(self.archive_listing())
        self.verify_archive(listings[-1]); self.verify_archive(listings[-2])
        self.assertEqual(len(json.loads(self.shown(publisher.ARCHIVE_RETAINED_INDEX))), 2)
        path = f"history/archive-{listings[0]['lessons'][0][1]}.json.gz"
        self.assertFalse(self.record.git('ls-tree', publisher.BRANCH, '--', path))

    def test_corrupt_old_trail_omits_its_entire_directory(self):
        with self.archive_requesting():
            first = publisher.publish(self.record)['commit']
        old = self.archive_listing()
        target = f"history/archive-{old['lessons'][0][1]}.json.gz"
        self.record.append('say', 'alice', {'text': 'Another publication'})
        real = publisher.committed_blob
        def corrupt(record, head, path, **kwargs):
            if path == 'site/house.js': return b'fetch("history-portions.json");fetch("archive.json")'
            if head == first and path == target: return b'bad seal'
            return real(record, head, path, **kwargs)
        with patch.object(publisher, 'committed_blob', side_effect=corrupt):
            publisher.publish(self.record)
        self.verify_archive(self.archive_listing())
        self.assertEqual(len(json.loads(self.shown(publisher.ARCHIVE_RETAINED_INDEX))), 1)
        self.assertFalse(self.record.git('ls-tree', publisher.BRANCH, '--', target))

    @unittest.skipUnless(os.environ.get('HOUSE_HISTORY_PUBLIC_PREFIX'), 'Set retained public prefix for large acceptance')
    def test_real_retained_archive_publication(self):
        root = Path(os.environ['HOUSE_HISTORY_PUBLIC_PREFIX'])
        body = (root / 'history.json').read_bytes(); wire = json.loads(body)
        parts = {entry['path']: (root / entry['path']).read_bytes() for entry in wire['parts']}
        nodes = join_parts(wire, parts.__getitem__)['nodes']
        from house.history_companion_publish import PublicViews
        view = PublicViews(body, parts, nodes)
        identity, count = view.identity, view.frame_count
        self.assertGreaterEqual(count, 50_000)
        snapshot = {'nodes': nodes, 'final': {'house_id': identity['house_id']}}
        summary = {'seq': count, 'history_version': 4, **identity}
        del view
        real = publisher.committed_blob
        def committed(record, head, path, **kwargs):
            if path == 'site/house.js': return b'fetch("history-portions.json");fetch("archive.json")'
            if path in ('site/index.html', 'site/house.css'): return b'captured fixture client'
            if path.startswith('site/') and kwargs.get('optional'): return None
            return real(record, head, path, **kwargs)
        from house import history_companion_publish as companions
        original = companions.prepare
        costs = []
        def prepare(*args, **kwargs):
            files, stats = original(*args, **kwargs); costs.append(stats['max_cold_visit_bytes'])
            return files, stats
        with patch.object(publisher, '_history_with_cache', return_value=(body, summary, parts, snapshot)), \
                patch.object(publisher, 'committed_blob', side_effect=committed), \
                patch.object(publisher, 'project_contents', return_value={}), \
                patch.object(publisher, 'current_snapshot_files', return_value={'current.json': b'{}'}), \
                patch.object(publisher, 'building_balance', return_value={}), \
                patch.object(companions, 'prepare', side_effect=prepare):
            started = time.monotonic(); publisher.publish(self.record)
            seconds = time.monotonic() - started
            listing = self.archive_listing()
            self.assertEqual({key: listing[key] for key in self.api.IDENTITY}, identity)
            self.assertEqual(listing['total_frames'], count)
            entries = listing['lessons']
            for entry in (entries[0], entries[len(entries)//2], entries[-1]):
                self.api.open_trail(listing, entry[0], self.shown(f'history/archive-{entry[1]}.json.gz'), identity)
            paths = self.record.git('ls-tree', '-r', '--name-only', publisher.BRANCH).decode().splitlines()
            self.assertEqual(sum(path.startswith('history/archive-') for path in paths), len(entries))
            self.assertLessEqual(costs[0], 4_000_000)
            print(json.dumps({'frames': count, 'lessons': len(entries), 'cold_visit_bytes': costs[0],
                              'publish_seconds': round(seconds, 3),
                              'archive_listing_sha256': hashlib.sha256(self.shown('archive.json')).hexdigest()}, sort_keys=True))


if __name__ == '__main__':
    unittest.main()
