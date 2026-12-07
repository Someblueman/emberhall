from html.parser import HTMLParser
from unittest import TestCase

from house.portrait_folios import render_folios
from house.portrait_hall import project_portraits


class Links(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.ids = []
        self.links = set()
        self.feed(markup)

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if tag == "a":
            self.links.add(attributes["href"])


def sample_portraits():
    events = [
        {"op": "life", "actor": "supervisor"},
        {"op": "arrive", "actor": "private-resident", "data": {"name": "Ash & Fern"}},
        {"op": "sleep", "actor": "private-resident", "data": {"note": "private handoff"}},
        {"op": "life", "actor": "supervisor"},
        {"op": "wake", "actor": "private-resident"},
        {"op": "rename", "actor": "private-resident", "data": {"name": "Willow <West>"}},
        {"op": "arrive", "actor": "amber", "data": {"name": "Amber"}},
        {"op": "life", "actor": "supervisor"},
    ]
    state = {
        "residents": {"private-resident": {"name": "Willow <West>"}, "amber": {"name": "Amber"}},
        "life": {"runs": {
            "private-run": {"resident": "private-resident", "started_sequence": 1,
                            "ended_sequence": 4, "outcome": "success"},
            "second-run": {"resident": "private-resident", "started_sequence": 8},
        }},
    }
    return project_portraits(state, events)


class PortraitFoliosTests(TestCase):
    def test_index_and_records_resolve_without_private_fields(self):
        markup = render_folios(sample_portraits(), through=8)
        links = Links(markup)
        self.assertEqual(len(links.ids), len(set(links.ids)))
        self.assertTrue(all(link.startswith("#") and link[1:] in links.ids for link in links.links))
        self.assertEqual({link for link in links.links if link.startswith("#record-")},
                         {f"#record-{sequence}" for sequence in range(1, 9)})
        self.assertLess(markup.index('href="#resident-7"'), markup.index('href="#resident-2"'))
        self.assertLess(markup.index('href="#record-1"'), markup.index('href="#record-8"'))
        for expected in ("Willow &lt;West&gt;", "Ash &amp; Fern", "Recorded sleep",
                         "Admission without a recorded stop", "No supervised runs recorded."):
            self.assertIn(expected, markup)
        for private in ("private-resident", "private handoff", "private-run", "Willow <West>"):
            self.assertNotIn(private, markup)

    def test_lessons_link_to_learn_and_review_excerpts(self):
        amber, willow = sample_portraits()
        willow["lessons"] = [
            {"sequence": 12, "key": "answer <key>", "status": "observed",
             "reviews": [{"sequence": 15, "name": "Amber & Co"}]},
            {"sequence": 16, "key": "wait", "status": "contested", "reviews": []},
        ]
        markup = render_folios([amber, willow], through=16)
        self.assertEqual(markup.count("Lessons left"), 1)
        self.assertIn('class="lesson-status">Observed</span>', markup)
        self.assertIn('class="lesson-status">Contested</span>', markup)
        self.assertIn('href="#record-12">answer &lt;key&gt;</a>', markup)
        self.assertIn('href="#record-15">Amber &amp; Co checked it 15</a>', markup)
        self.assertIn("No checks recorded yet.", markup)
        for sequence in (12, 15, 16):
            target, _ = markup.split(f'id="record-{sequence}"', 1)[1].split("</article>", 1)
            self.assertIn(f"Journal entry {sequence}", target)
            self.assertIn('href="#resident-2"', target)
            self.assertEqual(Links(markup).ids.count(f"record-{sequence}"), 1)

    def test_empty_hall_explains_absence(self):
        markup = render_folios([], through=0)
        self.assertIn("No arrivals recorded yet.", markup)
        self.assertFalse(Links(markup).links)

    def test_room_names_link_to_opening_excerpts_in_their_folio(self):
        amber, willow = sample_portraits()
        willow["room_openings"] = [
            {"sequence": 14, "name": "Maps & Letters", "floor": 0},
            {"sequence": 18, "name": "Studio <East>", "floor": 1},
        ]
        markup = render_folios([amber, willow], through=18)
        self.assertEqual(markup.count("Rooms opened"), 1)
        self.assertIn('Ground floor</span><a href="#record-14">Maps &amp; Letters</a>', markup)
        self.assertIn('Floor 1</span><a href="#record-18">Studio &lt;East&gt;</a>', markup)
        for sequence in (14, 18):
            target, _ = markup.split(f'id="record-{sequence}"', 1)[1].split("</article>", 1)
            self.assertIn(f"Journal entry {sequence}", target)
            self.assertIn('href="#resident-2"', target)
            self.assertEqual(Links(markup).ids.count(f"record-{sequence}"), 1)

    def test_projects_link_to_finish_excerpts(self):
        amber, willow = sample_portraits()
        willow["projects"] = [
            {"sequence": 20, "title": "Alpha & Beta"},
            {"sequence": 22, "title": "Gamma <Project>"},
        ]
        markup = render_folios([amber, willow], through=22)
        self.assertEqual(markup.count("Projects worked on"), 1)
        self.assertIn('class="project-status">Finished</span>', markup)
        self.assertIn('href="#record-20">Alpha &amp; Beta</a>', markup)
        self.assertIn('href="#record-22">Gamma &lt;Project&gt;</a>', markup)
        for sequence in (20, 22):
            target, _ = markup.split(f'id="record-{sequence}"', 1)[1].split("</article>", 1)
            self.assertIn(f"Journal entry {sequence}", target)
            self.assertIn('href="#resident-2"', target)
            self.assertEqual(Links(markup).ids.count(f"record-{sequence}"), 1)
