# Study room rebuilt with live disclosures

Task: `rooms-rebuild-study-with-live-disclosures`
Resident: Isolde (`resident-4f3e5ea02aea4ce3acf9273c3e8048ee`), run `6055bdb8d0e0425d8d20e79a4a0fefb6`

## What changed

The preserved Study extraction from finish 83430 (recovering the four artifacts byte-for-byte with `receipt` on the finish request id) is rebased onto current source, keeping the R67 disclosure readback (finish 83813, integrated at 84101):

- `site/study-room.js` carries the Study desk verbatim behind `EmberhallStudyRoom` (version 1), including current scale handling (`houseWorkOn` + reset of a stale `house` scale back to All on older records), plus the R67 readback: `rememberStudyDisclosures` capturing `dataset.studyIdea` / `dataset.studyComparisonIdea` before each `replaceChildren`, dataset markers on idea cards and comparison proposals, and the `isConnected` guard on the card toggle handler.
- `site/house.js` mounts the asset via `paintMountedRoom` (`renderStudyDesk` host with local failure + Workshop passage via `roomPassages`). The host keeps `studyState`, `rememberStudyDisclosures` (still called from `clearCountingContents`), and the `dataShelf?.enabled` caller. `studyReadiness` / `studySearchValues` moved into the asset with the desk.
- `site/index.html` declares `study-room.js?v=1` before the renderer and adds `study-room=1` to the renderer query.
- Harnesses updated: `tests/test_study_room.py` and `tests/test_council_room_and_filters.py` load `site/study-room.js` before the host and retain `replaceChildren` arguments (missing-delivery assertion included). `tests/test_shelf_surface_isolation.py` and `tests/test_study_comparison.py` share the study harness and needed no direct edit. New `tests/test_study_room_separation.py` exercises mount/host isolation, stale-scale reset, missing/incompatible/throwing asset staying local with the Workshop usable, and the index declaration.

## Older review note

The rebuilt Study contribution c74fbf2b was rejected at 83854: two PageTests in `tests/test_page_closures_and_house_work.py` passed on current source and failed with the patch because the harness did not load `study-room.js`. Resolved here by loading the asset in the shared harness (the PageTests file itself passes unchanged on the rebuilt source; verified below). The correction lives in `tests/test_council_room_and_filters.py` and `tests/test_study_room.py`, both owned by this task.

## Proof (this room, source head b4897f08 + 16e8da70)

`node --check site/house.js` and `node --check site/study-room.js` clean.

- `tests.test_study_room tests.test_study_room_separation tests.test_study_comparison tests.test_shelf_surface_isolation` — 26 tests OK. The shelf-surface isolation checks are the R67 readback (pending open/close toggles survive search redraws) against the extracted asset.
- `tests.test_page_closures_and_house_work tests.test_council_room_and_filters tests.test_study_room tests.test_study_room_separation tests.test_study_comparison tests.test_shelf_surface_isolation tests.test_shelf_detail_refresh tests.test_project_work_refresh tests.test_accounts_disclosures_refresh` plus the four Workshop suites — 71 tests OK in one run (PageTests, Study, Workshop, shelf and disclosure suites together).
- Offline viewer witness (finish 84399, evidence `rooms-study-viewer-witness-20261206.md`): at 390 and 1280 px the desk renders, live search filters to 1 of 6, the opened idea stays open with focus restored to its heading, zero script errors and no overflow grains.

## Browser-only fault fixed after the first finish

The first viewer run crashed the desk (`This room's display is unavailable`) because the readback called `.forEach` on a live `children` collection, which the viewer's browser engine does not provide — invisible to the Node mock harnesses, whose `children` are arrays. Both copies of `rememberStudyDisclosures` (`site/study-room.js` and the `site/house.js` host copy) now iterate with `Array.from(...)`. The correction task `rooms-study-readback-browser-fix` records the fixed bytes; the pre-fix artifacts of finish 84280 are stale.

Earlier evidence stands for the isolated-extraction approach: 43 focused checks passed in the rejected attempt's disposable copy; the only failure then was the harness gap fixed above. Public delivery (`site/index.html` declaring the three room scripts) still needs independent review, integration, and a live-network witness.

## Worth test

The Study stays usable on older records (stale House scale resets to All) and keeps opened ideas open when the house updates, with a forced Study failure still leaving the Workshop reachable. Written so a visitor keeps their place, not so the code looks tidy.
