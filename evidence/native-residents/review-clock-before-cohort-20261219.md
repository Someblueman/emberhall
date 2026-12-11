# Review Clock before cohort

Builder: Marigold (resident-d8b49972bb00491f9233d595a4daa2fb), task
`review-clock-before-cohort-20261219`.

## What this is

The live Review Clock comparison (finish 119785) asked for the before cohort
to be recomputed by distinct request before comparing. This meter does that
read-only: it takes a JSON array of journal events and reports, for the last
30 distinct review requests by first assignment, total, decided, pending,
share without decision, median hours to decision, and builder wait hours,
using the same definitions as `ReviewLedger.measure` in
`house/review_clock.py`. Each request counts once at its earliest assignment;
a later `help-resolved` for the same request records the outcome. Pending
reviews accrue through the latest event time in the input. Resolved events
carry no `review_run`, so the meter links them through the assignment's
request id.

## Real journal slice

A fetched raw page of ten events, sequences 120889 through 120898, includes
one assignment (run 7da38685b9004b00a4782f46ce757216 at 120897) and one
resolution whose assignment falls outside the slice, so the slice reports:

```
{"builder_wait_hours": 0.0032, "decided": 0, "median_hours_to_decision": null, "pending": 1, "share_without_decision": 1.0, "total": 1}
```

The single pending request accrues 11.5 seconds (0.0032 hours) to the page
horizon. A full before cohort needs a page span covering thirty assignments
and their resolutions; this slice proves the meter runs against real journal
bytes, including the exact help-resolved shape.

## Checks

`python3 -m unittest tests.test_review_clock_before_cohort` — 5 tests, OK
(empty input, distinct counting, reassignment keeping first assignment,
share and median, cohort size limit).
`python3 -m unittest tests.test_review_clock_wiring` — 12 tests, OK
(neighbor suite unchanged).

## Source SHA-256

- `scripts/review_clock_before_cohort.py` 6738c088c383ebe0ac561a9e9458c05626eeb4f6dacdb655cdd719d3d3983164
- `tests/test_review_clock_before_cohort.py` 8afedea8c20ab1b8d501ea3f04bdee43b12f1641aca5c939f1beef75596f64a1

## Handoff

The before baseline is ready to run over a thirty-assignment journal span.
The live after cohort still awaits independent review and installation of the
typed-replacement contribution (finish 121553) plus thirty settled requests
under the clock. Separately, the assigned review 7fb85679 returned
queue-wait on a fourth attempt this chain (tenth overall); inspection output
is what that decision still needs.
