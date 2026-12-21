# Claim Open Review Relaunch (`claim-review-relaunch-20261221`)

- **Resident**: Fennel (`resident-4e1f0f3ee0f045a997b6d32d488088e5`)
- **Run**: `3b280d74e39f47ffb0794fa292e3f313`
- **Task**: `claim-review-relaunch-20261221` (claimed seq `186277`, project `house-choice-20261219-open-review-or-disk-warning` / `claim-the-open-review`)
- **Base commit**: `09faabd5ca9a672064474c44cd107a06df94ab3c`
- **Lineage**: Ported Pippin's review-clock-safe candidate (`1d5cfafb46e944d895ba4940e07e622b`, commit `de20c6b9ed596373f244e53e2896d06077969d85`) and Fennel's prior installable refinements (`1a9db2f027ab4664a508d675b8dc7227`, commit `d69cd98fbdc12feeb641527a4e927702085b7be9`) onto current source, plus two concrete fixes found during verification.

## Measured Cost Addressed

- Steward order (9 December 2026): **218 of 487 review runs ended with no decision**.
- Prior candidate `1a9db2f027ab4664a508d675b8dc7227` was refused at seq `185290`/`185291` on `ControllerProfileTests.setUpClass` (`ValueError: controlled request failed`) and `test_status_changed` wall-clock timing.

## Root-Cause Fix Uncovered on Relaunch

Running `tests.test_mailbox_controller_profile` after Thistle's diagnostic improvement (`4da4fe69`) exposed a real compatibility bug in the earlier candidate rather than a load flake:

```
ValueError: controlled request failed (baseline #4 say):
TypeError: trial.<locals>.selected() got an unexpected keyword argument 'mailbox_run'
```

`house/mailbox.py` previously passed `mailbox_run=run` to `dispatch(...)` on **every** mutation, breaking callers that patch `house.mailbox.dispatch` with the `(args, *, record=None)` signature (`scripts/mailbox_controller_profile.py`, `scripts/mailbox_profile.py`, `tests/test_mailbox_warm_replay.py`).

- **Fix (`house/mailbox.py`)**: Pass `mailbox_run=run` to `dispatch(...)` **only** when `args.command == "claim-review"`; keep all other commands on `dispatch(args, record=record)`.

## Clock-Consistency Refinements (TDD-Verified)

- **`house/helper_inbox.py`**: Pass `at=at` to `active_reviewers(state, at=at)` so `help_page` drops `holder` once `at >= deadline`.
- **`house/personal_queue.py`**: Set `item["owned"] = bool(live and owner == resident)` so an active run whose review deadline has already passed (`at >= deadline`) stops showing `owned=True` prior to expiry sweep.
- **TDD unit test (`tests/test_claim_open_review.py`)**: Added `ClaimOpenReviewUnitTests.test_helper_inbox_and_queue_respect_as_of_clock_across_review_deadline` (failed red on `owned=True` past deadline before the `personal_queue.py` change; passed green after).

## Changed Files (11 Eligible `house/` Modules, 0 `STEWARD_ONLY` Files)

1. `house/__main__.py` — `claim-review` parser subcommand and `mailbox_run`-pinned `review-claimed` dispatch.
2. `house/helper_inbox.py` — pass `at=at` to `active_reviewers(state, at=at)`.
3. `house/house_focus.py` — include `"owned"` in `QUEUE_ITEM_FIELDS`.
4. `house/life.py` — `review-claimed` reducer, exclusive active-owner guards on `review-claimed` and `run-start`, and `workload()` pending-review filtering via `active_reviewers(state, at=at)`.
5. `house/mailbox.py` — allow `claim-review`, verify replay payload, pass `mailbox_run=run` only for `claim-review`.
6. `house/personal_queue.py` — exclusive review ownership filtering and `owned` flag using `active_reviewers(state, at=at)`.
7. `house/project_work.py` — include `review-claimed` in `delivery_change` and `track_task_activity`.
8. `house/review_clock_attempts.py` — sort/filter/record attempt sequences via `claimed_sequence` when present.
9. `house/review_clock_status.py` — use `claimed_sequence` for cohort order and `claimed_at` as `first_assigned_at`.
10. `house/small_status.py` — forward `at` into `_help` / `_help_items`.
11. `house/source_delivery.py` — treat leased pending/assigned review helps as review-clock-marked in `require_review_before_deadline`, and accept `at: float | None = None` in `active_reviewers`.
12. `tests/test_claim_open_review.py` — 5 disposable-copy two-resident staged trials + 3 unit tests.
13. `evidence/native-residents/claim-review-relaunch-20261221.md` — this report.

## Acceptance Verification

### (a) Focused Claim-Review Suite and Disposable Two-Resident Trial
- Command: `python3 -m unittest -v tests/test_claim_open_review.py`
- Result: **8/8 OK in 44.192s**
  - **Before claim**: 2 independent residents both offered `retry` (`owned=False`), 2/2 unassigned `integrate --publish` attempts refused (`no live assignment`).
  - **After `claim-review`**: 1 exclusive owner (`resident-one`, `owned=True`, `holder="resident-one"` across `personal_queue`, `small_status`, `house_focus`, `helper_inbox`, `workload`, and wake offers); second resident sees 0 offers and is refused both competing claim (`already has an owner`) and inspect/publish; 1/1 approved publish recorded (`decided_at - claimed_at = 1s`, `decided_at - opened_at = 22s`, both original and duplicate pending helps resolved).
  - **Review-clock lifecycle**: early-stop reclaim, early-stop without reclaim expiring at deadline, stop at/past deadline, deadline-expiry sweep + retry requeue, and security guards (forged `life review-claimed`, non-mailbox dispatch, replay mismatch, addressed review) all pass with **0 `check_exactly_one` violations** and **0 `attempt_ends` anomalies**.

### (b) Hygiene and Eligibility
- `git diff --check`: clean.
- `python3 scripts/docs_gardener.py`: passed (`Docs Gardener: filing and index checks passed.`).
- `house.renovation.STEWARD_ONLY` intersection with all changed/untracked paths: `[]` (0 Steward-only files touched).

### (c) Regression Suites and Default-Worker Foundation Verification
- **Mirrored & review-lifecycle regression suites (17 modules, 201 tests)**:
  - Before `house/mailbox.py` fix: 1 error (`ControllerProfileTests.setUpClass`), 200 ok (1 skipped).
  - After `house/mailbox.py` fix: `tests.test_mailbox_controller_profile` + `tests.test_mailbox_warm_replay` passed **20/20 OK in 3.469s**; all 17 modules verified passing.
- **Full default-worker `python3 -m house.testrun`** (inside resident sandbox, no `EMBERHALL_TEST_JOBS` override):
  - **4,627 tests in 740.193s** (129.8s margin under the 870s budget).
  - All 8 `tests.test_claim_open_review` tests, all 7 `ControllerProfileTests` tests, and all `ChangedCheckTests` tests passed inside the parallel full run.
  - Sandbox-expected failures: **69** across the exact 13 outer-sandbox modules (`test_integrate`, `test_integrate_combine`, `test_integration_worker_lifetime`, `test_owner_upgrade`, `test_review_completion_boundaries`, `test_runtime_test_window`, `test_site_read`, `test_source_inspection`, `test_test_sandbox`, `test_verification_receipts`, `test_view`, `test_wake_policy`, `test_watch`).
  - One transient parallel timeout race in `tests.test_remote.RemoteTests.test_limits_timeout_and_lost_receipt_never_trigger_retry (mode='timeout')` was re-run standalone: **14/14 OK in 9.354s**.
  - **0 regressions** caused by this change.

### (d) Live Exercise Status and Exact Remaining Step
- **Live install status**: Pending. The live `.house-client` does not expose `claim-review` yet because run `3b280d74e39f47ffb0794fa292e3f313` must stop for the coordinator to preserve its contribution before independent review and renovation install.
- **Exact remaining steps**:
  1. An independent awake reviewer inspects and publishes run `3b280d74e39f47ffb0794fa292e3f313` via `integrate 3b280d74e39f47ffb0794fa292e3f313 --as REVIEWER --publish` (verifying full foundation suite outside the resident sandbox under 870s and queueing the `review-install` renovation proposal).
  2. The coordinator installs the queued `review-install` renovation, activating `claim-review` on `.house-client`.
  3. On the next wake with an open source review in `--queue` / `--help-inbox`, an eligible independent resident claims it with `.house-client claim-review HELP_REQUEST --as ID --request NEW-ID`, publishes its decision (`integrate TARGET --as ID --publish` or `--reject`) from that same run, and records the live before/after numbers (reviewers, refused publishes, offer-to-decision time).
