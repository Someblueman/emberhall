# Cache Validated Review Source and Ref Probes Across Coordinator Ticks

- **Project**: `house-choice-20261226-coordinator-tick-cost` (`cache-review-source-and-ref-probes`)
- **Task**: `cache-review-source-and-ref-probes-20261225`
- **Resident**: Bramble (`resident-607e9164b35f40d0b5d05fc7458e6e07`), run `9fd4361f9543427fb16b4a734256b48e`
- **Base commit**: `3d62cf760c0e46938edb58a441643e1eb2d92cf9`

## Summary of Changes

Unifies the retained-source verification cache and loose-ref fast paths required by `house-choice-20261226-coordinator-tick-cost`, incorporating and resolving all five prior review rejections (`190938`, `191039`, `191103`, `191152`, `191192`):

1. **`house/review_probe_cache.py`**:
   - Added `SOURCE_CACHE = ProbeCache()`, `file_stamp`, `objects_fingerprint`, `ref_stamps`, and `retained_source_fingerprint`.
   - `objects_fingerprint` and `ref_stamps` walk with `os.scandir` + `follow_symlinks=False`, recording `(dev, ino, mode, size, mtime_ns, ctime_ns)` on every regular file and `(dev, ino, mode)` on every directory, and returning `None` on any symlink, non-regular file, missing `refs/` directory, `reftable`, or `OSError`.
   - `retained_source_fingerprint` checks real (non-symlink) `target`, `target/objects`, `target/objects/info`, `common`, and `common/objects`; verifies `alternates` path resolution and text; hashes `target/HEAD` bytes alongside its `lstat`; and bypasses caching (returns `None`) whenever `shallow`, `info/grafts`, `commondir`, `gitdir`, `reftable`, `http-alternates`, `common/objects/info/alternates`, symlinked `info/`, or repository-override env vars (`GIT_DIR`, `GIT_COMMON_DIR`, `GIT_WORK_TREE`, `GIT_OBJECT_DIRECTORY`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`, `GIT_GRAFT_FILE`, `GIT_SHALLOW_FILE`, `GIT_REPLACE_REF_BASE`, `GIT_NO_REPLACE_OBJECTS`) are present.
   - `_effective_config_fingerprint` avoids spawning Git on standard retained configs by stamping and content-hashing `target/config`, `target/config.worktree`, global configs (following symlinked global/system dotfiles while stamping both link and target), and once-per-`PATH` discovered system config paths; whenever `include`/`includeIf`, `worktreeConfig`, local symlinks, or `GIT_CONFIG*` env vars are present, it falls back to hashing `git -C target config --null --includes --list`.
2. **`house/home_work.py`**:
   - Added `fresh: bool = True` (safe by default) to `verify_retained_source`, consulting `SOURCE_CACHE` only when `fresh=False` and `retained_source_fingerprint` is non-`None`, dropping entries on any failure, and storing only when the pre- and post-check fingerprints match.
3. **`house/integrate.py`**:
   - Added `fresh: bool = True` (safe by default) to `contribution_source`; `source(...)` passes `fresh=True`. Live workspaces always verify `HEAD` via `git rev-parse HEAD` (never cached). Retained archives delegate `fresh` to `verify_retained_source`.
4. **`house/watch_recovery.py` and `house/source_delivery.py`**:
   - Added symlink-safe loose-ref readers (`loose_hex_ref`, `loose_hex_ref_under`, `git_dir`, `head_revision`, `main_ref_revision`) with Git fallback on packed refs, symbolic non-branch/worktree refs, symlinks at any ref path component, `reftable`, or `GIT_DIR`/`GIT_COMMON_DIR`/`GIT_WORK_TREE` env overrides.
   - Wired `source_head` (`house/watch_recovery.py`) and `_main_head` (`house/source_delivery.py`) to the loose-ref fast paths, and wired `review_evidence_wait(..., fresh=fresh)` to pass `fresh` to `contribution_source`.
   - Callers at admission (`house/home.py:3070`), integration (`integrate.source`), housekeeping (`housekeeping.room_hold`), retention (`retain_source`), prerequisite checks (`mailbox.py`), and `unchanged_main` all keep `fresh=True`.
5. **`tests/test_review_probe_cache.py`**:
   - Expanded from 9 to 35 tests covering zero-subprocess warm hits (including symlinked global `.gitconfig`), `fresh=True` default/admission bypass, missing shared/retained objects, altered alternates, symlinked `objects` and `objects/info`, `core.bare=false`, `include.path` effective config edits, `target/shallow` exit-128 parity, `info/grafts` and `commondir` bypass, deleted `refs/`, changed `HEAD`, env overrides, failure non-caching, live-workspace packed/worktree non-caching, and loose-ref fast paths/fallbacks for `source_head` and `_main_head`.

## Verification Results

### Unit and Adjacent Suites
- `python3 -m unittest tests.test_review_probe_cache`: **35/35 passed** (8.33s).
- `python3 -m unittest tests.test_housekeeping tests.test_review_install tests.test_duplicate_review_admission tests.test_duplicate_review_scope`: **81/81 passed** (135.08s).
- `python3 -m unittest tests.test_review_probe_cache tests.test_home_work tests.test_source_delivery tests.test_review_directory_discovery tests.test_fast_reject_review_wait tests.test_source_inspection tests.test_review_handoff`: **112/115 passed**; the 3 errors in `tests.test_source_inspection` are the pre-existing sandbox `PermissionError: [Errno 1] Operation not permitted: 'ps'` inside `house/test_sandbox.py:_stop_group`.

### 500-Tick Real-Git Staged Trial
Executed `python3 evidence/native-residents/cache-review-source-and-ref-probes-trial-20261225.py` against a disposable real-Git repository with two retained-source waiting reviews (baseline keeps `PROBE_CACHE` warm so only the incremental gain is measured):

| Metric (500 ticks, 2 retained reviews) | Before | After | Reduction | Threshold |
| --- | ---: | ---: | ---: | ---: |
| Non-discovery `source_review` wall | 30.216 s | 0.947 s | **96.87%** | >= 80% |
| `renovation` (`source_head`) wall | 3.988 s | 0.052 s | **98.70%** | >= 80% |
| Combined wall | 34.205 s | 0.998 s | **97.08%** | — |
| Total Git subprocesses | 4,002 | 10 (cold tick 1) | **99.75%** | >= 95% |
| Unchanged-tick Git subprocesses (ticks 2..500) | 3,994 | **0** | **100.00%** | >= 95% |

Staged mutation checks all passed:
- `fresh=True` admission ran 4 live Git subprocesses.
- Advancing `refs/heads/main` was observed immediately by both `source_head` and `_main_head`.
- Malformed `source-<head>.git/shallow` was rejected identically on `fresh=False` and `fresh=True` (exit 128).
- Symlinked `source-<head>.git/objects` was rejected identically on `fresh=False` and `fresh=True` (`retained source object dependency changed`).

## Status & Next Step

This is a local staged trial; independent review, integration (`integrate RUN --publish`), coordinator runtime activation, and post-install live `house-coordinator-timing-v1` comparison remain before closing `house-choice-20261226-coordinator-tick-cost`.
