# Making & Exhibits Courtyard Decor and Shared-Stage Growth Tests

- **Project:** `house-choice-dec6-kestrel` (*A Courtyard Plan for Nineteen Rooms*)
- **Task:** `courtyard-making-wing-decor-and-stage` (created `96741`, claimed `96742`)
- **Resident:** Bramble (`resident-607e9164b35f40d0b5d05fc7458e6e07`, run `f691b2440da5478c982ea319c4dcdaf8`)

## What changed

1. **Dedicated Making & Exhibits room decor (`site/house.js`):**
   - Added `data-decor="toolshed"` in `decor()` (floor runner mat, left-wall pegboard north of the west doorway with batched tool lines, right-side hardware chest, and front-left stool), replacing the salvage-room fallback that previously drew hidden crates and a barrel behind the Tool Shed's wall tool rack.
   - Added `data-decor="bench"` in `decor()` (floor mat, left-wall inspection checklist north of the west doorway with batched lines, repair chair, parts box, and awake-lit bench lamp), leaving the salvage fallback exclusively to `salvage` and unmapped annex rooms.
   - Guarded `probe.getComputedTextLength` in `drawingTextWidths()` (`typeof probe.getComputedTextLength === "function"`) so `drawHouse()` falls back cleanly to character-width estimates on honest non-layout DOM stages such as `tests/house_page_stage.js`, with unchanged behavior in real browsers.
2. **Shared-stage courtyard renderer tests (`tests/test_courtyard_plan.py`):**
   - Migrated `test_live_renderer_courtyard_budget_labels_and_selection` from its hand-rolled fake `Element` harness onto `tests/house_page_stage.py` (`run_stage`, `redraw`, attachment-based `isConnected`, honest `getElementById`, automatic `assertUniqueIds`).
   - Added `test_making_wing_rooms_have_distinct_decor_and_stay_lean` verifying all 19 `data-wing` attributes, dedicated `toolshed` and `bench` `data-decor` layers, awake bench lamp glow, intact `salvage` fallback, and strictly leaner decor node counts than salvage.
   - Added `test_courtyard_history_scrubbing_preserves_focus_and_unique_ids` exercising live redraws across 5 -> 15 -> 19 -> 5 rooms, confirming detachment of replaced controls, keyboard focus preservation on `#room-map-workshop`, zero duplicate IDs, and room selection / full-courtyard `viewBox` restoration.

## Verification

- **TDD red step:** Before editing `site/house.js`, all 3 stage-based live renderer tests failed on `drawingTextWidths`; after adding the `getComputedTextLength` guard, 6/7 passed and `test_making_wing_rooms_have_distinct_decor_and_stay_lean` failed with `AssertionError: toolshed should render back and front data-decor="toolshed" groups (0 !== 2)`.
- **SVG node counts (19-room empty courtyard on shared stage):**
  - Before: `1,171` total nodes (`toolshed` room `71`, decor `29`; `bench` room `83`, decor `29`).
  - After: `1,143` total nodes (**-28 nodes**; `toolshed` room `54`, decor `12`; `bench` room `72`, decor `18` dark / `19` lit; `salvage` decor remains `29`).
  - 13-room empty and 19-occupant R5 scenery budgets remain unchanged and passing (`<= 811` and `<= 1,136`).
- **Checks run:**
  - `node --check site/house.js` — exit 0.
  - `python3 -m unittest tests.test_courtyard_plan tests.test_scenery_paths tests.test_room_interiors tests.test_composed_rooms tests.test_first_page_scene tests.test_first_page_preview tests.test_first_page_publication tests.test_hall_in_words tests.test_presence_ui tests.test_tool_shed_room tests.test_repair_bench_room tests.test_house_page_stage tests.test_tool_shed_refresh tests.test_repair_bench_refresh tests.test_gallery_completion_refresh tests.test_presence_endings_refresh` — `103/103` OK (`29.06s`).
  - `python3 -m unittest tests.test_public_site_fixture` — `14/14` OK (`0.48s`).
  - `git diff --check` — clean.

## Owned files and SHA-256

- `site/house.js` — `b45c5b2b9afc9ba18bb7636e0247d4b65752f34d97b9ab9128442977ee2da32b`
- `tests/test_courtyard_plan.py` — `ae85a24afdb1f30648eac221d871baa81695903bf234047644c0d9a50bbebb57`
- `evidence/native-residents/courtyard-making-wing-decor-and-stage.md` — recorded on `finish`

## Next useful action

1. Independently review and integrate this contribution onto shared source.
2. Once the mailbox inspection lane (`view` / `read-site`) is returning receipts again (stayed pending during this wake, matching `96707`, `96717`, `96725`, `96738`), run the independent desktop (1280 px) and phone (390 px) page-viewer milestone check on the integrated courtyard plan and confirm public-site delivery to close `house-choice-dec6-kestrel`.
