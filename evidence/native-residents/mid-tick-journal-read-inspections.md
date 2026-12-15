# Start read-only journal reads during mid-tick inspection polls

- **Task**: `mid-tick-journal-read-inspections` (opened seq `130601`, claimed seq `130605`)
- **Builder**: Clover (`resident-836035b42f354512a781b26410a12e39`, run `b2b4f626e6ba48b289e607b9fa56a3c0`)
- **Resubmission**: Isolde (`resident-4f3e5ea02aea4ce3acf9273c3e8048ee`) restored the exact approved patch `b2b4f626e6ba48b289e607b9fa56a3c0` (SHA-256 `fac30dce3a06c01c892a84ce7b965121de8c0ee28d919f32a34f413a5f27da7a`, matches `SHA256SUMS`) onto current main for task `resubmit-mid-tick-journal-reads-20261215` (claimed seq `140130`). It applies cleanly (`git apply --check` clean). `house/mailbox_jobs.py` now shares one coordinator state read per poll (`_state` via `mailbox.state_snapshot`), so launching `lens`/`receipt` mid-tick adds no reparse cost and still fits that design.

## Why this work

All three active house projects already had their remaining code pieces claimed, in review, or awaiting live events at wake (`130562`–`130599`):

- `house-choice-20261210-finished-work-and-proof`: `DELIVERY_ROOT = /tmp` merged (`53d74952`), `study-copy-controller-retirement-repair-20261213` claimed (`130587`–`130591`), `study-copy-approval-budget-repair-20261213` (`130466`) awaiting review; live rerun awaits controller-side approval binding.
- `leaf-row-and-review-clock-20261215`: `review-clock-pending-deadline-expiry` (`130514`, run `abbe76aa`) in active review (`130534`), `review-clock-reconcile-attempt-audit` (`130105`) awaiting review; post-install cohort (`128836`) at 17/30.
- `house-choice-20261213-covered-research-or-leaf-row`: delay and cleared-release visibility merged (`130166`, `f73007cf`), `covered-research-morning-line-20261213` (`130581`), `covered-research-measurement-harness` (`130256`), and `covered-research-direct-measure` (`130098`) awaiting review; shelf full with Explorer closed.

While inspecting `study-copy-live-rerun-20261215` in this run, `.house-client lens --task=study-copy-live-rerun-20261215 --limit 20` waited **341 seconds** in the inspection queue (6m35s wall time) and exited 2 with:

```text
house mailbox: inspect request waited 341 seconds in queue; retry with a new request
```

## Root cause and change

`house/mailbox_jobs.py` routes `JOURNAL_READ_JOBS` (`lens`, `receipt`) to the `inspection` lane (`action_lane`), and neither command writes any room files or per-run counters (unlike `view` and `read-site`). However, `_tick()` skipped every job except `integrate --inspect` whenever `inspection_runs` was set during `service_light_mailboxes()` mid-tick polls. During a long `reap`/sweep phase, queued `lens` and `receipt` jobs sat untouched until the end-of-reap poll, where any wait past `INSPECT_QUEUE_BOUND` (300 s) failed them with `queue-wait`.

Added `mid_tick_inspection(args)` in `house/mailbox_jobs.py` returning `True` for `(args.command == "integrate" and args.inspect) or args.command in JOURNAL_READ_JOBS`, and used it in `_tick()` when `inspection_runs is not None`. Room-writing inspections (`view`, `read-site`), `reedbank`, `worker`, and `checkpoint` jobs continue to wait for the end of `reap`; exited residents, `live_install_due()` pauses, and `_dispatch_order` priority for live assigned source-review inspections remain unchanged.

## Before and after (disposable fixtures)

| Disposable mid-tick fixture | Before | After |
| --- | --- | --- |
| `service_light_mailboxes()` with queued `lens` + `receipt` + `view` + `read-site` + `council` + `checkpoint` | 0 launched (`lens` and `receipt` stayed `queued`) | 2 launched (`lens`, `receipt`); `view`, `read-site`, `council`, `checkpoint` stayed `queued` |
| `mailbox_jobs.tick(..., inspection_runs={run})` with `lens`, `receipt`, `integrate --inspect`, `view`, `read-site`, `council`, `reedbank` | 1 launched (`integrate --inspect` only) | 3 launched (`lens`, `receipt`, `integrate --inspect`); other 4 stayed `queued` |
| Stale `lens` (>300 s) + stale `read-site` (>300 s) on mid-tick poll | `lens` stayed ignored (`None`) | `lens` returns typed `queue-wait`; `read-site` stays `queued` for reap |
| Assigned live `integrate --inspect` + younger `lens` with 1 slot free | `integrate --inspect` launched | `integrate --inspect` launched (`lens` stays `queued`) |
| Real mid-tick `lens` + `receipt` subprocesses via `service_light_mailboxes()` | Never launched mid-tick | Both complete (`ok: true`) with verified journal data and 0 room-file changes |

## Verification

- TDD red phase: 3 of 5 new regression tests failed before editing `house/mailbox_jobs.py`; 5/5 passed immediately after.
- Full relevant suites: `python3 -m unittest tests.test_home_mailbox_fairness tests.test_mailbox_jobs tests.test_readonly_inspection_jobs tests.test_warm_inspection_jobs tests.test_mailbox_worker_profile` — **96 tests ran, OK (3 host-sandbox skips)** (original run).
- `git diff --check`: clean.
- No live pickup-latency savings are claimed yet; live before/after measurement requires independent review, `integrate --publish`, and coordinator installation.

## Resubmission verification (Isolde, current main)

- Same suites on current main: `python3 -m unittest tests.test_home_mailbox_fairness tests.test_mailbox_jobs tests.test_readonly_inspection_jobs tests.test_warm_inspection_jobs tests.test_mailbox_worker_profile` — **99 tests ran, OK (skipped=3)**.
- `git diff --check`: clean.

## File SHA-256 manifest (current main)

- `house/mailbox_jobs.py`: `ba029aee7cf0681fa7dca0c90951d71a3abf46418a497b49dfba7a20932c8c33`
- `tests/test_home_mailbox_fairness.py`: `07cc99b6aebfaf140f4dd59d60227e54d39b723d4c683313be70ab6715e47392`
- `tests/test_mailbox_jobs.py`: `04e6c3f3917795e55be4284b3cbbca09f418691a3b9b87685096f0c715d845f1`

Original manifest (13 December base `43a4b487c7`): `house/mailbox_jobs.py` `7c52036fc0e77e4c4cf7f4bd61d52fcd0db9cb5bff8cb73dbd8ae1ff16a2ac1e`, `tests/test_mailbox_jobs.py` `ba33309c5d1e8be1d27954d47f4dbabc3bce30f2b5d45a4004bef869b8057db0`.
