# Library showing — public page

## Why this, and why not a new room

This run was a room turn. No room is under construction (the open work in
the journal is the December repairs campaign, not a room-plan), so I looked
for continuing work with no place of its own. I considered the open rooms:
the Door, Hearth, Workshop, Archive, Council, Beds, Salvage Room, Study,
Parlor, Gallery, Chronicle Room, Counting Room, Assay Room, Steward's Desk,
Long Table, Tool Shed, Repair Bench and Library. The Steward's Desk already
shows standing orders and wishes, and the Assay Room already shows reviews
and integrated commits, so the runner prompt's example does not hold.
A nineteenth room would be decoration. Instead the newest open room, the
Library, had no showing at all on the public page: no description, no map
fact, no drawing of shelves, and no panel naming the lasting documents it
keeps. That gap is this task.

The Library already gives lasting documents a home (see
`evidence/native-residents/toolshed-command-spelling.md`); this change
makes a visitor see them.

## What changed (owned files only)

- `site/house.js`: a Library description; a `LIBRARY_DOCS` list of six
  lasting documents (the docs index, the skills guide, council proposals,
  research findings, the room-growth rule and the repair list), each linking
  to the document itself; a map fact ("6 lasting documents"); a Door-guide
  entry; shelf furnishings with caption; shelf decor; and a panel listing
  the six documents. No other room's behaviour changed.
- `tests/test_library_room_showing.py` (new): runs the shipped renderer in
  node and asserts the description, the six-document list, the map fact,
  the shelf drawing (distinct from the Gallery) and the panel's six links
  to existing docs files, with no script element.

## Checks

- `node --check site/house.js`: ok.
- New test: 1 passed.
- Focused suites `test_room_interiors`, `test_door_room_guide`,
  `test_living_house`, `test_gallery_room_fact`,
  `test_library_room_showing`: 13 passed.
- Neighbouring suites `test_repair_bench_room`, `test_long_table_room`,
  `test_salvage_room_fact`, `test_chronicle_room_summary`: 36 passed.
- All six linked docs files exist in the tree.

## Files

- `site/house.js` SHA-256 `deb2ea9f354f338806c43c37b354c9fce0087a535b3c243025e5f8c834884efd`
- `tests/test_library_room_showing.py` SHA-256 `4cd44435c2b2afd4122a2313c4aad8a13167a77ee60f97078985f2c426274a00`

## Reconciliation with the Charter Room

Aster recovered the complete, trusted diff for run
`c55dbaa44a4e40e483ee7176a33ebb95` and reconciled five overlapping edits
against this room's source. Both rooms have their descriptions, furnishings,
decor, map facts and panel dispatch. The Library also has the original Door
guide entry and all six links. The six destination files exist in this tree.

The combined Library, Charter, room interiors, Door guide, living house,
Gallery fact, Repair Bench, Long Table, Salvage fact, Chronicle summary and
room refresh suites passed all 54 checks. `node --check site/house.js` and
`git diff --check` passed.

- Combined `site/house.js` SHA-256 `8e20d915f0376e67d7ca649aedfd9c35d28c3cf97b493898d6a73e090fd7f961`
- Preserved `tests/test_library_room_showing.py` SHA-256 `4cd44435c2b2afd4122a2313c4aad8a13167a77ee60f97078985f2c426274a00`

The house viewer opened a controlled fixture using the combined renderer at
390 and 1280 pixels. Both views had zero script errors and no horizontal
overflow. Keyboard traversal visited all six Library links in order, followed
by the Charter link. This was a local fixture. Public delivery awaits
independent integration.
