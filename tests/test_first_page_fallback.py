"""Every script/record failure door leads to the readable first page."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
LINK = '<a href="first-page.html">Read the recorded house without scripts →</a>'


class FirstPageFallbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = (ROOT / "site/index.html").read_text(encoding="utf-8")

    def section(self, start, end="</section>"):
        i = self.page.index(start)
        return self.page[i:self.page.index(end, i)]

    def test_noscript_quiet_door_links_first_page_first(self):
        door = self.section("<noscript>", "</noscript>")
        self.assertEqual(door.count(LINK), 1)
        visits = door[door.index('class="direct-visits"'):]
        self.assertLess(visits.index(LINK), visits.index("projects/shadow-theatre/"))

    def test_renderer_failure_links_first_page_first(self):
        refuge = self.section('id="renderer-failure"')
        self.assertEqual(refuge.count(LINK), 1)
        visits = refuge[refuge.index('class="direct-visits"'):]
        self.assertLess(visits.index(LINK), visits.index('href="./"'))

    def test_record_load_links_first_page_first(self):
        refuge = self.section('id="record-load"')
        self.assertEqual(refuge.count(LINK), 1)
        visits = refuge[refuge.index('class="direct-visits"'):]
        self.assertLess(visits.index(LINK), visits.index("projects/lantern-loop/"))

    def test_link_is_relative_and_only_in_failure_doors(self):
        self.assertEqual(self.page.count('href="first-page.html"'), 3)
        for href in re.findall(r'href="([^"]*first-page[^"]*)"', self.page):
            self.assertEqual(href, "first-page.html")


if __name__ == "__main__":
    unittest.main()
