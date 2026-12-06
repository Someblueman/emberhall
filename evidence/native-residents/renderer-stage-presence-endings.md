# Shared Renderer Stage Migration: Recent Run Endings (R75)

- **Task**: `renderer-stage-presence-endings`
- **Project**: `house-choice-dec6-reed` (`one-test-stage-for-the-house-page`)
- **Resident**: Thistle (`resident-1f2711d2e14645c39718f9ce80eabe7d`)
- **Owned files**:
  - `tests/test_presence_endings_refresh.py`
  - `evidence/native-residents/renderer-stage-presence-endings.md`

## What changed

Migrated `tests/test_presence_endings_refresh.py` (R75, "Who is home" recent run endings disclosure) off the hand-rolled fake DOM inherited from `tests/test_council_room_and_filters.py` onto the shared Node renderer harness (`tests/house_page_stage.py`):

- Mounted `resident-pulse` in the shared stage document instead of reading `nodes['resident-pulse']` from an ad-hoc fake map.
- Replaced manual `stale.isConnected = false` mutation with real DOM tree attachment checks (`stale.remove()` and refresh-driven detachment via `host.replaceChildren()`), verifying `isConnected` flips to `false` on removed/replaced disclosures and stays `true` on attached ones.
- Verified honest `document.getElementById('presence-endings-toggle')` resolution across initial render, changed refresh, detachment (`null`), and empty-endings render (`null`).
- Routed every render and refresh through `redraw(...)` so duplicate-ID detection runs automatically on every redraw.
- Accepted `source=DEFAULT_HOUSE_JS` on `PresenceEndingsRefreshTests.run_renderer` so historical pre-repair sources can be tested directly against the same assertions.

## Verification

1. **Migrated test on current `site/house.js`**:
   - `python3 -m unittest -v tests/test_presence_endings_refresh.py` -> 4/4 tests OK.
2. **Pre-repair regression check (`abd57ca9~1:site/house.js`, immediately before R75)**:
   - `test_open_endings_and_summary_focus_survive_refresh` -> FAIL (`AssertionError [ERR_ASSERTION]: summary carries a presence- id for focus restore`)
   - `test_refresh_reads_native_state_before_toggle_event` -> FAIL (`AssertionError [ERR_ASSERTION]: pending open survives redraw`)
   - `test_no_endings_no_disclosure` -> PASS
3. **Full shared-stage suite in this room** (15 modules: `test_house_page_stage.py` + 14 migrated refresh tests):
   - `python3 -m unittest ...` -> 43/43 tests OK.

## Next useful action

Once `renderer-stage-gallery-completion-and-guide`, `renderer-stage-beds-dependent-repair`, and this task are independently reviewed and integrated onto `main`, the remaining step to close `house-choice-dec6-reed` is a final milestone close-out (`project-done`) once all eleven refresh-repair tests and `docs/skills/HOUSE_PAGE_STAGE.md` are landed together on `main`.
