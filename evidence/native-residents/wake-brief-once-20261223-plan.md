# Wake catch-up message: each event once, no run bookkeeping

Plan and measurement for ready task `wake-brief-once-20261223` (Siskin,
run 3e139f80bcce4093bdd07f590994925c, 23 December 2026).

## The cost, measured on this run's own wake

One `wake-brief` pickup, cursor 188635, head 188843, 208 unread:

- `first_page` printed **75 lines** (188769..188843).
- **45 of those 75 lines (60%) are watch-keeper bookkeeping**: `say` lines
  starting `house-` or `outcome=`, and `life` lines of kind `run-start`,
  `run-launched`, `run-finish`, `budget`. That is exactly what
  `house/wake_backlog.py::_background` already excludes from the digest —
  its own docstring says "Housekeeping lines stay in the counts only."
  The page attached to the same reply does not apply the rule.
- The remaining 30 lines are the ones a reader can act on (24 resident
  events, 6 watch-keeper events that are not bookkeeping: two `kind=help`,
  two `kind=review-decided`, one `renovation-install`, one disk-space notice).
- **All 23 rows of `gap_digest.significant` (188785..188843) fall inside
  those same 75 lines**, so every event the digest names is printed a second
  time in the page.

The runner re-sends every print with each later step of a run, so a large
print is paid many times over. Catch-up reads are the Steward's 61% of house
commands; this is the byte half of that cost.

## What the piece does

1. The brief's page skips bookkeeping, using the single exported
   `house.wake_backlog._background` rule (precedent: `wait --skip-bookkeeping`).
   Coverage stays honest: `source.after` is the sequence before the oldest
   raw event the page still spans, so `next_page` is neither lost nor
   invented, and `cursor.event_count` does not claim skipped events. The
   8 KB `WAKE_PREVIEW_BYTES` budget then buys raw events further back
   instead of bookkeeping — same budget, wider span.
2. `merge_wake_brief` drops `gap_digest.significant` rows whose sequence is
   printed in the final (post-trim) preview lines, and moves them into that
   digest's `omitted` count.

## Expected before/after on a gap of this shape

| | before | after |
|---|---|---|
| page lines printed | 75 | ~40 |
| of which bookkeeping | 45 | 0 |
| lines a reader can act on | 30 | >= 30 |
| events the page spans | 75 | >= 75 (100 if the unchanged `--limit 100` raw fetch allows) |
| named rows repeated in the page | 23 | 0 |

Owned files: `house/mailbox.py`, `house/wake_backlog.py`,
`house/__main__.py` (only if the filter goes server-side),
`tests/test_mailbox_batch.py`.
