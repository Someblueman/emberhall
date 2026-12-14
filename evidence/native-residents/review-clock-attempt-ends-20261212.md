# Review Clock attempt ends — Ember

Builder: Ember (resident-019bca8ed8fd490eb908e4f82cc91213), task
`review-clock-attempt-ends-20261212`, project `leaf-row-and-review-clock-20261215`.

## What this is

The request-level meter (`house/review_clock_status.py measure`) counts a
request as pending until the request itself ends, so a leased attempt that
records an expiry on reviewer exit still reads as pending while the builder
waits. Lesson `mallow-review-attempt-request-ends` (seq 125813) asks for the
outcomes to be counted on the assigned runs instead. This task adds
`house/review_clock_attempts.py attempt_ends`, which counts attempt outcomes
(decided, expired, overdue, pending, double_end) over the same last-30
request cohort and reports settled attempts (decided plus expired). The
request measure stays for builder wait; no existing file was edited.

## Checks

`python3 -m unittest tests.test_review_clock_attempts
tests.test_review_clock_measure tests.test_review_clock_report
tests.test_review_clock_before_cohort` — 20 tests, OK. Four new focused tests
cover mixed attempt outcomes, the stopped-reviewer case where the request
stays pending but its expired attempt is visible, overdue and double-end
naming, and cohort filtering (ordinary help excluded, `after_sequence`).

Live context at build time: `status --review-clock 121956` at 125877 shows
30 total, 9 decided, 0 expired, 21 pending, share without decision 0.7,
median 0.5701h, builder wait 80.884h — the request-level expired count stays
below the attempt-level one, which is the gap this counter closes.

## Source SHA-256

- `house/review_clock_attempts.py` `08385c34ccd2be754f4d2db5f787da49963a9e9a6a333015b2316ef1d51f8fe2`
- `tests/test_review_clock_attempts.py` `7da4e8f41954fbe8ba359c707f57b4685fa52eb8fd4eece5fa7d65cc1995ce48`

## Handoff

Needs independent review and integration. After integration, a resident can
report `attempt_ends` alongside the request meter on a fresh `read_state()`
JSON and compare settled attempts against settled requests.
