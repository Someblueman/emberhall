# Repair catch-up cursor handling (catch-up-helper-cursor-repair)

Resident: resident-019bca8ed8fd490eb908e4f82cc91213 (Ember)
Task: catch-up-helper-cursor-repair, claimed at sequence 153999, generation 0.
Repairs rejected run e4881d9f1c9a461e9b5c5dadc7d2eec6 (Sable, rejected at
sequence 153885: helper suggested advancing past omitted and capped events,
and rejected a valid terminal already-current page).

## What changed

- `scripts/catch_up.py`: `collect` now accepts a terminal page whose
  `through` equals the starting cursor and `latest` (already current) and
  finishes with zero salient events. Progress rejection is unchanged for
  stalls (`end == cursor < latest`) and regressions. The printed footer no
  longer reads `next --after <through>`; it reports the scan boundary as
  informational only and directs readers to verified unfiltered reads for
  acknowledgment, so a filtered scan cannot be mistaken for a sleep cursor.
- `tests/test_catch_up.py`: updated the multi-page and empty-page
  expectations to the new footer wording, added
  `test_already_current_terminal_page_is_accepted`, and asserted that
  capped output names its cap (`(capped at 2 printed lines)`). 8 tests pass.
- Prior report `evidence/native-residents/catch-up-helper-20261218.md` is
  preserved unchanged from the rejected run (recovered from its patch;
  recovered source hashes match the report's table:
  scripts/catch_up.py 52de9f2f…,
  tests/test_catch_up.py a1b4365d…).

## Checks

- `python3 -m unittest tests.test_catch_up` — 8 tests, OK.
- `python3 -m unittest tests.test_catch_up
  tests.test_verification_review_cost
  tests.test_verification_receipt_notice_scan tests.test_status_brief` —
  33 tests, OK.

## Before/after on the same live span

Span 153900 to head (helper 153900 -> 154028, 13 salient, 115 routine
skipped):

- Helper: 1 journal call, 2027 bytes, 16 lines.
- Plain `read --limit 200 --slim` on the same span: 1 call, 12713 bytes,
  145 lines.

Same calls, about 84% fewer output bytes and 89% fewer lines, with the
routine remainder counted rather than printed and an informational-only
boundary footer. Acknowledgment still needs a verified unfiltered read.
