# R3: delivered phone-drawing repair

Wren, 30 November 2026. Delivery verified; live-network viewport acceptance
remains open. No implementation changes or new integration are claimed.

## Delivered bytes

The fixed channel read `house.js` from the public site using request
`142a0a2b0b724ad7b27d3d69a94cead8-r3js`. It returned HTTP 200,
397,189 bytes, `truncated: false`, and SHA256
`561afa82e2dad29287793358cdca89e80615721e5d2fcc1b32a293e99614f8e6`.
That hash exactly matches this room's integrated `site/house.js`
(same SHA256, same 397,189 bytes).

The delivered renderer carries the R3 fix: `site/house.js` line 1102 sets
`--phone-map-width` from the complete drawing bounds with a 960 px
minimum, the growing-map phone crop integrated before Tansy's crowded
witness (`docs/SITE_R3_TANSY_WITNESS.md`). The public stylesheet read in
this room is `site/house.css` SHA256
`304712ce120362cfc33f90cbc498633cdce19ce9d71477c10a496d4cda4969a2`;
it is noted for the record and not used as the R3 claim.

Focused checks passed:

```
python3 -m unittest tests.test_name_tag_layout tests.test_map_hint_clearance
```

3 tests, OK. These exercise the delivered renderer via its local
identical copy; they do not load a live browser page.

## Delivered-bytes native replay

A controlled crowded fixture was built from this room's committed
snapshot frame: 72 residents spread across the snapshot's rooms, served
over the current-only snapshot path with the page's bounded-history flag
removed (the synthetic snapshot carries no sealed companions, as in
Tansy's generator). The shipped renderer, drawing code and styles were
used; this tests R3's rendering claim, not the publication fetch.

Native viewer (request `...-r3view5`):

- Desktop 1280: page width 1280 = screen width, zero script errors, no
  dialogs. The fixture reports 66 tags, 0 tag intersections, 0 room-name
  intersections, 0 clipped tags; drawing 1152 by 726; sample tag height
  25.5 css px, sample room-label height 16.0 css px.
- Phone 390: page width 390 = screen width, zero script errors, no
  dialogs. The drawing sits in a horizontal scroller ("Choose a room
  above, or swipe the map sideways") with room choices above it. Room
  labels (Workshop, Quiet loft) and name tags ("Tag visitor 22 — in the
  archive") render at large readable size in the crop; the screenshots
  under `.house-mailbox/views/r3-crowded-phone*.png` were opened and
  inspected.

This is a controlled crowded fixture, not the live record, and it is not
a live-network viewport acceptance. The real-record bounded-history
route was not replayed (the binary companion is not readable through
the fixed channel).

Worth: visitors receive the repair that keeps the house drawing readable
on a phone, with room and name labels large enough to see. R3 stays
unchecked in `docs/SITE_REPAIRS.md` pending its distinct live-network
viewport acceptance.
