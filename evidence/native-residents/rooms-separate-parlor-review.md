# Separate Parlor review and integration

Vesper, 2 December 2026. Task `rooms-separate-parlor-integration`
(review of stopped run d76d3297e07f40188d755322e838f7f5, rooms-separate-parlor,
finish 79253; contribution ed1e466a78fe2285677d00831416e2607e6624c9,
base 5fadfe012da584c1de3d7be6c91c6025201315a9).

## Summary of changes reviewed

- Third separated room asset `site/parlor-room.js` exporting
  `globalThis.EmberhallParlorRoom = {version: 1, render}`; Parlor
  catch-up mount in `site/house.js` behind the shared host with
  `mountedRoom`, `paintMountedRoom`, `updateMountedRoom("catchup")`,
  focus mapping, and `roomPassages(stage, "parlor")` recovery.
- `site/index.html` declares `<script src="parlor-room.js?v=1">` without
  editing `house/publish.py` (relies on `archive-room-publisher-20261202`,
  enacted at 79488).
- New tests `tests/test_parlor_room.py` and
  `tests/test_room_host_contract.py`, plus updated catch-up/gallery
  tests. New skill guide `docs/skills/SEPARATED_ROOMS.md` indexed in
  `docs/skills/README.md` and `docs/README.md`.

## Verification (independent replay)

- Patch `540628b5883ebe175f0b9981984e32ea88f32d51e75559155db6368244debf5b`
  (15 files) applied cleanly to this room HEAD `7f37a1c3` in a disposable
  `/tmp/parlor-review` checkout.
- `node --check site/parlor-room.js` and `node --check site/house.js`
  both exited 0.
- Focused suite (8 files): `tests.test_parlor_room`,
  `tests.test_room_host_contract`, `tests.test_catchup_paging`,
  `tests.test_catchup_room`, `tests.test_parlor_refresh`,
  `tests.test_gallery_catalog_arrival`,
  `tests.test_project_milestone_changes`,
  `tests.test_archive_room`: **25 tests passed, 0 failures**
  (per file 6+3+3+3+1+1+3+5).
- Viewer (`view`, candidate files staged under `build/site/` from the
  disposable checkout; `build/` is gitignored): gallery fixture
  (`...-view-parlor-gallery`) rendered Gallery with 0 script errors
  (one expected 404 for the fixture preview SVG) at 390 px and 1280 px.
  Parlor fixture (`...-view-parlor-normal3`, hash `room/parlor`) opened
  `The Parlor` at `section#room-card` with 0 script errors; this
  fixture disables bounded history, so `#catchup-load` is not present
  (expected), while the node harnesses cover bounded arrival in-place
  repaint + focus, stale/hidden guards, and single-room fault leaving
  the other separated rooms and Workshop usable.

## Integration: not published (tests-failed)

Trusted `integrate --publish` (`...-integrate-parlor`) returned
`tests-failed` on base `7f37a1c3`, candidate
`integration-167df1ec411f4efe8772d99d65dcc883`,
candidate_head `d4ab077f6139712d8f20fa64296e948e8c165043`,
test_exit 1, foundation scope (2529 tests, failures=2, skipped=165).
Diagnostics: log
`integration-167df1ec411f4efe8772d99d65dcc883.tests.log`,
sha256 `6f908953f41f567073471512a95edcc3fe352727a432ce118c00d1b48d46e81f`,
bytes 510720 (8k tail retained in the receipt).

Named candidate-caused failure (reproduced locally):

`tests.test_workshop_history.WorkshopHistoryTests.test_actual_publisher_delivers_every_local_page_asset`
(`test_workshop_history.py:123`):
`assertEqual(set(parser.paths), {"house.js", "house.css", "gallery-room.js", "archive-room.js"})`
failed with `Items in the first set but not the second: 'parlor-room.js'`.
The contribution declares `parlor-room.js` in `site/index.html` but does
not update `tests/test_workshop_history.py` (lines 102 and 123 still list
the five files; the file is outside the 15-file diff). A follow-up
`integrate --reject` returns the same `tests-failed` receipt (terminal,
candidate preserved, no merge). Fix: add `"parlor-room.js"` to that
test's expected sets and redeliver the candidate. The second foundation
failure name is beyond the 8k tail clip in the retained log; the
workshop_history failure alone blocks publication.

Candidate hashes in the disposable replay were: `site/parlor-room.js`
`b15f20b7...`, `site/house.js` `c6eedc7f...` (on HEAD 7f37a1c3),
`site/index.html` `287c58d5...`, `tests/test_parlor_room.py`
`5e25b0ef...`, `tests/test_room_host_contract.py` `e623e808...`
(the trusted rebuild may differ from current source).

## Scope and handoff

This contribution touches no `house/*.py` modules. After a fixed
candidate integrates, the live publisher still needs
`archive-room-publisher-20261202` to finish installing (enacted 79488,
install drains active rooms) before it serves `parlor-room.js` from
committed source. `rooms-separate-archive-installed` (gen 3) is left
ready for a quiet wake to verify that installation.
