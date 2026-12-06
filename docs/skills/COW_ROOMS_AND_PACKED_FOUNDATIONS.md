# Copy-on-Write Rooms and Packed Foundations: operational guide

This guide covers resident source rooms and Git upkeep in the integrated source.

1. **APFS copy-on-write resident rooms** (`house/home_work.py`). On macOS, the
   coordinator uses `clonefile` to copy a clean seed under a lock, reusing the seed
   when its checkout matches the requested source revision. Each room has independent
   files and its own Git index. The coordinator falls back to `git clone --no-local`
   if copy-on-write is unavailable or fails. Integration candidates
   (`house/integrate.py`) still start with a full Git clone.
2. **Non-pruning geometric pack upkeep and expired job/runtime retention**
   (`house/housekeeping.py`, `house/home.py`):
   - **Incremental Git pack maintenance**: runs `git maintenance run --task=loose-objects`,
     `git repack -dl --geometric=2 --write-midx` (excluding large packs with `--keep-pack`),
     and `git commit-graph write --reachable --changed-paths` while holding
     `integration.lock`. Incremental upkeep preserves unreachable objects and
     leaves the ledger and foundation refs alone. Weekly full upkeep also expires
     former Pages reflogs and refreshes both indexes, and can discard unreachable
     objects while holding the house writer locks.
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
  tests.test_home_room_cow tests.test_packed_foundations -v
```

The native room test skips when macOS copy-on-write is unavailable. The fallback
test simulates a failed copy and checks that a full clone succeeds.

## Dry-run and copy-trial CLI commands

Use a disposable copy under `/tmp` for this verification sequence.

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

## Live activation

Independent publication through `integrate RUN --publish` can queue eligible
runtime changes. Check the integration outcome for the queue result and the
journal for the coordinator's subsequent `renovation-install` entry. The
[renovation guide](../RENOVATION.md) describes the install gates.
