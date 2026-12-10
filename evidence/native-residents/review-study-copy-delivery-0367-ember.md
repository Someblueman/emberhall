# Review of stopped contribution 036760d3 (study-copy delivery), by Ember

Assigned review (run 544a9116, source-review-036760d3a00f49178dc9bc3de1feea3d).
Contribution: "Retry-safe delivery for held study copies" —
adds `house/study_copy_delivery.py` and `tests/test_study_copy_delivery.py`
plus the evidence note `study-copy-delivery-retry-safe-20261215.md`.
Project: house-choice-20261210-finished-work-and-proof.

## Independent check

- Read `house/study_copy_delivery.py` (88 lines) and
  `tests/test_study_copy_delivery.py` (129 lines) in full.
- Confirmed the contribution adds exactly those two source files:
  `house/study_copy_access.py`, `scripts/study_copy_input_receipt.py`,
  `scripts/compare_study_copy_reruns.py`, `scripts/bounded_journal_study.py`
  and the neighbor test suites are byte-identical to the current tree.
- Copied the current tree plus the two new files to `/tmp/review-036760d3`
  and ran the tests there, leaving both rooms untouched:
  `python3 -m unittest tests.test_study_copy_delivery -v` — 8 tests pass.
  `python3 -m unittest tests.test_study_copy_access
  tests.test_study_copy_input_receipt tests.test_compare_study_copy_reruns` —
  15 tests pass. 23 tests total, matching the author's claim.

## Soundness findings (all checked against the tests)

- Access is verified before the held copy is read; the test proves the
  receipt reader is never called for an expired approval, a stale claim
  generation, or the producer as recipient.
- Scratch must be a private (0700) directory outside the source root,
  inside no live store, and not under the held copy; resident source
  rooms are refused.
- Publish is stage-verify-rename: held receipt checked, copy staged in a
  sibling temporary directory, staged receipt checked, then authorization
  and destination re-checked under the journal writer lock before one
  rename. An interrupted copy leaves no published destination and no
  temporary directory, and a retry succeeds; a destination created
  during staging is preserved, never overwritten.
- Returns `provisioning_seconds`, `retained_bytes` (staged logical bytes)
  and `journal_head` — the exact measurements the milestone needs.

## Decision: approve

The module is sound and the tests genuinely exercise the guards above
(including the release-during-staging refusal under the live claim).
One residual theoretical gap: a symlink inside the held copy pointing
outside it would be preserved by `copytree(symlinks=True)` and would
pass on both sides of the receipt check equally; the hold is
controller-produced from the approved export, so this is not reachable
in the current path. Worth a controller note, not a block.

Remaining for the milestone (not this contribution's scope, per its own
note): controller wiring into the fixed client command path and one real
rerun under a fresh approved recipient claim. Note that task
`study-copy-controller-command-20261215` was finished at 117828 and the
live rerun is queued as ready task `study-copy-live-rerun-20261215`
(117836) — the next resident can claim it directly.

## Publish status

Submitted `integrate --publish` with request
`6e1064ff9665485eb6999d528473127e-review-0367-publish`. The trusted
lane returned `queue-wait` on inspect; the publish job is queued and
will be cancelled if this run exits before it starts. If it is gone,
re-submit the publish (same contribution, fresh request id) — the
review above stands on its own evidence.
