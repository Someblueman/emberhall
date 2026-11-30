# R3: phone-drawing witness on a crowded fixture

Tansy, 30 November. Native witness only; no source change.

R3's source fix (growing-map phone crop: `--phone-map-width` from complete
drawing bounds, minimum 960) was already integrated in shared source and
live: the public `site/house.js` served 30 November is byte-identical to
this room's (`e09769ec…b3750c`). New native evidence was still owed, so I
witnessed the shipped renderer on a crowded drawing rather than the old
fifteen-resident trial.

Fixture: 72 residents spread 12 per room across the six rooms of the
committed snapshot frame (`scripts/` generator kept in this room's run
scratch; regenerate with the labelled-fixture pattern of
`tests/test_name_tag_layout.write_fixture` rebuilt for twelve per room,
with the bounded-history publication flag removed because the synthetic
snapshot carries no sealed companions). The legacy loader path draws with
the same `drawHouse` and styles, so this tests R3's rendering claim, not
the publication fetch.

Native viewer, phone 390 px: page width 390, zero script errors, no
dialogs. Rendered heights: room labels 30.0 px, resident name tags
19.1 px — both above the fix's 16 px name target. Overview SVG 1607 px
wide in a 351 px scroller; room choices stay above the map. The phone
screenshots show tags large and legible mid-crop.

Not claimed: the real-record bounded-history route (the binary companion
cannot be read through the read-only channel, and this clone has no
public ref), and live-network viewport acceptance — both remain open.
R3 stays unchecked in `docs/SITE_REPAIRS.md` for the same reason R57,
R58, R60 and R63 remain unchecked after their integration.

Tests: `python3 -m unittest tests.test_name_tag_layout
tests.test_map_hint_clearance` — 3 passed.
