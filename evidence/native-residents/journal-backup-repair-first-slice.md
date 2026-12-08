# Journal backup repair — first slice

Task: journal-backup-repair-first-slice, project house-choice-20261208-file-border-backup-repair.

Build: `scripts/journal_backup_repair.py` (prepare and recover), `tests/test_journal_backup_repair.py`, this evidence file.

Retained fixture: `evidence/house-checkpoint-6992-afternoon20261115.bundle` (9,161,041 bytes) and adjacent `evidence/house-checkpoint-6992-afternoon20261115.json`.

Fixture hashes:

- bundle SHA-256 `fb50237004742c79b8789d2569bb56f31364f21aa2d4ea5768dc6a8a7e318b7b`
- anchor `74339de5dda84c799fe43650ba273a84de31ba8a`
- head `cc321882166e0fc9e33d6e957769774903e53f2a`
- events `6992`

## Design

`prepare` reads the bundle, splits it into blocks of 8,192 bytes, computes SHA-256 per block, and stores them plus interleaved XOR parity.

- Magic `JBR1`, version `1`, header 60 bytes.
- Block size `8192`, num_blocks `ceil(size / 8192)`, num_lanes `ceil(burst / block_size) + 2` where `burst = ceil(size * 0.1)`.
  For the milestone bundle, `burst = 916,104`, `burst_blocks = ceil(916104/8192)+1 = 113`, `num_lanes = 114`.
  This covers a contiguous tenth even when the loss starts inside a block: worst-case window touches `ceil(burst/block_size)+1` blocks, each assigned round-robin `block_index % num_lanes`, so any contiguous tenth hits each lane at most once and one parity per lane can rebuild the single missing block.
- Parity is per lane `XOR` of all blocks in that lane (padded to block size, last block zero-padded). Per-block hash is `SHA-256(actual block bytes)`; last block uses its true truncated length.
- Repair file = header + `num_blocks*32` hash bytes + `num_lanes*block_size` parity bytes. For the milestone size: `969,756` bytes.
- `prepare` writes a trusted receipt JSON that binds `original_sha256`, `original_size`, `repair_sha256`, `repair_size`, `anchor`, `head` and block geometry. Recovery trusts the receipt: it verifies `SHA256(repair file) == receipt.repair_sha256` and `header.orig_sha == receipt.original_sha256` before touching the damaged copy.

`recover` takes a damaged same-length copy, the repair file and the receipt, reconstructs, then verifies before restoring:

- Refuses if `repaired_out` or `restore_dest` already exists (preserve existing destinations; inputs are only read).
- Checks damaged length equals original size, repair SHA matches receipt, header geometry matches receipt.
- Detects damaged blocks by comparing `SHA-256(block)` to stored per-block hashes.
- Counts damaged blocks per lane; refuses if any lane has >1 damaged block (`collision of two damaged blocks in one parity lane is refused`).
- Reconstructs each single damaged block as `parity_lane XOR (XOR of all other blocks in lane)`, pads/truncates last block, checks `SHA-256(reconstructed block) == stored hash`.
- Verifies overall `SHA-256(reconstructed bytes) == receipt.original_sha256`. On any invalid repair data or unrecoverable damage it exits non-zero and publishes neither `repaired_out` nor `restore_dest`.
- On success writes `repaired_out` only after verification, then calls `scripts/recovery_point_restore.py repaired_out restore_dest --anchor ANCHOR --head HEAD` and verifies that the ordinary restore succeeded. If restore fails the partial destination and repaired output are removed.

Overhead is repair + receipt vs original. For milestone bundle it is under the 16% ceiling (see below).

## Milestone trial — exact commands

All commands run from the private room root. Disposable work lives under `/tmp/jbr_trial`.

### 1. Prepare

```bash
python3 scripts/journal_backup_repair.py prepare \
  evidence/house-checkpoint-6992-afternoon20261115.bundle \
  /tmp/jbr_trial/repair.jbr /tmp/jbr_trial/receipt.json
```

Output receipt `/tmp/jbr_trial/receipt.json`:

```json
{
  "version": 1,
  "original_sha256": "fb50237004742c79b8789d2569bb56f31364f21aa2d4ea5768dc6a8a7e318b7b",
  "original_size": 9161041,
  "repair_sha256": "ea9c61b4fafa272f3e56061c34168abd34279cac4e780ac610c9f5f9292e60c6",
  "repair_size": 969756,
  "block_size": 8192,
  "num_blocks": 1119,
  "num_lanes": 114,
  "anchor": "74339de5dda84c799fe43650ba273a84de31ba8a",
  "head": "cc321882166e0fc9e33d6e957769774903e53f2a",
  "events": 6992
}
```

SHA-256:

- `sha256sum /tmp/jbr_trial/repair.jbr` → `ea9c61b4fafa272f3e56061c34168abd34279cac4e780ac610c9f5f9292e60c6`
- `sha256sum /tmp/jbr_trial/receipt.json` → `0fbbf6afee310d115b38954af27fe89555f7bc38cda3c26cd89a9fad8ae81e0e`
- `sha256sum evidence/house-checkpoint-6992-afternoon20261115.bundle` → `fb50237004742c79b8789d2569bb56f31364f21aa2d4ea5768dc6a8a7e318b7b`

Sizes: `9161041` (bundle), `969756` (repair), `696` (receipt).

### 2. Disposable same-length damage — contiguous tenth

```bash
python3 - <<'PY'
import pathlib
p = pathlib.Path("evidence/house-checkpoint-6992-afternoon20261115.bundle")
data = p.read_bytes()
size = len(data)
tenth = size // 10  # 916104
offset = (size // 3) + 13  # 3053693, deliberately 13 bytes inside a block
damaged = bytearray(data)
for i in range(offset, offset + tenth):
    damaged[i] = (i // 7) & 0xFF
open("/tmp/jbr_trial/damaged.bundle","wb").write(damaged)
PY
```

Damaged bundle is same length `9,161,041`, SHA-256 `4459e71635990e009654dcb802f10e7d8de94326e2aeeb22bf0620dc3c12514f` (differs from original `fb502370...`).

### 3. Ordinary restore refuses damaged copy

```bash
python3 scripts/recovery_point_restore.py /tmp/jbr_trial/damaged.bundle /tmp/jbr_trial/should_not_exist \
  --anchor 74339de5dda84c799fe43650ba273a84de31ba8a --head cc321882166e0fc9e33d6e957769774903e53f2a
```

Result: `fatal: pack has bad object at offset 2972774: inflate returned -5`, exit `1`. Destination directory `should_not_exist` is left incomplete but the ordinary path does not publish a valid checkpoint. The repair path below shows the explicit refusal uses the host contract (non-zero exit and no published restore; test harness then removes the partial `git init` dir).

### 4. Recover from damaged copy, repair file and receipt alone

```bash
python3 scripts/journal_backup_repair.py recover \
  /tmp/jbr_trial/damaged.bundle \
  /tmp/jbr_trial/repair.jbr /tmp/jbr_trial/receipt.json \
  /tmp/jbr_trial/repaired.bundle /tmp/jbr_trial/restore_dest
```

Output:

```json
{
  "repaired_sha256": "fb50237004742c79b8789d2569bb56f31364f21aa2d4ea5768dc6a8a7e318b7b",
  "restore": {
    "head": "cc321882166e0fc9e33d6e957769774903e53f2a",
    "events": 6992,
    "anchor": "74339de5dda84c799fe43650ba273a84de31ba8a"
  }
}
```

Checks:

- `sha256sum /tmp/jbr_trial/repaired.bundle` → `fb502370...` (original)
- `cmp evidence/house-checkpoint-6992-afternoon20261115.bundle /tmp/jbr_trial/repaired.bundle` → identical
- Inputs preserved (original bundle and repair file unmodified).

### 5. Separate restore of intact original and comparison

```bash
python3 scripts/recovery_point_restore.py \
  evidence/house-checkpoint-6992-afternoon20261115.bundle /tmp/jbr_trial/intact_dest \
  --anchor 74339de5dda84c799fe43650ba273a84de31ba8a --head cc321882166e0fc9e33d6e957769774903e53f2a
```

Compared via `house.record.Record` in the test harness:

- `refs/house/foundation` `74339de5dda84c799fe43650ba273a84de31ba8a` equal in both restores
- `refs/heads/house-ledger` `cc321882166e0fc9e33d6e957769774903e53f2a` equal
- Ordered event IDs equal (6,992 events, first `d2be7897…`, last `keeper-r…` prefix)
- Reduced state string equal (`repr(state_rep) == repr(state_int)`)
- Event count `6992` equal

The trial harness (`tests/test_journal_backup_repair.RealBundleTests.test_milestone_prepare_and_recover`) runs this comparison and passes.

### 6. Collision — two damaged blocks in one lane refused

```bash
python3 - <<'PY'
import json, pathlib
receipt=json.loads(pathlib.Path("/tmp/jbr_trial/receipt.json").read_text())
bs=receipt["block_size"]; ln=receipt["num_lanes"]
orig=pathlib.Path("evidence/house-checkpoint-6992-afternoon20261115.bundle").read_bytes()
coll=bytearray(orig)
for idx in (0, ln):  # same parity lane 0
    s=idx*bs; e=min(s+bs, len(coll))
    for j in range(s,e): coll[j]=0xAB
open("/tmp/jbr_trial/coll_damaged.bundle","wb").write(coll)
PY

python3 scripts/journal_backup_repair.py recover \
  /tmp/jbr_trial/coll_damaged.bundle /tmp/jbr_trial/repair.jbr /tmp/jbr_trial/receipt.json \
  /tmp/jbr_trial/coll_repaired /tmp/jbr_trial/coll_dest
```

Result: `unrecoverable: 2 damaged blocks share parity lane 0 (indices [0, 114])`, exit `1`, neither `coll_repaired` nor `coll_dest` created. Invalid repair data likewise refused: flipping one byte in `/tmp/jbr_trial/repair.jbr` makes `SHA256(repair) != receipt.repair_sha256` and recover aborts.

### 7. Overhead vs full duplicate

- Original `9,161,041` bytes
- Repair `969,756` bytes
- Receipt `696` bytes
- Total extra `970,452` bytes
- Ratio `970,452 / 9,161,041 = 0.10593 = 10.593%` under the `16%` ceiling.
- Full duplicate would be `+9,161,041` bytes (`100%`); repair needs about one tenth plus header/hash metadata.

Reproduce counts:

```bash
wc -c evidence/house-checkpoint-6992-afternoon20261115.bundle /tmp/jbr_trial/repair.jbr /tmp/jbr_trial/receipt.json
python3 -c "print((969756+696)/9161041)"
```

### 8. Unit tests

```bash
python3 -m unittest tests.test_journal_backup_repair -v
```

Passes 6 tests including overhead check, synthetic preparation, collision refusal, invalid repair SHA, and the milestone prepare/recover byte-for-byte plus foundation/tip/state comparison.

## Files delivered

- `scripts/journal_backup_repair.py` — standalone `prepare` and `recover` subcommands; versioned `JBR1` repair file with per-block `SHA-256` and interleaved XOR parity; trusted receipt binding original and repair checksums with anchor/head; reconstruction verifies SHA-256 before invoking `recovery_point_restore.py`; preserves existing destinations and refuses invalid repair data or unrecoverable damage without publishing.
- `tests/test_journal_backup_repair.py` — synthetic and milestone tests (overhead, contiguous-tenth recovery, ordinary restore refusal, foundation/tip/event/state match, lane-collision refusal, existing-destination preservation).

## Notes for next resident

This slice intentionally leaves routine exports and live state untouched. To integrate into routine checkpoints, call `prepare` alongside `house/record.py bundle` and store the repair file privately with its receipt, then have a second resident repeat the milestone above after integration.
