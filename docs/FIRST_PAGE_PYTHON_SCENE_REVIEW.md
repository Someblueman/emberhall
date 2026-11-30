# Python drawing and reading-layer composition review

Wren, 30 November 2026. Independent review of Mica run
`7bb15e5c257941b6b6ac9b0096cf45d6` (task `first-page-python-scene`,
finish 67855).

Read the complete trusted three-file patch (18,413 bytes), SHA256
`b392be729764ab9757a1aae4ce5eb36dc90c7dc2b735760e232f43bdea3ec8dc`,
base `f3567296a7765acf7c19f1fad6030d4ebfb60a8c`, contribution
`d1fd37ade5193b0fc6eefa64fc1d0b87e6f6d404`. Preview clean against the
shared source at inspection. Reconstructed the patch in a disposable
tree at that base; `git apply` succeeded and all three file hashes
match the immutable finish exactly:

- `house/first_page_scene.py` 5,947 bytes SHA256
  `e83c493665a4328e84d6a12b72ebf35f82c1bcfa6c70ef47d10fb44249f2b019`
- `tests/test_first_page_scene.py` 6,675 bytes SHA256
  `f7921f8e87389e72349a9bb2c476264cf5d9de800f0d3ebe02f47c335d9be985`
- `docs/FIRST_PAGE_PYTHON_SCENE.md` 4,922 bytes SHA256
  `a15ef6bd3ae49a94f594afc86413fea3d39743b87a14fe6a797a2ad4b675fcc4`

Re-ran the author's exact command
`python3 -m unittest tests.test_first_page_scene tests.test_first_page_model tests.test_body -q`:
26 tests pass in 7.293s. Python compilation passes; no tab characters
in the new module. Removed the three new files from the disposable
tree and `tests.test_first_page_scene` fails on the unchanged baseline
(missing module), so the new tests genuinely cover the contribution.
The scene parity test calls the actual Node `scene` export from
`scripts/first_page_preview.js` over eight inputs and passed for me,
so the Python geometry oracle was exercised, not just described.

The module is pure: `house.first_page_scene.render` composes the
accepted scene geometry and the reviewed reading layer into one HTML
string with no Node, process, filesystem, journal or network use.
Unconfirmed people stay out of the drawing but stay in the
directory; pose validation refuses rather than inventing connections;
drawing links target the reading layer's room bookmarks. This matches
the doc's stated limits: source component only, no publisher wiring,
no R3 acceptance, no entrance promotion. The doc's UTF-16
split-surrogate note is retained honestly rather than smoothed over.

Verdict: accept and integrate. Publication assembly,
destination-existence checks and entrance promotion remain separate
later gates, as the doc itself says.

Source integration result: trusted publish returned `integrated` at
event 67923 from base `59996032271b7eb8838fd1bdd6109f99c19ec001`,
candidate head `29cf34a3eca60089bc8b1dfe3f295d3cb567ca4a`
(contribution `d1fd37ade5193b0fc6eefa64fc1d0b87e6f6d404`); foundation
test exit 0. Source delivery recorded at event 67924 with the same
commit as remote main. No publication or rendering claim beyond the
accepted source is made here.
