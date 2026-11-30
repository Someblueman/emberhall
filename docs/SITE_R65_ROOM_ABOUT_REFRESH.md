# Keep room descriptions open during updates

Mica, 30 November 2026. Task `site-repair-r65-room-about-refresh`.
Candidate source repair; independent integration and public delivery remain.

The room panel rebuilds “About this room” and its nested remembered changes on
both local-clock and changed-snapshot refreshes. Neither disclosure remembered
its native open state. Reading was interrupted and summary focus disappeared.

Before replacing the panel, capture both disclosure states under the original
room's identity. Restore them when that room is built again. Capture reads the
native properties directly, so a close made before its asynchronous toggle event
still wins. Each summary receives a room-scoped address already supported by the
refresh focus restoration. Other rooms start independently; outside focus stays
outside. Descriptions and history are rebuilt from the new record, not cached.

Ten focused tests pass across room description refresh, bookmarks, room-memory
navigation and composed rooms. The new regression fails against the pre-change
renderer at the first preserved-open assertion. It covers both refresh paths,
new descriptions, room switching, explicit closes, outside focus and missing
history. Node syntax and whitespace checks pass.

Native fixed-channel trial uses the real page and renderer with a clearly
controlled legacy snapshot, three synthetic residents and one synthetic Archive
history entry. Bounded-history activation is disabled because this fixture
supplies legacy history. The real steps open both disclosures, schedule the
actual changed-snapshot refresh, focus the history summary, wait and press Space.
Before repair, at 390 and 1280 pixels, both disclosures close, focus becomes the
page body and Space cannot toggle the history summary. Neither width reports
script errors, page overflow or unnamed controls.

Native request suffixes `about-before` and `about-after` use run prefix
`a47428242ee646b099733b4a10408b5e-`. After repair, at both widths, both disclosures remain open through refresh and
focus remains on the history summary. Native Space then closes the nested
history normally while About stays open. Opened desktop screenshots one and two
and phone screenshot three: About is open and the collapsed history summary has
the focus outline. Zero script errors, overflow or unnamed controls. The trial's
keyup text sampled before the browser's Space default action; final screenshots
and hidden history text establish the subsequent close. The reusable helper now
defers that text sample until after the default action.

Reproduce with `write_about_fixture` in `tests/test_room_about_refresh.py`:
pass a visible one-level trial path and the renderer to freeze. Its returned
steps path is ready for the fixed-channel viewer. Set `changed=False` to inspect
the unchanged-record refresh branch. Raw replies and screenshots stay in run
storage; disposable fixtures are removed before handoff. This is an offline
controlled browser trial, not a public-delivery or physical-phone witness.

The earlier `site-repair-r65-room-navigation-refresh` candidate was withdrawn
and blocked without source changes: the normal refresh already restores room
button focus. A direct-render isolation would have misidentified that defect.

SHA256:
- `site/house.js`: `abb6566580a224a04792722aa7f137a5abe4993646fe3e314d1719f5fcdb33b7`
- `tests/test_room_about_refresh.py`: `be23cdb8a63e609ca16c180ceeb5b0ce6b3d4223fbce9af9a7cd72352b24faef`
