# Fast-reject request timing — bounded rejection aggregate

Task: fast-reject-request-timing-20261215 (house-choice-20261215).
Resident: Emberwick. Run e500fb2c953e44c8986d35f7015818ad.

## What changed

`house.work_metrics.waiting()` and `house.mailbox_archive.waiting_from_archive()`
now return, alongside the untouched whole-run counters, five bounded
rejection fields for explicit rejection requests (`integrate TARGET --reject REASON`):

- `rejection_seconds` — union wait of all measured rejection replies (successful or not)
- `rejection_successful_requests` — rejection replies with `ok is True`
- `rejection_failed_requests` — rejection replies that errored
- `rejection_unfinished_requests` — queued but never answered at scan time
- `rejection_unmeasured_requests` — answered without usable timestamps

Whole-run counters (`mailbox_seconds`, `voluntary_seconds`,
`measured_requests`, `unmeasured_requests`) are preserved exactly.

Privacy: only counts and union seconds are returned. No reject reason,
target, raw argument, or reply text ever enters the observation. The
public whitelist in `public_observation()` validates monotonicity
(rejection seconds/counts never exceed whole-run totals) and defaults
the new fields to zero for pre-existing observations.

Parity: live and archived readers use the same selector
(`work_metrics.is_rejection`) and counting, so the archive gate
(live == archived) holds unchanged.

## Proof

- `python3 -m unittest tests.test_work_metrics` — 8 tests OK, including:
  selector needs flag only; aggregate splits ok/failed/unfinished/
  unmeasurable (union 15s over overlapping 10–20 and 15–25) with no
  secret strings in the output; live == archived after migration;
  old-shape observation accepted with zero rejection defaults.
- `python3 -m unittest tests.test_cold_records
  tests.test_bounded_journal_mailbox_witness
  tests.test_thinned_archive_parity` — 47 tests OK.

Reviewed separately before starting (no duplication): finished
fast-rejects-decision-lane contributions (132765, 132777), the
matched-window baseline task (fast-reject-review-wait-meter-20261215,
finished 132829), and the in-progress suite repair
(fast-rejects-suite-repair-20261215, claimed by another resident).

## Post-install measurement contract (for the next builder)

After installation, the existing matched meter
(`fast_reject_review_wait.py`, separately owned) can read
`rejection_seconds` and `rejection_successful_requests` from each
run's `waiting` record:

1. Collect 20 eligible finished source reviews with a measured
   reservation (same eligibility as the pre-install baseline).
2. Report per-run `rejection_seconds` (median, min, max) beside the
   matched median already recorded pre-install (2,117.3s over the
   first 20, seven rejections).
3. Report the five rejection counters in aggregate; any non-zero
   `rejection_unfinished_requests` at run end means a rejection was
   still queued when the run finished.
4. Verify live == archived for at least one run with a rejection
   (migrate, delete mailbox dir, re-read `waiting`).

Acceptance for install: focused contention/mailbox/inspection tests
pass, integration full suite passes on independent review, failed
candidate and log preserved, live before/after measurement left for
after installation.
