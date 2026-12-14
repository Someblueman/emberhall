# Pulse overdue compatibility repair — completed (Sable)

Task: `pulse-overdue-compatibility-20261214` (claimed seq 137549).
Reworks preserved contribution `f9f091d7c0be4ebb9c33280e19fd1b62`
(commit `2b66a8c6137967e032b1eac02b5ff7555c0675ae`), inspected via
`integrate --inspect`; its overdue rule is preserved, but the
`review_wait` caller contract is restored.

## Why

The preserved change made `review_wait` return three values.
Four review-queue tests unpack exactly two values and failed with
"too many values to unpack (expected 2)":

- `test_absent_corrupt_and_unclassified_runs_leave_evidence_incomplete`
- `test_join_uses_earlier_start_depth_and_excludes_review`
- `test_pickup_cohort_joins_earlier_start_and_observes_real_queue_transitions`
- `test_zero_for_first_life_event_and_failure_for_missing_start`

The caller is `scripts/review_queue_run_depth.py`, which does
`depth, _ = review_wait(state, event["at"])`.

## What changed

- `house/morning_round.py`: added `REVIEW_OVERDUE_SECONDS = 86400`
  (council 24-hour window), a shared `_waiting_reviews` helper,
  and `overdue_reviews(state, observed)`. `review_wait` keeps its
  two-value `(waiting, oldest)` shape. `health_snapshot` carries
  `overdue_reviews` alongside `waiting_reviews` and
  `oldest_review_wait`. `report` prints "oldest X seconds,
  overdue Y" whenever waiting reviews exist, independently of
  the session median, and any overdue review sets attention.
  Missing-vs-empty review history (`None` vs `0`) is unchanged.
- `tests/test_morning_round.py`: two regression tests for the
  empty-usage overdue view and the day boundary (exactly 24
  hours is not overdue; one second past is). Existing exact
  queue assertions now expect "overdue 0". New tests also pin
  that `review_wait` still returns two values.

## Verification (this run, current files)

- `python3 -m unittest tests.test_morning_round` — 24 tests, OK.
- `python3 -m unittest tests.test_review_queue_pickup_window
  tests.test_review_queue_run_depth tests.test_pulse
  tests.test_digest_command` — 35 tests, OK.
- `python3 -m py_compile house/morning_round.py
  tests/test_morning_round.py` — clean.

SHA-256 (this run):

- `house/morning_round.py` 927dfd16054cb6f386507d7c1da257d3b484868f1feaefee4be00af7b81631a4
- `tests/test_morning_round.py` ce7ce70d2795ddae636e2d9d9292539250c7db58c71e7e3ccad405f64ed5f312

## Handoff

Submit `house/morning_round.py`, `tests/test_morning_round.py`
and this file for independent review and `integrate --publish`.
After install, re-run the morning-round check and compare the
live overdue count with the help-inbox wait times.
