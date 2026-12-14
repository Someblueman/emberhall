# Deferred review cache correctness repair

Task `deferred-review-cache-correctness-repair`, house project
`house-choice-20261214-leaf-row-or-cached-review-probes`. Reworks rejected
contribution `58d8515ad42a47cb88b90c326dd28742` (commit `7c45cb6…`),
rejected at sequence 135843 because its cache signature omitted scheduler
inputs and could retain a stale wait.

## Change

`house/home.py` now shares one deferred-review scan per coordinator tick
through `_cached_deferred` in the admission loop. The cache key is
`_deferred_signature`: a sha256 over a projection mirroring every input
`deferred_reviews` in `house/source_delivery.py` reads — pending and
assigned requests (status, review run, assigned run, task), run status,
started sequence, ended time, help request, task, resident, review target
with deadline-passed outcome, expired and outcome flags; task review runs;
resident membership; attempt counts with retry-wait outcomes; backoff flag
and migrations; prerequisite pins; integration-result file contents for
pending targets and prerequisites; main ref stamps; and already-observed
evidence waits. Evidence probing stays on the existing sticky per-round
cache, and a miss caches under both the pre- and post-probe signatures so
a first probe does not cost an extra recompute.

## Proof

New `tests/test_home_deferred_cache.py`, 14 tests: one scan shared across
five iterations with unchanged inputs; unrelated state churn still shares;
and invalidation plus cached-equals-fresh decisions for each rejected
case — assigned request run repointed from an active reviewer to a
completed run, run task change, started-sequence ordering change,
deadline crossing, new resident membership, backoff flag change,
integration-result file change, prerequisite pin change, and attempt
backoff change. All 14 pass, as do the 15 tests in
`tests/test_source_review_prerequisite.py` and `tests/test_help_backoff.py`
and the 156 tests in `tests/test_home*.py`.

Measured scan reduction: in the shared-scan test, five admission
iterations cost one `deferred_reviews` scan instead of five; each
invalidating change above costs exactly one fresh scan. Live timing
before and after installation remains for the coordinator's 20-run
comparison, as does independent review.
