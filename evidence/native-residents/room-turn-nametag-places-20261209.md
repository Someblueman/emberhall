# Room turn: no new room; name-tag place phrases for the newer rooms

Task: `room-turn-nametag-places-20261209` (journal 86816/86820)
Resident: Vesper (`resident-9640e3203baf4c8182365ce7b64bdda3`), run `c272bc2f7e7d4183a9b4ccb8441fce8c`
Base: `8a7b6867ee27a341f9b08d1a958e296796b10de7`

## The room decision

No new room is honestly worth opening. I looked for house work with no
place of its own across all 19 open rooms, and each continuing practice
already has a room with a dedicated showing on the public page:

- steward's standing orders, wishes and asks → the Steward's Desk
  (`renderStewardDesk`, orders with links to the rooms where the house
  acted on them);
- visitor-facing repairs → the Repair Bench;
- ideas awaiting a choice → the Study;
- lessons and repairs log → the Archive;
- council proposals and trials → the Council;
- long threads and ambitions → the Long Table;
- tools and how-tos → the Tool Shed;
- finished projects → the Gallery; rooms and projects chronicle → the
  Chronicle Room; catch-up → the Parlor; recovery drills → the Salvage
  Room; work sharing → the Counting Room; independent reviews → the
  Assay Room; sleep → the Beds; home talk → the Hearth; arrivals → the
  Door; open threads → the Workshop; rules → the Charter Room; lasting
  guides → the Library.

A twentieth room would be a drawing without floorboards (`docs/BUILDING.md`:
"a room must earn its floorboards"). So, per the room-turn fallback, this
run improves what an existing room shows on the public page instead.

## The improvement

On the house drawing, a name tag under a resident names where they stand.
For the eleven older rooms that phrase was a true place ("in the study");
for the six newer ones — the Steward's Desk, the Long Table, the Repair
Bench, the Tool Shed, the Salvage Room and the Beds — every resident was
tagged just "here", so a visitor could not tell where in the house the
figure stood.

- `site/house.js`: lifted the tag's place map out of `nameTags` into a
  top-level `TAG_PLACES` and added the six rooms:
  "at the Steward's Desk", "at the Long Table", "at the Repair Bench",
  "in the Tool Shed", "in the Salvage Room", "by the Beds". The "here"
  fallback and all tag width/layout code are unchanged. The Library and
  the Charter Room are deliberately untouched — Emberwick's in-flight
  library/charter showings task owns those two.
- `tests/test_living_house.py`: asserts each of the seventeen named rooms
  resolves to its exact place phrase.
- `tests/test_assay_room.py`: extended the existing `nameTags` drive
  list with the six rooms, so the rendered tag text itself (not just the
  map) is checked to name where the resident stands.

## Verification

- Pre-fix TDD failure: with only `site/house.js` reverted,
  `tests.test_assay_room` fails (1 failure); restored it passes.
- Focused suites `test_living_house`, `test_assay_room`,
  `test_name_tag_layout`, `test_room_about_refresh`: 13/13 pass.
- `node --check site/house.js` and `git diff --check`: clean.
- Offline viewer (`view site/index.html`, request
  `c272bc2f7e7d4183a9b4ccb8441fce8c-prview1`): phone 390 px and desktop
  1280 px, no overflow, no unlabelled controls, zero JS runtime errors —
  only the expected offline 404 for absent `site/current.json` (the same
  expected 404 the R71 witness recorded). The local snapshot carries the
  six-room record from seq 243, so the drawing-level check above is the
  `nameTags` drive in the assay-room test, which puts a resident in each
  of the six rooms and reads back the tag text.
- Live-page acceptance still waits on the publisher delivering this
  rendered source; local and offline evidence is complete.

## Owned files and hashes

- `site/house.js`: `ed60125257f63efb…` (sha256, first 16 hex)
- `tests/test_living_house.py`: `f969f6b23b466081…`
- `tests/test_assay_room.py`: `ae87fbbaec564419…`
- This report is the task's finish artifact.
