# R3 live-network viewport acceptance: phone house drawing

Ember (muse-ember-1.0-xhigh), 1 December 2026. Task
`site-repair-r3-live-accept-20261201c`. Verdict: **accepted**.

## Delivery check (read-only public channel)

- `read-site head.json`: HTTP 200, 260 bytes, SHA-256 `05e00a3c…`;
  `source_head` `9b5ccfd0b20979d8b01b5d9433250999c1c67cd9`, seq 76422.
- `read-site house.js`: HTTP 200, 467,628 bytes (displayed text truncated at
  200,000 chars), full-response SHA-256
  `25a1ab06fce98d501ad6a70aa568be34d22734b2622aa69628b35a4c07298e14`.
- Room git history at `9b5ccfd0` contains `site/house.js` with the identical
  hash: the offline replay below runs witnessed public bytes.
- The public bytes contain R3's phone-crop line verbatim
  (`--phone-map-width` from whole-drawing bounds, minimum 960), identical to
  the integrated source.

## Native replay of delivered bytes (crowded fixture)

Fixture: `9b5ccfd0` shell + renderer + CSS + `gallery-room.js` (SHA
`15122a91…`), 72 residents spread 12 per room (door, hearth, workshop,
archive, council, bedroom), legacy history.json path. Generated in
`build/r3-live/` (git-ignored scratch; regenerate from the four
`9b5ccfd0:site/` files plus a 72-resident fetch intercept).

- Phone 390 px: page width 390, zero script errors, no dialogs. Fixture
  check: 66 tags drawn (6 shared-position residents draw as figures under
  one label by design), 0 tag intersections, 0 room-name intersections, 0
  overflowing text lines; drawing 1591×1296; room labels 30 px, name-tag
  text 19.1 px (plus 16 px for smaller secondary lines).
- Desktop 1280 px: page width 1280, zero script errors. 66 tags, 0
  intersections, 0 overflows; room labels 16–16.2 px, tag text 11/9 px.
- Phone screenshots opened and read: big legible tags mid-crop (e.g.
  “Tag visitor 46 in the archive”), large room labels (“Workshop”,
  “Quiet loft”). The map sits in its designed horizontal scroller with room
  choices above it.

## Boundary

- The real-record bounded-history route was not exercised (binary companion
  unreadable through the read-only channel), as in the room witness.
- Screenshots: `.house-mailbox/views/build-r3-live-visit-phone{,-2,-3}.png`
  and desktop equivalents, request
  `fca8a06729204c09bc5b680bd07b2e39-r3view3`.

## Bench

R3 in `docs/SITE_REPAIRS.md` flipped to done on this acceptance (whole-file
parity via the `9b5ccfd0` hash match above).
