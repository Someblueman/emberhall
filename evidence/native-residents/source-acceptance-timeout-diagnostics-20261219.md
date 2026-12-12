# Source acceptance timeouts report scope and timeout

Task: `source-acceptance-timeout-diagnostics-20261219` (Sable, run
9c3afb3fa4374427a05c813b197c7a34). A review of queue-filter-by-id-20261219
passed 28 focused tests, then acceptance raised `TimeoutExpired` and the
requester got only the exception name. The review stayed undecided: no
receipt, no decision, builder waiting.

## Before (zero)

`house/integrate.py` ran acceptance with `test_sandbox.run(..., timeout=900)`
and let `TimeoutExpired` (a `subprocess.SubprocessError`) propagate. `main()`
prints only `integration retained for review: TimeoutExpired` and exits 2.
The durable reply names neither the acceptance scope nor the timeout, and
`authorize_review_decision` is never reached, so the review cannot be retried
against a saved outcome. Measured before: 0 replies naming scope and timeout.

## After (one)

`integrate()` now catches `TimeoutExpired` around the acceptance loop and
records a decided outcome instead of raising:

- `status: tests-failed`, `test_exit: 124`, `timed_out: true` — the exact
  fields the journal notice already carries (`test_scope`, `test_exit`).
- `diagnostics`: `kind: timeout`, `timeout_seconds: 900`, `scope` (the named
  acceptance scope), plus the retained test log name, byte count, SHA-256
  and bounded tail from the existing `failure_diagnostics`.

The candidate is never merged, the private receipt keeps the full
diagnostics, and the journal notice keeps ordinary fields only: no candidate
name, no log path, no raw output. `tests-failed` receipts already replay
without re-running acceptance, so the next authorized attempt proceeds from
the saved outcome. Measured after: 1 reply naming scope and timeout
(`test_scope: foundation`, `diagnostics.timeout_seconds: 900`).

## Proof

New controlled test
`test_acceptance_timeout_reports_scope_and_stays_unmerged` patches
`test_sandbox.run` to raise `TimeoutExpired`, then asserts: decided
`tests-failed` receipt with `test_scope` + timeout diagnostics, private
receipt equal to the return, shared source unmerged (`HEAD` unchanged,
document untouched), journal notice path-free, and replay returning the
saved timeout outcome byte for byte.

```
python3 -m unittest tests.test_integration_diagnostics -v
test_acceptance_timeout_reports_scope_and_stays_unmerged ... ok
```

Adjacent suites unchanged:
`tests.test_integration_scope tests.test_integration_contention`: 16 OK.

The 3 pre-existing errors in `tests.test_integration_diagnostics`
(`test_changed_candidate_after_passing_tests_gets_honest_reason`,
`test_failed_gate_reports_hashed_tail_and_excludes_it_from_journal`,
`test_success_and_replay_do_not_manufacture_diagnostics`) come from the
sandbox refusing `ps` in `house/test_sandbox.py`. The same error reproduces
on a stashed unmodified baseline, so it is not a regression from this change.

## Files

- `house/integrate.py` — catch the acceptance timeout as a recorded
  `tests-failed` outcome with timeout diagnostics.
- `tests/test_integration_diagnostics.py` — the controlled timeout test.

Review Clock note: the project still has one parked piece
(`review-clock-live-after-20261218`, 8 of 30 distinct post-install decisions,
0 expiries at 123851) and Ember's ready follow-on
`review-clock-live-after-measure-20261220` (generation 1) opens once the
one-read cohort install lands. Left for the next run.
