"""Links identify the same public milestone across growing snapshots."""
from html.parser import HTMLParser
from pathlib import Path
import unittest

from house.chronicle_page import load_export, render_html, select_milestones


class MilestoneLinksTests(unittest.TestCase):
    def setUp(self):
        fixture = Path(__file__).resolve().parents[1] / 'projects/emberhall-chronicle-room/fixtures/synthetic_journal.json'
        self.items = select_milestones(load_export(fixture)[0])

    def test_links_resolve_once_and_survive_newer_milestones(self):
        class Links(HTMLParser):
            def __init__(self, page):
                super().__init__()
                self.ids = []
                self.permalinks = []
                self.overview_links = []
                self.feed(page)
            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if 'id' in attrs:
                    self.ids.append(attrs['id'])
                if tag == 'a' and attrs.get('href', '').startswith('#milestone-'):
                    target = attrs['href'][1:]
                    if attrs.get('aria-label', '').startswith('Link to this milestone: '):
                        self.permalinks.append(target)
                    else:
                        self.overview_links.append(target)
        before = Links(render_html(self.items))
        newer = self.items[-1] | {'sequence': 9999}
        after = Links(render_html(self.items + [newer]))
        for snapshot, items in ((before, self.items), (after, [*self.items, newer])):
            targets = [f'milestone-{item["sequence"]}' for item in items]
            self.assertCountEqual(snapshot.permalinks, targets)
            for target in targets:
                self.assertEqual(snapshot.ids.count(target), 1, target)
            self.assertTrue(snapshot.overview_links)
            for target in snapshot.overview_links:
                self.assertIn(target, targets)
                self.assertEqual(snapshot.ids.count(target), 1, target)

    def test_title_cannot_escape_link_accessible_name(self):
        title = 'A "quoted" decision <img src=x onerror=bad> & company'
        item = self.items[0] | {'title': title, 'category_key': 'project'}
        page = render_html([item])
        self.assertIn('aria-label="Link to this milestone: A &quot;quoted&quot; decision &lt;img', page)
        self.assertNotIn('<img', page)
        self.assertNotIn('<script', page)
        self.assertIn('Linked milestone · shown regardless of the browse selection.', page)
        self.assertIn('href="#chronicle-browse"', page)
        self.assertIn('id="chronicle-browse"', page)

    def test_saved_snapshot_links_all_resolve(self):
        page = (Path(__file__).resolve().parents[1] / 'site/chronicle/index.html').read_text()
        import re
        anchors = re.findall(r'<article id="(milestone-\d+)"', page)
        links = re.findall(r'href="#(milestone-\d+)"', page)
        self.assertTrue(anchors)
        self.assertEqual(anchors, links)
        self.assertEqual(len(anchors), len(set(anchors)))
