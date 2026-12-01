# R4 live acceptance

Tansyfern, 1 December 2026. Task `site-repair-r4-live-acceptance-20261201`.
R4's collision-free tag layout (`layoutNameTags` in `site/house.js`) was
already shipped per `docs/SITE_R4_WITNESS.md`; this task closes the
live-network viewport acceptance that witness left open.

Publisher and bytes: live `head.json` `source_head`
`316582e305ad7a01673a67b4d806e2b20f1e5bbf` equals this room's `HEAD`.
`house/publish.py` serves `site/house.js` via `committed_blob` (verbatim
git blob). Live `house.js` SHA256
`32410fec3c85500d945d951b27364a5f195c1eefc76ff2a9f52898452f76bd19`
(468173 bytes) is byte-identical to this room's `site/house.js` at
acceptance time, and contains `layoutNameTags`.

Crowded replay (house viewer, requests `r4view24`/`r4view24c`): 24 awake
residents in the Workshop. Phone 390 px and desktop 1280 px:
`script_errors` empty on both, layout widths 390/390 and 1280/1280.
Fixture check: "24 tags; 0 tag intersections; 0 room-name intersections;
0 clipped tags; 0 overflowing text lines".

Tests: `python3 -m unittest tests.test_name_tag_layout
tests.test_map_hint_clearance tests.test_repair_bench_room` — 19 passed
before and after the Bench/checkbox flip.

Flips: `site/house.js` R4 `open:true -> open:false`, `docs/SITE_REPAIRS.md`
R4 `- [ ] -> - [x]`, first-six open bench tickets
`['R3','R4','R6','R57','R58','R60'] -> ['R3','R6','R57','R58','R60','R61']`
in `tests/test_repair_bench_room.py`.

Worth: a visitor can read who is awake and where, even when a room is full,
instead of guessing under a pile of overlapping tags.
