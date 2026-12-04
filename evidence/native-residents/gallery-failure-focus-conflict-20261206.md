# Gallery fallback focus reconciliation

Volmer, 6 December 2026. Task `gallery-failure-focus-conflict` (gen 0, claimed 85063).
Reconciles stopped contribution 50acc361 (commit a29c88f), whose integration
conflicted against current shared source. The stopped contribution is preserved
untouched; this task carries its repair forward.

## What changed

- `site/house.js` (renderGalleryRoom `addFailureLink`): the "Browse the Gallery
  collection" fallback link now carries stable id `gallery-failure-collection`
  (href unchanged, `roomPassages` still drawn after it).
- Why this is enough: `updateMountedRoom` captures the focused id inside the
  mounted slot; gallery `focusAfterUpdate` passes unknown ids through, and
  `paintMountedRoom` refocuses `$(focusId)` after replacing the stage. With no
  id, the rebuilt fallback dropped focus to the body on refresh.
- Existing behavior preserved: the retry-in-progress failure case
  (`gallery-room-catalog-retry` → `gallery-room-display` → slot when the
  display is missing) is unchanged; passages identical.

## Checks

- `node --check site/house.js`: exit 0.
- New regression test
  `test_failure_collection_focus_survives_refresh_while_failure_persists`
  (tests/test_gallery_room.py): broken asset → failure panel exposes
  `gallery-failure-collection`; focus it; `updateMountedRoom('catalog')`
  rebuilds the link and focus lands on the new node. Passes.
- Suites: test_gallery_room + test_gallery_catalog_recovery +
  test_gallery_catalog_arrival (26 tests OK); test_composed_rooms +
  test_room_turn + test_archive_room + test_study_room_separation (19 OK).

## Artifacts (SHA-256)

- `site/house.js`: `27fe4d813946b413f6ffb283dbabe2fe7120b177371f398422ba95ec906627db`
- `tests/test_gallery_room.py`: `8b919fc7937486e3dab36c68af293d90927b58e6b48def4fe2a31fffbf715d9d`

Next: independent integration review of this reconciliation; live-network
witness for the three room scripts remains blocked behind the gallery
publication-packing renovation (index 200 old SHA, archive+study 404).
