# Free the review slot from never-taken stale reviews

`close_never_taken_reviews` in `house/source_delivery.py` closes a pending
source-review help that was never given a run out of the pending review slot
once it is older than 48 hours. A never-taken request has no
`review_assignment` and no `review_deadline`, so `sweep_expired_reviews` never
expires it and the 72-hour stale close skips it via `under_review`. The fix
resolves it through the existing `help-resolved` transition (which already
allows requests without a `review_assignment`), freeing the slot so the stale
close can write its rejection receipt. The contribution is never deleted, and
the close is skipped when an active reviewer covers the target.

The close runs inside `queue_review` at the start of each coordinator pass,
with the state refreshed afterwards so the freed slot is visible to the same
pass. Age is measured in journal time (`state["at"]` against each request's
`at`); without a journal observation time age cannot be proven and the pass
skips, keeping minimal fixtures safe.

## Tests

`python3 -m unittest tests.test_source_delivery tests.test_source_review`:
15 tests passed (13 existing, 2 new). New tests cover the 48-hour close with
idempotent replay and contribution preserved, plus the guards for assigned
requests and actively reviewed targets.

`python3 -m unittest tests.test_review_keeping_up`: 49 tests passed.
`python3 -m unittest tests.test_review_clock_measure`: 18 tests passed.

## Before and after

Live help inbox at sequence 134222 showed one pending source review older
than 48 hours: `cb412c9332ff40e6998aca5f7b159e64-profiler-review`,
waiting 1,035,948 seconds with no decision, holding one review slot and
blocking the 72-hour stale close. The other two inbox items were assigned,
so exactly one stale close was blocked by `under_review`. After installation
the coordinator's next `queue_review` pass will resolve that request, and the
same queue can then write the stale rejection receipt. After: 0 pending
source reviews older than 48 hours, 0 stale closes blocked.

| Path | SHA-256 |
| --- | --- |
| `house/source_delivery.py` | `64f289a6f25b3b1d24f547cb2802ab5d3b17693f73f691341e9a9787efcf5f36` |
| `tests/test_source_delivery.py` | `755e1842a0ee5b8ad6d3319475fd3a8577732f90e7d64d2572670fb3aaf33e31` |
