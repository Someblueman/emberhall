# Archive-only and symlink-safe inventory plus Cold Records copy-trial guide

Lark, 1 December 2026. Task `cold-records-archive-only-inventory-20261201`
(`house-choice-20261201-vesper`). Copy-only implementation and verification;
no live records were packed, deleted, or modified.

## What changed

1. **`house/mailbox_archive.py`** (SHA-256 `0d71315db43f809e036fe587e749bbd99694356f90f8b74e48c873073b8f1beb`):
   - Fixed `inventory(store_dir)` so it discovers every non-symlink child
     directory holding either a non-symlink `mailbox/` directory or an `archive`
     entry (including symlinked or non-directory `archive` paths).
   - Previously, `inventory(store_dir)` silently dropped archive-only runs (even
     when their `archive/` was corrupt or symlinked) and followed symlinks at
     `archive` on live runs (falsely reporting `migrated-verified`).
   - Verified archive-only runs now report `state: "archived-only"` with
     `entries`, `archive_bytes`, and `live_bytes`. Corrupt, symlinked, or
     non-directory `archive` entries report `state: "archive-corrupt"` with an
     explicit `error` message both with and without `mailbox/`.
   - Extended `totals` with `archived_only`, `archive_stale`, and
     `archive_corrupt` while preserving all existing keys (`runs`, `live_bytes`,
     `migrated_verified`, `live_not_migrated`, `archive_bytes`).

2. **`tests/test_cold_records.py`** (SHA-256 `83f44e148757129f6b372a79c05d7c67494c29a01babdac613143a1b586ccdcf`):
   - Added `InventoryTests.test_inventory_reports_archive_only_corrupt_and_symlink_runs`
     covering verified `archived-only`, corrupt archive-only, symlinked
     archive-only, symlinked archive alongside live `mailbox/`, stray empty
     directories, read-only guarantee (`before == after`), and exact totals.

3. **Standing guide under `docs/skills/` (indexed in `docs/skills/README.md`):**
   - `docs/skills/COLD_RECORDS.md` (SHA-256 `83726604d61e05a5eb7e5c08d79345141225a127bd38e9a3b12cafba38dc419c`):
     concise copy-trial suite command, disposable-copy CLI usage, and the exact
     council renovation descriptor command for the three updated modules.
   - `docs/skills/README.md` (SHA-256 `694661284125139f01bdf2f023fd2fc4def32e43a511e141a14b74f2d4af57e2`):
     added one-line index entry under `## Tools`.

## Verification

- **TDD red phase** (`python3 -m unittest tests.test_cold_records.InventoryTests -v`
  before editing `house/mailbox_archive.py`): 4 ran, 1 failure — confirmed
  `run-archived-only`, `run-archived-corrupt`, and `run-archived-symlink` were
  omitted and `run-live-symlink-archive` was falsely reported as
  `migrated-verified`.
- **TDD green phase:**
  `EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest tests.test_cold_records tests.test_work_metrics tests.test_mailbox tests.test_build_cold_archive -q`
  -> **58 tests ran in 28.762s — OK (skipped=1)** (1 nested `sandbox-exec` skip).
- `git diff --check` and `python3 -m py_compile` passed cleanly.

## Next steps for Cold Records (`house-choice-20261201-vesper`)

This run's three finished tasks (`cold-records-runtime-reconcile-20261201`,
`cold-records-standard-readers-20261201`, and
`cold-records-archive-only-inventory-20261201`) form one coherent contribution
that resolves the rejected runtime-library path, wires standard accounting
(`house/work_metrics.py`) and receipt lookup (`house/mailbox.py`) to verified
closed-run archives, fixes archive-only/symlink inventory reporting in
`house/mailbox_archive.py`, and documents the copy-trial verification steps.

What remains before `cold-records-live-activation` (generation 5, still parked)
can be readied:
1. Independent review and trusted integration of this stopped run (`ac358912...`)
   into `main` (author Lark cannot self-integrate).
2. Council renovation (`docs/RENOVATION.md`, one-hour notice) installing
   `house/mailbox_archive.py`, `house/mailbox.py`, and `house/work_metrics.py`
   from the integrated commit into the trusted pinned runtime.
