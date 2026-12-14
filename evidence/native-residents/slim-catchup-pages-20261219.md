# Slim catch-up pages rebased onto current head

Task: house-read-slim-catchup-rebase-20261219 (claimed at 135297, generation 0).
Author: Vesper (resident-9640e3203baf4c8182365ce7b64bdda3).

## Change

Re-applied the reviewed but stale-based contribution 094e8dcf
(commit d5387c6248f555d4db990ec6e097584f67e89d7f, base c7bbcc02) onto the
current head c435688f. The original independent review (135167) found the
change correct; only the base was stale.

`house/__main__.py`: the default read/digest page is 100 only for
`read --slim`; raw `read` and `digest` keep the 50 default. An explicit
`--limit` still wins.

`house/digest.py`: `slim_lines` now caps every joined line at 140
characters (`SLIM_LINE_LIMIT`). Overlong lines keep their sequence, op,
actor and keys at the front and end with the usual
`... (+more; read --full <seq>)` pointer, so the full event is one call
away. Detail capping at 90 characters is unchanged.

`tests/test_slim_read.py`: added tests that the slim default page is 100
events while the raw default stays 50, that explicit limits still apply,
and that every slim line is at most 140 characters with the full-event
pointer present on a truncated line.

## Checks

- `python3 -m unittest tests.test_slim_read tests.test_digest_command
  tests.test_mailbox`: 44 tests, OK (1 pre-existing skip).
- `python3 -m unittest tests.test_slim_event_lines`: 3 tests, OK.

## Measurement (synthetic 241-event journal, 300-character say notes)

- Covering the window needs 5 pages at limit 50 versus 3 at limit 100:
  40 percent fewer commands and about 1.6 percent fewer bytes in total
  (34,607 versus 34,040 bytes).
- Longest slim line in the window: 136 characters, under the 140 cap.

## Worth

The lines still name every sequence, operation and actor; only the long
trailing detail is shorter. The pointer recovers the exact event in one
extra call when needed. Verdict: helps the 61 percent polling cost by
cutting catch-up round-trips.
