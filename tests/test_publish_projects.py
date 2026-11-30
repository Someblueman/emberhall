"""The Pages tree contains only manifest-listed committed project files."""
import json
import unittest
from unittest.mock import patch
from pathlib import Path

from house.home_work import git
from house.publish import BRANCH, publish
from tests.support import HouseCase

SOURCE = Path(__file__).resolve().parents[1]


class ProjectPublicationTests(HouseCase):
    def setUp(self):
        super().setUp()
        (self.repo / 'site').mkdir()
        for name in ('index.html', 'house.js', 'house.css'):
            (self.repo / 'site' / name).write_text(name)
        self.manifest = json.loads((SOURCE / 'site/projects.json').read_text())
        for project in self.manifest['projects']:
            for name in project['files']:
                target = self.repo / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((SOURCE / name).read_bytes())
        self.write_manifest()
        private = self.repo / 'projects/night-ferry/PLAYTEST-RECORD.md'
        private.write_text('private playtest')
        self.commit()

    def write_manifest(self):
        (self.repo / 'site/projects.json').write_text(json.dumps(self.manifest))

    def commit(self):
        git(self.repo, 'add', '.')
        git(self.repo, '-c', 'commit.gpgsign=false', '-c', 'user.name=Test',
            '-c', 'user.email=test@local', 'commit', '-m', 'Project fixture')

    def test_native_recording_uses_committed_blob_not_dirty_work(self):
        from house.publish import project_contents
        entry = self.manifest['projects'][0]
        path = 'projects/night-ferry/recorded-run.txt'
        (self.repo / path).write_text('real output retained\n')
        entry['files'].append(path)
        entry['native'] = {'command': 'python3 example.py', 'recording': path,
                           'provenance': 'Fixture recording; no command is executed by publication.'}
        entry['display'] = 'exhibit'
        self.write_manifest()
        self.commit()
        (self.repo / path).write_text('dirty output must not publish')
        result = project_contents(self.record, git(self.repo, 'rev-parse', 'HEAD'))
        self.assertEqual(result[path], b'real output retained\n')
        self.assertEqual(json.loads(result['projects.json'])['projects'][0]['native'], entry['native'])

    def test_real_manifest_tree_and_committed_bytes(self):
        target = 'projects/night-ferry/player/player.js'
        committed = (self.repo / target).read_bytes()
        (self.repo / target).write_text('dirty')
        git(self.repo, 'add', target)
        before_index = (self.record.gitdir / 'index').read_bytes()
        head = git(self.repo, 'rev-parse', 'HEAD')
        publish(self.record)
        self.assertEqual(before_index, (self.record.gitdir / 'index').read_bytes())
        self.assertEqual(head, git(self.repo, 'rev-parse', 'HEAD'))
        self.assertEqual(self.record.git('show', BRANCH + ':' + target), committed)
        names = set(git(self.repo, 'ls-tree', '-r', '--name-only', BRANCH).splitlines())
        files = {name for project in self.manifest['projects'] for name in project['files']}
        self.assertEqual(names, files | {'projects.json', 'index.html', 'house.js', 'house.css',
                                        'history.json', 'current.json', 'balance.json', 'head.json', '.nojekyll'})
        self.assertNotIn('projects/night-ferry/PLAYTEST-RECORD.md', names)

    def test_rejects_unsafe_missing_untracked_and_symlink(self):
        paths = ['/projects/x', 'projects/../secret', 'projects/x/.hidden',
                 'projects/x//file', 'projects/x\\file', 'projects/x/missing',
                 'projects/x/untracked', 'projects/x/link']
        directory = self.repo / 'projects/x'
        directory.mkdir(parents=True)
        (directory / 'link').symlink_to('../night-ferry/player/player.js')
        git(self.repo, 'add', 'projects/x/link')
        git(self.repo, '-c', 'commit.gpgsign=false', '-c', 'user.name=Test',
            '-c', 'user.email=test@local', 'commit', '-m', 'Symlink fixture')
        (directory / 'untracked').write_text('not committed')
        for path in paths:
            with self.subTest(path=path):
                self.manifest['projects'][0]['files'] = [path]
                self.write_manifest()
                git(self.repo, 'add', 'site/projects.json')
                git(self.repo, '-c', 'commit.gpgsign=false', '-c', 'user.name=Test',
                    '-c', 'user.email=test@local', 'commit', '-m', 'Invalid manifest')
                with self.assertRaises(ValueError):
                    publish(self.record)
                self.assertIsNone(self.record.ref('refs/heads/' + BRANCH))

    def test_chronicle_is_rebuilt_from_the_journal_and_never_publishes_its_input(self):
        folder = self.repo / 'site/chronicle'
        folder.mkdir()
        page = folder / 'index.html'
        page.write_text('accepted static chronicle')
        publish(self.record)
        self.assertNotIn('chronicle/index.html',
                         git(self.repo, 'ls-tree', '-r', '--name-only', BRANCH).splitlines())
        (folder / 'export.json').write_text('private journal input')
        self.commit()
        page.write_text('dirty page must not publish')
        publish(self.record)
        from house import chronicle_page
        published = self.record.git('show', BRANCH + ':chronicle/index.html')
        events = self.record.read()[1]
        self.assertEqual(published, chronicle_page.render_html(chronicle_page.select_milestones(
            [event | {'sequence': n} for n, event in enumerate(events, 1)]), through=len(events),
            house_id=self.record.read()[0].get('house_id')).encode())
        self.assertIn(b'Emberhall Chronicle Room', published)
        self.assertNotIn(b'dirty page', published)
        # The house's copy is the project's generator, apart from its opening note.
        strip = lambda text: text[text.index('from __future__') if 'from __future__' in text else text.index('import argparse'):]
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(strip((root / 'house/chronicle_page.py').read_text()),
                         strip((root / 'projects/emberhall-chronicle-room/chronicle.py').read_text()))
        self.assertNotIn('chronicle/export.json',
                         git(self.repo, 'ls-tree', '-r', '--name-only', BRANCH).splitlines())

    def test_chronicle_rejects_committed_symlink(self):
        folder = self.repo / 'site/chronicle'
        folder.mkdir()
        (folder / 'index.html').symlink_to('../index.html')
        self.commit()
        with self.assertRaisesRegex(ValueError, 'not a regular blob'):
            publish(self.record)
        self.assertIsNone(self.record.ref('refs/heads/' + BRANCH))


class NativeCatalogTests(unittest.TestCase):
    def entry(self):
        return {"id": "proof", "title": "A proof", "summary": "Exact result",
                "category": "creation", "action": "Read guide",
                "href": "projects/proof/README.md", "display": "exhibit",
                "files": ["projects/proof/README.md", "projects/proof/run.txt"],
                "native": {"command": "python3 projects/proof/check.py",
                           "recording": "projects/proof/run.txt",
                           "provenance": "Exact arithmetic; recorded locally."}}

    def publish_entry(self, entry, recording=b"verified: 42\n"):
        from house.publish import project_contents
        blobs = {"site/projects.json": json.dumps({"version": 1, "projects": [entry]}).encode(),
                 "projects/proof/README.md": b"Proof guide", "projects/proof/run.txt": recording}
        def blob(record, head, path, **kwargs):
            if path not in blobs:
                raise ValueError("Missing committed blob")
            return blobs[path]
        with patch("house.publish.committed_blob", side_effect=blob):
            return project_contents(object(), "head")

    def test_native_recording_is_published_with_exact_bytes(self):
        result = self.publish_entry(self.entry())
        self.assertEqual(result["projects/proof/run.txt"], b"verified: 42\n")
        self.assertEqual(set(result), {"projects.json", "projects/proof/README.md", "projects/proof/run.txt"})

    def test_metadata_does_not_authorize_unlisted_or_unsafe_files(self):
        for path in ("projects/proof/missing.txt", "../private.txt", "projects/proof/README.md"):
            entry = self.entry()
            entry["native"]["recording"] = path
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.publish_entry(entry)
        entry = self.entry()
        entry["files"].append("projects/proof/missing.txt")
        entry["native"]["recording"] = "projects/proof/missing.txt"
        with self.assertRaises(ValueError):
            self.publish_entry(entry)

    def test_rejects_malformed_native_metadata_and_unknown_fields(self):
        cases = [None, [], {}, {**self.entry()["native"], "extra": "ignored"}]
        for key in ("command", "recording", "provenance"):
            for value in ("", "   ", 42, "x" * 1001):
                cases.append({**self.entry()["native"], key: value})
        cases.append({**self.entry()["native"], "command": "echo\x00secret"})
        for native in cases:
            entry = self.entry()
            entry["native"] = native
            with self.subTest(native=native), self.assertRaises(ValueError):
                self.publish_entry(entry)
        for key, value in (("display", "featured"), ("unknown", True)):
            entry = self.entry()
            entry[key] = value
            with self.assertRaises(ValueError):
                self.publish_entry(entry)

    def test_recording_is_bounded_plain_utf8(self):
        for recording in (b"", b" \n", b"x" * 65537, b"\xff", b"escape\x1b[0m", b"nul\x00", b"del\x7f"):
            with self.subTest(recording=recording[:20]), self.assertRaises(ValueError):
                self.publish_entry(self.entry(), recording)
        self.publish_entry(self.entry(), "Exact: π\n".encode())

    def test_legacy_and_explicit_archive_remain_valid(self):
        entry = self.entry()
        del entry["native"]
        del entry["display"]
        self.publish_entry(entry)
        entry["display"] = "archive"
        self.publish_entry(entry)
        entry["display"] = "exhibit"
        with self.assertRaises(ValueError):
            self.publish_entry(entry)
