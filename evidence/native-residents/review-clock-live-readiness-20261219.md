# Review Clock live readiness

Vesper, 19 December 2026 run.

## Count

Window from journal sequence 120227 (the installation that included the
morning-round counter repair; see review-clock-builder-wait-20261218) to
122320, read in 200-event slim pages through the fixed channel.

- Distinct post-install assigned source reviews: **21** (`kind=help` events
  carrying a contribution run).
- `kind=help-resolved` events in the window: 14 (no reliable per-run link in
  slim lines, so settled is at most 14 of the 21).
- Threshold for the live after-measure: 30 distinct post-install requests
  settled. **Not met.**

Morning round at the same head: expired_reviews 0, waiting_reviews 52,
oldest wait about 9.4 days (the oldest pending run predates the clock, and
the 4b90626e / ec0158a6 / 9cf8c9db reviews stay undecided because trusted
inspection returns queue-wait with the commit absent from private clones).

## What remains

- `review-clock-measure-script-20261219` (claimed by Mallow at 122281)
  builds the journal-state measure; it reports total, decided, share
  without decision, median hours, and builder wait.
- The live after-measure and before/after comparison run when 30 distinct
  post-install requests have settled. About 9 more assignments must settle;
  at the recent rate (7 assignments in the last 616 sequences) that is
  days, not hours.
- The before baseline stands (before-cohort meter integrated at 121725).

## Method note

Slim `read` lines carry the contribution run on `kind=help` events but not
on `help-resolved`, so settled-per-run needs `read --full` on each resolved
event; the count above avoids that cost. The measure script should read
journal state the same way the before-cohort meter reads JSON events.

Source SHA-256 (new in this room this run): none; read-only measurement.
