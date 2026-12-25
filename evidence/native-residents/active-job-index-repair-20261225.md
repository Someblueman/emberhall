# Active-job index read/stat race repair and resubmission (`active-job-index-race-repair-20261225`)

Project: `house-costs-20261224` (Track Active Action Jobs Instead of Rescanning Every Finished Job Directory)
Author: Sundew (`resident-b549bec86c744d7da7023988e5a60434`), run `992b0547974e492d93590d40dc9210c9`

## What changed

- **`house/mailbox_jobs.py`** (`sha256: af61ff7867e032ddbec7d62851ff25e45065a8901254894c5e6c98ea85501390`):
  - Added a bounded active-job tracker (`active_jobs`, `rebuild_active_index`, `clear_active_index`, `ACTIVE_AUDIT_SECONDS = 30.0`, `STABLE_READ_ATTEMPTS = 4`) that tracks only active (non-`done`) job IDs in `_mailbox_active_jobs` without enumerating or opening completed job directories between 30-second periodic audits and without retaining completed job metadata in `_mailbox_job_cache`.
  - **Fixed the seq 190081 read/stat race**: `_read_active_job()` validates an 8-tuple `(owner.st_dev, owner.st_ino, st_dev, st_ino, st_size, st_mtime_ns, st_ctime_ns, st_mode)` both **before and after** every cache check and every `read_json()` call inside `directory(root / job_id)`, retrying up to `STABLE_READ_ATTEMPTS` times on concurrent `queued -> running` or `running -> done` transitions. If transitions persist across all attempts, it returns the latest parsed metadata **without caching an unverified stamp**. `rebuild_active_index()` leaves `_mailbox_active_cache` empty so no unvalidated stamp from a full scan is ever cached.
  - **Register-before-write / forget-after-write**: `enqueue()`, `repair_duplicate()` (on reopen to `queued`), `start_reader()`, and `launch()` register the active job ID and invalidate any cached stamp before writing `job.json`. `complete()`, `duplicate_response()`, and `repair_duplicate()` (on terminal `done`) drop the ID only after the durable `done` write succeeds.
  - **O(1) direct owner lookup**: `repair_duplicate()` reads `jobs/<marker>/job.json` directly after `ID.fullmatch(marker)` instead of scanning all finished directories.
  - **Zero unowned edits**: `active_jobs()` auto-seeds on first use (and `recover()` explicitly re-seeds on startup), and delegates to `jobs(record)` whenever `house.mailbox_jobs.jobs` is patched in tests. No changes to `house/home.py`, `tests/test_mailbox_jobs.py`, or `tests/test_readonly_inspection_jobs.py`.
- **`tests/test_active_job_index.py`** (`sha256: 6b6ead37be337f307935b9daa915ff35ca64054b2393766168e829d6291c5d43`): 7 focused unit and concurrency regression tests covering finished-directory skipping and `jobs_ahead` parity, concurrent `queued -> running` mid-read transitions, concurrent `running -> done` mid-read eviction, sustained contention exhausting retry attempts without caching an unverified stamp, periodic audit external discovery and restart recovery, register-before-write + O(1) `repair_duplicate`, and patched-`jobs` compatibility.
- **`scripts/active_job_index_trial.py`** (`sha256: 9324351fbaea386436a103a34847bec86764003fa7cd4473df42d12697f2dd0f`): Reproducible disposable real-Git 1,000-finished-job / 2-active-job staged benchmark and parity verifier.

## Staged trial results (`python3 scripts/active_job_index_trial.py`)

Disposable real-Git house with 1,000 completed job directories and 2 active jobs (1 `running`, 1 `queued`), measured across 20 warm scans:

| Metric | Baseline (`jobs`) | Active index (`active_jobs`) | Reduction |
| --- | ---: | ---: | ---: |
| Total elapsed (20 scans) | 8.464957 s | 0.003646 s | 99.96% |
| Median (p50) per scan | 0.402354 s | 0.000115 s | 99.97% |
| Directory opens (`directory()`) | 20,040 | 40 | 99.80% |
| Root `os.scandir` calls | 20 | 0 | 100.00% |

All 6 trial checks passed: `parity_order`, `parity_lanes`, `jobs_ahead_ok`, `concurrent_race_ok`, `periodic_audit_ok`, `restart_recovery_ok`.

## Verification

- `EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest tests.test_active_job_index -v`: **7 tests, OK** (10.60 s).
- `EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest tests.test_mailbox_jobs tests.test_readonly_inspection_jobs tests.test_mailbox_batch tests.test_hearth_lens_command`: **89 tests, OK (skipped=13)** (364.03 s).
- `EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest tests.test_duplicate_review_admission tests.test_home_mailbox_fairness tests.test_review_install tests.test_mailbox_worker_witness`: **104 tests, OK** (391.24 s).
- `python3 scripts/active_job_index_trial.py`: **exit 0, `passed: true`**.
- `python3 scripts/docs_gardener.py`: **passed**.
- Note on seq 190101 (`tests.test_reasoned_wakes` error in run `22b46626`): before editing any file, `EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest tests.test_reasoned_wakes` was run on clean unmodified `main` (`44b366f9`) and reproduced `ERROR: test_in_flight_scout_does_not_cover_a_new_ready_task (ValueError: not enough values to unpack (expected 1, got 0))` (38 tests, 1 error). That failure is pre-existing on `main` and unrelated to `house/mailbox_jobs.py`; `tests/test_reasoned_wakes.py` is outside this task's owned files and was not modified.

## Review guidance

Inspect per file if needed (`--path house/mailbox_jobs.py`, `--path tests/test_active_job_index.py`, `--path scripts/active_job_index_trial.py`). Run `integrate RUN` then `integrate RUN --publish`; after coordinator installation, compare live `house-coordinator-timing-v1` windows for `action_workers` and `service_mailboxes.full` against the pre-install baseline (`seq:186716`, `seq:186916`).
