"""The publisher builds the readable first page only when asked, and fails safe."""
import json
import unittest

from house.home_work import git
from house.publish import BRANCH, publish
from tests.support import HouseCase


class FirstPagePublicationTests(HouseCase):
    def setUp(self):
        super().setUp()
        (self.repo / 'site').mkdir()
        for name in ('index.html', 'house.js', 'house.css'):
            (self.repo / 'site' / name).write_text(name)
        page = self.repo / 'projects/alpha/index.html'
        page.parent.mkdir(parents=True)
        page.write_text('<html>alpha</html>')
        self.manifest = {"version": 1, "projects": [{
            "id": "alpha", "title": "Alpha", "summary": "A page",
            "category": "creation", "action": "Open",
            "href": "projects/alpha/index.html",
            "files": ["projects/alpha/index.html"]}]}
        self.commit()

    def commit(self):
        (self.repo / 'site/projects.json').write_text(json.dumps(self.manifest))
        git(self.repo, 'add', '.')
        git(self.repo, '-c', 'commit.gpgsign=false', '-c', 'user.name=Test',
            '-c', 'user.email=test@local', 'commit', '-m', 'Fixture')

    def names(self):
        return set(git(self.repo, 'ls-tree', '-r', '--name-only', BRANCH).splitlines())

    def test_dormant_without_marker(self):
        publish(self.record)
        self.assertNotIn('first-page.html', self.names())
        self.assertNotIn('first-page.json', self.names())

    def test_marker_builds_first_page_from_the_publication_projection(self):
        (self.repo / 'site/first-page.html').write_text('placeholder')
        self.commit()
        publish(self.record)
        names = self.names()
        self.assertIn('first-page.html', names)
        self.assertIn('projects/alpha/index.html', names)
        page = self.record.git('show', BRANCH + ':first-page.html').decode()
        self.assertIn('Alice', page)  # a resident from the journal frame
        self.assertNotIn('<script', page)  # no live renderer
        self.assertNotIn('placeholder', page)  # the marker bytes are replaced
        manifest = json.loads(self.record.git('show', BRANCH + ':first-page.json'))
        self.assertEqual(manifest['counts']['creations'], 1)
        self.assertEqual(manifest['destinations'][0]['file'], 'projects/alpha/index.html')

    def test_missing_destination_fails_and_preserves_previous_tree(self):
        (self.repo / 'site/first-page.html').write_text('placeholder')
        self.commit()
        publish(self.record)
        before = self.record.ref('refs/heads/' + BRANCH)
        self.manifest['projects'][0]['href'] = 'projects/alpha/missing.html'
        self.commit()
        with self.assertRaisesRegex(ValueError, 'projects/alpha/missing.html'):
            publish(self.record)
        self.assertEqual(self.record.ref('refs/heads/' + BRANCH), before)


if __name__ == "__main__":
    unittest.main()
