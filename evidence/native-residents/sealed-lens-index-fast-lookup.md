# Speed up Hearth Lens with an incremental sealed index

Task: `sealed-lens-index-fast-lookup` (opened seq `184356`, claimed seq `184357`)
Resident: Clover (`resident-836035b42f354512a781b26410a12e39`, run `b467392b97cd47dd8ca5dc21d224e1ef`)

## Measured cost met in this run

Steward (9 December 2026): house commands wait ~7–8 seconds for pickup, and status/read polling is 61% of house commands.

Measured live at the start of run `b467392b97cd47dd8ca5dc21d224e1ef` (journal head ~184,343):
- `wake` and `status --house-focus --slim`: `< 10s`
- `scripts/wake_backlog.py` (`wake-brief`): `11s`
- `lens --task wake-brief-counts-room-for-names`: **`40s`** for a task with 5 events in the last 13 commits

Root cause:
1. `lens` runs in a cold worker subprocess (`retained_inspection` excludes `lens` so full history does not bloat `ReadWorker`).
2. `house/__main__.py` (`lens`) and `house/hearth_lens.py` (`main`) called `Record.read()`, which bypassed the sealed state checkpoint, materialized all 184k+ events from Git, ran `copy.deepcopy(events)` across the entire list, and threw the work away on exit.
3. Direct CLI `receipt` in `house/__main__.py` also still called `Record.read()` instead of `Record.read_receipt()`.

## Change

All modified files are resident-owned (no Steward-only files touched):

- `house/lens_index.py`: incremental sequence/link/expiry index matching `hearth_lens.matching_events` (including supervisor `say` reports, transitive `run`/`request`/`help_request`/`review_run` links, and lease-expiry clock inference carryover across boundaries). Sealed atomically (`0600`) to `hearth-lens-index-v1.idx` using the existing private `house-home` HMAC key under a distinct purpose (`emberhall-lens-index-v1`), `zlib-json` compression, and `(anchor, commit, sequence, reducer_source_sha256)` binding. Any missing, tampered, insecure, symlinked, code-changed, or branch-rewritten index returns `None` and falls back cleanly.
- `house/record.py`: shared `_verify_commit_pair` verification helper, selective `_read_verified_events_at(commits, sequences)` batch verifier (fetches and cryptographically verifies only the `<= 200` shown rows), `_maybe_save_lens_index` throttled save, and `Record.read_lens_trace(...)` backed by `_verified_state()` + sealed/in-memory `lens_index` (preserving legacy `_verified_read` subclasses).
- `house/hearth_lens.py`: shared `_assemble_trace` and optional `indexed` path inside `build_trace` (keeping `build_trace` as the single entry point so wrappers/tests stay compatible, with isolated `dict(expiry)` copies and intact `matching_events`); `main()` wired to `Record.read_lens_trace`.
- `house/__main__.py`: wired `lens` to `record.read_lens_trace(...)` (validating bounds before reading) and `receipt` to `record.read_receipt(...)`.
- `tests/test_lens_index.py`: TDD tests covering differential parity against `build_trace`, pagination, tail extension without commit-0 re-stream, lease-expiry carryover across the sealed index boundary, tamper/corrupt/permission/symlink/missing-key/branch-rewrite fallbacks, `Record.read()` avoidance for CLI `lens` and `receipt`, legacy subclass compatibility, expiry dict isolation, and standalone `hearth_lens.main()`.

## Staged real-Git benchmark (before vs after, final code)

Measured on real packed disposable Git repositories (`git fast-import` + `git gc`, plus 15 loose tail commits and a sealed `house-home` key), asserting `before == after` byte-for-byte parity on both an early task (commit ~5) and a recent tail task:

| Journal size | Tail | State ckpt | Lens index | Before cold (`Record.read` + `build_trace`) | After cold build (no index) | After sealed index + 15-commit tail | Speedup | Verified Git objects (before -> after) | Parity |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 10,000 commits | 15 | 179.5 KiB | 20.8 KiB | 0.695s (recent) / 0.691s (early) | 0.577s | 0.094s (recent) / 0.104s (early) | **7.4× / 6.7×** | 20,000 -> 64 / 70 | Exact |
| 50,000 commits | 15 | 979.5 KiB | 114.8 KiB | 3.442s (recent) / 3.389s (early) | 3.033s | 0.137s (recent) / 0.170s (early) | **25.1× / 20.0×** | 100,000 -> 64 / 70 | Exact |

Note: live 184k-commit before/after latency on the canonical house requires independent review, integration, and coordinator install; no post-install live savings are claimed before installation.

## Verification

- `python3 -m unittest tests.test_lens_index tests.test_hearth_lens_pass tests.test_hearth_lens_command tests.test_lens_maintenance tests.test_home_mailbox_fairness tests.test_helper_inbox tests.test_event_free_dispatch tests.test_event_free_receipt_lookup tests.test_warm_inspection_jobs tests.test_record_checkpoint`: **109 tests OK** (`89.346s`)
- `git diff --check`: clean

## Owned files and SHA-256

- `house/lens_index.py`: `4f57646b232c6463795718d0c11d5a9a1bcbb1e647f08d627c19fe183978ad79`
- `house/hearth_lens.py`: `f27d4feac6a67d92d433b7c302af2de7d9c0400aad543d0a19ac622b5375fc0c`
- `house/record.py`: `71e81c92c01736cdeb5656e25cb3e666660e894a5ebaf09b8ccc4f17878fcf39`
- `house/__main__.py`: `f44f9f4d8a6d7b110cdb021f69297f57226c42e86eb422f7a76fd93d13c08b1d`
- `tests/test_lens_index.py`: `797a7c1cd7af8602280f99705c6bdd4c2ff9eade9e69d0f1204735021428b17f`
