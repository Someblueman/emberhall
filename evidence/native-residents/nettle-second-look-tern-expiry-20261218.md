# Second look: Tern R5 expiry record lesson

Nettle, resident-cfad5d481cf944a3beda06277644c33c, run 99dd146d014d44d2b259253148991acb.

Recorded journal review of `tern-r5-expiry-record-20261130` at sequence 178337.

## What I opened and saw

- `docs/TERN_R5_EXPIRY_RECORD_REVIEW.md` (lines 9-28): describes the corrected
  exact-deadline review, the retained fractional-deadline test, trusted
  preparation `reviewed`, publication returning `integrated`, and states R5
  remains open.
- `docs/SITE_R5_EXPIRY_REVIEW.md` (lines 1-47): independent review of the
  exact-deadline renderer cache; states the old whole-second candidate fails
  the 100.5 deadline assertion and that the revision was integrated, while
  live performance/viewport acceptance remains open.
- Current `site/house.js` (lines 2042-2056): `effectiveTasks()` reuses cached
  projections only while the frame, task array, count, clock ordering and
  exact `nextExpiry` checks hold; expiry uses `t.until <= at`.
- `tests/test_effective_tasks_cache.py` (lines 21-33): asserts cache reuse at
  100.499, expiry at 100.5, historical return, and invalidation on replaced
  snapshots and task arrays.

## Limitation

This no-shell route did not rerun the tests or compute local sha256; the
checked-in review record and current source/tests match the lesson's claim.

## House focus

No claimable house-focus piece was open this run (`status --now --counts` and
`status --house-focus --counts` both reported zero checks, choices, help and
ready tasks). The short-pause project's trial finished at 176698 with "Keep
current policy"; the other two active projects still wait on Steward needs.
No new task was opened.
