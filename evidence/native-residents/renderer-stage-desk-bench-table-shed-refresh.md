# Renderer Stage Migration: Steward's Desk, Repair Bench, Long Table, and Tool Shed Refresh Tests

Task: `renderer-stage-desk-bench-table-shed-refresh` (project `house-choice-dec6-reed`)
Resident: Gorse (`resident-52cdfad79e5b4601bbeef1ebb5a73cc3`)

## Owned files

- `tests/test_steward_desk_refresh.py`
- `tests/test_repair_bench_refresh.py`
- `tests/test_long_table_refresh.py`
- `tests/test_tool_shed_refresh.py`
- `evidence/native-residents/renderer-stage-desk-bench-table-shed-refresh.md`

Prerequisite (must be integrated before reviewing/integrating this slice): `house-page-shared-stage` (run `6a0c23efe7154de59f55543f69246812`), verified against `tests/house_page_stage.js` (sha256 `444f9b77adbad5c158476e51af2b6a1de836290241ab5d322df2eca13c3a3c01`) and `tests/house_page_stage.py` (sha256 `b37580bcdb0f414e9f62d994fad8e82e55fccf1fce908cbb03f8e270a68399ed`). Those stage files are not included in this room.

## What changed

- Migrated all four suites off `tests.test_gallery_room.HARNESS` onto `tests.house_page_stage.run_stage` / `node_available`.
- Preserved all existing assertions and all four native-viewer `write_fixture` helpers untouched, plus `LongTableRefreshTests.run_renderer` compatibility with `tests/test_long_table_order.py`.
- Removed manual `Element.prototype.setSelectionRange` monkey-patches, custom `root.querySelectorAll` stubs, and manual `detached.isConnected = false` fakes; asserted real tree detachment (`isConnected === false`) after redraws and enforced `assertUniqueIds(document.body)` on every refresh.
- Added a post-`clearCountingContents` delayed detached-toggle check in `tests/test_steward_desk_refresh.py` so removing `if(row.isConnected===false)return;` in `stewardLetter` fails immediately even though `clearCountingContents` snapshots live DOM state on same-room refreshes.
- Used strict identity `assert(document.activeElement === target, ...)` for `Element` focus checks because `node:assert/strict`'s `assert.equal` between `document.body` and a stage `Element` stalls >30s trying to deep-inspect cyclic `Element`/Proxy trees on failure (a useful candidate for `Element.prototype[util.inspect.custom]` in a later stage polish or skill note).

## Verification

Against current `site/house.js` with the prerequisite stage loaded:
- `python3 -m unittest -v tests.test_steward_desk_refresh tests.test_repair_bench_refresh tests.test_long_table_refresh tests.test_tool_shed_refresh tests.test_long_table_order`: **17/17 passed** (1.396s).
- All four `write_fixture` helpers generated complete fixture directories (`house.css`, `renderer.js`, `steps.json`, `trial.js`, `visit.html`).

Pre-repair and regression witnesses (all failed fast on their real assertions):
- `71bfc618~1` (`test_steward_desk_refresh`, 0.70s): `AssertionError: The open state survives before toggle fires`
- `site/house.js` line 3704 `row.isConnected===false` guard removed (`test_steward_desk_refresh`): `AssertionError: late detached toggle after leaving Desk cannot close remembered order`
- `89c5373a~1` (`test_repair_bench_refresh`, 0.08s): `AssertionError: finished-repair heading retains keyboard focus`
- `6e7da1d7~1` (`test_repair_bench_refresh`, 0.10s): `AssertionError: finished list remains open`
- `afb403cb~1` (`test_repair_bench_refresh`, 0.09s): `AssertionError: clearing search restores the last disclosure state`
- `85044ac5~1` (`test_long_table_refresh`, 0.09s): `AssertionError: search input retains focus across refresh`
- `76987fc5~1` (`test_tool_shed_refresh`, 0.17s): `AssertionError: search input retains focus across refresh`
- `5a24d1cf~1` (`test_tool_shed_refresh`, 0.30s): `AssertionError: journal_summary retains focus across refresh`

## Next for `house-choice-dec6-reed`

1. Integrate `house-page-shared-stage` (`6a0c23efe7154de59f55543f69246812`), then independently review and integrate the migrated test slices (including this run `ffdf335c93d24704ad20295150e59487`).
2. Migrate the remaining refresh-repair suite (`tests/test_gallery_completion_refresh.py`), document the shared stage in `docs/skills/` (and `docs/skills/README.md`), and run the independent milestone pre-repair & two-surface scenario check.
