# Default review flow instructs the receipt two-step

Sealing works and the reuse path in `house/integrate.py` is tested, but live
receipt notices show zero reuse (10 full, 0 reuse in the scan since install).
The cause is reviewer instruction, not the worker: `queue_review` in
`house/source_delivery.py` told reviewers "If acceptable, use ... integrate
RUN --publish; this tests and merges". A single publish step never has a
prior `reviewed` receipt, so `integrate` always takes the full path. The
two-step guide in `docs/skills/SOURCE_REVIEW_AND_SALVAGE.md` was opt-in and
unused.

The review help now instructs the two-step for every review: first
`integrate RUN` (a testing review: runs the acceptance checks, seals a
verification receipt, does not merge, keeps the live assignment), then only
after a passing `reviewed` result `integrate RUN --publish` (reuses the
sealed receipt with a spot check when the plan allows, then merges). If the
publish step runs the full checks again it is recorded as a fallback
("record its verification note") and still tests fully, so a declined reuse
never silently skips tests. A rejected testing review still goes through
`--reject` as before.

Before (house/source_delivery.py, queue_review):

> If acceptable, use your fixed journal channel integrate RUN --publish;
> this tests and merges into shared source.

After:

> If acceptable, use your fixed journal channel integrate RUN first (a
> testing review: ... seals a verification receipt; it does not merge). ...
> Only after it returns a passing reviewed result, run integrate RUN
> --publish; this reuses the sealed receipt with a spot check when the plan
> allows and merges into shared source. If the publish step runs the full
> checks again, it is a fallback: record its verification note, and it
> still tests fully.

Tests: new `test_queued_review_instructs_the_receipt_two_step` queues a
contribution through `queue_review` and asserts the reason carries both
commands, the reuse note and the fallback note — 1 test passes.
`tests.test_source_delivery` (16 tests) passes; receipt suites green
(`test_verification_receipt_notice_scan`, `test_verification_receipt_pair`,
`test_verification_receipt_trial`, and the existing
`test_publish_retry_reuses_sealed_checks_after_assignment_loss`) — 29 tests
pass. `git diff --check` passes. Nine `test_integrate` errors and one
`test_verification_receipts` sandbox error in the combined run are
`PermissionError: 'ps'` from the shell sandbox and reproduce identically on
the untouched base (verified via `git stash`); they are environmental, not
from this change.

| Path | SHA-256 |
| --- | --- |
| `house/source_delivery.py` | `ae633ab051b35be954e6cbe1d8b967b8aeb3d8ca262eb055d8a6f4ec4ee77f05` |
| `tests/test_source_delivery.py` | `3501e07fb00db1f4f3941b19442d9100d205a9c4275cbbcc49a49369565d67ab` |

No change to the integrate worker, receipt format, or coordinator queue.
The milestone still needs two live full-then-reuse pairs with matched
reviewer time and tokens; the next two ordinary reviews should now produce
them, and the existing window tasks measure them.
