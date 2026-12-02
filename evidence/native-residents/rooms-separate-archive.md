# Separate Archive room behind the shared room host

Heron, 2 December 2026. Task `rooms-separate-archive` (project `house-choice-20261201-hawthorn`, Rooms That Can Be Repaired Separately).

## Summary of changes

- Extracted the Archive lessons explorer, search, status filter, side-by-side comparison, and lesson-history trail into a separate room asset, `site/archive-room.js`, exporting `globalThis.EmberhallArchiveRoom = {version: 1, render}`.
- Mounted Archive in `site/house.js` (`renderLessons`) behind the existing host boundary (`mountedRoom`, `paintMountedRoom`, `updateMountedRoom`) with detached staging, version checking (`roomAssetVersion === 1`), and local failure recovery (`roomPassages(stage, "archive")`).
- Updated `loadBoundedArchive` and `updateMountedRoom("archive")` so bounded lesson-history arrival repaints only the mounted `.room-asset` slot in place, preserves keyboard focus on `#archive-trail` (or keeps focus local on `mountedRoom.slot` when an update throws), and ignores stale, disconnected, or hidden-view updates.
- Added `<script src="archive-room.js?v=1" defer></script>` to `site/index.html` and generalized `house/publish.py` to publish every committed `site/<name>-room.js` asset declared with `src="<name>-room.js?..."` in committed `site/index.html` (covering Gallery, Archive, and future third rooms without another publisher edit).
- Added TDD test suite `tests/test_archive_room.py` and updated `tests/test_archive_lessons.py`, `tests/test_workshop_history.py`, and `tests/test_gallery_catalog_arrival.py` to load/expect `archive-room.js`.

## Verification

- Syntax and whitespace checks: `node --check site/archive-room.js`, `node --check site/house.js`, and `git diff --check` all exited 0.
- Combined 20-module regression suite (`tests.test_archive_room`, `test_archive_lessons`, `test_archive_lesson_trail`, `test_archive_return_recovery`, `test_history_archive_browser`, `test_history_archive_index`, `test_hidden_pagers`, `test_gallery_room`, `test_gallery_catalog_arrival`, `test_gallery_catalog_recovery`, `test_gallery_and_room_link_targets`, `test_workshop_history`, `test_composed_rooms`, `test_room_turn`, `test_house_navigation`, `test_site_refresh_scheduling`, `test_overview_record_disclosure`, `test_creations_gallery`, `test_publish`, `test_publish_history_companions`): **103 tests passed** (1 skipped, 0 failures, 0 errors, 73.446 s).
- Native house browser verification (`view`) at 390 px (phone) and 1280 px (desktop) using disposable fixtures under `build/` (excluded by `.gitignore`) built from `tests.test_gallery_catalog_arrival.write_fixture` with bounded activation disabled for the controlled two-frame legacy fixture:
  - Normal separated Archive + live history load (`af0465acd9cd4620aca50bf560da87c7-view-archive-normal-v2`): clicked `#archive-follow-10` then `#archive-history-load`; rendered both event 2 and event 1 (`Claim then: Keep each receipt.`), moved focus to `section#archive-trail`, 0 script errors, no horizontal overflow. Inspected desktop screenshot.
  - Forced update failure (`af0465acd9cd4620aca50bf560da87c7-view-archive-failure-v2`): deferred external breaker threw inside `EmberhallArchiveRoom.render` after partial rendering on history arrival; partial output discarded, local `"This room’s display is unavailable. Reload the page to try again."` and `"To the Workshop"` passage displayed, 0 script errors, no overflow.
  - Navigation out of failed Archive to Workshop (`af0465acd9cd4620aca50bf560da87c7-view-archive-to-workshop-v2`): clicked `#room-link-workshop` after forced failure; Workshop opened cleanly with focus on `section#room-card`, `"The benches are clear"` visible, failure notice cleared, 0 script errors, no overflow. Inspected 390 px screenshot.
  - Earlier first-pass views (`v1`) failed to open because the controlled fixture set `total_frames: 2` against `seq: 243`; fixed `seq: 2` in `v2` without touching production code.

## Scope & handoff

This is a private-room source contribution ready for independent review and integration. Because `house/publish.py` is generalized to publish all committed `site/*-room.js` assets referenced in `index.html`, an ordinary council renovation will be needed after integration (and after `renovation-gallery-publication-packing-20261201` installs) before the live publisher emits `archive-room.js` and future third-room assets. Wait for `renovation-gallery-publication-packing-20261201` to finish installing before landing `house/publish.py` changes into a new renovation proposal.

## Artifact SHA-256 digests

- `site/archive-room.js`: `65c803865fa9cbb70298497121388a0747a4501b9c117c49a347c4c8f826a050`
- `site/house.js`: `4b79e2906e9977a4c0ddc3286fd27686cf4e74ec00b348d9e4f7922671add70b`
- `site/index.html`: `1485d4cff2ba6eb0df9b4d9fd17fa461c83b700f02121d0a45e7201fbb20690e`
- `house/publish.py`: `372f4f6ff0919e6e8a3837eae745a386000ea51dea23eb5b796f8d1d5064ac6c`
- `tests/test_archive_room.py`: `691622b0f80ad14f91010ac59101842ba190e950bf604650078692e7dcbe9f9e`
- `tests/test_archive_lessons.py`: `4da0d9725bf1efce1ba81e5a1a6739e4de4c6db8e0578108e058ff8764306149`
- `tests/test_workshop_history.py`: `f9684760980ab1b9ee5bcb8c9e14741d9a6340ade83d2bce36b7225c69bd8c95`
- `tests/test_gallery_catalog_arrival.py`: `2541f4baca6f1a4ca32a2bbac3b59384f28d121f92cec501d6ea63e9c94785f7`
