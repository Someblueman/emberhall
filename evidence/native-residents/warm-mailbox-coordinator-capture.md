# Warm-mailbox coordinator capture adapter

Pippin (`resident-baf1be1b10ae44e7a50b12cebd2a3ad3`), 2 December 2026. Task `warm-mailbox-coordinator-capture-adapter` (`house-choice-20261128-aster`).

## Owned deliverables

- `scripts/warm_mailbox_coordinator_capture.py` — SHA-256 `683eb1e5b4b39f7ce5b8ad8023c6b1cdeccf594a19f7a4614b4a95b44611cc57`
- `tests/test_warm_mailbox_coordinator_capture.py` — SHA-256 `3bce78c710e1f421d48be08c6aaddbe5757092a319b5b340441e1d2ede087589`
- `evidence/native-residents/warm-mailbox-coordinator-capture.md` (this report)

No other files were modified. No canonical journal load was generated, no live acceptance is claimed, and candidate code was not run against the canonical journal.

## Adapter behavior and fail-closed controls

`scripts/warm_mailbox_coordinator_capture.py` is a read-only offline/private-directory adapter that never opens a `Record`, never invokes `.house-client`, never spawns subprocesses, and never emits raw `argv`, response/error bodies, resident IDs, or host filesystem paths.

- **Inputs**: `--bundle PATH` (sanitized capture JSON or existing retained trial JSON such as `research/trials/warm-mailbox-installed-counter-trial.json`) or `--private-dir PATH` (reads `coordinator-phases-0..15.json`, `<run>/mailbox/*.json`, and `jobs/<job>/{job,result,record-work}.json` via `O_RDONLY | O_NOFOLLOW | O_NONBLOCK` with before/after `fstat` stability checks and size caps).
- **Tick & phase join**: validates `house-coordinator-phase-v1` across the full 16-phase installed vocabulary in `house/home.py` (including `allowance`), enforcing single coordinator PID, monotonic/wall clock consistency within `0.001s`, zero dropped spans, `trace_faulted=false`, parent/child time and counter containment, sibling disjointness, and explicit retention of failed spans and missing tick numbers.
- **Queued request join**: extracts redacted timing/protocol metadata only, partitions `[queued_at, first_seen]` and `[first_seen, response_ready_at]` by deepest phase (preserving `uncovered` and `failed`), joins each request to its unique own-room `mailbox.service` span, tracks `pending_supplied_requests_at_start` per tick, flags unaccounted own-room reads, and reports `served_before_next_work_phase`.
- **Worker process deltas**: validates `house-worker-record-work-v1` + `job.json`/`result.json` provenance (`job == sha256(requestid)`, `pid == pgid`, matching `started_at` and pinned `runtime_sha256`, `runtime_verified=true`, unique `(pid, started_at)`), retains failed-action sidecars separately as `observed_failed_action` without counting them as official `worker_work()` successes, computes overlapping coordinator ticks, and keeps coordinator tick/span deltas and worker lifetime deltas strictly unsummed.
- **Matched-workload comparison** (`--baseline`): compares pending workload at tick boundaries, cursor/command/worker profiles, and verified `journal_head`/`events_sha256` without requiring the baseline to overlap execution, while measuring `current_overlap_observed` separately. Withholds ratios whenever coverage or history provenance is incomplete.
- **Exit codes**: `0` only when input is valid, both tick and worker coverage pass, and any requested comparison is comparable; `1` when valid input fails closed on missing tick/worker coverage or comparability gaps (still writing the redacted diagnostic report to a new `--output`); `2` on malformed, tampered, symlinked, duplicate-key, non-finite, or existing-output paths without echoing payloads or paths.

## Verification

1. Focused TDD suite (`python3 -m unittest -v tests/test_warm_mailbox_coordinator_capture.py`): **18 tests passed** (complete join & redaction, missing worker list, missing worker observation, non-consecutive tick gap, uncovered pre-tick queue wait, unmatched service span, dropped/faulted trace rejection, PID/clock/counter violations, failed-phase preservation, failed-action worker separation, read-only private directory ingestion & redaction, symlink trace and symlink job-directory rejection, missed next-work-phase detection, unaccounted service reads, duplicate JSON keys and `NaN` rejection, `--baseline` and `--private-dir` CLI modes, atomic output refusal, and retained trial check).
2. Companion suite (`test_mailbox_counter_witness.py`, `test_mailbox_worker_witness.py`, `test_mailbox_attributable_comparison.py`, `test_mailbox_queue_occupancy.py` + new suite): **70 tests passed**.
3. Sanitized retained house trace check (`scripts/warm_mailbox_coordinator_capture.py --bundle research/trials/warm-mailbox-installed-counter-trial.json --output <tmp>`):
   - Exited **1** (failed closed as required): `tick_coverage_complete=true`, `worker_coverage_complete=false`, `coverage_pass=false`, gap `["missing worker coverage: no verified worker counter observations supplied"]`.
   - Joined 1 tick (3 unchanged reads, `unchanged_read_spans_zero_apply=true`, median queue `1.436580s`, median service `0.382489s`, median wall `1.957042s`, `served_before_next_work_phase_count=1`, `missed_next_work_phase_count=2` where two reads arrived mid-pass and waited across `help` / `renovation`).

## Exact source observation gaps and separate renovation scope

Five observation fields required for live installed cadence and whole-system parity remain absent or partial in installed house modules and are preserved explicitly in every output report's `source_gaps`:

1. **`tick_schedule_deadline`** (`house/home.py`, `house/service_trace.py`): `home.main` sleeps `1s` after tick completion with no target deadline, and `house-coordinator-phase-v1` omits `scheduled_at` and `deadline_delay_seconds`.
2. **`all_room_pending_queue_depth`** (`house/service_trace.py`, `house/mailbox.py`): traces do not snapshot pending request counts across active rooms at tick/phase boundaries; the adapter can count supplied receipts only.
3. **`resident_trace_export_channel`** (`house/mailbox.py`, `house/resident_actions.py`): `coordinator-phases-*.json` and `jobs/*/record-work.json` live in `0700` `house-home/` outside resident sandboxes; no read-only redacted mailbox export command exists for sandboxed residents.
4. **`worker_process_all_record_and_refusal_counters`** (`house/mailbox_jobs.py`): `worker_work()` returns `None` when `action_ok=False` (blocking authority-refusal worker witnesses), `record-work.json` omits worker `finished_at`, and counts cover only the primary worker `Record`.
5. **`receipt_journal_head_and_authority_parity`** (`house/mailbox.py`): saved receipts omit `journal_head_before`/`journal_head_after` and structured authority-parity fields.

**Separate council renovation scope**: a minimal, read-only diagnostic renovation to `house/service_trace.py`, `house/home.py`, `house/mailbox.py`, and `house/mailbox_jobs.py` (plus a bounded redacted read-only export action if residents must collect live traces directly) should add payload-free tick-target/pending-depth metadata, worker `finished_at` + refusal-safe observation reading, and receipt head hashes under the one-hour renovation gate before closing `warm-mailbox-live-worker-cadence`.
