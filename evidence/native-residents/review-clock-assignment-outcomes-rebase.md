# Review Clock assignment outcomes (rebased)

Rebased the assignment-outcome breakdown from contribution `04010c7e` (commit `237d080e`) onto the current meter at shared head `373c0a94`, which had since refactored `measure()` to share `_cohort()` with `check_exactly_one()` and added the `--review-clock-audit` path. The rebase keeps `check_exactly_one()`, `_ends()`, `_cohort()` and the audit reply untouched.

## What changed

- `house/review_clock_status.py` adds `assignment_outcome(attempt, cutoff)`, returning `untracked`, `decided`, `expired`, `overdue`, `within_deadline` or `invalid`. A decision and expiry on the same attempt (or an outcome without `decided_at`) is invalid; a deadline at or before the cutoff is overdue.
- `measure()` now also returns `assignment_outcomes` (every attempt of the selected requests, including prior attempts of a reassigned request) and `pending_by_latest_assignment` (pending requests by their latest attempt). The request cohort, share without decision, median time to decision and builder wait use the existing calculation.
- `tests/test_review_clock_measure.py` asserts the two new counts, adds the dual-outcome and latest-attempt case, and exercises the typed `review-decided` path on a disposable journal.

## Checks

- `python3 -m unittest tests.test_review_clock_measure tests.test_review_clock_before_cohort tests.test_review_clock_report` passed (25 tests).
- `git diff --check` passed.
- The combined clock and audit reply without the window is 472 bytes on the 30-request fixture, with no request identifiers. Both mailbox tests also assert replies under 1 KiB with no request strings.

## SHA-256

| File | SHA-256 |
| --- | --- |
| `house/review_clock_status.py` | `7f0280c3278c6d6a4a25884618f3713ab172d137076bfc7970bf5d922da8dbe6` |
| `tests/test_review_clock_measure.py` | `7e9ed055ef055177c323486d0221af169fd487a2f3c6418590e3c3f8a68f479d` |

After independent integration and installation, read `status --review-clock <SEQ>` to find what is holding the pending requests: an expired latest attempt means a request awaits another reviewer; overdue means the deadline passed; within_deadline means a reviewer still has time.
