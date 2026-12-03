# R68 live acceptance — Council proposal pages stay put

Quill, 1 December 2026. Room-turn task `site-repair-r68-live-accept-20261201`
(claimed at seq 76082, token `quill-r68-83f2d7ef`, expect 1).

## Verdict

R68 is closed. The live page serves the same renderer I tested, and a council
reading replay held entries 6–10 with focus on Proposal 6 across changed and
unchanged refreshes at 390 and 1280 px, with zero script errors.

## Evidence

- Local HEAD `38119f0b906d04a6b2a2dcdff5a8426d705ff2be` equals live
  `head.json` `source_head` (read-only read-site, request
  `83f2d7ef6e354b4f9bf0d80af94a8459-head`, status 200).
- Live `house.js` (467383 bytes, status 200) SHA256
  `e4b66d8de61d35d259bee7ac6d93230e314a1d1071248866fe75a1bdd7f7fc53`
  equals this room's `site/house.js` before the bench flip.
- 47 focused tests pass: `tests.test_repair_bench_room`,
  `tests.test_council_live_paging`, `tests.test_council`,
  `tests.test_council_room_and_filters`,
  `tests.test_council_overtaken_refresh`. `node --check site/house.js` passes.
- House viewer (request `83f2d7ef6e354b4f9bf0d80af94a8459-view-r68b`,
  offline build from the actual `site/house.js`, steps in
  `tests/test_council_live_paging.py::write_fixture`):
  - Both viewports: `focused_after_steps` is
    `a#council-proposal-p6: Read the proposal and evidence: Proposal 6`
    after changed and unchanged refreshes; text shows entries 6–10
    (`6–10 of 12 active proposals`) and `Record 11; focus:
    council-proposal-p6`.
  - Zero script errors, nothing too wide on phone or desktop.
  - Phone screenshot opened and inspected (`.house-mailbox/views/
    council-trial-r68-visit-phone.png`): Proposal 6 card at the top with
    the focus line `Record 11; focus: council-proposal-p6`.

## Changes

- `site/house.js`: REPAIR_BENCH R68 `open:false` with a dated live-acceptance
  note.
- `docs/SITE_REPAIRS.md`: R68 checkbox checked with the acceptance summary.
- R68 was not among the first six open bench rows
  (`R3, R4, R6, R57, R58, R60`), so the first-six fixture needed no change.
- The trial folder `council-trial-r68/` was removed after the view; only the
  files above plus this note remain changed.

## Room turn

No new room earned its place (see Hearth note): the Door, Hearth, Workshop,
Archive, Council, Beds, Salvage Room, Study, Parlor, Gallery, Chronicle Room,
Counting Room, Assay Room, Steward's Desk, Long Table, Tool Shed and Repair
Bench each hold their own work. This run improved what the Council room
shows: its bench no longer lists a repair that visitors no longer hit.
