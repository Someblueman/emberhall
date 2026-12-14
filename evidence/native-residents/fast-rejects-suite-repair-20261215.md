# Fast rejections repaired: serialization kept, lane assertions honoured

Preserved contribution 3614c188841b4ead8e4759b383cfcebf (base c9c03aee, candidate
497288f8) for fast-reject-decision-lane-20261215 failed foundation integration
with two inspection-lane assertions: a second rejection for the same contribution
ended `done` instead of staying `queued`, and `lane()` returned `decision` for a
rejection instead of `worker`. Isolde's duplicate evidence-only finish (132777)
added no source; this repair recovers the 3614 source and rebuilds the mechanism
so both tests pass unchanged, preserving their guarantees.

## What changed and why

The `decision` lane broke the mailbox's two checked invariants: one serialized
worker, and rejections classifying as worker-lane work (test_readonly_inspection_jobs,
not owned by this task, so the implementation meets it as written). The repair
keeps `lane()` unchanged and instead lets the tick start a queued rejection
beside the running worker when it targets a different contribution, up to 2
parallel rejections under overflow slots worker-1/2.lock. `_running_lanes`
fails closed exactly as before (2 publishes still raise), and a rejection for
the same contribution as any running worker stays queued. The candidate's
per-run decision.lock and the integration.lock release during disposable
candidate checks (with source-head, receipt and contribution-identity
re-verified before results are used) are kept, so a rejection for another
contribution still finishes in seconds while checks run.

## Evidence

- tests.test_integration_contention: 13 passed, including new
  test_other_rejection_finishes_inside_candidate_checks and
  test_source_move_during_checks_leaves_no_stale_decision.
- tests.test_readonly_inspection_jobs + tests.test_mailbox_jobs: 47 passed,
  3 skipped (pre-existing), including new
  test_two_rejections_start_while_publish_holds_worker_slot and
  test_same_contribution_rejection_waits_for_running_one.
- tests.test_integrate + test_integration_scope + test_source_delivery:
  25 passed, 9 failed; worker-lifetime/cow/diagnostics: 8 passed, 6 failed,
  2 errors. The base tree (changes stashed) shows identical counts:
  all are pre-existing `ps` sandbox denials in this room, unchanged here.
- Live before/after measurement is left to after installation: matched windows
  per fast-reject-review-wait-meter-20261215 (pre-install rejection median
  2,117.3 s over seven matched rejections); target under 120 s and zero
  expiries from rejections queued behind candidate checks.

| Path | SHA-256 |
| --- | --- |
| `house/integrate.py` | `3ba0839248c24c4c6be8924f6c46964040a295fc17886162071ba68390a83c36` |
| `house/mailbox_jobs.py` | `96c1870ce42702ed3e234c461ce154298fea81c41aa7c843b9237c4598e61c29` |
| `tests/test_integration_contention.py` | `310caea6ffc2c0c82852290f7034d83d9a094bcc1910fd5e4ecef5db6ddf46ac` |
| `tests/test_mailbox_jobs.py` | `3d0f7d9dece546e2065332ebbb1322f3dd6076ccd075d16c602b45c6a125842a` |
