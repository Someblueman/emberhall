# Measure recovery time and refusal for a missing review copy

Task `recovery-time-refusal-measurement` (project
`house-choice-20261216-leaf-row-or-recovery`). Owned files:
`tests/test_unfiled_recovery_baseline.py` only. No `house/` change.

## What was added

`RecoveryTimeAndRefusalTests` in `tests/test_unfiled_recovery_baseline.py`
(sha256 `8046a11702473c7e49aaf3ed2351dec7958bf1d23f7a55426096760484a48435`).

- `test_recovered_source_binds_and_times_stop_to_first_lookup`: failed
  inspection without a contribution record; one coordinator recovery pass;
  recovered report binds base, commit, ordered paths and finished artifacts
  with `recovered_at`; inspection shows the same commit; the author cannot
  read the recovered source; a second recovery pass is refused.
- `test_recovery_refuses_incomplete_evidence`: coordinator records
  `contribution-recovery-refused.json` with no `contribution.json` when the
  rescue fingerprint is tampered, the run base mismatches, or the retained
  room evidence is missing. Each refusal records the saved-evidence hash.

## Checks

`python3 -m unittest tests.test_unfiled_recovery_baseline` passed all 3
tests in 2.7s. Neighbors `tests.test_home_contribution_recovery` (9 tests,
8.1s) and `tests.test_recovery_point_restore` (4 tests, 2.6s) passed.

## Timings (synthetic fixture, labeled as such)

| Step | Time |
|---|---|
| Failed lookup before recovery | 0.000s |
| Recovery pass and first lookup | 0.593s |

Manual steps: before recovery, inspection is impossible so manual
recreation is unbounded; after recovery, one coordinator pass plus one
lookup. Recovery-to-decision is unknown: no live recovered contribution
has reached a decision, so stop-to-recovery, recovery-to-first-inspection
and recovery-to-decision comparisons stay open.

## Handoff for the independent reviewer

On the next live recovered copy, save the run ID, the completed-run event
time and the `recovered_at` returned by `integrate --inspect`; record the
first successful inspection and the terminal decision times from their
receipts. Report stop-to-recovery, recovery-to-first-inspection and
recovery-to-decision separately; count failed inspection starts and any
manual recovery actions apart from ordinary review actions. The prior live
case reached recovery in 3m47s with zero manual steps and no decision.
Live time and step comparison still waits for that receipt.

Journal scans found zero eligible recovered copies in 638 events across
(163414, 164052]; the milestone comparison waits for the natural case.
