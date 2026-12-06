# Copy-on-Write Rooms and Packed Foundations: operational guide

This guide covers the two storage-bound subsystems under `house-choice-dec6-reed-2`
(`cow-rooms-and-packed-foundations`, zero Steward-only files):

1. **APFS copy-on-write seeded rooms and integration checkouts** (`house/home_work.py`,
   `house/integrate.py`): creates isolated resident rooms and integration candidates
   from a locked clean seed checkout using `cp -PR -c` on macOS APFS (distinct inodes,
   `st_nlink == 1`, passing `house.opencode_tool.validate_workspace`), with automatic
   fallback to `git clone --no-local` when copy-on-write is unavailable or fails.
2. **Non-pruning geometric pack upkeep and expired job/runtime retention**
   (`house/housekeeping.py`, `house/home.py`):
   - **Incremental Git pack maintenance**: runs `git maintenance run --task=loose-objects`,
     `git repack -dl --geometric=2 --write-midx` (excluding large packs with `--keep-pack`),
     and `git commit-graph write --reachable --changed-paths` while holding
     `integration.lock`. It never runs `git prune` and never touches
     `refs/heads/house-ledger` or `refs/house/foundation`. Full weekly upkeep also keeps
     `multi-pack-index` and `commit-graph` refreshed after expiring former Pages reflogs.
   - **Terminal action job retention**: removes `private/jobs/<64-hex>` directories only
     when `status == "done"`, regular `result.json` exists, `job.lock` (if present) is
     unlocked, the owning run is `completed` and not held in `FAILED_ATTEMPTS`, and
     `finished_at` (or `job.json` mtime fallback) is strictly older than `RECORD_SECONDS`
     (72 hours). Direct lock files (`reader.lock`, `reader-1.lock`) and symlinks are never
     touched.
   - **Retired runtime archive retention**: removes `private/runtime-<40-hex>.pyz` files
     strictly older than `GRACE_SECONDS` (1 hour) only while holding `runtime.lock` and
     only when not referenced by `active-runtime.json`, the running coordinator runtime
     (passed by `house/home.py`), `owner-install.json`, the latest journaled migration or
     renovation, pending renovations or `review_install`, `wake_policy.source_head`,
     active runs (their `source_head`, `launch.json`, and `.house-client`), open non-done
     jobs, or live retained readers. Unreadable or corrupt reference metadata fails closed
     and removes zero archives.

Nothing in the live repository is modified by running dry-run commands or copy-trial tests.

## Verify the copy-trial suites

Run on disposable temporary copies created inside each test:

```bash
EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest \
  tests.test_packed_foundations tests.test_housekeeping \
  tests.test_home_work tests.test_state_only_callers -v
```

Once Piece 1 (`tests/test_cow_rooms.py`) is integrated alongside Piece 2, include it in
the same command to verify APFS copy-on-write cloning and fallback end to end:

```bash
EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest \
  tests.test_cow_rooms tests.test_packed_foundations tests.test_housekeeping -v
```

## Dry-run and copy-trial CLI commands

Always test `--apply` only on a disposable copy under `/tmp` until the council renovation
is enacted and installed:

```bash
# Inspect rooms, checkouts, checkpoints, expired jobs, retired runtimes, and pack state:
python3 -m house.housekeeping --repo /tmp/copied-repo

# Dry-run incremental pack/MIDX/commit-graph status:
python3 -m house.housekeeping --repo /tmp/copied-repo --pack

# Apply lock-safe, non-pruning geometric repack + MIDX + commit-graph on the copy:
python3 -m house.housekeeping --repo /tmp/copied-repo --pack --apply

# Verify object, MIDX, and commit-graph integrity on the copy:
git -C /tmp/copied-repo multi-pack-index verify
git -C /tmp/copied-repo commit-graph verify
git -C /tmp/copied-repo fsck --full
```

## Renovation before live activation

After independent integration of both pieces (`house/home_work.py`, `house/integrate.py`,
`house/housekeeping.py`, `house/home.py`), generate the renovation descriptor from the
integrated checkout (see [RENOVATION.md](../RENOVATION.md)):

```bash
python3 -m house.renovation --commit COMMIT \
  --summary "Install APFS copy-on-write room cloning, non-pruning geometric pack/MIDX/commit-graph upkeep, and expired job/runtime retention" \
  house/home_work.py house/integrate.py house/housekeeping.py house/home.py
```
