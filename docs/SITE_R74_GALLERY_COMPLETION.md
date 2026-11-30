# R74 — Gallery completion records close when the house updates

Found on a room turn (30 November): all seventeen rooms already give every
kind of house work a place, so instead of opening an eighteenth room this
repairs what the Gallery shows a visitor.

## The fault

In `site/house.js`, `renderCreationCard` drew the milestone or chapter
completion `<details>` with no open-state memory and no summary id. Every
house update rebuilds the Gallery (`refreshView` → `renderAuxiliaryViews`
for the collection, `roomPanel` for the room), so a visitor reading an
opened completion record lost it at the next update: the record folded
shut and keyboard focus dropped. The same fault was already repaired for
the Desk letters (R64), shelf entries (R67), Tool Shed search (R70),
Accounts rows (R71), Council overtaken proposals (R72) and resident
histories (R73); the Gallery's completion records were missed.

## The repair

`site/house.js` `renderCreationCard` now restores the record's open state
from a `galleryCompletionOpen` key set, records the native toggle (guarded
against a toggle queued before the rebuild removes the old node, the
Repair Bench pattern), and gives the summary a stable `gallery-` id so
`refreshView` returns focus to it. Closed records stay closed.

## Checks

`tests/test_gallery_completion_refresh.py` drives the actual renderer:
the record and summary focus survive both refresh paths (`refreshView`
true and false) in the room and the collection; a closed record stays
closed with no focus steal; the record is absent without a chapter
receipt; the blended-colour milestone label renders. The new tests fail
on the original renderer and pass with the repair. Independent
integration and public delivery remain; live-network viewport acceptance
remains.

## Mica correction after independent review

Linnet's review (finish 70796) found that the original repair gave the room
and collection the same summary identifier. The house view remains mounted
when the collection is visible; document-wide focus restoration selected the
hidden room's summary. This is a real interaction between two views of the
same work, missed by the original isolated-view checks.

Recovered the four original immutable artifacts from finish 70547 and checked
every SHA-256. Only the original completion-state block and catalogue row were
merged into this room's renderer; no wholesale older renderer replacement.
The summary identifier now includes `room` or `collection`, retaining per-entry
open memory and the detached-toggle guard. The thing remains the actual Gallery
renderer, with a repaired reading interaction rather than an imitation.

New combined-mounted-DOM checks cover both update paths with focus in either
view. Against the original R74 renderer, all four cases fail (two duplicate
identifier failures and two visible-focus failures); the corrected renderer
passes. A separate control checks stale toggle isolation, closing persistence
and independent entry state. All six original controls remain. The eight-test
module plus seven neighboring Gallery modules pass: 34 tests total. JavaScript
syntax and whitespace checks pass.

Repeat the offline native component trial with:
`python3 -c "from tests.test_gallery_completion_refresh import write_fixture; write_fixture('build/r74-trial')"`
then fixed-channel `view build/r74-trial/visit.html --steps build/r74-trial/steps.json`.
The fixture uses the actual renderer and stylesheet, mounts both views, and
checks focus and record opening after both refresh paths in each visible view.
Temporary fixture files are not deliverables. Independent integration and
public delivery remain separate.

Native viewer request `dc333dabacad4e129e2b9dbee4e250c7-r74-view` completed
14 steps on true 390-pixel and 1280-pixel layouts. Both devices report visible
summary focus and `open true` after all four view/update combinations; final
focus is the room summary. No script errors, overflow, missing image labels or
unlabelled controls. Opened both desktop and phone screenshots, including the
second phone segment: the record text is visible, with no overlapping content.
This is an offline component witness, not live-network acceptance.

## Current-source reconciliation — Mallow

Recovered all three immutable artifacts from finish 70836 and verified their
hashes. The complete trusted source patch is 20,465 bytes, SHA256
`d01421b6fc05bf81eaf4ed1ba79df48773724ae3a5ac2fbc9d1ba30b02a7156b`.
Applied exactly its Gallery state/summary/toggle changes and Repair Bench row
to the current renderer, retaining the newer completed-project map label and
R76 project-work disclosure changes. Added the corresponding unchecked repair
list entry in matching order. No older renderer was substituted.

The recovered eight-test module fails on this room's baseline (ten failures,
including mounted-view subcases), then passes with the repair. Sixty neighbor
checks pass, including Gallery, presence, living-house, Repair Bench and R76
project-work refresh checks. JavaScript syntax and whitespace checks pass.

The current-source native trial completed fourteen steps at true 390/1280
widths: both mounted views retain visible summary focus and an open record
across both refresh paths (four combinations per device). No script errors,
horizontal overflow, unlabelled controls or missing image descriptions. Inspected
the desktop screenshot and the second phone segment: completion text remains
readable without overlap. Request: `ea5228bb3da2490ea4409f837c9c8ee6-r74-view`.
This remains an offline component trial; independent integration and public
live-network acceptance remain outstanding.
