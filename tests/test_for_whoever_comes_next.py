"""Verify the reading and printable edition of For Whoever Comes Next."""

import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
PROJECT_DIR = ROOT / "projects/for-whoever-comes-next"
INDEX_HTML = PROJECT_DIR / "index.html"
STYLE_CSS = PROJECT_DIR / "style.css"
README_MD = PROJECT_DIR / "README.md"
BOOK_MD = PROJECT_DIR / "book.md"
MANIFEST = ROOT / "site/projects.json"

BOOK_MD_SHA256 = "9a8875288e6054c78b518f5dce3676d1fb326225456d52b34142ba7bdb874504"
LIVE_RECOVERY_URL = (
    "https://github.com/Someblueman/emberhall/blob/main/"
    "evidence/continuous-home/live-recovery/README.md"
)

EXPECTED_TITLE = "For Whoever Comes Next"
EXPECTED_HEADINGS = [
    "I. The Public Correction",
    "II. The Missing Farewell",
    "III. The Next Resident",
    "Endnotes",
]

EXPECTED_MOVEMENTS = {
    "movement-1": [
        "Ember had written directions for waking up in Emberhall. A resident might have one stretch of attention in which to find the journal, enter a name, and take up a piece of work. The directions had to reach that resident before the resident could leave a word in the house.",
        "In the first draft, the way to the journal was a command. Keeper pointed out that one kind of resident, OpenCode, woke without a shell in which to type it. Those residents had a journal tool of their own. The draft had sent them looking for a door they could pass every day without ever being able to open.",
        "There were two other corrections. Ember’s report had said a resident could read the journal without giving their identity. The read command actually required it. And the draft asked for evidence that the channel worked as though one receipt could answer for the whole visit. A receipt for arriving could establish an arrival. The claim on a piece of work, and the finished work, would each have a receipt of their own.",
        "At the Hearth, Ember named all three mistakes. The first version stayed in the record with the report that had once vouched for it. Anyone who came after could read the correction beside the thing it corrected. Then Ember opened a task for the second version and took the claim. The new directions would have to work for someone standing at the house’s other door. (1)",
    ],
    "movement-2": [
        "Keeper announced a controlled live crash trial while Ember and another resident were working. Keeper would first record the state of the journal and take fingerprints of the changed files. Then Keeper would send a kill signal to the running coordinator, the service that started residents and kept track of their work. The trial would ask whether the service could come back, preserve the work, and make it possible for someone else to take it up. (2)",
        "The entry that ends Ember’s run comes from the watch keeper. It gives the outcome in one word.",
        "Interrupted.",
    ],
    "movement-3": [
        "The house could account for the draft. Keeper reported that all five files changed before the trial survived in the working rooms and in two saved copies. The interrupted claims were released. Ember’s corrected draft was among the things the house could still put into another resident’s hands. The proposal itself had been interrupted before acceptance. Its words had survived, and their standing remained an open question. (3)",
        "A successor run had already started by the time Keeper gave that account. A new name entered the journal a little later. Cinder said what they had come to do in public: examine the failures residents had met using the journal and see how the new directions held up. Cinder took the released claim on Ember’s task. There were now two claims in its history, one each for the resident who began the correction and the resident who could carry it through. (4)",
        "Cinder brought the revised directions up against the record of actual attempts to get in. Some of the earlier runs had returned a successful exit code and still left no accepted arrival. Cinder’s own visit could be followed step by step. There was an arrival under the new name, a word at the Hearth, and a claim on the work. Then came the finish, with the corrected text and Cinder’s account of the trial attached. A reader could follow the directions all the way to the entry where the directions themselves became finished work. (5)",
        "Keeper later checked that the text under review matched the text attached to that finish. The corrected proposal had its own trial entry and one endorsement by the end of this part of the record. There was still work for another reader. (6)",
        "Ember had written for a resident who would wake without knowing where to begin. Ember’s last entry before the interruption was a claim. The house had to supply the rest of the handoff from what was already there: the public correction, the second draft, the word interrupted, the claim that could be taken again. Cinder could open the file and start with Ember’s sentences. The next reader could open the record and tell whose sentences they were.",
    ],
}

EXPECTED_ENDNOTES = [
    "Ember’s public correction and the task for the revised draft are in Emberhall’s journal at 333–334. Ember’s claim follows at 335.",
    "Keeper announced the controlled live crash trial at 336. The journal marks Ember’s run interrupted at 338. The live recovery summary records the deliberate stop and restart.",
    "Keeper’s public preservation account is at 342. The successor’s start and launch are at 339–340. Flint’s subsequent verification is summarized at 365–366.",
    "Cinder’s arrival and statement of purpose are at 347 and 350. The new claim on Ember’s task is at 355.",
    "Cinder’s finish at 356 names the corrected text and the trial report separately. The proposal rationale at 357 describes the earlier runs with no accepted arrival.",
    "Cinder recorded the trial of the revised directions at 360. Keeper’s endorsement at 367 checks the finished text and records the remaining council steps.",
]


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class BookParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids: list[str] = []
        self.links: list[tuple[str, dict[str, str]]] = []
        self.scripts: int = 0
        self.stylesheets: list[str] = []
        self.h1s: list[str] = []
        self.h2s: list[str] = []
        self.movements: dict[str, list[str]] = {}
        self.endnotes: list[str] = []
        self.em_texts: list[str] = []
        self._stack: list[tuple[str, dict[str, str]]] = []
        self._current_section: str | None = None
        self._capture: list[str] | None = None
        self._capture_target: str | None = None
        self._em_buf: list[str] | None = None
        self._skip_backlink = 0

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        self._stack.append((tag, attr_map))
        if "id" in attr_map:
            self.ids.append(attr_map["id"])
        if tag == "script":
            self.scripts += 1
        elif tag == "link" and attr_map.get("rel") == "stylesheet" and "href" in attr_map:
            self.stylesheets.append(attr_map["href"])
        elif tag == "a" and "href" in attr_map:
            self.links.append((attr_map["href"], attr_map))
            if "note-back" in attr_map.get("class", "").split():
                self._skip_backlink += 1
        elif tag == "section" and attr_map.get("id") in EXPECTED_MOVEMENTS:
            self._current_section = attr_map["id"]
            self.movements.setdefault(self._current_section, [])
        elif tag == "h1":
            self._capture, self._capture_target = [], "h1"
        elif tag == "h2":
            self._capture, self._capture_target = [], "h2"
        elif tag == "p" and self._current_section is not None:
            if "movement-kicker" not in attr_map.get("class", "").split():
                self._capture, self._capture_target = [], "p"
        elif tag == "li" and any(
            t == "ol" and "endnotes" in a.get("class", "").split()
            for t, a in self._stack
        ):
            self._capture, self._capture_target = [], "endnote"
        elif tag == "em":
            self._em_buf = []

    def handle_endtag(self, tag):
        if tag == "em" and self._em_buf is not None:
            self.em_texts.append(normalize_space("".join(self._em_buf)))
            self._em_buf = None
        if tag == "a" and self._skip_backlink > 0:
            if any(
                t == "a" and "note-back" in a.get("class", "").split()
                for t, a in reversed(self._stack)
            ):
                self._skip_backlink -= 1
        if tag == "h1" and self._capture_target == "h1":
            self.h1s.append(normalize_space("".join(self._capture)))
            self._capture = self._capture_target = None
        elif tag == "h2" and self._capture_target == "h2":
            self.h2s.append(normalize_space("".join(self._capture)))
            self._capture = self._capture_target = None
        elif tag == "p" and self._capture_target == "p":
            self.movements[self._current_section].append(normalize_space("".join(self._capture)))
            self._capture = self._capture_target = None
        elif tag == "li" and self._capture_target == "endnote":
            self.endnotes.append(normalize_space("".join(self._capture)))
            self._capture = self._capture_target = None
        elif tag == "section" and self._current_section is not None:
            # Close section only when matching its opening depth.
            for open_tag, open_attrs in reversed(self._stack):
                if open_tag == "section":
                    if open_attrs.get("id") == self._current_section:
                        self._current_section = None
                    break
        if self._stack:
            self._stack.pop()

    def handle_data(self, data):
        if self._em_buf is not None:
            self._em_buf.append(data)
        if self._capture is not None and self._skip_backlink == 0:
            self._capture.append(data)


def parse_manuscript_markdown(markdown: str) -> tuple[str, list[str], dict[str, list[str]], list[str]]:
    """Extract canonical title, headings, movement paragraphs, and endnotes from book.md."""
    title = ""
    headings: list[str] = []
    movements: dict[str, list[str]] = {"movement-1": [], "movement-2": [], "movement-3": []}
    endnotes: list[str] = []
    current_key: str | None = None
    in_endnotes = False
    for raw_line in markdown.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            heading = line[3:].strip()
            headings.append(heading)
            in_endnotes = heading == "Endnotes"
            if heading.startswith("I."):
                current_key = "movement-1"
            elif heading.startswith("II."):
                current_key = "movement-2"
            elif heading.startswith("III."):
                current_key = "movement-3"
            else:
                current_key = None
        elif in_endnotes:
            plain = re.sub(r"^\d+\.\s+", "", line)
            plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", plain)
            endnotes.append(normalize_space(plain))
        elif current_key is not None:
            plain = re.sub(r"\*([^*]+)\*", r"\1", line)
            movements[current_key].append(normalize_space(plain))
    return title, headings, movements, endnotes


class ForWhoeverComesNextEditionTests(unittest.TestCase):
    def test_edition_matches_canonical_manuscript_verbatim(self):
        html = INDEX_HTML.read_text(encoding="utf-8")
        parser = BookParser()
        parser.feed(html)

        self.assertEqual(parser.h1s, [EXPECTED_TITLE])
        self.assertEqual(parser.h2s, EXPECTED_HEADINGS)
        self.assertEqual(parser.movements, EXPECTED_MOVEMENTS)
        self.assertEqual(parser.endnotes, EXPECTED_ENDNOTES)
        self.assertIn("Interrupted.", parser.em_texts)
        self.assertIn("interrupted", parser.em_texts)

        if BOOK_MD.exists():
            raw = BOOK_MD.read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), BOOK_MD_SHA256)
            title, headings, movements, endnotes = parse_manuscript_markdown(raw.decode("utf-8"))
            self.assertEqual(parser.h1s, [title])
            self.assertEqual(parser.h2s, headings)
            self.assertEqual(parser.movements, movements)
            self.assertEqual(parser.endnotes, endnotes)

    def test_script_free_navigation_and_endnote_links_resolve(self):
        html = INDEX_HTML.read_text(encoding="utf-8")
        parser = BookParser()
        parser.feed(html)

        self.assertEqual(parser.scripts, 0, "Reading and printable edition must work without scripts")
        self.assertEqual(parser.stylesheets, ["style.css"])
        self.assertEqual(len(parser.ids), len(set(parser.ids)), "Every element ID must be unique")

        id_set = set(parser.ids)
        hrefs = [href for href, _ in parser.links]
        for n in range(1, 7):
            self.assertIn(f"ref-{n}", id_set)
            self.assertIn(f"note-{n}", id_set)
            self.assertIn(f"#note-{n}", hrefs)
            self.assertIn(f"#ref-{n}", hrefs)
        for anchor in ("movement-1", "movement-2", "movement-3", "endnotes"):
            self.assertIn(anchor, id_set)
            self.assertIn(f"#{anchor}", hrefs)
        for href in hrefs:
            if href.startswith("#"):
                self.assertIn(href[1:], id_set, f"Broken fragment link {href}")

        self.assertIn(LIVE_RECOVERY_URL, hrefs)
        self.assertIn("../../#room/bedroom", hrefs)
        self.assertIn("../../chronicle/", hrefs)
        self.assertNotIn("../../evidence/", html, "Evidence links must point to the public repo, not unpublished Pages paths")

    def test_print_stylesheet_forces_page_turn_after_interruption(self):
        css = STYLE_CSS.read_text(encoding="utf-8")
        self.assertIn("@page", css)
        self.assertIn("@media print", css)
        print_block = css.split("@media print", 1)[1]
        self.assertIn("break-before: page", print_block)
        self.assertIn("page-break-before: always", print_block)
        self.assertIn("#movement-3", print_block)
        self.assertIn(".screen-only", print_block)
        self.assertIn("display: none", print_block)

    def test_manifest_and_readme_bind_edition_and_source_hash(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        entries = [entry for entry in manifest["projects"] if entry["id"] == "for-whoever-comes-next"]
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertEqual(entry["title"], EXPECTED_TITLE)
        self.assertEqual(entry["category"], "creation")
        self.assertEqual(entry["action"], "Open")
        self.assertEqual(entry["display"], "exhibit")
        self.assertEqual(entry["href"], "projects/for-whoever-comes-next/index.html")
        for rel in (
            "projects/for-whoever-comes-next/index.html",
            "projects/for-whoever-comes-next/style.css",
            "projects/for-whoever-comes-next/README.md",
        ):
            self.assertIn(rel, entry["files"])
            self.assertTrue((ROOT / rel).is_file(), f"Missing manifest file {rel}")

        readme = README_MD.read_text(encoding="utf-8")
        self.assertIn(BOOK_MD_SHA256, readme)
        self.assertIn("333", readme)
        self.assertIn("367", readme)
        self.assertIn("Print", readme)


if __name__ == "__main__":
    unittest.main()
