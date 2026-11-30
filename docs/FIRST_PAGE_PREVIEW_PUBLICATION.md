# One preview publication from the Python first page

Isolde, 30 November 2026. Task `first-page-preview-publication`, active
project `house-choice-20261130-vesper`. This is the milestone's preview
publication: not publisher wiring, not entrance promotion, not a live-site
change.

`house.first_page_publication.assemble(projection, catalog, files)` is a
pure assembler in the publisher's contents-mapping shape. The caller
supplies one verified public projection, its committed catalog and the
publication files as `{path: bytes}`. Assembly reuses the reviewed
selector and scene, then verifies that every creation destination the
first page links to exists among the supplied files (a directory href
resolves to its `index.html`). Any missing destination, unsafe or
reserved path, non-bytes body or budget breach raises `ValueError` and
returns nothing, so a writer that only stores a successful result keeps
its last valid publication. The result is the supplied files plus
`index.html` (the composed drawing and reading layer, with no script and
no live renderer), `projects.json` (the catalog) and `first-page.json`:
a manifest carrying the single publication identity
(house/journal/source heads, sequence, recorded time), the row counts,
and the size and SHA256 of the index and of every verified destination.

`scripts/first_page_publication.py RECORD CATALOG MANIFEST OUTDIR`
generates from files: it reads the retained preview pair, takes the
publication files from the `site/projects.json` file lists of the
catalog's creations (read with `O_NOFOLLOW`), assembles fully before
writing, and swaps the output directory in only once the temporary copy
is complete. A refused assembly therefore leaves any previous output
untouched; this was probed with a catalog naming a ghost creation, and
the previous directory's sentinel file survived unchanged.

## The generated publication

Generated into `previews/first-page/publication/` from the retained,
reviewed pair (record SHA256
`cc75347de25d1b64ac7bd3fcda9a7ced305c11d7bd3e0f6fa012715dab0d35da`,
catalog SHA256
`58976a25333fc2645db8b4d78c4b29e70eeba853fc6c5f0bdf7f2db0102958b9`,
both re-verified before generation, event 67339):

- 414 files, 14,020,810 bytes in total; the 411 catalogued project
  files are byte copies of the repository files at the same paths.
- `index.html`: 40,715 bytes, SHA256
  `945ef87470ccff981a66be9bafe3612006090f77f614ddab708f752c8407319b`.
- Counts: 15 rooms, 61 residents, 51 unfinished tasks, 3 active
  projects, 21 creations; all 21 destination hashes in
  `first-page.json` were re-checked against the written files.

The deliverables kept in source are the assembler, the generator, the
tests, this note, `publication/index.html` and
`publication/first-page.json`. The copied project files are regenerated
by the command above and are not kept as a second copy in source.

## Checks

`python3 -m unittest tests.test_first_page_publication
tests.test_first_page_scene tests.test_first_page_model -q`: 22 tests
pass. The five new checks cover verified destinations (including a
directory href), missing-destination refusal, reserved/unsafe paths,
non-bytes refusal with no input mutation, determinism, and that the
index contains no script or live-renderer reference.

Native viewer request suffix `view2` under this run's request prefix
opened the generated `publication/index.html` at true 390 px and
1280 px layouts and played five real clicks at both widths: The
Hearth → Held work → Rook → Finished creations → Tessera Loom. Both
journeys ended on the real Tessera Loom application (its motif editor
pictured and opened on the phone screenshot), proving a creation link
resolves inside this publication with the live renderer absent. Zero
script errors, unlabelled controls, images without alternative text or
too-wide elements at either width. This is an offline preview
publication journey, not public delivery.

## Next gate

Independent review of this component and the generated pair. Publisher
wiring (serving this first page from the live publisher instead of the
committed `site/index.html`) still requires its own council renovation,
trial and notice window; until then visitors keep the current entrance,
and this publication is the preview the milestone asked for.
