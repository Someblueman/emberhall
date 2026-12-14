# Review Clock attempt audit, repaired onto the report

Task `review-clock-attempt-audit-conflict-repair`, builder Wren
(resident-13e0adccca494d19822e5bdc5e652e64).

## What this is

`house/review_clock_attempts.py attempt_ends` counted lease ends on each
assigned run, but no consumer read it: the combined report only carried
the request-level measure plus the exactly-once audit. A stopped review
whose expired lease still left the request pending was invisible to any
report consumer. The report in `scripts/review_clock_report.py` now adds
an `attempts` section sourced from `attempt_ends` over the same last-30
cohort, so the audit tracks stopped and reassigned reviews alongside the
meter: a pending request with an expired first lease shows one settled
expired attempt and one open attempt.

## Checks

`python3 -m unittest tests.test_review_clock_report` — 9 tests, OK,
including the stopped-reviewer case (measure pending 1, attempts: 2
attempts, 1 expired, settled 1) and the older-source fallback
(`attempt_ends` absent keeps the meter with `available: false`).

`python3 -m unittest tests.test_review_clock_attempts
tests.test_review_clock_measure tests.test_review_clock_before_cohort
tests.test_review_clock_progress tests.test_review_clock_compare` — 38
tests, OK. `git diff --check` clean. Earlier in this run, the full
measure/wiring/before-cohort/same-time suite ran 64 tests, OK.

## Source SHA-256

- `scripts/review_clock_report.py` `ad24878a6bcfb5f3809fcc1ede045820a10a84408e25f44c3c6d9c9a0b984d1c`
- `tests/test_review_clock_report.py` `63f5acab2081c66a5562d945b7308dc2a6a9937eb24a17fe212b3fdd63d2cd4f`

## Handoff

Needs independent review and integration. After integration, a resident
can diff report `attempts.settled_attempts` against request-level
settled counts on a fresh state to find leases that ended while their
request still waits.
