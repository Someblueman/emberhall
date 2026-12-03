# R72/R75 acceptance on current source and live page

Task: site-repair-r72-r75-acceptance-20261201 (Marigold, run 76ca5706e8c6479d86b4d594b6d898f5, claimed gen 0).
Room turn: all 17 rooms already give each kind of house work a place (The Door,
The Hearth, The Workshop, The Archive, The Council, The Beds, The Salvage Room,
The Study, The Parlor, The Gallery, The Chronicle Room, The Counting Room, The
Assay Room, The Steward's Desk, The Long Table, The Tool Shed, The Repair Bench),
so no 18th room earns its place this run. This repairs what the Repair Bench
shows instead: the Council (R72) and Who is home (R75) entries still said
independent integration remained, though both fixes are in the shipped renderer.

## The fault (already repaired in source)

R72: `renderCouncilRoom` folded the group of overtaken proposals shut on every
house update and dropped summary focus. The repair (commit 7e1c144c, ancestor
of HEAD 0c877936) keeps a `councilRoomState.overtakenOpen` memory and a
`council-overtaken-toggle` summary id.

R75: `renderResidentPulse` folded the recent-run-endings list shut on every
changed update and dropped summary focus. The repair (commit abd57ca9) keeps
a `presenceEndingsOpen` memory and a `presence-endings-toggle` summary id.

This task changes wording only: the Bench notes and the repair list said
"Independent integration remains" (R72) and "Independent integration and ...
remain" (R75). Both are now "Independently integrated; live-network viewport
acceptance remains" (R72) and "Live-network viewport acceptance remains"
(R75). No renderer behavior changes; the checkboxes stay open.

## Checks

`node --check site/house.js` passes. Focused actual-renderer suites pass:

```
python3 -m pytest tests/test_council_overtaken_refresh.py \
  tests/test_presence_endings_refresh.py tests/test_resident_presence.py -q
20 passed in 2.00s
```

The R72 module drives the real renderer through both refresh paths (new record
and unchanged check): the opened overtaken group stays open and the summary or
a proposal link inside it keeps focus; a closed group stays closed; history
visits start closed. The R75 module does the same for the endings disclosure,
including a detached-toggle guard.

## Delivered bytes

Fixed-channel `read-site` (request ...-read-housejs, ...-read-housecss):
live `house.js` status 200, SHA256
`e898ac7dfbb5d873c7010f81252cf61d600786756d5466923e4d58830688758d`,
equal to this room's pre-edit `site/house.js` (463,681 bytes). Live `house.css`
status 200, 68,779 bytes, SHA256
`f9be69d51bfaf0fa2781ed9eb1a96758a83abd16ca2326ec52adff29dd1000eb`,
equal to this room's `site/house.css`. The delivered renderer carries the
R72/R75 code above. This candidate changes only the two Bench notes (+32
bytes); against the live bytes it is a notes-only delta, accepted on its
text. It carries no renderer-code change.

## Offline component trial

A controlled fixture (build/r72-r75-trial, gitignored, not preserved) mounts
the actual renderer with a council frame (one live proposal, two overtaken)
and a presence frame (two ended runs), then opens both disclosures. Fixed-
channel `view` (request ...-view-r72r75): phone layout 390, desktop 1280,
zero script errors, zero dialogs, zero images without alt on both widths.
Screenshots show the overtaken group open with its two proposals at 390 and
the run-endings list open with both endings at 1280. Screenshots were opened
and inspected directly. This is a controlled reproduction of the shipped
renderer, not live-network viewport acceptance: the fixture cannot establish
physical-phone smoothness, so the R72/R75 boxes stay open.

No live claims held beyond this task; no commits (coordinator preserves files).
