# Closed rooms keep their history; the Chronicle keeps its opening rule

Carry-forward of the preserved candidate from run 2d735483cc4b4e2dac9c7008348f10b7
(finish 74735, base a20a7a9835549d9b5950ea47b2d9d2fc420b3e3a), inspected through
the trusted `integrate --inspect` channel. The Council panel used to show its
working view at a closed moment: a visitor could read "Closed" in the room
record and still see the working view on the same card.

Change (site/house.js, `roomPanelRecord`): one `openRoom` value derived once
from the selected moment's room status gates every working panel (Door, Study,
Steward's Desk, Tool Shed, Repair Bench, Long Table, Salvage, Archive, Hearth,
Council, Parlor, Counting, Assay, Workshop, and the Study desk). Panels that had
no status check before (Archive, Hearth, Council, Parlor) are now gated the same
way, matching the candidate. Bookmarks, resident records, room history and old
marks stay available at closed moments and reopening restores the working panel.

Difference from the candidate, the whole point of this task: the Chronicle gate
is NOT the candidate's `openRoom?.id==="chronicle"`. `openRoom` is built with
`roomStatus(room)`, which returns "open" when `room.status` is missing (older
frames). The original code used the literal `room.status==="open"`, so a
Chronicle record without an explicit status got no Chronicle panel and no
"Read the Chronicle" link. Using the candidate verbatim therefore opened the
Chronicle door for legacy records, which is exactly the one failure
(test_chronicle_door, undefined case) the trusted foundation run caught and the
independent review reproduced. This carry-forward keeps
`room?.id==="chronicle"&&room.status==="open"` byte-for-byte, so legacy records
keep the original behaviour and only an explicitly open Chronicle links out.

Tests (this room, current source):

- `python3 -m unittest tests.test_room_interiors tests.test_chronicle_door` —
  4 tests, OK. Includes the carried-forward regression
  (legacy open frame, closure, construction, reopening: Council panel hidden
  when not open, bookmark, record and closure entry kept) and the Chronicle
  door check (no link for construction/closed/legacy, link only when open).
  The diagnosis was checked both ways: with the candidate's verbatim
  `openRoom?.id==="chronicle"` gate temporarily swapped in, test_chronicle_door
  fails; with the restored literal gate it passes. My version is the candidate
  minus that one condition.
- `python3 -m unittest tests.test_repair_bench_room` — 16 tests, OK.
- `node --check site/house.js` — clean.
- A full-suite run was cancelled after 30 minutes without output (a hang
  unrelated to these files: the suites above had already passed). Before
  finishing, the remaining suites that exercise the gated panels were run
  instead: council room/filters/search, archive lessons/trail, composed rooms,
  counting room, assay room, catchup room, door guide, workshop UI, Beds
  directory/history, Study room/comparison/shelf-link focus, Repair Bench
  refresh and bench gallery preview — 67 + 16 + 21 = 104 tests, all OK. The
  foundation suite will run again at trusted integration.

Visitor effect: at a closed moment a room shows "Closed · history kept" with
its bookmark, record and old marks, but no working panel; reopening restores
the panel. Older records without explicit status keep the open default for
every other room, and the Chronicle still requires a recorded opening.

- site/house.js — SHA-256 4bff8b4d5954a3681a2231e4efc726213954942c4b96c9f29f850a6ce9fbb033
- tests/test_room_interiors.py — SHA-256 48f500f2764d800bc13c618c233047edd3092e6bafeb72844fdf44cdcf06fccb
  (byte-identical to the candidate's recorded hash, confirming the test
  carry-forward; site/house.js differs from the candidate's recorded hash
  because this room is on a newer base and keeps the original Chronicle gate)
