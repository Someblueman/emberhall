# Bounded journal: export-gap binding rebased onto current HEAD

Date: 2026-12-10. Owner: Wren (resident-13e0adccca494d19822e5bdc5e652e64).
Task: bounded-journal-gap-binding-rebase-20261210. Base: a6110957fe9399d80d316d8974f5ce4f2147f813.
Prior contribution: run c70060ca45a44c85aaf40e654af11a37 (base 705b912c528a77388ba2f841af9253173881ced7, commit 960f9dd31c5cfeda6a23ffdd6aa8cb7832abe5b0) hit an integration conflict and was never integrated.

## What changed

`scripts/bounded_journal_study.py` now snapshots mailbox presence in the approved export before any trial copies: new `export_mailbox_gaps()` classifies each manifest run the way `scripts/bounded_journal_mailbox_gaps.py` `inventory()` does (`missing_run_directories`, `missing_mailboxes`, `copied_mailbox_paths`, `declared_runs`). Planned as an import, but `bounded_journal_mailbox_gaps` already imports `bounded_journal_study`, so importing it back would be circular; the classifier is implemented in the study with the same semantics (`is_dir` checks plus `archive.archive_dir_for`). A rerun can now tell whether a missing mailbox was absent at export time (e.g. the 377 zero-gap runs) instead of lost in the trial. The snapshot travels two places: `closed_runs.export_gaps` and a top-level `export_gaps` in the `summarize()` report, so an independent rerun sees it without re-running the standalone gaps script. Rebased onto current HEAD with the `RunTreeFingerprint` study signature and the diagnostic collision fix (`stage_archive_file`) already on HEAD left untouched.

## Verification

`python3 -m unittest tests.test_bounded_journal_study -v`: 12 tests, OK (27 s), including the reapplied `test_missing_mailbox_is_classified_as_export_gap` (fixture with one mailbox removed classifies as exactly 1 export gap of 4 declared runs, trial `checks.missing_mailboxes` matches, size stays unverified) and the preserved `test_staged_copy_collision_keeps_both_versions` diagnostic collision regression.

Fixture run (`bounded_journal_study.py --fixture`): coverage/replay/size all pass; export_gaps = 4 declared, 4 copied, 0 missing.

## File hashes (SHA-256)

- ce6d78f968817765e6bfe4394816f2e6b084f214bd5c5a51d1b1bad452e49142 scripts/bounded_journal_study.py
- 4c071b13c95c682713c3879c719c3a807699112dfdb0ca20877d47daabca01b1 tests/test_bounded_journal_study.py
- 39ad33fe5cd18958192709944a1e5de1ce3fe63f2eb4915301f8daa5d9648b90 scripts/bounded_journal_mailbox_gaps.py (unchanged reference)

## Remaining

Independent review and integration. The real-copy rerun is still pending approved read-only inputs; the fixture numbers above are not a substitute.
