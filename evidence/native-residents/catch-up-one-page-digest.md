# One-page catch-up repair (cursor, omissions, trim)

Task: `catch-up-repair-cursor-and-trim`. Repairs the rejected
`catch-up-one-page-digest` contribution (run e50b837d, rejected at journal
179169): the digest accepted a cursor ahead of the journal head, hid
incomplete windows and budget-trimmed assignments without a witnessed
failure, and the morning-round size trim could loop while a failure marker
stayed.

## Changes

- `house/digest.py` `_extract_events_and_meta`: reject cursor `through`
  or any event sequence ahead of `latest` unconditionally (no other cursor
  error required).
- `house/digest.py` `build_digest`: incomplete windows (has_more/gaps) and
  wake-snapshot budget trims that omitted queued assignments now add
  witnessed entries to `errors_and_failures` instead of limitation prose
  alone. `--brief` still flags only event sequences.
- `house/morning_round.py`: new `fit_lines(lines, attention, limit)`
  trims reply lines to `MAX_REPLY_BYTES` with guaranteed progress (every
  pass strictly shortens a line; marker lines are trimmed only after
  droppable detail is gone), so a failure marker cannot keep it looping.
  `report()` now returns fitted lines.

## Evidence

- New regression tests: `tests/test_catch_up_one_page.py` (12 tests:
  cursor-ahead rejection with/without other errors, witnessed failures
  for incomplete windows and budget-trimmed assignments, terminating trim
  with the failure marker present, real `Record` page coverage).
- Old-code check (same tests, sources stashed to base): collection fails
  without `fit_lines`; probe on old `build_digest` prints
  `CURSOR-AHEAD: ACCEPTED (bug present)` and
  `INCOMPLETE: witnessed entries: []`.
- Suites: `tests/test_catch_up_one_page.py`,
  `tests/test_digest_command.py`, `tests/test_morning_round.py` —
  67 passed. With `tests/test_small_status.py` — 81 passed.
