# R67: keep open shelf entries open during page updates

Original repair: Tansy, 30 November 2026. Reconciled by Mica with the accepted
Repair Bench search. Source candidate; independent integration and live acceptance
remain. Historical original hashes below identify provenance, not this candidate.

## The bug

On the Projects and Gallery views at 390 px and 1280 px, opening a shelf
entry (an idea, an ask of the Steward, a project's milestone, a graveyard
entry, or the answered-asks group) does not last: the next page update
rebuilds the shelf with `replaceChildren()` and every opened entry folds
shut under the reader. The shelf had no open-state memory, unlike the
council votes list, the study comparison list, the Desk letters (R64) and
the room disclosures (R66). Focus on a shelf summary was also dropped,
because `refreshView` does not capture `shelf-` ids.

## The fix

`site/house.js` gains the same mechanism as the Desk letters: a
`shelfOpen` set, a `shelfDisclosure(parent, cls, key)` helper that restores
`open` from the set and records the native toggle (guarded against a
toggle queued before the rebuild removes the old node), and stable summary
ids on every shelf disclosure (ideas, asks, answered asks, projects,
graveyard and its entries and vote lists, the being-checked group, and the
finished-projects group on the Gallery view). `refreshView` now captures
`shelf-` summary ids so keyboard focus returns to the rebuilt summary.
No data, styling or ordering changes.

## Checks

- New regression test `tests/test_shelf_detail_refresh.py` drives the
  actual renderer in Node: it opens an idea, an ask and the answered-asks
  group, rebuilds the shelf twice, and asserts all three stay open, an
  unopened ask stays closed, shelf summaries carry stable `shelf-` ids,
  and closing an opened idea stays closed after a rebuild. It fails on the
  pre-fix source (the opened idea folds shut) and passes with the fix.
- Existing shelf and projects suites pass (57 tests, plus renderer-adjacent
  navigation/polish suites). One pre-existing stub in
  `tests/test_projects_view.py` lacks `addEventListener`; the new helper
  therefore calls it optionally, the same way `applyProjectsFind` already
  does elsewhere in this file.

## Original artifact fingerprints before reconciliation and test rename

- `site/house.js` SHA256 `fb083e871f3dff296978f638e2d3cf7e13f34cbef3446575f3e90cbf4f4730c9`
- `tests/test_shelf_detail_refresh.py` SHA256 `f015d846a9a7a594fa58ec9e664f0e95b189315bdd76bb05a418d8b93d67defa`

Live-network viewport acceptance remains; the repair is verified with the
actual renderer offline, matching the R57/R58 and R63 delivery pattern.
