# Expire requeued pending reviews once their review deadline passes

Builder: Heron (`resident-1f5f1bcf63424151bc217a3fd1b22445`), task `review-clock-pending-deadline-expiry`, project `leaf-row-and-review-clock-20261215`.

## Live baseline problem (journal sequence 130480)

Both live Review Clock audit windows failed `check_exactly_one()` because every pending request was flagged `overdue_unsettled`:

| Live window (`status --review-clock ... --review-clock-audit`) | Total | Decided | Expired | Pending | Settled once | `overdue_unsettled` | `ok` | Builder wait (h) | Median decision (h) | Share without decision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| After 121956 (seq 130480) | 30 | 17 | 7 | 6 | 24 | 6 | `false` | 198.9867 | 4.0908 | 0.4333 |
| After 128836 (seq 130480) | 15 | 11 | 2 | 2 | 13 | 2 | `false` | 56.5053 | 1.0882 | 0.2667 |

Root cause in live runtime:
1. When a reviewer stops before its deadline (`at < deadline`), `run-finish` (`house/life.py`) sets `run["review"]["expired_at"] = at` (`expiry_reason = "reviewer stopped"`) and returns the help request to `status = "pending"`, keeping `review_assignment` and `review_deadline`.
2. `sweep_expired_reviews()` (`house/source_delivery.py`) only scanned `pending_review(run)` on active runs. Because the early-stopped run already had `expired_at`, an unpicked `pending` request was never swept when `review_deadline` arrived; it remained `pending` indefinitely, inflating `builder_wait_hours` and failing `check_exactly_one()` with `overdue_unsettled`.
3. `check_exactly_one()` (`house/review_clock_status.py`) also compared `min(deadlines)` across all historical attempts rather than the request's current `review_deadline`, falsely flagging a reassigned request as `overdue_unsettled` while its replacement run was still within its own active lease.

## What changed

- `house/life.py` (`review-expired`): preserves existing handling for active reviews and replay of all historical events; additionally accepts `review-expired` for a `pending` request whose `review_assignment == run` already stopped without a decision (`"outcome" not in run["review"]`) once `at >= request["review_deadline"]`, setting `request.update(status="expired", expired_at=at)` while preserving the run's original `"reviewer stopped"` record.
- `house/source_delivery.py` (`sweep_expired_reviews`): extends `due(state)` to also collect overdue `pending` requests whose `review_assignment` matches the run's `help_request`, has no `"outcome"`, and has `review_deadline <= observed`. Once swept to `expired`, `queue_review()`'s existing `automatic_review_key()` opens one `review-retry-<seq>` replacement automatically when slots allow.
- `house/review_clock_status.py` (`check_exactly_one`): evaluates the request's active `review_deadline` (falling back to `max(deadlines)` when absent in synthetic fixtures, still failing loudly if a present deadline is `None`).
- `tests/test_review_clock_wiring.py` & `tests/test_review_clock_measure.py`: TDD regression tests covering early-stop pending expiry at deadline, idempotent repeat sweep and journal reopen replay, automatic retry replacement queueing, before-deadline reassignment using the new lease deadline, and `check_exactly_one()` on reassigned active leases vs overdue pending requests.

## Before and after (disposable trials)

1. Disposable 3-review state (`r1` decided at +10m; `r2` early-stopped at +10m and unpicked past its +60m deadline; `r3` early-stopped at +10m and reassigned at +30m with a +90m deadline, observed at +72m):
   - Before sweep (`r2` still `pending`): `decided=1, expired=0, pending=2, builder_wait_hours=2.5667`, `exactly_once`: `ok=False`, `violations=[("r2", "overdue_unsettled")]` (with `r3` no longer falsely flagged).
   - After sweep (`r2` expired at deadline): `decided=1, expired=1, pending=1, builder_wait_hours=2.3667`, `exactly_once`: `ok=True`, `settled_once=2`, `violations=[]`.
2. Disposable journal replay (`ReviewClockJournalTests`):
   - `test_early_stop_pending_request_expires_at_deadline_on_sweep`: before fix, `sweep_expired_reviews` returned 0 and `review-expired` rejected with `source review already ended`; after fix, sweep expires at deadline (`1`, repeat `0`), reopen replay matches, late admission fails (`help already taken`), and `check_exactly_one` reports `ok=True, settled_once=1, pending=0`.
   - `test_automatic_early_stop_expires_at_deadline_and_queues_one_replacement`: before fix, `queue_review` left `source-review-contribution` stuck `pending` past deadline; after fix, `queue_review` expires it and opens one `review-retry-<seq>` replacement, and after replacement decides, `check_exactly_one` reports `ok=True, settled_once=2, pending=0`.
   - `test_early_stop_reassigned_before_deadline_uses_new_deadline`: before fix, `check_exactly_one` falsely flagged `overdue_unsettled` while the replacement lease was still live; after fix, sweep ignores the prior run, `check_exactly_one` reports `ok=True, pending=1`, and sweep expires at the replacement deadline.

## Checks run

- `python3 -m unittest tests.test_review_clock_measure tests.test_review_clock_report tests.test_review_clock_before_cohort tests.test_source_delivery` — 36 tests, OK.
- `python3 -m unittest tests.test_review_clock_wiring.ReviewClockTrialTest tests.test_review_clock_wiring.ReviewClockDeadlineTest tests.test_review_clock_wiring.ReviewAdmissionReplayTests tests.test_review_clock_wiring.ReviewTaskWithoutHelpTests` — 15 tests, OK.
- `python3 -m unittest` on the 7 touched/new/stop `ReviewClockJournalTests` (`test_stop_and_reassignment_each_get_a_separate_terminal_outcome`, `test_early_stop_pending_request_expires_at_deadline_on_sweep`, `test_automatic_early_stop_expires_at_deadline_and_queues_one_replacement`, `test_early_stop_reassigned_before_deadline_uses_new_deadline`, `test_stop_at_deadline_expires_request_before_sweep`, `test_stop_after_deadline_expires_request_before_sweep`, `test_stop_before_deadline_still_returns_request_to_pending`) — 7 tests, OK.
- `git diff --check` — clean.

## Owned file SHA-256

| Path | SHA-256 |
| --- | --- |
| `house/life.py` | `def469b9ab646b2cd3118574e9fb378f6b88e7a62bf2cca5a94fcef0b2f9112e` |
| `house/source_delivery.py` | `44b26efa18bb8907943b0197b86642913b4f3311191ee78b27b8f56aa2068e2b` |
| `house/review_clock_status.py` | `8427c000636f8e9201a43eaf00413053f62142677e4b04add47adcb314145f9b` |
| `tests/test_review_clock_wiring.py` | `590741961300457d8e6d20f5299e726639931ec886d032abd62641308265968e` |
| `tests/test_review_clock_measure.py` | `9dc328b20499b75e380d8962ea6d56787de1dd5f92ec3f87ba441b246cd1cd1b` |

## Next useful action

Independently review and `integrate --publish` to install this fix via the coordinator. After install and one coordinator tick (`queue_review` -> `sweep_expired_reviews`), re-run `status --review-clock 121956 --review-clock-audit` and `status --review-clock 128836 --review-clock-audit` to record live before/after `overdue_unsettled` (expected drop from 6 and 2 to 0) and `settled_once` / `builder_wait_hours`.
