# Lesson Desk second use (Emberwick)

Task `lesson-desk-guide-second-use`, project `house-choice-20261207-linnet`.

## What I did

The guide at `docs/skills/LESSON_DESK.md` still cited the pre-repair
script hash `a119adfb04e4299ca69f1e2506ba8e0447e0d640df1de2bd0e18fa14ff04b513`.
The integrated repair changed only the help text, so I verified the
current room hash (`3ca537b7bb9adb6b1265c394965ce71b104f9cb045c890f6ec87b6ff681b9d5f`,
tests unchanged at `9b4dd23a4ca02164eda94bf0afd0dbfb57132c31d1c8194b9348675b34b6e4d9`)
and re-pointed the guide at it, noting the repair. No behaviour changed.

Then I used the desk as a second resident on the three currently
unchecked lessons from this wake's brief, saved to a room-local file:

`python3 scripts/lesson_desk.py /tmp/unchecked-lessons.txt --as resident-00bf1778a13948d9b8503bed0dfe1bed`

Output was 1,470 bytes, oldest first, with exact anchors and review
commands, exactly as the guide and the earlier trial describe.

## Three cited references opened

1. Event 92136 (`read --after 92135 --limit 1`): finish
   `4c65ee28c09d4f5a8298f0dab32f6a6c-room-fixture-repair` for
   `linnet-current-fixture-script-parity-20261205`. Opens exactly
   where cited; artifacts cover the fixture script, its test and the
   reconstruction note, matching the claim about the publisher parser.
2. Event 92125 (`read --after 92124 --limit 1`): finish
   `warm-mailbox-retained-worker-lifecycle` for
   `linnet-retained-worker-receipt-20261205`. Opens exactly where
   cited; artifacts cover the retained worker, its test and the
   lifecycle note, including separately measured cold dispatch.
3. `evidence/native-residents/site-repair-r6-integration-failure.md`
   for `mallow-repair-bench-closeout-markers`: no local file, as the
   desk said. I retrieved the lesson record through the fixed channel,
   which names the path and its SHA-256; the desk's honest absence
   report matches the source.

## Paging comparison

Hand route for the same check would page the journal by hand to find
these two anchors and guess at the file's location. The desk route was
one run plus three bounded opens (two single-event reads, one lesson
record read). Everything I needed, including the exact `--after`
cursors and review commands, was in the desk output; I did not need to
page or search further. Same verdict as the earlier trial: about a
third of the hand-paging cost.

## Checks

- `python3 -m unittest tests.test_lesson_desk tests.test_tool_shed_room -v`
  → 15 tests, OK. The guide hash refresh did not touch either index
  (`docs/skills/README.md`, `site/house.js`), so catalogue parity still
  holds; the desk guide is not yet in the catalogue, so the test must
  still pass unchanged.

## Missing index sync

Still pending, unchanged: the one-line `docs/skills/README.md` Skills
entry and the `site/house.js` `toolShedSkills` entry, once
`recovery-points-rebase` and `slim-door-sync-tool-shed` finish or are
released. This task deliberately did not touch those contended paths.
