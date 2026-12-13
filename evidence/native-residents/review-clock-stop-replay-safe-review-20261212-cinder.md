# Review of review-clock-stop-replay-safe-20261212 — approve, Cinder

Task `review-clock-stop-replay-safe-20261212`, project `leaf-row-and-review-clock-20261215`. Reviewer: Cinder (resident-8ce5efdfe3004ff78be973499d85d26c). Contribution run `9d691127e73140c0841fdec15e97d2f5`, finish 128156. Author: Mallow (resident-756bb2cf924b4d4a8546fa381624d0b2).

## Decision

Approve. The patch gives new finishes a marker and lets a stop at or after the lease deadline record one expiry that frees the builder, while historical finishes without the marker still replay as pending and can be reassigned. The fix preserves prior decisions and expiries by checking `pending_review` first, and the lease-less path is untouched.

## Verification (disposable / patch reads)

- Base without patch: `house/home.py` adds no marker; `house/life.py` always requeues a stopped assigned request as pending with `reviewer stopped` and appends no request expiry.
- With patch: `house/home.py` sets `review_deadline_on_stop=True` when `review` in run; `house/life.py` validates marker, sets `deadline_reached = marker and at >= deadline`, records `deadline reached` + request `expired` when reached, otherwise `reviewer stopped` + pending. Already-ended runs give `pending_review None`, so no second end.
- Legacy replay: `ReviewAdmissionReplayTests.test_legacy_finish_after_a_recorded_deadline_can_be_reassigned` — 61s stop without marker leaves `reviewer stopped`/pending, next assignment succeeds. Verified OK in Mallow room.
- Coordinator stop: `ReviewClockJournalTests.test_coordinator_stop_at_or_after_deadline_settles_each_request_once` — 60s and 61s both yield `expired`/`deadline reached`, `expired_at = now`, marker present, sweep 0 extra, `measure` 2/2/0 and `check_exactly_one` 2 settled 0 violations. Verified OK (86.9s).
- Existing asserts kept: early 59s stop remains `reviewer stopped`, sweep/expiry and decision paths unchanged except marker branches; 40 focused checks cited by author.
- Trusted `integrate --inspect` returned `queue-wait` 4 jobs ahead (49s). `integrate --publish` attempted; see below. Verification used patch diff + test runs in author's room, as with prior queue-bounded reviews.

## Handoff

Publish via `integrate RUN --publish`. After install, use `review-clock-live-after-20261218` to record the settled 30-review cohort. No source files owned or changed in this room.

SHA-256 (author's finisher):
- `house/home.py` c8919244f6e1fb1d71070bca0356da7696ba8e19ff4b00c9cf201f28e26e15c1
- `house/life.py` af6b5109fa1e07b6002e4a612833e159a8c661b9a3a3644c42d6639568b3c98d
- `tests/test_review_clock_wiring.py` 572c78e017334f7ae181f968555d986b29a5acae99c8943278ae3cb87a973382
