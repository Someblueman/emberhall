"""Private incremental checkpoints across separate public-tree preparations."""
import json
import os
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from house import publish as publisher
from house.history_companion_publish import IncrementalProducer
from house.history_journal import VerifiedJournal
from house.history_portions import MAX_VISIT
from house.history_writer_store import WriterStore
from house.home_work import git
from house.record import REF, Record
from house.record_archive import prepare_archive
from tests.support import HouseCase
from tests import test_publish_history_companions as companion_tests


class IncrementalPublicationTests(HouseCase):
    requesting = companion_tests.CompanionPublicationTests.requesting
    shown = companion_tests.CompanionPublicationTests.shown
    bundle = companion_tests.CompanionPublicationTests.bundle
    verify_bundle = companion_tests.CompanionPublicationTests.verify_bundle

    def setUp(self):
        super().setUp()
        (self.repo/'site').mkdir()
        for name in ('index.html', 'house.js', 'house.css'):
            (self.repo/'site'/name).write_text('committed '+name)
        self.commit('Fixture')
        self.cache = self.record.common/'house-home'/publisher.HISTORY_COMPANION_CACHE

    def commit(self, title):
        git(self.repo, 'add', '.')
        git(self.repo, '-c', 'commit.gpgsign=false', '-c', 'user.name=Test', '-c',
            'user.email=test@local', 'commit', '-m', title)

    def measured(self, calls):
        real = IncrementalProducer.prepare
        def prepare(instance, *args, **kwargs):
            files, stats = real(instance, *args, **kwargs)
            calls.append(stats)
            return files, stats
        return patch.object(IncrementalProducer, 'prepare', autospec=True, side_effect=prepare)

    def test_cold_append_and_source_only_use_fresh_checkpoint_objects(self):
        calls = []
        with self.requesting(), self.measured(calls):
            publisher.publish(self.record)
            first = self.bundle()
            self.assertEqual(calls[-1]['reused_frames'], 0)
            first_count = calls[-1]['frames']
            self.assertTrue(self.cache.is_file())
            self.assertEqual(self.cache.stat().st_mode & 0o777, 0o600)
            self.record.append('say', 'alice', {'text': 'One more public moment'})
            publisher.publish(self.record)
            self.assertEqual(calls[-1]['reused_frames'], first_count)
            self.assertEqual(calls[-1]['projected_frames'], 1)
            self.verify_bundle(first)  # Old sealed targets still survive.
            (self.repo/'site/house.css').write_text('source-only change')
            self.commit('Source-only fixture')
            before_source = self.record.ref('HEAD')
            before_index = (self.record.gitdir/'index').read_bytes()
            publisher.publish(self.record)
            self.assertEqual(calls[-1]['projected_frames'], 0)
            self.verify_bundle(self.bundle())
            self.assertEqual(self.record.ref('HEAD'), before_source)
            self.assertEqual((self.record.gitdir/'index').read_bytes(), before_index)
        # Every publication constructs a new producer from the private bytes.
        saved = publisher.read_companion_checkpoint(self.cache.parent)
        restored = IncrementalProducer(saved)
        self.assertEqual(restored.checkpoint(), saved)
        self.assertFalse(self.record.git('ls-tree', publisher.BRANCH, '--', publisher.HISTORY_COMPANION_CACHE))

    def test_publication_keeps_its_history_caches_across_a_journal_cut(self):
        source_head = self.record.ref("HEAD")
        bundle = self.root / "publication-cut.bundle"
        seed = self.record.bundle(str(bundle))
        prepared = prepare_archive(bundle, self.root / "publication-cut",
                                   expected_anchor=seed["anchor"], expected_head=seed["head"])
        attached = Record(self.repo, journal_root=prepared["hot"])

        publisher.publish(self.record)
        with (patch.object(VerifiedJournal, "reset", side_effect=AssertionError("lost verified history")),
              patch.object(WriterStore, "initialize", side_effect=AssertionError("lost writer checkpoint"))):
            for text in ("First entry after the cut", "Next entry after the cut"):
                receipt = attached.append("say", "alice", {"text": text})
                with self.assertRaises(ValueError):
                    self.record.git("cat-file", "-e", receipt["head"])
                self.assertTrue(publisher.publish(attached)["changed"])
                summary = json.loads(self.shown("head.json"))
                self.assertEqual(summary["seq"], receipt["sequence"])
                self.assertEqual(summary["journal_head"], receipt["head"])
                self.assertEqual(summary["source_head"], source_head)

        self.assertEqual(self.record.ref(REF), seed["head"])
        self.assertEqual(self.record.ref("HEAD"), source_head)
        self.assertEqual(self.shown("index.html"), b"committed index.html")
        self.assertIsNone(Record(prepared["hot"]).ref("refs/heads/" + publisher.BRANCH))

    def test_corrupt_oversized_and_obsolete_cache_rebuild_without_refusal(self):
        with self.requesting():
            publisher.publish(self.record)
            for damage in ('corrupt', 'oversized', 'obsolete'):
                if damage == 'corrupt':
                    self.cache.write_bytes(b'bad cache')
                elif damage == 'oversized':
                    with self.cache.open('wb') as output:
                        output.truncate(28_000_066)
                else:
                    import hashlib
                    body = json.loads(publisher.read_companion_checkpoint(self.cache.parent)[65:])
                    body['revision'] = 'old source revision'
                    body = json.dumps(body, separators=(',', ':')).encode()
                    publisher.save_companion_checkpoint(self.cache.parent, hashlib.sha256(body).hexdigest().encode()+b'\n'+body)
                self.record.append('say', 'alice', {'text': damage})
                calls = []
                with self.measured(calls):
                    publisher.publish(self.record)
                self.assertEqual(calls[-1]['reused_frames'], 0)
                self.verify_bundle(self.bundle())

    def test_failed_preparation_keeps_ref_and_previous_checkpoint_then_retries(self):
        with self.requesting():
            previous = publisher.publish(self.record)['commit']
            saved = self.cache.read_bytes()
            self.record.append('say', 'alice', {'text': 'Refused update'})
            with patch.object(publisher, 'retain_history_companions', side_effect=ValueError('refused')):
                with self.assertRaisesRegex(ValueError, 'refused'):
                    publisher.publish(self.record)
            self.assertEqual(self.record.ref('refs/heads/'+publisher.BRANCH), previous)
            self.assertEqual(self.cache.read_bytes(), saved)
            calls = []
            with self.measured(calls):
                publisher.publish(self.record)
            self.assertEqual(calls[-1]['projected_frames'], 1)
            self.verify_bundle(self.bundle())

    def test_cache_write_failure_cannot_undo_successful_publication(self):
        real = publisher.write_private
        def write(path, body):
            if path.name == publisher.HISTORY_COMPANION_CACHE:
                raise OSError('private cache unavailable')
            return real(path, body)
        with self.requesting(), patch.object(publisher, 'write_private', side_effect=write):
            result = publisher.publish(self.record)
        self.assertTrue(result['changed'])
        self.verify_bundle(self.bundle())
        self.assertFalse(self.cache.exists())

    def test_dormant_page_does_not_read_checkpoint_and_symlink_is_not_followed(self):
        with patch.object(publisher, 'companion_producer', side_effect=AssertionError('dormant')):
            publisher.publish(self.record)
        self.assertFalse(self.cache.exists())
        target = self.root/'unrelated-cache'
        target.write_bytes(b'leave this alone')
        self.cache.symlink_to(target)
        with self.requesting():
            publisher.publish(self.record)
        self.assertEqual(target.read_bytes(), b'leave this alone')
        self.assertFalse(self.cache.is_symlink())
        self.verify_bundle(self.bundle())


    @unittest.skipUnless(os.environ.get('HOUSE_HISTORY_INCREMENTAL_BEFORE') and os.environ.get('HOUSE_HISTORY_INCREMENTAL_AFTER'),
                         'Set retained public prefixes for complete publisher acceptance')
    def test_retained_append_through_real_public_tree_writer(self):
        from house.history_companion_publish import PublicViews, prepare
        from house import history_changes as changes
        from house.public_history import join_parts
        real = publisher.committed_blob
        def committed(record, head, path, **kwargs):
            if path == 'site/house.js':
                return b'fetch("history-portions.json")'
            if path in ('site/index.html', 'site/house.css'):
                return b'captured retained-prefix trial'
            if path.startswith('site/') and kwargs.get('optional'):
                return None
            return real(record, head, path, **kwargs)
        rows = []
        for variable, count in (('HOUSE_HISTORY_INCREMENTAL_BEFORE', 61303), ('HOUSE_HISTORY_INCREMENTAL_AFTER', 61324)):
            root = Path(os.environ[variable])
            body = (root/'history.json').read_bytes()
            wire = json.loads(body)
            parts = {entry['path']: (root/entry['path']).read_bytes() for entry in wire['parts']}
            joined = join_parts(wire, parts.__getitem__)
            views = PublicViews(body, parts, joined['nodes'])
            identity = views.identity
            snapshot = {'nodes': joined['nodes'], 'final': {'house_id': identity['house_id']}}
            summary = {'seq': count, 'history_version': 4, **identity}
            # The oracle independently exercises the unchanged cold APIs.
            oracle, _ = prepare(body, parts, public_nodes=joined['nodes'])
            meta, compressed = changes.seal(changes.build({**identity, 'frames': views.frames()}))
            oracle['changes.json'] = changes.packed(meta)
            oracle[meta['path']] = compressed
            calls = []
            with patch.object(publisher, '_history_with_cache', return_value=(body, summary, parts, snapshot)), \
                    patch.object(publisher, 'committed_blob', side_effect=committed), \
                    patch.object(publisher, 'project_contents', return_value={}), \
                    patch.object(publisher, 'current_snapshot_files', return_value={'current.json': b'{}'}), \
                    patch.object(publisher, 'building_balance', return_value={}), self.measured(calls):
                started = time.monotonic()
                result = publisher.publish(self.record)
                seconds = time.monotonic()-started
                for path, data in oracle.items():
                    self.assertEqual(self.shown(path), data)
                self.verify_bundle(self.bundle())
                self.assertEqual(calls[-1]['projected_frames'], count if count == 61303 else 21)
                self.assertLessEqual(calls[-1]['max_cold_visit_bytes'], MAX_VISIT)
                self.assertFalse(publisher.publish(self.record)['changed'])
            rows.append({'frames': count, 'seconds': round(seconds, 3), 'exact': True,
                         'projected_frames': calls[-1]['projected_frames'],
                         'max_cold_visit_bytes': calls[-1]['max_cold_visit_bytes']})
        print(json.dumps({'incremental_publication_acceptance': rows}, sort_keys=True))


    def test_public_ref_compare_failure_keeps_prior_cache_and_source(self):
        import subprocess
        with self.requesting():
            previous = publisher.publish(self.record)['commit']
            saved = self.cache.read_bytes()
            before_source = self.record.ref('HEAD')
            before_index = (self.record.gitdir/'index').read_bytes()
            self.record.append('say', 'alice', {'text': 'A compare-and-swap refusal'})
            real = subprocess.run
            def run(args, *more, **kwargs):
                if args[:1] == ['git'] and 'update-ref' in args and 'refs/heads/'+publisher.BRANCH in args:
                    raise subprocess.CalledProcessError(1, args, stderr=b'ref compare failed')
                return real(args, *more, **kwargs)
            with patch.object(publisher.subprocess, 'run', side_effect=run):
                with self.assertRaises(subprocess.CalledProcessError):
                    publisher.publish(self.record)
            self.assertEqual(self.record.ref('refs/heads/'+publisher.BRANCH), previous)
            self.assertEqual(self.cache.read_bytes(), saved)
            self.assertEqual(self.record.ref('HEAD'), before_source)
            self.assertEqual((self.record.gitdir/'index').read_bytes(), before_index)
            calls = []
            with self.measured(calls):
                publisher.publish(self.record)
            self.assertEqual(calls[-1]['projected_frames'], 1)

    def test_rejected_upload_keeps_cache_for_local_publication_and_next_append(self):
        import subprocess
        remote = self.root/'local-pages.git'
        subprocess.run(['git', 'init', '--bare', str(remote)], capture_output=True, check=True)
        git(self.repo, 'remote', 'add', 'origin', str(remote))
        with self.requesting():
            publisher.publish(self.record, push=True)
            self.record.append('say', 'alice', {'text': 'Locally published, upload refused'})
            hook = remote/'hooks/pre-receive'
            hook.write_text('#!/bin/sh\nexit 1\n')
            hook.chmod(0o700)
            with self.assertRaises(subprocess.CalledProcessError):
                publisher.publish(self.record, push=True)
            saved = self.cache.read_bytes()
            state = json.loads(publisher.read_companion_checkpoint(self.cache.parent)[65:])
            self.assertEqual(state['builders'][0]['result']['journal_head'], self.record.read()[2])
            hook.unlink()
            self.assertFalse(publisher.publish(self.record, push=True)['changed'])
            self.assertEqual(self.cache.read_bytes(), saved)
            self.record.append('say', 'alice', {'text': 'Next public moment'})
            calls = []
            with self.measured(calls):
                publisher.publish(self.record, push=True)
            self.assertEqual(calls[-1]['projected_frames'], 1)
            self.verify_bundle(self.bundle())


    def test_checkpoint_reuse_in_a_separate_python_process(self):
        import hashlib
        import subprocess
        import sys
        from tests.test_history_companion_publish import fixture, wire
        full = fixture(45)
        producer = IncrementalProducer()
        producer.prepare(wire({**full, 'frames': full['frames'][:40]}), {})
        saved = self.root/'producer.checkpoint'
        saved.write_bytes(producer.checkpoint())
        body = self.root/'public.json'
        body.write_bytes(wire(full))
        code = """import sys,json,hashlib
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from house.history_companion_publish import IncrementalProducer
producer=IncrementalProducer(Path(sys.argv[2]).read_bytes())
files,stats=producer.prepare(Path(sys.argv[3]).read_bytes(),{})
print(json.dumps({'hashes':{path:hashlib.sha256(body).hexdigest() for path,body in files.items()},'projected':stats['projected_frames'],'reused':stats['reused_frames']}))
"""
        root = str(Path(__file__).resolve().parents[1])
        result = subprocess.run([sys.executable, '-I', '-c', code, root, str(saved), str(body)],
                                cwd=self.root, capture_output=True, text=True, check=True)
        actual = json.loads(result.stdout)
        expected, _ = IncrementalProducer().prepare(body.read_bytes(), {})
        self.assertEqual(actual['hashes'], {path: hashlib.sha256(data).hexdigest() for path, data in expected.items()})
        self.assertEqual((actual['projected'], actual['reused']), (5, 40))
