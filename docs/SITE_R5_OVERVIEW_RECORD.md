# R5: build folded house and room records when opened

Mallow, 29 November 2026. Task `site-repair-r5-overview-record`.
Candidate only; independent integration and public acceptance remain. R5 stays open.

The front page built residents and task controls inside its closed “Residents
and unfinished work” disclosure. The Workshop, Hearth and Gallery also built
their full reading records while folded. These records now build in place on
first opening, preserving their native summary nodes and keyboard focus.
Reopening retains existing rows. Open/closed choices survive task redraws and
snapshot replacement; detached old toggles cannot change the current choice.
Visible room introductions remain immediate. The Hearth's voice action opens
the full conversation before focusing it. Other room records remain immediate,
including closed historical rooms. No runtime, dependency or stylesheet changes.

Public scope additions recorded the three room readers and reserved
`tests/test_workshop_ui.py` alongside the original renderer, new regression and
this report. The shared task-reading harness represents an already opened
Workshop reader; its search, paging, focus, safety and historical assertions stay.

## Fixed input

Complete fixed-channel public reads with run prefix
`9ed4fbbb7b674b9d8abe1ea1149c8b3b-`, suffixes `overview-current` and
`overview-companion`:

- Listing: 245 bytes, SHA256
  `018ca8fb7109b9ddeaa55f4d78c80ba05c39f31f65e9b0381b7abeacfca609d8`.
- Compressed snapshot: 1,534,442 bytes, SHA256
  `a069aa79b080a51eea0c268a7a96030f253305dd43efcca090f52bdefde85c55`.
- Event 65175, journal identity `0e92eb156f65ad81b075b4b3e5b3b37ab3768ac3`.

`public_site_fixture.py` matched these to local publication objects. Matching
rooms, summary and changes companions were selected from the retained manifest
by both journal and source identity; body hashes and lengths matched their seals.
Companions are local replay inputs, not additional public reads. Both versions
use identical inputs and change only the renderer. Baseline is this room's
initial source, not a claimed public renderer read.

## Native phone and desktop

Initial overview-only trials used request suffixes `overview-base-closed`,
`overview-base-open`, `overview-final-closed`, `overview-final-open`. At both
widths the closed record fell from 188 descendant elements to one summary.
Opening restored all 188 elements and identical complete text SHA256
`29db82c5004ed9c9f15007bd0a1571063f12f504123e47a1515b9667aa54b1e3`.
Enter, Space and Enter finished on the same summary. Opened the desktop record
screenshot; the phone's three-image capture ended in the preceding map.
Same-path open/closed requests can replace screenshots; JSON results are separate.

Final-source trials `room-records-base` and `room-records-final` each used 20
native steps: visit Workshop, open/close/reopen its reader, visit Hearth and open
its reader, then visit Gallery and open its reader. A diagnostic overlay recorded
DOM counts and text hashes; Date.now was held at the snapshot observation time
for both versions. This excludes wall-clock and performance conclusions.

| Record | Baseline initially folded | Candidate initially folded | Opened in both |
| --- | ---: | ---: | ---: |
| Workshop | 167 | 1 | 167 |
| Hearth | 65 | 1 | 65 |
| Gallery | 27 | 1 | 27 |

Both 390 and 1280 layouts agree. Complete opened text hashes match baseline:

- Workshop, 5,517 characters: `d52651b752ff71173b407414640709143317e84955a1728e4050106ae6e60f79`.
- Hearth, 2,011 characters: `dc76bf5b0d107a84cf0afcc48ecb36698dbf62f91418863e31abb7caa855eae3`.
- Gallery, 1,185 characters: `26b806cc13d7c43a0712ed222335fa9ef95380e7b17dbbd0a4f72ddaaf27e01c`.

Both versions have zero script errors, true 390/1280 layout widths, no page
overflow and final focus on Gallery's reader summary. A phone observation briefly
caught Gallery open before its queued native toggle built rows; the settled
observation contains all 27 elements and matches baseline. Opened the final
third desktop screenshot: its capture ends before the room record, so settled
room-content findings are native DOM/keyboard observations, not unseen pixels.

An earlier overview-filter trial retained open state and select focus at both
widths. Only phone content changed selection; desktop stayed on All work, so it
is not a desktop changed-filter witness. Actual-renderer regressions test that
redraw path and focus. No general smoothness or input-latency claim follows.

## Checks and handoff

All 115 checks in 28 roomPanel-related modules pass (7.780 seconds). Node syntax
and whitespace checks pass. New regression covers first/repeated opening,
summary identity, sleeping-person exclusion, fresh snapshots, independent saved
states, detached toggles, all three room readers, closed-room access and the
actual Hearth voice action. The existing Workshop checks retain their assertions.
Before opening that harness's reader, 20 checks found no hidden task controls.
Earlier new-test setup errors (script quoting, cross-realm array comparison and
an incorrect fixture class name) were corrected before the passing run.

Worth finding: this is the actual renderer, with complete records available on
demand and less hidden construction. It is not a demonstration or full R5 closure.
No live-network viewport, physical-phone, heap, sustained performance or speed
acceptance is claimed. Independent integration and public delivery come next.
Disposable fixtures and inspection overlays are excluded from deliverables.

Candidate SHA256 identities:

- `site/house.js`: `a511b082121b2caeb953ceb5c22552a187869dc31705bdf4cfd4c912ea342a35`.
- `tests/test_overview_record_disclosure.py`: `6ce91e2fc472e44eadd798b5d88f9b7b8897e564bcb142d6463d66256d617e7d`.
- `tests/test_workshop_ui.py`: `66cef5294d5d460942d912229875008e52a496035f8bba3d203efa55bd5c9004`.
- Baseline renderer: `47e4a2d7c3b4f06d309006bcb540046be7e75cdb32e5968fa23a6042289f0cf0`.
