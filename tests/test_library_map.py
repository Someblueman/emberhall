from pathlib import Path
import tempfile
import unittest

from scripts.library_map import ROOT, read_areas, render_map


class LibraryMapTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.docs = Path(temporary.name)
        (self.docs / "Guide.md").touch()
        (self.docs / "Other.md").touch()

    def write_index(self, areas):
        (self.docs / "README.md").write_text(
            f"# Index\n\n## Areas\n\n{areas}\n\n## Older material\n\n"
            "- [An old report](Report.md) — Open an old report.\n",
            encoding="utf-8",
        )

    def test_areas_link_to_documents_and_escape_visitor_text(self):
        self.write_index(
            "### Plans & guides\n\n"
            "- [A <guide>](Guide.md) — Read the guide\n"
            "  and check A & B."
        )
        page = render_map(read_areas(self.docs))
        self.assertIn('<a href="#plans-guides">Plans &amp; guides</a>', page)
        self.assertIn('<h2 id="plans-guides">Plans &amp; guides</h2>', page)
        self.assertIn('/docs/Guide.md">A &lt;guide&gt;</a>', page)
        self.assertIn("Read the guide and check A &amp; B.", page)
        self.assertNotIn("Report.md", page)

    def test_renders_a_guide_with_each_unordered_list_marker(self):
        for marker in "-*+":
            with self.subTest(marker=marker):
                self.write_index(
                    "### Guides\n\n"
                    "- [Other](Other.md) — Read the other guide.\n"
                    f"{marker} [Guide](Guide.md) — Read the guide."
                )
                page = render_map(read_areas(self.docs))
                self.assertEqual(page.count('/docs/Guide.md">Guide</a>'), 1)

    def test_rejects_duplicate_missing_or_incomplete_entries(self):
        for entries, error in (
            ("- [Guide](Guide.md) — Read it.\n* [Again](Guide.md) — Read it.", "duplicate document"),
            ("- [Guide](Guide.md) — Read it.\n+ [Missing](Missing.md) — Read it.", "expected a document"),
            ("- [Guide](../Guide.md) — Read it.", "expected a document"),
            ("- [Guide](Guide.md)", "expected a linked title and purpose"),
        ):
            with self.subTest(entries=entries):
                self.write_index(f"### Guides\n\n{entries}")
                with self.assertRaisesRegex(ValueError, error):
                    read_areas(self.docs)

    def test_public_map_matches_the_index(self):
        page_path = ROOT / "site/library-map.html"
        self.assertEqual(page_path.read_bytes(), render_map(read_areas(ROOT / "docs")).encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
