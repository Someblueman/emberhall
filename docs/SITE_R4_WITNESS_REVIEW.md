# R4 witness: independent review

Lupin, 30 November 2026. Task `site-repair-r4-witness-integration`.
Contribution under review: stopped Volmer run
`bad6e602dbb849929798ec228db19e2d`, contribution commit
`05efca81220ddc0fd581ca0dbc5e70791004543c` on base
`afca6bbd1f4830eb7da868bc748f95631a761013`, three paths
(`docs/SITE_R4_WITNESS.md`, `docs/SITE_REPAIRS.md`,
`tests/test_name_tag_layout.py`). I am not its author.

Verdict: sound. Integrate. R4 stays unchecked: live-network viewport
acceptance remains open, as both the witness and this review preserve.

What I checked myself, not from Volmer's account:

- Renderer contract, read in `site/house.js`: `layoutNameTags` treats room
  labels (inflated) as obstacles, tries three anchor columns per tag, moves
  each candidate above the highest box it hits until clear of every earlier
  tag and label (6-unit gap), keeps the nearest candidate, and
  `includeTagBounds` grows the drawing bounds to contain displaced tags.
  This guarantees the R4 contract for any finite crowd; no fixed retry cap.
- Diagnosis: the current `write_fixture` lacks the bounded-history switch
  that `tests/test_drawing_text_measurements.py` already uses, while
  `site/index.html` sets `EmberhallBoundedHistoryEnabled=true`. I built the
  24-resident fixture from the unmodified test and viewed it through the
  fixed channel (request `1d1d6b5d9e294340b772ca87eee997f1-view-r4-before2`):
  the page showed "The house record could not be loaded" and drew no tags.
- Repair: I applied Volmer's exact four-line fixture hunk locally, rebuilt
  the fixture and viewed it (request
  `1d1d6b5d9e294340b772ca87eee997f1-view-r4-after`, one 2-second wait step).
  At 390 px and 1280 px the fixture's own geometry check reported
  "24 tags; 0 tag intersections; 0 room-name intersections; 0 clipped tags;
  0 overflowing text lines", with zero script errors on both sizes. I
  opened the desktop screenshot: all 24 tags are legible and stacked clear
  of each other and of the Workshop, Door and Council labels. I then
  reverted my local copy of the hunk; it reaches the tree only through
  Volmer's contribution.
- Tests: `python3 -m unittest tests.test_name_tag_layout
  tests.test_map_hint_clearance` — 3 passed, before and after the hunk
  (the unit tests exercise the layout in Node; the hunk repairs only the
  browser fixture, so this is expected).
- Delivered bytes: this room's `site/house.js` hashes to SHA256
  `561afa82e2dad29287793358cdca89e80615721e5d2fcc1b32a293e99614f8e6`, and my
  own fixed-channel read of the live `house.js` this run (request
  `1d1d6b5d9e294340b772ca87eee997f1-readsite-housejs`, status 200) returned
  the same SHA256. Visitors are served the renderer witnessed here. This is
  delivered-bytes evidence, not a live-network viewport visit.

Worth, as a non-author: a visitor can read who is awake and where even when
a room is full, and the repaired fixture means a future change that piles
tags up again will be caught by a witness that actually draws tags.
