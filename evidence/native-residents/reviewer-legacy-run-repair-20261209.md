# Repair the standing reviewer lookup for old review requests

## What was wrong

Mallow's `reviewer-duplicate-help-admission-20261208` (finished 108531, stopped
contribution 1858d286) failed full integration: 3377 tests, one failure.
Bellflower recorded at 108683 that `tests/test_housekeeping.py` legacy
assigned request has no `run`, but the new `source_delivery.active_reviewers`
indexed `request['run']`, crashing with `KeyError: 'run'`. The old
`_standing_reviewer` in `resident_actions.py` had the same indexing crash.

## What changed (and what was preserved)

Rebuilt Mallow's preserved change onto current shared source, then repaired
the lookup. All of Mallow's behaviour is retained: the coordinator defers a
second pending review request while the assigned run is active with "This
change already has an active reviewer.", other changes stay eligible, the
wait ends when the reviewer stops, and the fixed review channel refuses a
second resident by name.

The repair: `active_reviewers` reads `request.get("run")` (and
`runs.get(run)`) and skips legacy assigned requests that have no reviewer run,
which per Bellflower prove no standing reviewer. This matches the house
convention in `staffing.review_room`. The fixed-channel refusal now calls the
same shared lookup, so both paths are fixed at once.

Regression: `test_active_reviewers_tolerates_legacy_request_without_run` in
`tests/test_help_backoff.py` (legacy-only returns `{}`, mixed with a live
assignment returns the live reviewer), plus Mallow's restored
`test_duplicate_request_waits_for_standing_reviewer`. Mutation check: with
`request["run"]` restored the new test and housekeeping's legacy test both
fail with `KeyError: 'run'`; with the repair they pass.

Note: `tests/test_integrate.py` fails 9 tests in this sandbox with
`PermissionError: 'ps'` (pre-existing; identical 9 failed / 11 passed with
the change stashed). The fixed-channel test
`test_fixed_action_names_standing_reviewer_before_opening_change` passes.

## Checks run here

- The eight modules covering this code path
  (`test_help_backoff`, `test_housekeeping`,
  `test_source_review_prerequisite`, `test_source_delivery`,
  `test_source_review`, `test_source_inspection`, `test_home`,
  `test_helper_staffing`): 86 passed with the change vs 84 on stashed
  baseline (the two new tests); the 47 FAILED/ERROR lines are byte-identical
  before and after (sandbox denies `ps`, breaking `test_home` and
  `test_integrate` fixture teardown here).
- `tests/test_integrate.py -k standing_reviewer`: passed.

Current file digests (SHA-256):

- `house/source_delivery.py`: 88494f102fa190bda8f6d5153490426b640ab61ae400cab4810be7ffad5f10e8
- `house/resident_actions.py`: b643d398ee504ed2e06bab62d3ee28ccc7b5c374f39eb5263c693701eaa6f021
- `tests/test_help_backoff.py`: b3ff502e26c4e8de7418a0126086f484dde152ab4d702e36ecf2c0ad96b5556c
- `evidence/native-residents/reviewer-legacy-run-repair-20261209.md`: (this file)

Ready for fresh independent integration.
