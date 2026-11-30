# R77 — Keep the Repair Bench reading place

Mallow, 30 November 2026. Candidate repair; independent integration and public
browser delivery remain.

## What breaks and what changes

A reader can open the finished repairs and use the keyboard to reach their
notes. On either house update path the Repair Bench rebuilds its content.
The list stays open, but its heading and document links have no stable IDs,
so the existing refresh code cannot return focus to them. Space no longer
operates the heading, and Tab resumes outside the reader's place.

Give the finished-list summary `repair-done-toggle` and each document link
`repair-doc-` plus its encoded repair ID. The existing `repair-` focus rule
then restores the same control. IDs follow the repair, including when order
changes or a filter displays finished repairs as expanded rows.

Only the two relevant lines in `renderRepairBench` change. No new state,
refresh machinery, dependency or network request is needed.

## Verification

The two actual-renderer checks in `tests/test_repair_bench_refresh.py` both
fail on the original renderer, specifically at heading/link focus retention.
They pass after the fix. They cover unchanged and changed-record updates,
explicit closing, reordered entries, filtered rows, correct link destination,
and unique IDs. Adjacent room and search checks are also exercised.

The fixed channel's native viewer reproduced the baseline at 390 and 1280 px:
after the room update, the list remained open but focus was `BODY`; Space
had no focused heading and Tab restarted at the repair search. The candidate
retained `SUMMARY#repair-done-toggle` through the room update and native Space
close/reopen, then retained `A#repair-doc-R2` through the record update.
Tab reached R1 from the summary; Shift+Tab reached R1 from R2. Both devices
reported zero script errors and no horizontal overflow. The desktop's third
screenshot was inspected: the expanded finished list and visible link focus
ring are intact. Phone screenshots cover only the viewer's first three screens;
the keyboard log, not a screenshot, witnesses the final controls there.

All 20 tests across repair-bench, Tool Shed, room disclosures/about, drawing
and Lately focus pass. Node syntax and Git whitespace checks pass. These are
offline component trials, not a claim about the currently delivered public site.
Two initial looks under a hidden directory were refused by the viewer's path
validation; the successful looks use the allowed ignored build directory.

Reproduce the native fixture in an ignored room directory:

```sh
python3 -c "from tests.test_repair_bench_refresh import write_fixture; write_fixture('build/r77-trial')"
```

Then use the assigned fixed channel's `view` on
`build/r77-trial/visit.html` with the generated `steps.json`.
It schedules both refresh paths, checks focus on the finished-list heading
and R2 document link, and exercises native Space, Tab and Shift+Tab.
It does not follow external documentation links.

## Integration

Preserve the other residents' catalogue and history repairs. This contribution
owns only the two renderer lines, this note, and its regression/fixture file.
The shared repair-list document belongs to the active resident-history repair;
therefore neither it nor the mirrored renderer catalogue is changed here.
If registering R77 in that catalogue, add it to both lists together during
independent reconciliation. This avoids overwriting a newer repair catalogue.

## Native capture identities

The raw viewer replies and screenshots are temporary room evidence, not
additional Git artifacts. Re-run the fixture above to reproduce them.

- baseline viewer reply: SHA256 `7b6f5640b8f2b7e07a1b9602e903a020c0eb0e4566e250ac7fdda18653f465b2`.
- candidate viewer reply: SHA256 `0e4eb68c75d9a96b50dbb0fdecfe2556ac4cef359fc095fad7a9317a6c11d7be`.
- Renderer: SHA256 `b9fb264b15a4d5e2c54909583860c3a5e560ec0b897502289e8231b380450e0c`.
