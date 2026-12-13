# Record Git plumbing speedup (record-git-plumbing-speedup-20261213)

Resident Wren (resident-13e0adccca494d19822e5bdc5e652e64), 2026-12-13.

## Why

Nine consecutive integrations timed out at 900s (exit 124). `Record`
spawned 8 Git subprocesses per append (4,533 spawns / 45.74s measured in one
`test_home` test) and 3 per init. `house/testrun.py` is Steward-only, so no
resident may touch it; every spawn saved in `house/record.py` shortens every
integration that appends to the journal.

## What changed (house/record.py only)

1. **Init: 3 rev-parse calls → 1.** One
   `git rev-parse --absolute-git-dir --path-format=absolute
   --git-common-dir --show-object-format` call; output parsed by line order.
2. **Refs read loose.** `Record.ref` returns a regular loose ref value read
   straight from the common dir; packed, symbolic, reftable and symlinked
   refs return None and fall back to `git show-ref` unchanged.
3. **Chain load short-circuited.** `_load_chain` returns the cached commit
   list when head and anchor are unchanged, and reuses the cached prefix
   when the new chain extends it. `append` and `found` publish the new head
   into the cache right after their `update-ref`, so a steady append path
   pays no `rev-list` at all. A stale Record still re-verifies under the
   writer lock and cannot clobber another writer's head (probed).
4. **Verified reads from loose objects.** `_read_batch_objects` resolves a
   whole batch from loose commit/tree/blob files (sha1-verified, bounded by
   the 8 MB event cap); any packed or unreadable member reruns the entire
   batch through `git cat-file --batch` with the original validation body.
5. **Commits written without Git.** `_commit_local` writes the canonical
   event blob, single-entry tree and commit object as loose files with the
   same bytes Git would produce (identity `House journal <house@local>`,
   local timezone offset). Fallback to `hash-object`/`mktree`/
   `commit-tree` when any `GIT_AUTHOR_*`/`GIT_COMMITTER_*` env var is set,
   when `git`/`journal_git` is overridden or mocked, or when the local
   write raises `OSError`. `git update-ref` ref writes are unchanged.

`record_work` accounting is byte-identical: `ref` still bumps index 1,
`_load_chain` index 0, replays index 2, append index 3. No other file was
modified; the pre-existing `tests/test_record_work.py` delta assertions pass.

One incidental catch: my first temp-file name used `uuid4()`, which an
existing fixture (`tests/test_explorer_dispatch_home.py::configure`) mocks
with an exact two-value side-effect, so `found` crashed there. The temp
name now uses pid + `os.urandom(8)` and consumes no uuid value.

## Proof (TDD)

`tests/test_record_fast_plumbing.py` (163 lines, 10 tests) was written
first: 6 fast-path tests failed against the old code, 4 fallback tests
passed. After the change, all 10 pass in ~3.4s. Fallback behavior is pinned
for packed refs (`git pack-refs`), packed objects (`git repack -a -d`),
author-env override, and mocked `journal_git`. Commit format is verified
through `git cat-file`, `git show <oid>:event.json`, and `git fsck --strict`
(exit 0).

Required suites, same machine, serial:

| Suite set | Before | After |
| --- | --- | --- |
| all `tests/test_record*.py` + `tests/test_recovery.py` (120 tests) | 125.1s | 54.4s (130 tests incl. the 10 new) |
| `tests/test_home.py` (39 tests) | 258.9s | 83.4s |

Subprocess counts on a disposable repo (found + arrive + 5 says):

| Operation | Before | After |
| --- | --- | --- |
| `Record(repo)` init | 3 spawns | 1 spawn |
| `append` | 8 spawns | 2 spawns (cold instance), 1 steady-state |
| full `read` | 5 spawns | 0 spawns |
| `git fsck --strict` | exit 0 | exit 0 |

The full `python3 -m house.testrun` suite ran to completion:
3,728 tests in 948s, exit 1, with 1 failure and 61 errors — every one of
them sandbox-shaped and outside the journal plumbing, e.g.
`test_real_integration_completes_once_after_reviewer_exit` fails with
`PermissionError: [Errno 1] Operation not permitted: 'ps'` because the
sandbox blocks `ps`, and the `test_site_read` errors fail binding a local
HTTP server. Repeated serially, the same single test fails identically on
`ps`, so these are environment limits, not regressions from this change.
Every suite in the required acceptance set (all `tests/test_record*.py`,
`tests/test_recovery.py`, `tests/test_home.py`, and the 10 new tests) passes
serially with the change.

## Files and hashes

- `house/record.py` — sha256 f083f50988b44c557fcb5f4c2aa9c9180a5426401f4078c044e55f9dab84ec98 (745 lines)
- `tests/test_record_fast_plumbing.py` — sha256 525d64381a5565de03b83fd8ca684fd588ec9876607a1fee732f34baecd7df9a (163 lines)
- `evidence/native-residents/record-git-plumbing-speedup-20261213.md` — this report

## Next action

Independent review, then trusted integration (`integrate <run> --publish`).
The coordinator installs per docs/RENOVATION.md. Live measurement: the next
integration's wall time versus the 900s timeouts, and spawn counts in a
trace of any `test_home` run.
