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
from house.history_portions import MAX_VISIT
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

    def timed_publish(self):
        """Opt-in real-data acceptance records nested phases, not a time limit."""
        phases = {'subprocess_calls': 0, 'subprocess_seconds': 0.0,
                  'archive_production_seconds': 0.0, 'archive_retention_seconds': 0.0}
        def measured(name, real, count=False):
            def call(*args, **kwargs):
                start = time.monotonic()
                try:
                    return real(*args, **kwargs)
                finally:
                    phases[name] += time.monotonic()-start
                    if count:
                        phases['subprocess_calls'] += 1
            return call
        with patch.object(self.api, 'prepare', side_effect=measured('archive_production_seconds', self.api.prepare)), \
                patch.object(publisher, 'retain_archive_history', side_effect=measured('archive_retention_seconds', publisher.retain_archive_history)), \
                patch.object(publisher.subprocess, 'run', side_effect=measured('subprocess_seconds', publisher.subprocess.run, True)):
            started = time.monotonic()
            publisher.publish(self.record)
            elapsed = time.monotonic()-started
        print(json.dumps({'publication_seconds': round(elapsed, 3),
                          'phases': {key: round(value, 3) for key, value in phases.items()}}, sort_keys=True))
        return elapsed, phases

    def assert_exact_archive_files(self, expected):
        listing = json.loads(expected['archive.json'])
        requests = [(f"history/archive-{entry[1]}.json.gz", entry[2]) for entry in listing['lessons']]
        actual = publisher.archive_previous_blobs(self.record, self.record.ref('refs/heads/'+publisher.BRANCH), requests)
        actual['archive.json'] = self.shown('archive.json')
        self.assertEqual(actual, expected)

    def test_archive_stays_dormant_for_portion_only_client(self):
        with self.requesting(), patch.object(self.api, 'prepare', side_effect=AssertionError('dormant')):
            result = publisher.publish(self.record)
        self.assertFalse(self.record.git('ls-tree', result['commit'], '--', 'archive.json'))

    def test_archive_same_head_migration_exact_seals_and_complete_visit_cost(self):
        with self.requesting():
            before = publisher.publish(self.record)['commit']
        from house import history_companion_publish as companions
        real = companions.IncrementalProducer.prepare
        calls = []
        def prepare(instance, *args, **kwargs):
            calls.append(kwargs['extra_transfer_bytes'])
            return real(instance, *args, **kwargs)
        with self.archive_requesting(), patch.object(companions.IncrementalProducer, 'prepare', autospec=True, side_effect=prepare):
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
            self.assertEqual(calls[0], len(self.shown('archive.json')) +
                             max(entry[2] for entry in listing['lessons']))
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
        self.record.append('learn', 'bob', {'lesson': 'second', 'key': 'retention',
                           'claim': 'Keep whole directories', 'evidence': 'A complete second trail'})
        with self.archive_requesting():
            first = publisher.publish(self.record)['commit']
        old = self.archive_listing()
        target = f"history/archive-{old['lessons'][-1][1]}.json.gz"
        self.record.append('say', 'alice', {'text': 'Another publication'})
        real = publisher.committed_blob
        def corrupt(record, head, path, **kwargs):
            if path == 'site/house.js': return b'fetch("history-portions.json");fetch("archive.json")'
            if head == first and path == target: return b'bad seal'
            return real(record, head, path, **kwargs)
        real_batch = publisher.archive_previous_blobs
        def corrupt_batch(record, head, requests):
            result = real_batch(record, head, requests)
            if head == first and target in result:
                result[target] = b'bad seal'
            return result
        with patch.object(publisher, 'committed_blob', side_effect=corrupt), \
                patch.object(publisher, 'archive_previous_blobs', side_effect=corrupt_batch):
            publisher.publish(self.record)
        self.verify_archive(self.archive_listing())
        self.assertEqual(len(json.loads(self.shown(publisher.ARCHIVE_RETAINED_INDEX))), 1)
        self.assertFalse(self.record.git('ls-tree', publisher.BRANCH, '--', target))
        for entry in old['lessons']:
            self.assertFalse(self.record.git('ls-tree', publisher.BRANCH, '--', f"history/archive-{entry[1]}.json.gz"))

    def test_batch_read_failure_preserves_public_ref_checkpoint_and_source(self):
        import subprocess
        with self.archive_requesting():
            previous = publisher.publish(self.record)['commit']
            cache = self.record.common/'house-home'/publisher.HISTORY_COMPANION_CACHE
            saved = cache.read_bytes()
            source = self.record.ref('HEAD')
            source_index = (self.record.gitdir/'index').read_bytes()
            self.record.append('say', 'alice', {'text': 'A moment after the saved publication'})
            with patch.object(publisher, 'archive_previous_blobs', side_effect=subprocess.CalledProcessError(1, ['git', 'cat-file'])):
                with self.assertRaises(subprocess.CalledProcessError):
                    publisher.publish(self.record)
            self.assertEqual(self.record.ref('refs/heads/'+publisher.BRANCH), previous)
            self.assertEqual(cache.read_bytes(), saved)
            self.assertEqual(self.record.ref('HEAD'), source)
            self.assertEqual((self.record.gitdir/'index').read_bytes(), source_index)
            publisher.publish(self.record)
        self.assertEqual(len(json.loads(self.shown(publisher.ARCHIVE_RETAINED_INDEX))), 2)
        self.assert_exact_archive_files(self.api.prepare(self.shown('history.json'), lambda path: self.shown(path))[0])

    def test_retained_trails_are_batched_bounded_and_still_seal_checked(self):
        with self.archive_requesting():
            first = publisher.publish(self.record)['commit']
        listing = self.archive_listing()
        entry = listing['lessons'][0]
        target = f"history/archive-{entry[1]}.json.gz"
        real_git = self.record.git
        calls = []
        def read(*args, **kwargs):
            calls.append(args)
            return real_git(*args, **kwargs)
        with patch.object(self.record, 'git', side_effect=read):
            got = publisher.archive_previous_blobs(self.record, first, [(target, entry[2])])
        self.assertEqual(got[target], self.shown(target, first))
        self.assertEqual(sum(args[:2] == ('cat-file', '--batch') for args in calls), 1)
        # An oversized or nonregular tree object is refused before body reads.
        with patch.object(self.record, 'git', side_effect=read):
            calls.clear()
            self.assertIsNone(publisher.archive_previous_blobs(self.record, first, [(target, 1)])[target])
        self.assertFalse(any(args[:2] == ('cat-file', '--batch') for args in calls))
        for requests in [[('../outside', 1)], [(target, 256001)]]:
            with self.assertRaises(ValueError):
                publisher.archive_previous_blobs(self.record, first, requests)
        over_budget = [(f"history/archive-{number:064x}.json.gz", 256000) for number in range(32)]
        with patch.object(self.record, 'git', side_effect=AssertionError('read before budget')):
            with self.assertRaises(ValueError):
                publisher.archive_previous_blobs(self.record, first, over_budget)
        calls.clear()
        def symlink(*args, **kwargs):
            calls.append(args)
            result = real_git(*args, **kwargs)
            return result.replace(b'100644 blob', b'120000 blob') if args[:2] == ('ls-tree', '-l') else result
        with patch.object(self.record, 'git', side_effect=symlink):
            self.assertIsNone(publisher.archive_previous_blobs(self.record, first, [(target, entry[2])])[target])
        self.assertFalse(any(args[:2] == ('cat-file', '--batch') for args in calls))
        absent = 'history/archive-'+('f'*64)+'.json.gz'
        self.assertIsNone(publisher.archive_previous_blobs(self.record, first, [(absent, 1)])[absent])
        def truncated(*args, **kwargs):
            result = real_git(*args, **kwargs)
            return result[:-1] if args[:2] == ('cat-file', '--batch') else result
        with patch.object(self.record, 'git', side_effect=truncated):
            with self.assertRaisesRegex(ValueError, 'Incomplete'):
                publisher.archive_previous_blobs(self.record, first, [(target, entry[2])])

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
        original = companions.IncrementalProducer.prepare
        costs, projected = [], []
        def prepare(instance, *args, **kwargs):
            files, stats = original(instance, *args, **kwargs); costs.append(stats['max_cold_visit_bytes'])
            projected.append(stats['projected_frames'])
            return files, stats
        with patch.object(publisher, '_history_with_cache', return_value=(body, summary, parts, snapshot)), \
                patch.object(publisher, 'committed_blob', side_effect=committed), \
                patch.object(publisher, 'project_contents', return_value={}), \
                patch.object(publisher, 'current_snapshot_files', return_value={'current.json': b'{}'}), \
                patch.object(publisher, 'building_balance', return_value={}), \
                patch.object(companions.IncrementalProducer, 'prepare', autospec=True, side_effect=prepare):
            seconds, cold_phases = self.timed_publish()
            listing = self.archive_listing()
            self.assertEqual({key: listing[key] for key in self.api.IDENTITY}, identity)
            self.assertEqual(listing['total_frames'], count)
            entries = listing['lessons']
            for entry in (entries[0], entries[len(entries)//2], entries[-1]):
                self.api.open_trail(listing, entry[0], self.shown(f'history/archive-{entry[1]}.json.gz'), identity)
            paths = self.record.git('ls-tree', '-r', '--name-only', publisher.BRANCH).decode().splitlines()
            self.assertEqual(sum(path.startswith('history/archive-') for path in paths), len(entries))
            self.assertLessEqual(costs[0], MAX_VISIT)
            print(json.dumps({'frames': count, 'lessons': len(entries), 'cold_visit_bytes': costs[0],
                              'publish_seconds': round(seconds, 3),
                              'archive_listing_sha256': hashlib.sha256(self.shown('archive.json')).hexdigest()}, sort_keys=True))
            # A new worker/source identity must reuse the three sparse reducers
            # while still executing the actual Archive publication and retention.
            root_ref = wire['root']['ref']
            offset = sum(entry['nodes'] for entry in wire['parts'])
            rebound_root = {**nodes[root_ref], 'source_head': 'f'*40}
            wire['nodes'][root_ref-offset] = rebound_root
            nodes[root_ref] = rebound_root
            rebound = json.dumps(wire, separators=(',', ':')).encode()
            next_identity = {**identity, 'source_head': 'f'*40}
            next_summary = {**summary, 'source_head': 'f'*40}
            with patch.object(publisher, '_history_with_cache', return_value=(rebound, next_summary, parts, snapshot)):
                warm_seconds, warm_phases = self.timed_publish()
            self.assertLess(warm_phases['subprocess_calls'], 150)
            self.assert_exact_archive_files(self.api.prepare(rebound, parts, public_nodes=nodes)[0])
            latest = self.archive_listing()
            self.assertEqual({key: latest[key] for key in self.api.IDENTITY}, next_identity)
            self.assertEqual(projected[-1], 0)
            self.assertEqual(latest['total_frames'], count)
            for entry in (entries[0], entries[len(entries)//2], entries[-1]):
                self.api.open_trail(listing, entry[0], self.shown(f'history/archive-{entry[1]}.json.gz'), identity)
            self.assertLessEqual(costs[-1], MAX_VISIT)
            print(json.dumps({'phase': 'source-only-with-archive', 'frames': count,
                              'projected_companion_frames': projected[-1],
                              'cold_visit_bytes': costs[-1], 'publish_seconds': round(warm_seconds, 3)}, sort_keys=True))
            after_directory = os.environ.get('HOUSE_HISTORY_INCREMENTAL_AFTER')
            if after_directory:
                after_root = Path(after_directory)
                after_body = (after_root/'history.json').read_bytes()
                after_wire = json.loads(after_body)
                after_parts = {entry['path']: (after_root/entry['path']).read_bytes() for entry in after_wire['parts']}
                after_nodes = join_parts(after_wire, after_parts.__getitem__)['nodes']
                after_view = PublicViews(after_body, after_parts, after_nodes)
                self.assertEqual(after_view.frame_count, 61324)
                after_identity = after_view.identity
                after_summary = {'seq': after_view.frame_count, 'history_version': 4, **after_identity}
                after_snapshot = {'nodes': after_nodes, 'final': {'house_id': after_identity['house_id']}}
                with patch.object(publisher, '_history_with_cache', return_value=(after_body, after_summary, after_parts, after_snapshot)):
                    append_seconds, append_phases = self.timed_publish()
                self.assertLess(append_phases['subprocess_calls'], 150)
                self.assertEqual(projected[-1], 21)
                self.assert_exact_archive_files(self.api.prepare(after_body, after_parts, public_nodes=after_nodes)[0])
                self.assertLessEqual(costs[-1], MAX_VISIT)
                # Every complete previous directory survives, not just selected probes.
                self.verify_archive(latest)
                self.assertEqual(len(json.loads(self.shown(publisher.ARCHIVE_RETAINED_INDEX))), 2)
                print(json.dumps({'phase': 'append-with-archive', 'frames': after_view.frame_count,
                                  'projected_companion_frames': projected[-1], 'cold_visit_bytes': costs[-1],
                                  'publish_seconds': round(append_seconds, 3), 'exact_cold_archive': True}, sort_keys=True))



if __name__ == '__main__':
    unittest.main()
