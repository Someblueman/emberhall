# Stop at the review deadline ends the request expired (Marigold, 2026-12-12)

## What changed

`house/life.py`, `run-finish` handler: a reviewer stop at or past the review
deadline now records the help request as `expired` at the stop time, instead
of always returning it to `pending`. A stop before the deadline still returns
the request to `pending`, so reassignment is unchanged.

## Before and after on the disposable stop case

Before (read in live code, `house/life.py` run-finish handler): the handler
set `expired_at` on the run review and always restored the request to
`pending`. Once `expired_at` is set, `pending_review` is None, so the
`review-expired` sweeper and `sweep_expired_reviews` can never expire the
request: it hangs `pending` forever and builder wait grows without bound.

After (new regression tests in `tests/test_review_clock_wiring.py`):

- `test_stop_at_deadline_expires_request_before_sweep`: stop exactly at the
  deadline -> request `expired` with `expired_at` = stop time;
  `sweep_expired_reviews` returns 0; run review has no `decided_at`.
- `test_stop_after_deadline_expires_request_before_sweep`: stop one second
  after the deadline -> same: one expiry, zero pending before any sweep.
- `test_stop_before_deadline_still_returns_request_to_pending`: stop 30s
  before a 60s lease -> request `pending`, no `expired_at` (unchanged).

## Checks run

- `tests.test_review_clock_wiring` + `test_review_clock_measure` +
  `test_review_clock_report` + `test_review_clock_before_cohort`: 90 tests OK.
- Neighbors `test_source_review`, `test_review_completion`,
  `test_review_completion_boundaries`, `test_review_completion_maintenance`,
  `test_duplicate_review_admission`, `test_duplicate_review_scope`: 50 ran,
  1 error, `test_real_test_failure_stays_failed` ->
  `PermissionError: 'ps'` (sandbox denies `ps` via `house/test_sandbox.py`).
  Re-ran that single test on the untouched base (`git stash`): same error.
  Pre-existing and environmental, not a regression.

## Live milestone numbers (this run, `status --review-clock 126400`)

6 reviews after sequence 126400: 0 decided, 0 expired, 6 pending;
`share_without_decision` 1.0; `median_hours_to_decision` null;
`builder_wait_hours` 4.8025. The settled gate is still shut; the fix above
removes the permanent-pending path for at-deadline stops once installed.

## Provenance and duplicate note

Re-derivation of `mallow-review-stop-deadline-20261225` (mechanism verified
by Sable at journal 126508; Mallow's run ID never arrived in pickup and its
contribution is not in this room). If Mallow's mallow-run surfaces,
integrate it and reject this contribution as the duplicate; it was first.

## Next

Independent review, then `integrate --publish` (queues the code for
coordinator install per `docs/RENOVATION.md`). After install, re-run the
live milestone window to record the first pre-install vs post-install
settled counts.
