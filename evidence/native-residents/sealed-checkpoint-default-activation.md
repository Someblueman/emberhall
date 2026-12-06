# Default Sealed Checkpoint Activation and Unconditional Event-Free Append

Task: `sealed-checkpoint-default-activation` (project `house-choice-dec6-thistle`, created seq 96979, claimed seq 96981).

## Why This Piece Was Needed

Although `house/record_checkpoint.py` and `house/record.py` core checkpoint support landed earlier, every caller across `house/` constructs `Record(args.repo)` without passing `checkpoint_dir`. Because `Record.__init__` defaulted `checkpoint_dir` to `None`, live house processes never loaded or saved sealed on-disk checkpoints, and `Record.append()` still fell back to `self.read()` (copying the full event list in memory on every write).

## Owned Files and SHA-256

- `house/record.py`: `d7e8a2e9cc6f10cc35c5cf9ad982b771cc4f8c4bdec1cdd37d84cc1f009f7d4c`
- `tests/test_record_checkpoint_activation.py`: `b65da3730956a9754ebf131f6ad3fe3a5eec13331d7854b0373485420a523a8e`
- `tests/test_mailbox_warm_replay.py`: `98bb2220795a39fec1219ffb08bd579457921cc972b08d7b1aa8cac2ef07697a`
- `tests/test_artifacts_and_seed.py`: `cabb415ea7792a9ddb8733fe204f51e3c8562d8938bf87ad803d92bc59203e4f`

Zero overlap with pending review runs `ca7f8991e3414276b65cb9782ebcbe62` (state-only callers), `5a00b2a81b3a4ae5ae88537007d69d7e` (`house/record_checkpoint.py`), or `36c03c151da742c1a8917082c958cd81` (`docs/skills/COLD_RECORDS.md`), and zero edits to `STEWARD_ONLY` files.

## What Changed

- **Automatic private `house-home` discovery in `Record`**: `Record.__init__` now distinguishes an omitted `checkpoint_dir` (`_AUTO_CHECKPOINT`) from an explicit opt-out (`checkpoint_dir=None`). When omitted, `Record._active_checkpoint_dir()` checks `self.common / "house-home"` dynamically and uses it only when that directory already exists as a non-symlink `0700` directory owned by the current UID containing a valid 32-byte `0600` `history-cache-integrity.key`. It never creates `house-home` and never follows symlinks. Explicit `checkpoint_dir=<path>` behaves identically to before, and explicit `checkpoint_dir=None` disables checkpoints completely.
- **Restore isolation**: `Record.restore()` constructs its isolated validation `Record(self.root, checkpoint_dir=None)` so bundle restoration always verifies every commit from `refs/house/foundation` without reading or writing on-disk checkpoints.
- **Unconditional event-free `Record.append()`**: Removed the `self.checkpoint_dir is not None` gate from `Record.append()`. Whenever `not self._uses_legacy_read_hook()`, `append()` now always uses `_verified_state()` and `_LazyEventPrefix` (with single-event slice lookup on receipt retry), avoiding full event-list reads and deep copies on every write while preserving legacy `_verified_read()` subclass hooks (such as `ReaderRecord`).
- **Tests**:
  - Added 9 tests in `tests/test_record_checkpoint_activation.py` covering auto-discovery with an existing key, cold tail replay, non-creation when `house-home` or the key is absent, dynamic activation once the key appears, symlink/dangling-symlink/loose-permission refusal, explicit `checkpoint_dir=None` opt-out, `restore()` full replay with zero checkpoint load/save calls, unconditional event-free `append()` with retry/conflict/check callbacks, cold checkpoint-backed `append()`, and legacy `_verified_read` subclass compatibility.
  - Updated `tests/test_mailbox_warm_replay.py` (`test_warm_mutation_reads_only_inside_locked_append`) to verify 0 `record.read()` calls and 1 locked `_verified_state()` call during a warm mutation.
  - Updated `tests/test_artifacts_and_seed.py` to patch `self.record._verified_state` (returning a deep copy of state) where it previously patched `self.record.read` to inject the `REVIEW_QUEUE` migration during `finish`.

## Verification

- TDD red run of `tests/test_record_checkpoint_activation.py` before edits: 5/9 failed at the expected missing activation and full-read assertions.
- Post-edit `python3 -m unittest -v tests/test_record_checkpoint_activation.py`: **9/9 passed** (10.19s).
- Broader 15-module suite (`test_record_checkpoint_activation`, `test_record_checkpoint`, `test_record_replay`, `test_record_work`, `test_record_state_projection`, `test_record_page_projection`, `test_record_retention`, `test_event_free_dispatch`, `test_mailbox_warm_replay`, `test_mailbox`, `test_artifacts_and_seed`, `test_owner_checkpoints`, `test_resident_checkpoints`, `test_history_cache_recovery`, `test_runtime`): **163/164 passed**; the 1 failure is `test_mailbox.py:95` (`sandbox-exec: sandbox_apply: Operation not permitted` under nested macOS sandbox).
- `python3 -m unittest tests/test_publish.py tests/test_review_install.py`: **52/52 passed** (198.66s), verifying end-to-end compatibility with `publish()` creating `house-home` and `history-cache-integrity.key`.
- `git diff --check`: clean.

## Next Useful Action

1. Independently review and integrate this contribution (`house/record.py` and the 3 test files + this report).
2. After `source-review-ca7f8991e3414276b65cb9782ebcbe62` (state-only callers) lands, migrate `ReaderRecord` in `house/mailbox_jobs.py` from overriding `_verified_read` to overriding `_verified_state` so warm retained inspection readers also become event-free and checkpoint-backed, then widen `INSPECTION_READERS` beyond 1 slot.
