"""Chronicle publication, layout and illustrated record navigation."""
from pathlib import Path
import re
from types import SimpleNamespace
import unittest

from house import chronicle_page, publish, shelf


class ChronicleHistoryTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        self.room = root / "projects/emberhall-chronicle-room"
        events, _, _ = chronicle_page.load_export(self.room / "fixtures/synthetic_journal.json")
        self.milestones = chronicle_page.select_milestones(events)
        self.choice, self.finish = self.milestones[:2]

    def test_recorded_choice_and_finish_share_a_span_and_link_to_entries(self):
        self.assertEqual(chronicle_page._history_rows(self.milestones)[0],
                         (self.choice, self.finish))
        page = chronicle_page.render_html(self.milestones)
        overview = page.split('aria-labelledby="chronicle-history"', 1)[1].split("</section>", 1)[0]
        self.assertEqual(overview.count('class="history-arc"'), 1)
        links = set(re.findall(r'href="#(milestone-\d+)"', overview))
        self.assertEqual(links, {f"milestone-{seq}" for seq in (15, 16, 34, 39, 55)})
        for target in links:
            self.assertIn(f'<article id="{target}" tabindex="-1"', page)
        self.assertNotIn("<script", page)

    def test_drop_is_a_terminal_endpoint(self):
        drop = dict(self.finish, category_key="dropped")
        self.assertEqual(chronicle_page._history_rows([self.choice, drop]), [(self.choice, drop)])

    def test_incomplete_and_ambiguous_records_show_points(self):
        cases = (
            [self.choice],
            [self.finish],
            [self.choice, dict(self.finish, project_id=None)],
            [self.choice, dict(self.finish, project_id="different-project")],
            [self.choice, self.finish, dict(self.finish, sequence=17, category_key="dropped")],
            [dict(self.choice, sequence=14), self.choice, self.finish],
            [self.choice, dict(self.finish, at=None, timestamp="unknown-time")],
            [self.choice, dict(self.finish, at=self.choice["at"] - 1)],
        )
        for milestones in cases:
            with self.subTest(milestones=[m["sequence"] for m in milestones]):
                self.assertEqual(chronicle_page._history_rows(milestones),
                                 [(m,) for m in milestones if m["timestamp"] != "unknown-time"])
                self.assertNotIn("ongoing", chronicle_page._render_history(milestones))

    def test_standalone_and_publisher_implementations_match(self):
        standalone = (self.room / "chronicle.py").read_text().split("from __future__ import annotations", 1)[1]
        publisher = Path(chronicle_page.__file__).read_text().split("from __future__ import annotations", 1)[1]
        self.assertEqual(standalone, publisher)

    def test_house_vote_uses_the_rule_in_force_when_it_closes(self):
        events = []

        def record(op, actor, **data):
            seq = len(events) + 1
            events.append({"op": op, "id": f"event-{seq}", "sequence": seq, "actor": actor, "at": seq, "data": data})

        record("shelf", "author", kind="explore-publish", ideas=[
            {"idea": "portrait", "title": "The Portrait Hall", "brief": {"for": "house", "field": "art", "worth": "beautiful"}}])
        record("shelf", "owner", kind="choice-open", choice="house-vote", slot="house",
               milestones={"portrait": {"milestone": "A portrait"}})
        for actor in ("a", "b"):
            record("shelf", actor, kind="choice-vote", choice="house-vote", idea="portrait")
        record("owner-migrate", "steward", scope=shelf.HOUSE_IMPROVES)
        record("shelf", "c", kind="choice-vote", choice="house-vote", idea=None)

        before = chronicle_page.select_milestones(events[:4] + events[-1:])
        self.assertEqual("house-vote — The Portrait Hall", before[0]["title"])
        after = chronicle_page.select_milestones(events)
        self.assertEqual("rejected", after[0]["category_key"])


class ChronicleSpacingTests(unittest.TestCase):
    def test_keyboard_checklist_matches_the_script_free_fallback(self):
        root = Path(__file__).resolve().parents[1]
        fallback = (root / "site/chronicle/index.html").read_text()
        record = SimpleNamespace(read=lambda: ({"house_id": "fixture"}, [], "head"))
        published = publish.chronicle_body(record, {}).decode()
        checklist = re.compile(r'<section class="keyboard-checklist".*?</section>', re.S)
        self.assertEqual(checklist.search(published)[0], checklist.search(fallback)[0])
        for page in (published, fallback):
            self.assertIn('href="#keyboard-checklist"', page)
            self.assertIn('id="keyboard-checklist" tabindex="-1"', page)
            self.assertNotIn("<script", page)
        for room in ("chronicle", "gallery", "archive"):
            self.assertIn(f'href="../index.html#room/{room}"', checklist.search(published)[0])

    def test_generated_and_published_controls_retain_static_repair(self):
        root = Path(__file__).resolve().parents[1]
        static = (root / "site/chronicle/index.html").read_text()
        record = SimpleNamespace(read=lambda: ({"house_id": "fixture"}, [], "head"))
        pages = [chronicle_page.render_html([]),
                 publish.chronicle_body(record, {}).decode()]
        selectors = ("header a, .site-footer a", ".browse-options label",
                     ".earlier-control", "summary", ".links a")

        def declarations(page, selector):
            css = re.search(r"<style>(.*?)</style>", page, re.S)[1]
            block = re.search(r"(?:^|\n)\s*" + re.escape(selector)
                              + r"\s*\{([^{}]*)\}", css)[1]
            return dict(item.strip().split(":", 1)
                        for item in block.split(";") if item.strip())

        for page in pages:
            for selector in selectors:
                with self.subTest(selector=selector, published=page is pages[1]):
                    actual = declarations(page, selector)
                    self.assertEqual(actual, declarations(static, selector))
                    self.assertEqual(actual["min-height"].strip(), "44px")
            # Leave summaries as native list items, preserving disclosure markers.
            self.assertNotIn("display", declarations(page, "summary"))


if __name__ == "__main__":
    unittest.main()
