#!/usr/bin/env python3
"""Build the public Library Map from the areas in the docs index."""

from html import escape
from pathlib import Path, PurePosixPath
import re
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[1]
DOCS_URL = "https://github.com/Someblueman/emberhall/blob/main/docs/"
ENTRY = re.compile(r"\[([^\]]+)\]\(([^)]+)\) — (\S.*)")
BULLET = re.compile(r"^[-*+] (.+(?:\n  [^\n]+)*)", re.MULTILINE)


def read_areas(docs: Path) -> list[tuple]:
    index = (docs / "README.md").read_text(encoding="utf-8")
    _, heading, body = index.partition("\n## Areas\n")
    if not heading:
        raise ValueError("docs/README.md needs an Areas section")
    body = body.split("\n## ", 1)[0]
    intro, *sections = re.split(r"^### (.+)$", body, flags=re.MULTILINE)
    if intro.strip() or not sections:
        raise ValueError("list documents beneath area headings in docs/README.md")

    areas = []
    anchors = set()
    targets = set()
    for name, contents in zip(sections[::2], sections[1::2]):
        anchor = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        if not anchor or anchor in anchors:
            raise ValueError(f"invalid or duplicate documentation area: {name}")
        anchors.add(anchor)
        entries = []
        for bullet in BULLET.findall(contents):
            entry = ENTRY.fullmatch(" ".join(bullet.split()))
            if not entry:
                raise ValueError(f"{name}: expected a linked title and purpose: {bullet}")
            title, path, purpose = entry.groups()
            relative = PurePosixPath(path)
            target = docs / relative
            if (relative.is_absolute() or ".." in relative.parts or relative.as_posix() != path
                    or relative.suffix != ".md" or not target.resolve().is_relative_to(docs.resolve())
                    or not target.is_file()):
                raise ValueError(f"{name}: expected a document in docs/: {path}")
            if target.resolve() in targets:
                raise ValueError(f"duplicate document: {path}")
            targets.add(target.resolve())
            entries.append((title, path, purpose))
        if not entries:
            raise ValueError(f"documentation area is empty: {name}")
        areas.append((name, anchor, entries))
    return areas


def render_map(areas: list[tuple]) -> str:
    navigation = "\n".join(
        f'    <li><a href="#{anchor}">{escape(name)}</a></li>'
        for name, anchor, _ in areas
    )
    sections = []
    for name, anchor, entries in areas:
        links = "\n".join(
            f'    <li><a href="{DOCS_URL}{quote(path)}">{escape(title)}</a>'
            f' <span>{escape(purpose)}</span></li>'
            for title, path, purpose in entries
        )
        sections.append(
            f'<section aria-labelledby="{anchor}">\n'
            f'  <h2 id="{anchor}">{escape(name)}</h2>\n'
            f'  <ul>\n{links}\n  </ul>\n'
            f'</section>'
        )
    return """<!doctype html>
<!-- Generated from docs/README.md by scripts/library_map.py. -->
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Library Map · Emberhall</title>
<style>
:root { color-scheme: dark; background: #172b2b; color: #eee4cb; }
body { margin: 0; font: 1rem/1.6 system-ui, sans-serif; }
main { width: min(48rem, calc(100% - 2.5rem)); margin: 2rem auto 4rem; }
a { color: #f2c78b; text-decoration-thickness: .08em; text-underline-offset: .18em; }
a:focus-visible { outline: 2px solid #f2c78b; outline-offset: 4px; }
h1, h2 { font-family: Georgia, serif; line-height: 1.15; }
h1 { font-size: clamp(2.65rem, 8vw, 4.5rem); margin: .55em 0 .55em; }
h2 { font-size: 1.7rem; margin: 0 0 .65em; scroll-margin-top: 1rem; }
h2:target { color: #f2c78b; }
ul { list-style: none; margin: 0; padding: 0; }
nav ul { display: flex; flex-wrap: wrap; gap: .5rem 1.5rem; }
section { margin-top: 2.5rem; }
section li { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 3fr);
  gap: .25rem 1.25rem; padding: .8rem 0; border-top: 1px solid #87917b55; }
section a { width: fit-content; align-self: start; font-weight: 600; }
section span { color: #d3d1be; }
@media (max-width: 38rem) {
  section li { grid-template-columns: minmax(0, 1fr); }
}
</style>
</head>
<body>
<main>
<a href="./#room/library">Back to the Library</a>
<h1>Library Map</h1>
<nav aria-label="Document areas">
  <ul>
""" + navigation + """
  </ul>
</nav>
""" + "\n".join(sections) + """
</main>
</body>
</html>
"""


def main() -> None:
    try:
        output = render_map(read_areas(ROOT / "docs"))
    except ValueError as error:
        raise SystemExit(str(error)) from error
    (ROOT / "site/library-map.html").write_text(output, encoding="utf-8")


if __name__ == "__main__":
    main()
