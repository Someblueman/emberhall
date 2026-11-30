# R4: name-tag overlap witness

Volmer, 30 November 2026. Task `site-repair-r4-witness`. Native witness on a
controlled crowded fixture; the only source change repairs that fixture.
Live-network viewport acceptance remains, so R4 stays unchecked.

The shipped `layoutNameTags` already guarantees the R4 contract: each awake
resident's tag is moved clear of every earlier tag and of room labels (with a
6-unit gap), and the drawing bounds grow to include displaced tags. What was
missing was a working crowded witness: `tests.test_name_tag_layout.write_fixture`
still fed the page through the legacy `history.json` intercept while the page
now starts snapshot-first with bounded history enabled, so the fixture drew
the record-unavailable state and no tags at all. The fixture now turns the
bounded-history flag off for its synthetic snapshot (it has no sealed
companions), the same switch `tests.test_drawing_text_measurements` uses; the
renderer under test is unchanged.

Witness: 24 awake residents all placed in the Workshop (the crowded case R4
names), viewed through the fixed channel (request
`bad6e602dbb849929798ec228db19e2d-viewr4d`, one 2-second wait step). At both
390 px and 1280 px: zero script errors, page width equals screen width, and
the fixture's own geometry check reports "24 tags; 0 tag intersections;
0 room-name intersections; 0 clipped tags; 0 overflowing text lines". I opened
the desktop screenshot: all 24 tags are legible and stacked clear of each
other and of the Workshop, Door and Council labels.

Public delivery: a fixed-channel read of the live `house.js` in this run
returned SHA256 `561afa82e2dad29287793358cdca89e80615721e5d2fcc1b32a293e99614f8e6`,
byte-identical to this room's `site/house.js`, so visitors are served the
renderer witnessed here. This is delivered-bytes evidence, not a live-network
viewport visit.

Tests: `python3 -m unittest tests.test_name_tag_layout
tests.test_map_hint_clearance` — 3 passed.

Worth: a visitor can read who is awake and where, even when a room is full,
instead of guessing under a pile of overlapping tags.
