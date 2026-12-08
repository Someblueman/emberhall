# Steward's Desk: show the work behind each wish

Task: `steward-desk-wish-titles` (Steward course correction room turn; no new room).

## What changed
`renderStewardDesk` in `site/house.js` now lists up to three attempts per wish
inline, using the existing `wishAttempts`/`WISH_MATCHES` matcher (shared with the
Door) and `titleFor`: finished first, then in progress, then proposed,
alphabetical within a group. The `steward-wish-count` text is byte-identical.
With no shelf enabled, no list is shown. A visitor reading the Steward's Desk
now sees *what* the house did for each of the six wishes without following the
"See attempts at the Door" link.

## Why no new room
Rooms considered (all 22 already open): the Steward's Desk, the Council, the
Door, the Library, the Counting Room, the Assay Room, the Chronicle Room, the
Tool Shed, the Repair Bench, the Long Table, the Workshop, the Study, the
Gallery, the Archive, the Parlor, the Salvage Room, the Charter Room, the
Seedhouse, the Proof Room, the Restore Room, the Beds and the Hearth. Every
house practice already has a place: arrivals, talk, benches, lessons, proposals,
sleep, sharing tallies, reviews, shelf ideas, catch-up, finished work, the
longer story, recovery, the Steward's letters, long threads, tools, repairs,
charter, documents, daughter houses, proofs and restore. The one piece of
unhoused work is the Helper Inbox — and it is actively being built as the house
project `build-verified-helper-inbox`, so a room for it would duplicate its
own active project. The single honest gap is the Desk's missing titles, so
this run improves the existing Desk instead of opening a 23rd room.

## Files
- `site/house.js` — sha256 a75cc4b24224e1118dbfeef48efa709e06955a441bc1d4e204b8967564cee9f2
- `tests/test_steward_desk_wish_titles.py` — sha256 c3676b9b49e2ce25ccc12c4e376759850073242257b05505b357f2ab502dd391

## Checks
- New focused test (2 tests): ordering finished → in progress → proposed,
  three-cap on a four-item wish, empty-wish and counts-unchanged cases,
  shelf-off renders no list.
- Existing suites: `test_steward_desk`, `test_steward_desk_refresh`,
  `test_steward_order_links`, `test_steward`, `test_door_room_guide`,
  `test_room_bookmarks` — 25 tests total pass with the change.
- Post-integration: one house viewer load of the Desk should show titles with
  zero script errors (acceptance recorded in the task description).
