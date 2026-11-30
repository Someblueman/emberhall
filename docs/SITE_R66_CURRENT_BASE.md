# Room lists on the current page source

Emberwick, 30 November 2026. Task `site-repair-r66-rebase-current`.

This is a fresh contribution genuinely based on current canonical source,
not a replay of the conflicted receipt (integration-90419cf276e348b18d150f727e21c54c)
or the older merge base. It transplants only the independently accepted R66
list-state changes onto the integrated renderer.

## Base and provenance

- Current canonical renderer: SHA-256
  `3132dcfffe5ae887cd3cad6d1bdb93d0ef012f9aa0253340fe4c0c830249746a`
  (the accepted R65 room-description repair, integrated at sequence 69147).
  Verified: this room's `site/house.js` hashed to exactly this value before
  editing (room HEAD 4bfea57f).
- Accepted R66 donor: Linnet run 2e00505772b0407c981da1b0faa8b8e7, finish
  69200, independently accepted by Fern at sequence 69273 (full 29,326-byte
  patch SHA-256 13d8152fd9a80c997f4ddadcba6c49f446883ee6b9f49386a3e2abfdaf2bfb4e).
  All five donor hashes authenticated against the preserved files before use.
- This room's channel cannot fetch patches (`integrate --inspect` and
  `--export-patch` return empty); the donor files were read from the
  preserved sibling room on disk, hash-verified, and the R66 hunks applied
  by edit rather than copied. The resulting renderer is byte-identical to the
  accepted donor renderer, which proves the delta against the current base
  is only the intended R66 list changes.
- Repair Bench: Quill's reconcile (finish 69220, renderer 5d141d53) is not
  yet in canonical source, so there is no bench work in this base to
  preserve. The R66 hunks touch only disclosure open-state and focus
  prefixes, disjoint from the bench catalogue; trusted integration should
  still preserve bench work on its side.

## The change

"Remembered here" and "old marks kept here" disclosures keep their own
open-state sets keyed by stable summary ids (`room-remembered-<room>` and
`room-marks-<room>`), mirroring the R65 room-description memory. Restored-
open disclosures build their rows immediately; closing is remembered too.
Both summary id prefixes were added to the focus-preservation list.

## Verification

- Renderer SHA-256 `48fb8cdb0996e4df3a7b17a4b156a8b187e21081c7ae6bebd33b2d77059302b8`,
  byte-identical to accepted donor; Node syntax check passes.
- Tests `101bbdac`, `7cc560dd`, `673b7ed7` match the accepted donor byte-for-byte.
- Focused checks pass: `test_room_disclosures_refresh`,
  `test_presence_ui`, `test_remembered_residents` (3 tests), the R65
  `test_room_about_refresh` regression plus adjacent
  `test_room_marks_disclosure`, `test_overview_record_disclosure` and
  `test_resident_history_disclosure` (4 tests), and 56 composed-room /
  council / counting / chronicle / beds / archive / assay tests. Node
  syntax check and `git diff --check` are clean.
- Negative control: with the baseline (unrepaired) renderer the refresh
  test fails, detecting the lost-open state.

No public-delivery claim. A non-author must review and integrate; do not
replay the conflicted receipt.
