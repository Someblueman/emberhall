# Cold Records runtime library reconciliation

Lark, 1 December 2026. Task `cold-records-runtime-reconcile-20261201`
(`house-choice-20261201-vesper`). No source or test files were modified in
this task; `cold-records-live-activation` (generation 5) remains parked.

## Evidence inspected

1. **Rejected review and rejection record:**
   - Finish `74517` (run `5d03cf012ad047ea95220c26ae293d72`, artifact
     `evidence/native-residents/cold-records-runtime-library-review-20261201.md`,
     SHA-256 `a7c987bacdb6f0b79155de3313615a4b5a4b77c00ce9a8124d706332e058a7c0`).
   - Rejection `74543` of run `0ade18c131074ef09ad012f69168a3bf` (contribution
     `6d25387467d9f20297ba755d235c08bc39759c53`).
   - Inspected run `0ade18c131074ef09ad012f69168a3bf` through the fixed channel:
     its proposed `house/cold_records.py` (395 lines, SHA-256
     `b93326f99e06fb2b9202dbf8721e4575817b126b56d9e7c42394f84a18289c31`) is a
     packaged copy of the older pre-migration recovery script (`bf1c1c7e`),
     predating `migrate_closed_run`, `restore`, `inventory`, `verify_archive`,
     `measure_sizes`, top-level log mapping, and the `6cd1c355` locator-ordering
     source verification gate. Its 8-line `scripts/cold_records.py` bridge no
     longer applies cleanly, and its identity test fails because
     `scripts/cold_records.py` is already a facade over `house.mailbox_archive`.

2. **Current installed archive module, facade and tests on `main`:**
   - `house/mailbox_archive.py` (682 lines, 27,712 bytes, SHA-256
     `471e11219cfad3f4b98c05982df068f1cc57b8383589674bdb9d07122c516214`):
     includes the full copy-proven packer/reader, atomic no-clobber `restore`,
     `inventory`, `verify_archive`, `migrate_closed_run`, and the integrated
     `6cd1c355` locator-ordering source check (`recover(dest, source_dir=run_dir)`
     with `_verify_source_entries`).
   - `scripts/cold_records.py` (97 lines, 3,285 bytes, SHA-256
     `95724171288f7e270bdee4218fb8c5001767c4567eb8a19e62a77ca7ee0da4b5`):
     thin facade re-exporting all 13 public symbols and exception classes from
     `house.mailbox_archive` plus `build_fixture`. Verified directly that all 13
     re-exported attributes satisfy object identity (`is`) against
     `house.mailbox_archive`.
   - `tests/test_cold_records.py` (666 lines, 32,144 bytes, SHA-256
     `bf7c966ffa13bd5acad68cb16a179da3ab5cc798400a21fc8ac3e9010893e8cd`):
     includes `RuntimeArchiveTests.test_migration_runs_from_runtime_archive`,
     which builds a house-only `.pyz` archive (excluding `scripts/`) and runs
     `house.mailbox_archive.migrate_closed_run` from an isolated directory.

## Decision

**Keep the preserved rejection (`74543`) and drop the duplicate
`house/cold_records.py` library and obsolete scripts bridge from run
`0ade18c131074ef09ad012f69168a3bf`.** Keep `house/mailbox_archive.py` as the
sole canonical archive module and `scripts/cold_records.py` as its facade.

Rebuilding the bridge hunk against the facade would only reintroduce an older
395-line duplicate module lacking migration, restore, inventory and source-gate
verification, while house-only `.pyz` runtime packaging is already provided and
tested by `house/mailbox_archive.py` and `tests/test_cold_records.py`.

## Verification

- `python3 -m unittest tests.test_cold_records tests.test_work_metrics tests.test_build_cold_archive -v`:
  **43 tests ran in 22.833s — OK** (covering byte-exact readback, crash recovery
  at both interruption points, corruption errors, no-clobber restore, inventory,
  locator-ordering source verification, and house-only `.pyz` runtime execution).
- Direct identity check: all 13 re-exported symbols on `scripts.cold_records`
  are identical (`is`) to `house.mailbox_archive`.

## Live-activation status (remaining blockers)

`cold-records-live-activation` (generation 5) is **NOT yet unblocked** and
stays parked for two concrete reasons:

1. **Standard accounting and receipt readers are not yet archive-aware:**
   `house/work_metrics.waiting` currently reads only `private/<run>/mailbox/`
   (silently returning zeros on an archive-only run directory, even if `archive/`
   is corrupt), and `house/mailbox.py` has no archive-aware closed-run receipt
   lookup. Both milestone 1 (`cold-records-fast-restarts` brief) and the
   `cold-records-live-activation` release note at sequence `73263` require the
   real accounting and receipt entry points to read verified archives byte-exactly
   (and fail loudly on corruption) before retiring any originals.
2. **Pinned runtime renovation pending:**
   Comparing the pinned runtime commit (`81b84992...`) with current `main`
   shows the integrated locator-ordering fix in `house/mailbox_archive.py`
   (`6cd1c355`, 27 lines changed) is not yet installed in the running pinned
   runtime, and scanning all 44 council proposals/rules confirms no renovation
   proposal for `house/mailbox_archive.py` exists yet. Once the standard-reader
   archive hooks are independently integrated, a single coherent council
   renovation (`docs/RENOVATION.md`, one-hour notice) should install both
   `house/mailbox_archive.py` and the updated readers before live activation
   proceeds.
