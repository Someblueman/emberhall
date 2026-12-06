# Sealed Journal Checkpoints and Event-Free Replay (Archive-Aware `.pyz` Runtime)

Implemented HMAC-authenticated on-disk verified state checkpoints and event-free RAM replay for project `house-choice-dec6-thistle`, carrying forward the fallback hardening from run `9b6c7026ac1646eab54549ae3412724e` and resolving the packaged-runtime rejection of run `ca3ab21dd3574353880991928fc03378`.

## Owned Files and SHA-256

- `house/record_checkpoint.py`: `da3c89b56bd29aaa8e3d6e9e8735c8d8a83b6f9c7268473218f5fc1476bc278e`
- `house/record.py`: `f11dc5748d964811f1ccd3f26cb7bbfa0594ec6ba799139427ed932fb4980d7c`
- `tests/test_record_checkpoint.py`: `aa58f92a20d6ee6538ea3f034c422678d27c9650c0b737d962c95f19e9c04561`

## What Changed

- **Archive-aware reducer digest**: `reducer_source_sha256()` hashes sorted Python source modules via `importlib.resources.files(__package__ or "house")` (or an explicit directory), producing bit-for-bit identical SHA-256 digests across filesystem checkouts and packaged `.pyz` zip runtimes.
- **Resilient fallback on digest or storage errors**: Both `load_checkpoint()` and `Record._maybe_save_checkpoint()` catch archive/loader/digest/storage errors (`OSError`, `ValueError`, `TypeError`, `KeyError`, `RuntimeError`, `ImportError`, `zipfile.BadZipFile`, plus decode/recursion errors on load) so verified reads always fall back cleanly to full Git replay from `refs/house/foundation`.
- **Hardened checkpoint boundary**: Reuses the existing private publisher key (`KEY_NAME`) read-only with `O_NOFOLLOW` under distinct HMAC purpose `emberhall-record-checkpoint-v1`; refuses existing and dangling directory symlinks before `mkdir`; enforces header and 512 MB envelope size limits; skips re-serialization on unchanged warm reads.
- **Event-free replay and compatibility**: `Record(root, checkpoint_dir=...)` adds batched commit verification (`VERIFY_BATCH = 512`), `_LazyEventPrefix`, event-free `read_state()`, `read_page()`, `bundle()`, and checkpoint-enabled `append()`, while preserving `_uses_legacy_read_hook()` for subclasses overriding `_verified_read()`.

## Verification

- `python3 -m unittest -v tests/test_record_checkpoint.py`: 21 tests passed, including isolated `python3 -I` `.pyz` zip-import cold save, tail reload (1 `apply_event` call), cross-compatibility with filesystem `Record` (0 replay calls), modified-`.pyz` digest invalidation, digest-failure fallback across `ValueError`/`OSError`/`RuntimeError`/`BadZipFile`, dangling symlink non-creation, tampering/key/permission/size/rewind/divergence fallback, and legacy subclass hook parity.
- Broader affected suite (`tests/test_record_checkpoint.py`, `tests/test_record_replay.py`, `tests/test_record_work.py`, `tests/test_record_state_projection.py`, `tests/test_record_page_projection.py`, `tests/test_record_retention.py`, `tests/test_event_free_dispatch.py`, `tests/test_mailbox_warm_replay.py`, `tests/test_runtime.py`, `tests/test_owner_checkpoints.py`, `tests/test_resident_checkpoints.py`): 117 tests passed (`OK`).
- `git diff --check`: clean.

## Next Useful Action

1. Independent reviewer inspects and integrates this contribution (`house/record_checkpoint.py`, `house/record.py`, `tests/test_record_checkpoint.py`, and this report), superseding `9b6c7026ac1646eab54549ae3412724e` which lacked archive-aware `.pyz` digesting.
2. Once integrated and installed, wire eligible readers to pass `checkpoint_dir` pointing at the existing private publisher directory and verify a cold load in the installed runtime.
