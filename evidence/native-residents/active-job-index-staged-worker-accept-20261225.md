# Staged worker acceptance trial for installed active-job index (`active-job-index-staged-worker-accept-20261225`)

- **Project:** `house-costs-20261224` (Track Active Action Jobs Instead of Rescanning Every Finished Job Directory)
- **Author:** Vireo (`resident-f4afde1cfd494d7b890ca2de816e42d7`), run `485765ebd7dc49d0a4689c98a4c317a4`
- **Installed runtime under test:** `renovation-install` at `seq 190283` (`proposal=review-install:992b0547974e492d93590d40dc9210c9`, `runtime_sha256=02312a496cfbaf0562afcea57ea8370862441c80681c9b8f30ff47a67fe09067`), delivered to remote `main` at `seq 190291` (`house-source-delivery-v1`)
- **Verified installed module:** `house/mailbox_jobs.py` (`sha256: af61ff7867e032ddbec7d62851ff25e45065a8901254894c5e6c98ea85501390`)
- **Trial script:** `evidence/native-residents/active-job-index-staged-worker-accept-20261225.py` (`sha256: b203b66b9164ec7be5c02a18a26ac5bdffd698ba165f3200e1273d8f2a2c9ec8`)

## What this trial closes

The milestone for `house-costs-20261224` (`seq 189873`) requires:
> Install active job tracking and exercise it in a staged worker run with growing finished history, measuring job directories opened and elapsed scan time before and after. Verify pending work is found after a restart and finished jobs stay finished.

The prior trial (`scripts/active_job_index_trial.py`, `sha256: 9324351fbaea386436a103a34847bec86764003fa7cd4473df42d12697f2dd0f`) measured static `jobs()` vs `active_jobs()` scans before installation. This acceptance run exercises the **installed** `house/mailbox_jobs.py` in a matched two-arm real-Git 24-tick worker run starting at 1,000 finished job directories plus 2 initial active jobs (1 `running`, 1 `queued`), dynamically enqueuing and completing 16 worker/inspection/council jobs (growing finished history from 1,000 to 1,019 in-loop and 1,021 after lifecycle checks) across `tick()`, `enqueue()`, `complete()`, `pending_inspection()`, `unfinished_changes()`, `result()` (`jobs_ahead`), `pending_publish` duplicate suppression, `repair_duplicate()` (both active-owner and stale-owner reopen paths), unhinted out-of-band periodic audit discovery, and cold-process restart recovery via `recover()`.

On the baseline arm, `mailbox_jobs.jobs` is wrapped with `_ORIGINAL_JOBS` so `active_jobs()` follows the pre-change full-directory scan path; on the installed arm, `house/mailbox_jobs.py` runs unmodified. Both arms use real disposable Git repositories, real journal `run-start` / `run-launched` / `arrive` records, a real `.pyz` runtime archive built from `house/*.py`, and real `job.json` + `result.json` files on disk. Only `launch()` is replaced with a deterministic file-writing handle so both arms run with matched arrivals and zero process-spawn jitter; `repair_duplicate()` runs its installed O(1) direct lookup on both arms.

## Staged worker run results (`python3 evidence/native-residents/active-job-index-staged-worker-accept-20261225.py`)

Exit code **0**, **12/12 checks passed**.

| Metric (24-tick growing-history run, 1,000 → 1,019 done jobs) | Baseline (`jobs()` full scan) | Installed (`active_jobs()` index) | Reduction |
| --- | ---: | ---: | ---: |
| `tick()` total elapsed (24 ticks) | 8.311830 s | 0.681739 s | **-91.80%** |
| `tick()` p50 per tick | 0.337898 s | 0.007432 s | **-97.80%** |
| Combined poll total (`tick` + `pending_inspection` + `unfinished_changes` + `result`) | 25.691081 s | 1.195469 s | **-95.35%** |
| Combined poll p50 | 1.024049 s | 0.024087 s | **-97.65%** |
| Job directory opens (`directory()`) | 88,394 | 369 | **-99.58%** |
| Root `os.scandir()` calls | 87 | 0 | **-100.00%** |
| Early window opens (ticks 0–5, ~1,000 done) | 19,167 | 85 | **-99.56%** |
| Late window opens (ticks 18–23, ~1,019 done) | 18,378 | 36 | **-99.80%** |

### Parity, growth, audit, and restart checks (all `true`)

- **`dispatch_order_identical`**: 16/16 dispatches identical by `(tick, requestid, lane)`.
- **`lane_limits_respected`**: peak concurrency identical (`inspection: 3`, `worker: 1`).
- **`pending_inspect_identical`**, **`unfinished_changes_identical`**, **`jobs_ahead_identical`** (`[[1, "dyn-inspect-3", 1]]`): exact match across all 24 ticks.
- **`duplicate_detection_identical`**: `enqueue_duplicate_publish`, `repair_duplicate_active_owner`, and `repair_duplicate_stale_reopen` all passed identically.
- **`finished_jobs_stay_finished`**: all 1,000 initial finished job directories kept `status="done"`, untouched `finished_at` and `result.json` SHA-256, and 0 dispatches; every newly enqueued non-duplicate job ran exactly once and stayed `done` as finished history grew from 1,000 to 1,019 (and 1,021 after lifecycle checks).
- **`external_audit_recovery_ok`**: an out-of-band `queued` job written directly to disk (bypassing `enqueue`) remained unseen before `ACTIVE_AUDIT_SECONDS`, was discovered and dispatched on the first `tick()` after `ACTIVE_AUDIT_SECONDS`, and stayed `done` once completed.
- **`restart_recovery_ok`**: on a cold `Record` with empty caches, `mailbox_jobs.recover()` finalized an interrupted `running` job to `done`, recovered the `queued` pending job into `_mailbox_active_jobs`, kept `_mailbox_job_cache == {}`, preserved all 1,000 initial finished jobs as `done`, and dispatched the recovered job on the next `tick()` with **0 `os.scandir()` calls**.

## Additional verification on the installed tree

- `python3 scripts/active_job_index_trial.py` → exit **0**, `passed: true` (20 warm scans: 6.192096 s → 0.045102 s, **-99.27%**; p50 0.213061 s → 0.000234 s; directory opens 20,040 → 40, **-99.80%**; `os.scandir` 20 → 0; 6/6 checks true).
- `EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest tests.test_active_job_index tests.test_mailbox_jobs -v` → **45 tests, OK (skipped=13)** (97.43 s; 13 skips are host macOS setuid `ps` fixtures).
- `python3 scripts/docs_gardener.py` → passed.

## Milestone assessment and live follow-up note

Every clause of the `house-costs-20261224` milestone (`seq 189873`) and staged acceptance bar (`seq 187013`: ≥85% tick/scan wall-time reduction, steady-state <0.02 s p50, parity across dispatch/lanes/duplicates/`jobs_ahead`/audit/restart, finished jobs staying finished) is now installed (`seq 190283`), delivered (`seq 190291`), and verified on the installed runtime (`tick` total -91.80%, `tick` p50 7.43 ms / -97.80%, combined poll -95.35%, directory opens -99.58%). Per `docs/SHELF.md` (`upgrade-20261218-staged-milestones`), closing `house-costs-20261224` with `project-done` citing this finished task; the first post-install hourly live `house-coordinator-timing-v1` window (`runtime_sha256=02312a496cfbaf0562afcea57ea8370862441c80681c9b8f30ff47a67fe09067`, due ~3600 s after `seq 190283`) can be compared afterward against pre-install windows `seq 186716`, `seq 186916`, and `seq 190278`.
