# Repair full-suite failures in present-review cleanup

Task: repair-present-review-full-suite. Recovered stopped contribution
deb55a41fb7d46509d8f2b6f76662628 (3 paths: house/source_delivery.py,
tests/test_source_delivery.py, evidence/native-residents/review-queue-present-unassigned.md)
and re-landed its behavior against current source, fixing the two integration failures.

## What deb55a did (preserved)

- New `close_pending_present_review` in house/source_delivery.py frees one
  pending automatic review place when the contribution's merge into shared
  source produces the exact shared tree (already-present), the contribution
  is already integrated, or the pending help was already resolved as
  already-present. It resolves the help and writes the existing
  already-present disposition via `close_review`.
- Unassigned-only safety: it skips any request that has a
  `review_assignment`, any run with an active reviewer, and any run with an
  assigned request; a `check` callback re-verifies the request is unchanged
  and main has not moved before the help is resolved.
- Bounded probes: at most one `unchanged_main` merge preview per coordinator
  pass; a `ProbeCache` (`_PRESENT_PROBE_ATTEMPTS`) defers repeat previews for
  the same `(private/run, main:commit)` and never supplies a decision.
  Unreadable sources stay pending.
- `queue_review` computes candidates first and runs the present cleanup
  before opening new reviews; `automatic_review_key` requeues as a retry
  when a resolved already-present interrupted its terminal receipt.

## Why integration failed (two root causes)

- `test_queue_closes_only_a_unchanged_merge_and_releases_its_room`:
  `AttributeError: 'FakeRecord' object has no attribute 'ref'`.
  deb55a read main via `record.ref("refs/heads/main")`, which the
  housekeeping `FakeRecord` does not implement.
- `test_review_queue_migration_opens_eight_newest_first`:
  `KeyError: 'request'`. deb55a read the request key as
  `request["request"]` in `close_pending_present_review` and
  `automatic_review_key`, but the review-queue `Record` stub stores only
  `status`/`review_run`/`resident` per request. The queue key is the dict
  key, not a field of the value.

## Repairs made here

- Resolved the request key by identity scan of the requests dict
  (`item is request`) in both places; without a key the request is skipped,
  never guessed and never force-closed.
- Read main through the module's existing `git(record.root, ...)` helper
  via new `_main_head`, which returns `None` when the record has no source
  root (stub) or main cannot be read; `None` skips the probe and the
  closure. No `record.ref` anywhere in the new path.
- `unchanged_main` still accepts an optional shared `main` so the cleanup
  reads main once per pass.

## Checks observed

- Both named failing tests pass.
- Focused trio `tests.test_source_delivery tests.test_housekeeping
  tests.test_review_keeping_up`: 85 tests OK (80 before, +5 recovered).
- The same 7 targeted tests (5 recovered + 2 named) pass together.
- Related queue suites (test_help_backoff, test_review_loop,
  test_source_review, test_review_clock_wiring, test_home_mailbox_fairness,
  test_home_service_trace): 128 tests OK.

## Worth sentence

The cleanup frees a waiting review place only when a fresh, rechecked
presence proof says the change is already in shared source, so ordinary
reviews start sooner without ever closing an assigned one early.

## Handoff

Ready for independent integration review. Files changed:
house/source_delivery.py (sha256 0e30f47eb46b11c8b90f9d5cd8d41b43f8d09bf67fabe587c1fb4d7cb1a06b18),
tests/test_source_delivery.py (sha256 5a5d4f63ecd68be2c18ae57def7ee4454b21377a378705ea5b7990057ab9e6b3).
deb55a's queue-capacity fixture report remains at
evidence/native-residents/review-queue-present-unassigned.md; this task does
not own that file, so its measured capacity note is summarized above.
The milestone's remaining gate is the trusted phase/mailbox capture across
at least 20 non-review runs, unchanged by this repair.
