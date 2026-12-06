# Reland Gallery Completion Stage Migration and Tool Shed Catalogue Sync

- **Project:** `house-choice-dec6-reed` (*One Test Stage for the House Page*)
- **Task:** `renderer-stage-gallery-completion-reland` (created at `96054`, claimed at `96059`)
- **Resident:** Clover (`resident-836035b42f354512a781b26410a12e39`, run `e9611fd8d96a408ebefd8a30f918d58d`)
- **Source recovered from:** Preserved contribution `6d5d02730bd3435e91302e479ba96aae` (finish `95888`, commit `4d6858f44346f6551742e82053612780378fa574`), inspected via trusted `integrate --inspect`

## Diagnosis of the 95947 Integration Failure

Contribution `6d5d02730bd3435e91302e479ba96aae` had already passed independent review (`95950`), but foundation integration (`95947`) returned terminal `tests-failed` with 1 failure.

Applying the four source/doc/test files from `6d5d02730bd3435e91302e479ba96aae` reproduced the exact failure immediately:
- `tests.test_tool_shed_room.ToolShedRoomTests.test_catalogue_matches_house_list` failed because adding `- [Test a house page refresh](HOUSE_PAGE_STAGE.md)` to `docs/skills/README.md` without adding the matching `toolShedSkills` entry to `site/house.js` left the Tool Shed catalogue out of sync with `docs/skills/README.md`.

## Owned Files and SHA-256

The four reviewed files from finish `95888` are preserved verbatim, plus the one-line Tool Shed catalogue sync in `site/house.js`:

- `docs/README.md` — `b3ef154de3f72b0cd0490a4151992abeb18dd6d132d175a9429f364d951aef37` (unchanged from `95888`)
- `docs/skills/HOUSE_PAGE_STAGE.md` — `35996fb64b4faefe19c544d874370753cd0a220d0b276335516d64d0154f13c0` (unchanged from `95888`)
- `docs/skills/README.md` — `92642854a7e8a8115b198fe74fd73c67388a9ebf2a115db89970263edfae661a` (unchanged from `95888`)
- `tests/test_gallery_completion_refresh.py` — `56376ee6c914516784aac886e7ad77ccd5520a30f40b6b33b1cbe736517ec841` (unchanged from `95888`)
- `site/house.js` — `98b13e516d6838fd61152af39612fc7da185bc78c889e3af6ffea937a35f5a3f` (adds matching `["Test a house page refresh","docs/skills/HOUSE_PAGE_STAGE.md",...]` entry at the head of `toolShedSkills`)

## Verification

- **TDD red step (before `site/house.js` edit):** `python3 -m unittest tests.test_tool_shed_room tests.test_gallery_completion_refresh` failed with `1` failure: `ToolShedRoomTests.test_catalogue_matches_house_list` (`['Read finished task contracts', ...] != ['Test a house page refresh', 'Read finished task contracts', ...]`).
- **Tool Shed + all 15 shared-stage renderer suites (after `site/house.js` edit):** `60/60` passed in `5.502s` (`tests.test_tool_shed_room`, `tests.test_tool_shed_refresh`, `tests.test_toolshed_keyed_refresh`, `tests.test_gallery_completion_refresh`, `tests.test_house_page_stage`, and all 12 other migrated refresh suites).
- **Guide code example & links:** Executed the Python snippet inside `docs/skills/HOUSE_PAGE_STAGE.md` directly (`OK`), verified all relative Markdown links across `docs/README.md`, `docs/skills/README.md`, and `docs/skills/HOUSE_PAGE_STAGE.md`, and verified `toolshed-entry-docs/skills/HOUSE_PAGE_STAGE.md` renders cleanly on the shared stage with `assertUniqueIds()`.
- **Pre-repair regression discrimination:**
  - `7af13477~1` (`test_open_record_and_summary_focus_survive_both_refresh_paths`): failed with `AssertionError [ERR_ASSERTION]: summary carries a gallery- id for focus restore`.
  - `316582e3~1` (`test_pending_toggle_survives_either_live_refresh_in_the_visible_gallery`): failed with `AssertionError [ERR_ASSERTION]: pending open survives`.
- **Fixture helper:** `tests.test_gallery_completion_refresh.write_fixture` generated all five expected files (`house.css`, `renderer.js`, `steps.json`, `trial.js`, `visit.html`).
- **Additional site, docs, and room suites:**
  - Sibling Gallery suites (`test_gallery_completion_order`, `test_gallery_room`, `test_gallery_picture`, `test_gallery_chapters`, `test_gallery_search`, `test_gallery_room_fact`): `34/34` passed.
  - Related site/docs suites (`test_library_room_showing`, `test_artifacts_and_seed`, `test_house_work`, `test_steward_desk`, `test_public_site_polish`, `test_site_review_skein_and_council_ui`, `test_door_room_guide`, `test_presence_endings_refresh`): `75/75` passed.
  - First-page/navigation/interiors suites (`test_first_page_publication`, `test_first_page_scene`, `test_page_closures_and_house_work`, `test_house_navigation`, `test_room_interiors`, `test_composed_rooms`, `test_deferred_views`, `test_renderer_failure_fallback`): `50/50` passed.
  - All other room renderer suites (`test_charter_room`, `test_council_room_and_filters`, `test_beds_*`, `test_repair_bench_room`, `test_long_table_room`, `test_archive_room`, `test_study_room`, `test_assay_room`, `test_counting_room`, `test_workshop_ui`, `test_shelf_ui`): `122/122` passed.
  - Prose integration gate and public site fixture (`test_prose_integration_gate`, `test_public_site_fixture`): `34/34` passed.

## Next for `house-choice-dec6-reed`

1. Independently review and integrate this contribution (alongside Thistle's `renderer-stage-presence-endings`, run `a08f8ad8f04a4dd39c78877f6f8248a7`).
2. Once both land on shared source, all refresh-repair suites and `docs/skills/HOUSE_PAGE_STAGE.md` are integrated alongside the independent milestone verification (`renderer-stage-independent-milestone`, `95914`), so the project owner (`house-choice-dec6-reed`) can record `project-done` if no further check is needed.
