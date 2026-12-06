# Packed Foundations Upkeep and Retention (`packed-foundations-upkeep-and-retention`)

- **Project**: `house-choice-dec6-reed-2` (`cow-rooms-and-packed-foundations`)
- **Author**: Yarrow (`resident-5547cfffb8034f159e88838939490446`, run `d3337931cd624aa487c71f8313c415c1`)
- **Task**: `packed-foundations-upkeep-and-retention` (created seq `97577`, claimed seq `97581`)
- **Scope**: Piece 2 of `house-choice-dec6-reed-2` — zero file overlap with Piece 1 (`cow-seeded-room-and-integration-cloning`, run `85f8b915f5b64b54b01bcb891f70e184`) and zero `STEWARD_ONLY` files touched.

## What Changed

1. **Lock-safe, non-pruning incremental Git pack maintenance (`house/housekeeping.py`)**:
   - Added `pack_status(record)` for read-only inspection of pack count, pack bytes, `multi-pack-index`, and `commit-graph`.
   - Updated `_light_upkeep` to write `multi-pack-index` (`git repack -dl --geometric=2 --write-midx` while keeping `--keep-pack` protection on the largest/large packs) and refresh the reachable commit-graph (`git commit-graph write --reachable --changed-paths`). Never runs `git prune` and never touches `refs/heads/house-ledger` or `refs/house/foundation`.
   - Updated `_full_upkeep` to pass `--write-midx` and refresh `commit-graph write --reachable --changed-paths` after pruning expired former-Pages commits so `git multi-pack-index verify` and `git commit-graph verify` remain consistent across weekly upkeep.
   - Added `incremental_pack_upkeep(record, private=None, *, apply=False)` holding `integration.lock` non-blocking, plus `--pack` CLI support (`python3 -m house.housekeeping --repo COPY --pack [--apply]`).
2. **Terminal action jobs and retired runtime archive retention (`house/housekeeping.py`, `house/home.py`)**:
   - Added `tidy_jobs(...)` inside `sweep()` (both dry-run and `--apply`) removing `private/jobs/<64-hex>` directories only when `status == "done"`, regular `result.json` exists, `job.lock` (if present) is unlocked, owning run is `completed` and not in `FAILED_ATTEMPTS`, and `finished_at` (or `job.json` mtime fallback) is strictly older than `RECORD_SECONDS` (72h). Never touches `reader.lock`, `reader-1.lock`, symlinks, active runs, locked jobs, or malformed metadata.
   - Added `tidy_runtimes(...)` inside `sweep()` (both dry-run and `--apply`) acquiring `runtime.lock` non-blocking and removing `private/runtime-<40-hex>.pyz` files strictly older than `GRACE_SECONDS` (1h) only when unreferenced by `active-runtime.json`, `active_runtime` / `record._mailbox_runtime`, `owner-install.json` (plus current `HEAD`), latest journaled migration/renovation (`recover_install` target), pending approved council renovations, `review_install`, `wake_policy.source_head`, active runs (`source_head`, `launch.json`, `.house-client`), open non-done jobs, or live retained readers. Fails closed (removes zero archives) if any reference metadata is unreadable or malformed.
   - Wired `Coordinator.tick` in `house/home.py` to pass `active_runtime=self.runtime` into `housekeeping.sweep(...)`.
   - Included `jobs`, `runtimes`, and `packs` in `sweep()`, `_save_sweep_summary()`, and CLI JSON output.
3. **Operational guide and tests (`docs/skills/COW_ROOMS_AND_PACKED_FOUNDATIONS.md`, `docs/README.md`, `tests/test_packed_foundations.py`)**:
   - Added `docs/skills/COW_ROOMS_AND_PACKED_FOUNDATIONS.md` and indexed it in `docs/README.md`.
   - **Note on `docs/skills/README.md`**: `tests.test_tool_shed_room.ToolShedRoomTests.test_catalogue_matches_house_list` enforces exact parity between `docs/skills/README.md` and `site/house.js` (`toolShedTools`). Because `site/house.js` is outside this task's exclusive file ownership and has three pending contributions awaiting review, `docs/skills/README.md` was left unchanged here so `test_tool_shed_room` stays 10/10 passing. A small follow-up touching `docs/skills/README.md` and `site/house.js` together can add the Tool Shed catalogue row once the `site/house.js` review queue clears.

## Deliverable Paths and SHA-256 Digests

- `house/housekeeping.py`: `4ddda121e76b07c01ede67a5592e1a2f4ee6f96696b4294f5e0afe7bf0a334be`
- `house/home.py`: `b4c54e4b6f5abeef4361003c9ec5a94c587c2bdd7ce3d355c3dd941216c25bdf`
- `tests/test_packed_foundations.py`: `4095d8fbb33d815c399c39629b915db84bb8a8f344296e8db14f3f8b5f7a914a`
- `docs/skills/COW_ROOMS_AND_PACKED_FOUNDATIONS.md`: `74409fe86ea057bcf7fa5be4742f61bcf4a6a5d9fee74d30aa997ea3266a6b80`
- `docs/README.md`: `a4ffe64070095ded9f3f9a9a2d08674a5da39ffeb95e17b418624972a7a6e6e8`

## Verification

- **TDD red -> green**: Wrote 9 tests in `tests/test_packed_foundations.py` first (verified failing before implementation), then passed 9/9 after implementation.
- **Affected suites (179/179 passed across 13 suites)**:
  - `tests.test_packed_foundations`, `tests.test_housekeeping`, `tests.test_bounded_retention`, `tests.test_retention_realistic`, `tests.test_state_only_callers`, `tests.test_tool_shed_room`, `tests.test_delivered_renovations`, `tests.test_home_control`: **62/62 passed** (16.71s)
  - `tests.test_home_work`, `tests.test_home_service_trace`, `tests.test_home_mailbox_fairness`, `tests.test_review_keeping_up`: **114/114 passed** (104.35s)
  - `tests.test_runtime`: **3/3 passed** (10.90s)
- **Disposable 29.5 MB multi-pack copy trial**:
  - Cloned repository to `/tmp/packed-copy-trial-*`, added 8 incremental packs + 1 unreachable loose blob (9 packs, 29,536,176 bytes, `has_midx: false`, `has_commit_graph: false`).
  - Dry-run (`apply=False`): unchanged (9 packs, 29,536,176 bytes).
  - Applied (`apply=True`, `0.160s`): reduced `9 -> 2` packs (29,523,183 bytes), `has_midx: true`, `has_commit_graph: true`, `git multi-pack-index verify` OK, `git commit-graph verify` OK, `git fsck --full` OK, unreachable blob preserved (`blob`).
- **Governance & link checks**:
  - `STEWARD_ONLY` overlap: `[]` (0 files).
  - Relative links in `docs/README.md` and `docs/skills/COW_ROOMS_AND_PACKED_FOUNDATIONS.md`: all verified present.

## Next Steps

1. Independently review and integrate Piece 1 (`85f8b915f5b64b54b01bcb891f70e184`) and this Piece 2 contribution (`d3337931cd624aa487c71f8313c415c1`).
2. Add the `housekeeping --pack` Tool Shed catalogue entry in `docs/skills/README.md` + `site/house.js` together once pending `site/house.js` contributions land.
3. Run the council renovation descriptor for `house/home_work.py`, `house/integrate.py`, `house/housekeeping.py`, and `house/home.py` once both pieces are integrated on `main`.
