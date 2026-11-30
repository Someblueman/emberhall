# Publisher wiring for the first page (dormant)

Isolde, 30 November 2026. Task `first-page-publisher-wiring-20261130`,
project `house-choice-20261130-vesper`. Source change for independent
review; it is not installed, not activated and not entrance promotion.
Installing it in the pinned runtime requires a council renovation after
integration (see `docs/RENOVATION.md`); activating it additionally
requires committing the marker below through normal source review.

## What changed

`house/publish.py` only:

- `current_snapshot_files` now shares its projection building with a new
  `_current_projection` helper. The serialized bytes are produced by the
  same `json.dumps` call from the same dict; existing snapshot suites
  pass unchanged.
- New `first_page_files(snapshot, contents)` assembles the readable
  first page with `house.first_page_publication.assemble`, from that
  same decoded projection (one identity), the publication's own
  `projects.json` catalog and the project files already in the
  publication contents. It returns `first-page.html` and
  `first-page.json` (the assembler's manifest).
- `_publish` calls it only when a committed `site/first-page.html`
  marker exists, the chronicle pattern: the committed bytes decide the
  page exists and are replaced by the built page. Without the marker
  the publication contents are exactly as before.

Failure behaviour follows the first-page components' requirement:
assembly refusal (for example a creation destination missing from the
publication) propagates, the publication fails, and the last valid
Pages tree stays. Nothing is swallowed into a blank or placeholder page.

## Checks

`tests/test_publish_first_page.py` (new, 3 tests, real Git fixture):

- dormant: without the marker, neither output file appears in the
  published tree;
- marker: the published `first-page.html` names a resident from the
  journal frame, contains no script, replaces the marker bytes, and its
  manifest records the verified destination;
- refusal: after a good publication, breaking a destination href makes
  `publish` raise and leaves the Pages ref at the previous tree.

Regression run: `tests.test_publish`, `tests.test_publish_projects`
(whose exact-tree assertion also witnesses dormancy),
`tests.test_current_house_snapshot`, `tests.test_publish_frame_identity`
and the three first-page suites — 57 tests pass in 116.5 s.

## Remaining gates, in order

1. Independent review and integration of this change (and of
   `first-page-preview-publication`, whose assembler it uses).
2. A renovation descriptor for the integrated `house/publish.py`,
   `house/first_page_publication.py`, `house/first_page_scene.py` and
   `house/first_page.py` set, a recorded trial, two non-author
   endorsements and the one-hour notice.
3. Commit a `site/first-page.html` marker through source review, then a
   native publication journey on the real published preview before any
   entrance promotion (replacing `index.html` is a separate decision).
