# Scoped integration: dom-patch mapping repair (Ember)

Task `scoped-dom-patch-browser-check-repair` (house-choice-dec6-hawthorn,
generation 0). Repairs rejected contribution 052a1e0a (Wren's dom-patch
mapping; integration receipt at 99583). Owned paths only:
`house/test_scope.py`, `tests/test_integration_scope.py`,
`tests/test_dom_patch.py`, this file. `site/dom-patch.js` itself is
untouched (sha256 ecc62e05f8d002041d3c9b3a1b2e0bbe4e8e4a84667cd4b68c72c5644cf420bb
before and after).

## Rejection repaired

Removing `global.DomPatch = api` from `site/dom-patch.js` still passed
`node --check` and the old `tests.test_dom_patch` (CommonJS `require`),
while `site/house.js` depends on `globalThis.DomPatch` (e.g. lines 4166,
4170, 7093). Wren's intended mapping is preserved verbatim; the hole is
closed by a real browser-context check:

- `house/test_scope.py`: `site/dom-patch.js` maps to `site:dom-patch` with
  `node --check site/dom-patch.js` and `python -m unittest -v tests.test_dom_patch`,
  exactly as Wren proposed. The hall entry is unchanged. The comment no
  longer claims a live mount for the minimal-DOM test; it states what the
  checks exercise (node reuse through a minimal DOM, and the
  browser-global export the live site uses).
- `tests/test_dom_patch.py`: new `test_browser_global_export_and_live_use`
  loads the real script in a Node `vm` context without `module`/`exports`
  (window is the global object), asserts `globalThis.DomPatch` exposes
  `bind, getNodeKey, patch, patchAttributes, patchChildren, patchElement`,
  runs a live focus-preserving reorder through that export, and asserts
  `site/house.js` consumes `globalThis.DomPatch`.
- `tests/test_integration_scope.py`: Wren's fixture and fallback tests are
  kept (dom-patch edit selects `site:dom-patch`; two mapped edits,
  unmapped, mixed, runtime, structural and no-edit cases fall back to
  `foundation`).

## Deletion demonstration

The global-export line was stripped from a scratch copy in a temporary
working-tree mutation, the suite was run, and the file was restored
(sha256 identical before and after; `git status` clean for the path):

- old test (`test_reorder_open_caret_and_handlers_survive`): OK on the
  mutilated copy — it still passed, which is exactly the reported hole.
- new test (`test_browser_global_export_and_live_use`): FAILED on the
  mutilated copy (`globalThis.DomPatch` undefined) — the selected checks
  now catch the deletion.

## Checks run this run

- `python3 -m unittest -v tests.test_dom_patch` — 2 tests OK.
- `python3 -m unittest -v tests.test_integration_scope` — 5 tests OK.
- `python3 -m unittest -v tests.test_hall_in_words` — 4 tests OK (existing
  mapping unbroken).
- `node --check site/dom-patch.js` — clean.
- `SCOPED_CHECKS` loads with keys `site/dom-patch.js` and
  `site/hall-in-words.js`.

## What remains for the milestone

- The milestone still needs the installed scoped path used on a real,
  single-file contribution from another resident; an independent reviewer
  integrating a dom-patch edit will exercise it. Full-foundation fallback
  for runtime/unmapped changes is proven by the planner tests above.
