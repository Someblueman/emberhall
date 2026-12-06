"""Complete matching history publications and recovery, using real Git trees."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import unittest
from unittest.mock import patch

from house import publish as publisher, history_changes as changes
from house import history_room_index as rooms, history_summary_index as summaries
from house.home_work import git
from house.public_history import decode, join_parts
from tests.support import HouseCase
from tests import test_history_portion_publish as portion_tests


class CompanionPublicationTests(HouseCase):
    requesting = portion_tests.PortionPublicationTests.requesting

    def setUp(self):
        super().setUp()
        (self.repo / 'site').mkdir()
        for name in ('index.html', 'house.js', 'house.css'):
            (self.repo / 'site' / name).write_text('committed ' + name)
        git(self.repo, 'add', '.')
        git(self.repo, '-c', 'commit.gpgsign=false', '-c', 'user.name=Test', '-c',
            'user.email=test@local', 'commit', '-m', 'Publication fixture')
    def shown(self, path, commit=None):
        return self.record.git('show', (commit or publisher.BRANCH) + ':' + path)

    def bundle(self, commit=None):
        return {kind: json.loads(self.shown(kind + '.json', commit))
                for kind in ('rooms', 'summary', 'changes')}

    def verify_bundle(self, listings, commit=None):
        identity = {key: listings['rooms'][key] for key in summaries.IDENTITY}
        return {
            'rooms': rooms.open_index(listings['rooms'], self.shown(listings['rooms']['path'], commit),
                                     identity['journal_head'], identity['source_head'], identity['house_id']),
            'summary': summaries.open_index(listings['summary'], self.shown(listings['summary']['path'], commit), identity),
            'changes': changes.open_index(listings['changes'], self.shown(listings['changes']['path'], commit),
                                          identity['journal_head'], identity['source_head']),
        }

    def test_dormant_client_does_not_prepare_any_companion(self):
        with patch('house.history_companion_publish.IncrementalProducer.prepare', side_effect=AssertionError('dormant')):
            result = publisher.publish(self.record)
        for path in ('rooms.json', 'summary.json', 'changes.json'):
            self.assertFalse(self.record.git('ls-tree', result['commit'], '--', path))

    def test_matching_seals_equal_full_public_oracle_and_budget_includes_changes(self):
        from house import history_companion_publish as producer
        real = producer.IncrementalProducer.prepare
        calls = []

        def prepare(instance, body, parts, **kwargs):
            lock_path = self.record.common / 'house-home/publisher.lock'
            with lock_path.open('a+b') as lock:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            calls.append(kwargs)
            return real(instance, body, parts, **kwargs)

        with self.requesting(), patch.object(producer.IncrementalProducer, 'prepare', autospec=True, side_effect=prepare):
            publisher.publish(self.record)
        full = decode(json.loads(self.shown('history.json')),
                      lambda path: self.shown(path))
        actual = self.verify_bundle(self.bundle())
        for kind, module in [('rooms', rooms), ('summary', summaries), ('changes', changes)]:
            expected = module.build(full)
            self.assertEqual(actual[kind], expected)
            listing, body = module.seal(expected)
            self.assertEqual(self.shown(kind + '.json'), module.packed(listing))
            self.assertEqual(self.shown(listing['path']), body)
        self.assertEqual(calls[0]['expected_identity'], {key: full[key] for key in summaries.IDENTITY})
        self.assertIsNone(calls[0]['public_nodes'])
        self.assertEqual(calls[0]['extra_transfer_bytes'], 0)  # Changes are now inside the combined producer budget.

    def test_portions_only_publication_migrates_same_heads_once(self):
        # Reproduce a previously installed portion publisher without companions.
        from house.history_companion_publish import IncrementalProducer
        real_prepare = IncrementalProducer.prepare
        def old_companions(instance, *args, **kwargs):
            files, stats = real_prepare(instance, *args, **kwargs)
            change_listing = json.loads(files['changes.json'])
            return {name: files[name] for name in ('changes.json', change_listing['path'])}, stats
        with self.requesting(), patch.object(publisher, 'retain_history_companions'), \
                patch.object(IncrementalProducer, 'prepare', autospec=True, side_effect=old_companions):
            before = publisher.publish(self.record)['commit']
        # Remove the old marker in the read receipt, as deployed older code did.
        real_git = self.record.git
        def read(*args, **kwargs):
            value = real_git(*args, **kwargs)
            if args == ('show', before + ':head.json'):
                head = json.loads(value)
                head.pop('history_companions_version', None)
                return json.dumps(head).encode()
            return value
        with self.requesting(), patch.object(self.record, 'git', side_effect=read):
            after = publisher.publish(self.record)
            self.assertTrue(after['changed'])
            self.verify_bundle(self.bundle())
            with patch('house.history_companion_publish.IncrementalProducer.prepare', side_effect=AssertionError('unchanged')):
                self.assertFalse(publisher.publish(self.record)['changed'])
        old = json.loads(self.shown('head.json', before))
        new = json.loads(self.shown('head.json'))
        self.assertEqual((old['source_head'], old['journal_head']), (new['source_head'], new['journal_head']))

    def test_companion_failures_leave_previous_publication_and_source_intact(self):
        with self.requesting():
            previous = publisher.publish(self.record)['commit']
        source = self.record.ref('HEAD')
        index = (self.record.gitdir / 'index').read_bytes()
        for target in ('house.history_companion_publish.IncrementalProducer.prepare', 'house.history_changes.seal',
                       'house.publish.retain_history_companions'):
            self.record.append('say', 'alice', {'text': 'Another public moment'})
            with self.requesting(), patch(target, side_effect=ValueError('refused')):
                with self.assertRaisesRegex(ValueError, 'refused'):
                    publisher.publish(self.record)
            self.assertEqual(self.record.ref('refs/heads/' + publisher.BRANCH), previous)
            self.verify_bundle(self.bundle())
            self.assertEqual(self.record.ref('HEAD'), source)
            self.assertEqual((self.record.gitdir / 'index').read_bytes(), index)

    def test_combined_budget_refuses_before_ref_change(self):
        previous = publisher.publish(self.record)['commit']
        with self.requesting(), patch('house.history_companion_publish.MAX_VISIT', 1):
            with self.assertRaisesRegex(ValueError, 'cold visit'):
                publisher.publish(self.record)
        self.assertEqual(self.record.ref('refs/heads/' + publisher.BRANCH), previous)

    def test_publication_identity_mismatch_keeps_previous_ref(self):
        with self.requesting():
            previous = publisher.publish(self.record)['commit']
        real = publisher._history_with_cache
        def wrong_identity(record, private, **options):
            body, summary, parts, snapshot = real(record, private, **options)
            summary = {**summary, 'journal_head': 'another publication'}
            return body, summary, parts, snapshot
        with self.requesting(), patch.object(publisher, '_history_with_cache', side_effect=wrong_identity):
            with self.assertRaisesRegex(ValueError, 'identity differs'):
                publisher.publish(self.record)
        self.assertEqual(self.record.ref('refs/heads/' + publisher.BRANCH), previous)
        self.verify_bundle(self.bundle())

    def test_old_sealed_companions_survive_multiple_new_publications(self):
        bundles = []
        with self.requesting():
            for number in range(4):
                self.record.append('say', 'alice', {'text': f'Moment {number}'})
                publisher.publish(self.record)
                bundles.append(self.bundle())
        for bundle in bundles:
            self.verify_bundle(bundle)
        retained = json.loads(self.shown('history-companions-retained.json'))
        self.assertEqual(len(retained), 4)

    def test_same_head_migration_and_rebuild_retain_distinct_companion_bundles(self):
        from house import history_companion_ranges as ranges
        from house.history_portion_publish import RETAINED_INDEX

        self.task()
        self.record.append('say', 'alice', {'text': 'Keep the earlier companion seals'})
        with self.requesting():
            legacy = publisher.publish(self.record)['commit']
        identity = json.loads(self.shown('history-portions.json', legacy))['identity']
        legacy_bundle = self.bundle(legacy)
        legacy_files = {seal['path']: self.shown(seal['path'], legacy) for seal in legacy_bundle.values()}
        digest = hashlib.sha256(self.shown('history-portions.json', legacy)).hexdigest()
        portion_path = f'history-portion-listings/{digest}.json'

        real_blob = publisher.committed_blob

        def ranged_client(record, head, path, **kwargs):
            if path == 'site/house.js':
                return b'fetch("history-portions.json");fetch("history-companion-ranges.json")'
            return real_blob(record, head, path, **kwargs)

        with (
            patch.object(publisher, 'committed_blob', side_effect=ranged_client),
            patch.object(ranges, 'RANGE_FRAMES', 2),
            patch.object(ranges, 'LOOKBACK', 1),
        ):
            first = publisher.publish(self.record)['commit']
            directory = json.loads(self.shown(ranges.LISTING, first))
            first_bundle = {'ranges': directory, 'changes': json.loads(self.shown('changes.json', first))}
            ranged_paths = {
                ranges.seal_listing(kind, descriptor, identity)['path']
                for _, *descriptors in directory['ranges'] for kind, descriptor in zip(ranges.KINDS, descriptors)
            }
            ranged_files = {path: self.shown(path, first) for path in ranged_paths}
            self.assertTrue(set(legacy_files) - ranged_paths - {legacy_bundle['changes']['path']})
            with self.subTest(publication='v1 to v2'):
                self.assertEqual(json.loads(self.shown('history-portions.json', first))['identity'], identity)
                self.assertIn(portion_path, json.loads(self.shown(RETAINED_INDEX, first)))
                self.assertIn(legacy_bundle, json.loads(self.shown(publisher.HISTORY_COMPANION_MANIFEST, first)))
                for path, body in legacy_files.items():
                    self.assertEqual(self.shown(path, first), body)

            real_git = self.record.git
            real_segment = ranges.range_segment

            def needs_rebuild(*args, **kwargs):
                if args == ('ls-tree', first, '--', ranges.LISTING):
                    return b''
                return real_git(*args, **kwargs)

            def revised_range(value):
                if value.get('activity'):
                    value['activity'][0][1]['title'] = 'Rebuilt public activity'
                return real_segment(value)

            with (
                patch.object(self.record, 'git', side_effect=needs_rebuild),
                patch.object(publisher, 'read_companion_checkpoint', return_value=None),
                patch.object(ranges, 'range_segment', side_effect=revised_range),
            ):
                rebuilt = publisher.publish(self.record)['commit']

        with self.subTest(publication='v2 rebuild'):
            self.assertEqual(json.loads(self.shown('history-portions.json', rebuilt))['identity'], identity)
            self.assertNotEqual(json.loads(self.shown(ranges.LISTING, rebuilt)), directory)
            self.assertIn(portion_path, json.loads(self.shown(RETAINED_INDEX, rebuilt)))
            retained = json.loads(self.shown(publisher.HISTORY_COMPANION_MANIFEST, rebuilt))
            self.assertIn(first_bundle, retained)
            self.assertIn(legacy_bundle, retained)
            for path, body in {**legacy_files, **ranged_files}.items():
                self.assertEqual(self.shown(path, rebuilt), body)

    def test_retention_drops_whole_old_bundle_on_budget_or_corrupt_body(self):
        with self.requesting():
            first = publisher.publish(self.record)['commit']
            old = self.bundle()
            self.record.append('say', 'alice', {'text': 'Next publication'})
            with patch.object(publisher, 'HISTORY_COMPANION_RETAINED_BYTES', 0):
                publisher.publish(self.record)
        self.verify_bundle(self.bundle())
        self.assertEqual(len(json.loads(self.shown(publisher.HISTORY_COMPANION_MANIFEST))), 1)
        for kind in ('rooms', 'summary', 'changes'):
            self.assertFalse(self.record.git('ls-tree', publisher.BRANCH, '--', old[kind]['path']))
        # Restore a coherent old publication in this disposable repository.
        self.record.git('update-ref', 'refs/heads/' + publisher.BRANCH, first)
        real = publisher.committed_blob
        def corrupt(record, head, path, **kwargs):
            if path == 'site/house.js':
                return b'fetch("history-portions.json")'
            if head == first and path == old['summary']['path']:
                return b'bad seal'
            return real(record, head, path, **kwargs)
        with patch.object(publisher, 'committed_blob', side_effect=corrupt):
            publisher.publish(self.record)
        self.verify_bundle(self.bundle())
        self.assertEqual(len(json.loads(self.shown(publisher.HISTORY_COMPANION_MANIFEST))), 1)
        self.assertFalse(self.record.git('ls-tree', publisher.BRANCH, '--', old['rooms']['path']))

    def test_external_assets_use_only_captured_committed_requests(self):
        real = publisher.committed_blob
        def requested(record, head, path, **kwargs):
            if path == 'site/house.js':
                return b'load("history-companions.js");load("history-companion-loader.js")'
            if path in ('site/history-companions.js', 'site/history-companion-loader.js'):
                return ('captured ' + path).encode()
            return real(record, head, path, **kwargs)
        with patch.object(publisher, 'committed_blob', side_effect=requested):
            publisher.publish(self.record)
        self.assertEqual(self.shown('history-companions.js'), b'captured site/history-companions.js')
        self.assertEqual(self.shown('history-companion-loader.js'), b'captured site/history-companion-loader.js')

    def test_local_recovery_and_rejected_push_preserve_complete_bundles(self):
        remote = self.root / 'local-pages.git'
        subprocess.run(['git', 'init', '--bare', str(remote)], capture_output=True, check=True)
        git(self.repo, 'remote', 'add', 'origin', str(remote))
        ref = 'refs/heads/' + publisher.BRANCH
        with self.requesting():
            first = publisher.publish(self.record, push=True)['commit']
            bundle = self.bundle()
            # An unpublished rejected ancestor must not be uploaded on recovery.
            blob = self.record.git('hash-object', '-w', '--stdin', data=b'x'*120000).decode().strip()
            entries = self.record.git('ls-tree', first)
            tree = self.record.git('mktree', data=entries + f'100644 blob {blob}\toversized\n'.encode()).decode().strip()
            bad = self.record.git('commit-tree', tree, '-p', first, data=b'rejected').decode().strip()
            self.record.git('update-ref', ref, bad, first)
            with patch.object(publisher, 'MAX_PUBLIC_BLOB', 100000):
                recovered = publisher.publish(self.record, push=True)['commit']
            self.assertEqual(git(remote, 'rev-list', '--parents', ref), recovered)
            self.assertEqual(self.record.ref('refs/house-publication-recovery/' + bad), bad)
            self.verify_bundle(bundle)
            hook = remote / 'hooks/pre-receive'
            hook.write_text('#!/bin/sh\nexit 1\n')
            hook.chmod(0o700)
            self.record.append('say', 'alice', {'text': 'New record while remote refuses'})
            with self.assertRaises(subprocess.CalledProcessError):
                publisher.publish(self.record, push=True)
            retry = self.record.ref(ref)
            self.verify_bundle(self.bundle())
            self.assertEqual(git(remote, 'rev-parse', ref), recovered)
            hook.unlink()
            result = publisher.publish(self.record, push=True)
            self.assertFalse(result['changed'])
            self.assertEqual(result['commit'], retry)
            self.assertEqual(git(remote, 'rev-parse', ref), retry)

    @unittest.skipUnless(os.environ.get('HOUSE_HISTORY_PUBLIC_PREFIX'), 'Set retained public prefix for large acceptance')
    def test_retained_real_prefix_publication(self):
        root = Path(os.environ['HOUSE_HISTORY_PUBLIC_PREFIX'])
        body = (root / 'history.json').read_bytes()
        wire = json.loads(body)
        parts = {entry['path']: (root / entry['path']).read_bytes() for entry in wire['parts']}
        joined = join_parts(wire, parts.__getitem__)
        from house.history_companion_publish import PublicViews, prepare
        views = PublicViews(body, parts, joined['nodes'])
        identity, count = views.identity, views.frame_count
        self.assertGreaterEqual(count, 50_000)
        snapshot = {'nodes': joined['nodes'], 'final': {'house_id': identity['house_id']}}
        summary = {'seq': count, 'history_version': 4, **identity}
        expected_change = changes.seal(changes.build({**identity, 'frames': views.frames()}))
        del views
        real = publisher.committed_blob
        def committed(record, head, path, **kwargs):
            if path == 'site/house.js':
                return b'fetch("history-portions.json")'
            if path in ('site/index.html', 'site/house.css'):
                return b'captured fixture client'
            if path.startswith('site/') and kwargs.get('optional'):
                return None
            return real(record, head, path, **kwargs)
        with patch.object(publisher, '_history_with_cache', return_value=(body, summary, parts, snapshot)), \
                patch.object(publisher, 'committed_blob', side_effect=committed), \
                patch.object(publisher, 'project_contents', return_value={}), \
                patch.object(publisher, 'current_snapshot_files', return_value={'current.json': b'{}'}), \
                patch.object(publisher, 'building_balance', return_value={}):
            started = time.monotonic()
            result = publisher.publish(self.record)
            publish_seconds = time.monotonic() - started
            listing = json.loads(self.shown('history-portions.json'))
            expected, stats = prepare(body, parts, portion_listing=listing,
                                      extra_transfer_bytes=len(changes.packed(expected_change[0]))+len(expected_change[1]),
                                      public_nodes=joined['nodes'], expected_identity=identity)
            for path, data in expected.items():
                self.assertEqual(self.shown(path), data)
            self.assertEqual(self.shown('changes.json'), changes.packed(expected_change[0]))
            self.assertEqual(self.shown(expected_change[0]['path']), expected_change[1])
            self.verify_bundle(self.bundle())
            started = time.monotonic()
            self.assertFalse(publisher.publish(self.record)['changed'])
            unchanged_seconds = time.monotonic() - started
            old_bundle = self.bundle()
            # A source-only publication keeps every real public frame and seal,
            # while rebinding the temporary metadata/root to the new source.
            next_wire = json.loads(body)
            offset = sum(part['nodes'] for part in next_wire['parts'])
            root_index = next_wire['root']['ref']
            next_root = {**next_wire['nodes'][root_index-offset], 'source_head': 'f'*40}
            next_wire['nodes'][root_index-offset] = next_root
            next_nodes = list(joined['nodes'])
            next_nodes[root_index] = next_root
            next_snapshot = {**snapshot, 'nodes': next_nodes}
            next_summary = {**summary, 'source_head': 'f'*40}
            next_body = json.dumps(next_wire, separators=(',', ':')).encode()
            with patch.object(publisher, '_history_with_cache', return_value=(next_body, next_summary, parts, next_snapshot)):
                started = time.monotonic()
                self.assertTrue(publisher.publish(self.record)['changed'])
                warm_publish_seconds = time.monotonic() - started
            self.verify_bundle(old_bundle)
            self.verify_bundle(self.bundle())
            print(json.dumps({'retained_frames': count, 'identity': identity,
                              'cold_visit_bytes': stats['max_cold_visit_bytes'],
                              'companion_bytes': stats['companion_bytes'], 'changed': result['changed'],
                              'publish_seconds': round(publish_seconds, 3),
                              'warm_source_only_publish_seconds': round(warm_publish_seconds, 3),
                              'unchanged_seconds': round(unchanged_seconds, 3),
                              'listing_sha256': {kind: hashlib.sha256(module.packed(old_bundle[kind])).hexdigest()
                                                 for kind, module in [('rooms', rooms), ('summary', summaries), ('changes', changes)]}}, sort_keys=True))


if __name__ == '__main__':
    unittest.main()
