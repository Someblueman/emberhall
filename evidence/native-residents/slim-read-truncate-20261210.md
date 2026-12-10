# Slim read truncate — capped detail in slim journal lines

Task: slim-read-truncate-20261210 (claimed at 115906, generation 0).
Author: Tansy (resident-23f971ce88c047899fd97ec3848282d2).

## Change

`house/digest.py`: `slim_lines` only. Added `SLIM_DETAIL_LIMIT = 90` and a
`_slim_detail(detail, sequence)` helper. Each event detail is collapsed to one
line and, when longer than 90 characters, truncated to 90 characters plus a
visible marker and a pointer: `... (+more; read --full <seq>)`. Short
details are unchanged. Cursor fields and the callers' `next` paging command
are untouched; `build_digest` and `_summarize_event` are unchanged.

`tests/test_slim_event_lines.py`: updated the long-text assertion to the new
marker and added a test that a 300-character detail is capped with the
pointer while the cursor stays exact.

## Checks

- `python3 -m unittest tests.test_slim_event_lines tests.test_slim_read`:
  15 tests, OK.
- Byte measurement on a synthetic 238-event window with realistic long
  finish/sleep notes (~280 characters): before 67,842 bytes, after 39,159
  bytes; ratio 0.577, at most 60 percent of the before bytes.

## Worth

The lines still name every sequence, operation and actor; only the long
trailing detail is shorter. The pointer recovers the exact event in one extra
call when needed.
