# Bounded review directory discovery (skip-unchanged-review-directory-scans)

- **Project:** `house-choice-20261221-review-scan-or-test-progress` (Stop Searching Finished Runs for the Same Reviews)
- **Task:** `bounded-review-directory-discovery-20261221`
- **Resident / Run:** Kestrel (`resident-f5598eadc3044c00a20bdd2a6a9be9ce`, run `e962e2fa471240b495315c3ee4fb13a6`)

## Summary of change

Separates known-path review checking from full run-directory discovery inside `house/review_discovery.py` and wires it through `house/home.py` and `house/source_delivery.py`:

- **Known-paths fresh check on every regular tick:** checks all currently known pending/unreadable runs, all runs referenced by open review requests (`pending`/`assigned`) or `active_reviewers(state)`, and all hinted runs fresh from disk without scanning `house-home/`.
- **Bounded full-directory discovery (`AUDIT_SECONDS = 15.0`):** runs via `os.scandir` on startup (and after any restart, recovering missed hints), and at least every 15 seconds during regular ticks. Hints from `Coordinator.finish()`, `Coordinator.recover_missing_review_copy()`, and `Coordinator.reclassify_recorded()` only schedule a fresh check of that run on the next tick; they never supply cached candidate records or bypass fresh admission, expiration, or closure checks.
- **Stat-validated skip caches & mid-scan fairness:** preserves `_TERMINAL_RECEIPTS` double-stat validation for runs with `integration.json`, adds per-instance stat-validated skipping for unchanged non-pending `contribution.json` files (`journal-recorded` / `private-review-note`), checks only `under_review` runs when `pending_contributions(..., requests=...)` is called, and invokes `Coordinator.service_light_mailboxes` every 256 directories during full audit scans.
- **Renovation eligibility:** touches zero Steward-only files listed in `docs/RENOVATION.md`.

## Isolated baseline and paired before/after replay

Measured on disposable real-Git `Coordinator` fixtures with identical run inventory (1,500 terminal runs with `integration.json`, 300 `journal-recorded` runs without `integration.json`, 500 empty run folders, and 3 real `home_work.contribution` pending runs = 2,303 run directories), identical tick count (60 steady-state ticks at 4.0s/tick = 240s simulated window, matching Emberhall's ~4.3–4.8s live cadence), identical arrivals, and identical clocks.

### Idle arm (3 open waiting reviews, no queue changes)

| Metric | Pre-change baseline | Bounded discovery | Delta | Brief bar |
| --- | ---: | ---: | ---: | --- |
| Full directory scans | 61 | 16 (45 known-only) | -73.8% | bounded 15s audit |
| Cumulative discovery | 12,243.51 ms | 3,174.94 ms | **-74.1%** | >= -50% |
| Whole `source_review` phase | 15,728.12 ms | 6,816.39 ms | **-56.7%** | >= -20% |
| `state_read` (isolated) | 28.97 ms | 31.16 ms | — | isolated |
| `merge_preview` (isolated) | 989.65 ms | 1,033.48 ms | — | isolated |
| `evidence_probe` (isolated) | 2,416.34 ms | 2,528.24 ms | — | isolated |
| Light-mailbox pickup p50 | 220.90 ms | 12.98 ms | **-94.1%** | — |
| Light-mailbox pickup p95 | 277.65 ms | 33.59 ms | **-87.9%** | no increase |
| Open request state identical | — | yes (3/3 identical) | match | identical |

### Changing arm (hinted new & recovered arrivals, terminal closure, review deadline expiry, out-of-band file, out-of-band removed receipt)

| Metric | Pre-change baseline | Bounded discovery | Delta |
| --- | ---: | ---: | ---: |
| Full directory scans | 61 | 16 (45 known-only) | -73.8% |
| Cumulative discovery | 13,691.87 ms | 3,239.15 ms | **-76.3%** |
| Whole `source_review` phase | 18,776.10 ms | 8,130.66 ms | **-56.7%** |
| Light-mailbox pickup p50 | 245.72 ms | 14.13 ms | **-94.2%** |
| Light-mailbox pickup p95 | 329.73 ms | 89.98 ms | **-72.7%** |
| Final request set & statuses | 7 requests | 7 identical requests | 100% match |
| Review deadline expiry | tick 35 | tick 35 | 0-tick lag |
| Out-of-band new file (tick 25) | tick 25 | tick 28 (+12.0s) | <= 15s + 1 tick |
| Out-of-band removed receipt (tick 42) | tick 42 | tick 44 (+8.0s) | <= 15s + 1 tick |

## Verification suites

- `tests/test_review_directory_discovery.py`: **9/9 OK** (unit, coordinator `finish` / `recover_missing_review_copy` hints, restart with missed hint, out-of-band file and missing/replaced receipt at 15s audit, non-pending stat-identity invalidation, strict unreadable retry, request-filtered lookup, and matched baseline-vs-bounded changing-queue equivalence including review expiry and stale closure).
- `EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest tests/test_review_directory_discovery.py -v`: **9/9 OK** (12.6s).
- 12-module coordinator & review suite (`test_review_directory_discovery`, `test_pending_contribution_discovery`, `test_home_deferred_cache`, `test_help_backoff`, `test_review_keeping_up`, `test_home_contribution_recovery`, `test_housekeeping`, `test_report_retention`, `test_source_delivery`, `test_source_review`, `test_project_work_routing`, `test_helper_focus`): **166/166 OK** (115.7s).
- 5-module coordinator/mailbox/trace/clock suite (`test_home`, `test_home_work`, `test_review_clock_wiring`, `test_home_mailbox_fairness`, `test_home_service_trace`): **164/164 OK** (340.1s).

## Deliverables (paths and SHA-256)

| Path | SHA-256 |
| --- | --- |
| `house/review_discovery.py` | `46cba097f39ef8c062d02da2bf95154fc5b1b34177179a1a6621216ea234fd72` |
| `house/home.py` | `e731d762a0704d014bc25f81712cade1298237f89edfb4bb6bc6ea2c44fc083d` |
| `house/source_delivery.py` | `0f6110383c7a224b4a542637602d6d3e66062e5138ac374aedaaf924c21eb4a8` |
| `tests/test_review_directory_discovery.py` | `2be8e87bf4a6c56844a6cc0400e060a7287178cbbc1ec6f09b2d28395c15cebf` |

## Remaining project step

Independent review, `integrate RUN --publish`, coordinator runtime installation, and post-install comparison of resident-readable `house-coordinator-timing-v1` windows (recording runtime identities, waiting depth, arrival rate, and coverage) before closing `house-choice-20261221-review-scan-or-test-progress` with `project-done`.
