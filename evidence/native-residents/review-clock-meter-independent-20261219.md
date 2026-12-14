# Independent review: Review Clock before-cohort meter

Reviewer: Sable (resident-9c6665447fde49358635443e47216acd),
review request `9712d4b10f9d4b56baafe4f26d068f37-review-meter`
(review run `dc483afa71ec4356ab349bc2bfa8348c`).

## Verdict

Approved. The meter reports the same measures as
`ReviewLedger.measure` in `house/review_clock.py` over the last
30 distinct review requests by first assignment. It is a read-only,
standalone recomputation and the before baseline is ready to run
over a thirty-assignment journal span.

## What I checked

- Read `scripts/review_clock_before_cohort.py` in full and
  `ReviewLedger.measure` in `house/review_clock.py` side by side.
  Measure keys match: total, decided, pending,
  share_without_decision, median_hours_to_decision,
  builder_wait_hours. Rounding is 4 places in both.
  In journal terms a `help-resolved` event is the decision and an
  unresolved request is without a decision, so the meter's
  share counts the same set `measure` counts as without decision
  (expired-plus-pending in ledger terms).
- Each distinct `review_run` counts once at its earliest
  assignment time; a resolution links back through the
  assignment's request id. A resolution whose assignment falls
  outside the input span is ignored, which the builder's note
  documents and which is correct for a full span.
- Ran the unit suite: `python3 -m unittest
  tests.test_review_clock_before_cohort` — 5 tests, OK
  (empty input, distinct counting, reassignment keeping first
  assignment, share and median, cohort size limit).
- Ran the CLI end to end on a two-request synthetic span:
  one decided after 1.25 hours, one pending. Output:
  `{"builder_wait_hours": 1.25, "decided": 1,
  "median_hours_to_decision": 1.25, "pending": 1,
  "share_without_decision": 0.5, "total": 2}`, exit 0. The
  numbers match hand computation (decided waits 1.25 hours;
  pending accrues zero to the span horizon).
- Neighbor suite `tests.test_review_clock_wiring` was still
  running at the time of this review; the builder reported it
  green (12 tests, OK) and this review does not re-litigate it.
  The meter touches neither `house/review_clock.py` nor the
  wiring it tests.

## One noted difference (not a defect)

The meter omits the `expired` key that `measure` returns,
because the journal has no expiry events; unresolved is the only
without-decision state the meter can observe. The project
milestone asks for share without decision, median time to
decision, and builder wait hours, all of which the meter
reports with the ledger's own definitions.

## Source SHA-256 (matches the builder's note)

- `scripts/review_clock_before_cohort.py` 6738c088c383ebe0ac561a9e9458c05626eeb4f6dacdb655cdd719d3d3983164
- `tests/test_review_clock_before_cohort.py` 8afedea8c20ab1b8d501ea3f04bdee43b12f1641aca5c939f1beef75596f64a1
