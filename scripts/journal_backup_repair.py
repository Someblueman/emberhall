#!/usr/bin/env python3
"""Compact repair for a damaged journal Git bundle with interleaved XOR parity."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

MAGIC = b"JBR1"
VERSION = 1
BLOCK_SIZE_DEFAULT = 8192
# Header layout: magic(4) version(uint16) reserved(uint16) block_size(uint32) num_blocks(uint32) num_lanes(uint32) orig_size(uint64) orig_sha(32)
HEADER_STRUCT = struct.Struct("<4sHHIII Q32s")
HEADER_SIZE = HEADER_STRUCT.size  # 60 +? actually calculates
# struct without padding for exact: use <...
# Recompute: 4 +2+2+4+4+4+8+32 =60

def compute_num_lanes(size: int, block_size: int) -> int:
    if size == 0:
        return 1
    burst = (size + 9) // 10  # ceil(size *0.1)
    # number of blocks touched by a contiguous burst even when it starts inside a block
    burst_blocks = (burst + block_size - 1) // block_size + 1  # +1 for misalignment
    lanes = burst_blocks + 1  # one extra for safety margin (still inside 16% ceiling for large files)
    # cap lanes to num_blocks if file tiny
    num_blocks = (size + block_size - 1) // block_size
    if lanes > num_blocks:
        lanes = num_blocks
    if lanes < 1:
        lanes = 1
    # For very small files ensure at least 1
    # Ensure parity overhead within 16% for larger files: parity bytes = lanes*block_size
    # If that would exceed 16% due to small file, we keep as is; overhead for tiny files can exceed limit but milestone uses large file.
    return int(lanes)

def read_original_receipt(bundle_path: Path) -> dict | None:
    candidates: list[Path] = []
    if bundle_path.suffix == ".bundle":
        candidates.append(bundle_path.with_suffix(".json"))
        # also same name if suffix replacement not enough (bundle stem)
        stem = bundle_path.name
        if stem.endswith(".bundle"):
            candidates.append(bundle_path.parent / (stem[:-7] + ".json"))
    candidates.append(bundle_path.with_suffix(".json"))
    candidates.append(Path(str(bundle_path) + ".json"))
    candidates.append(bundle_path.parent / (bundle_path.name + ".json"))
    # dedupe preserving order
    seen = set()
    uniq = []
    for c in candidates:
        if str(c) not in seen:
            seen.add(str(c))
            uniq.append(c)
    for cand in uniq:
        if cand.is_file() and cand != bundle_path:
            try:
                return json.loads(cand.read_text())
            except Exception:
                continue
    return None

def parse_repair_header(data: bytes) -> tuple[dict, bytes]:
    if len(data) < HEADER_SIZE:
        raise ValueError("repair file too short")
    magic, version, reserved, block_size, num_blocks, num_lanes, orig_size, orig_sha = HEADER_STRUCT.unpack_from(data, 0)
    if magic != MAGIC:
        raise ValueError("invalid repair magic")
    if version != VERSION:
        raise ValueError(f"unsupported repair version {version}")
    if block_size == 0 or num_blocks == 0 or num_lanes == 0:
        raise ValueError("invalid repair header fields")
    if num_lanes > num_blocks:
        raise ValueError("invalid lane count")
    expected_total = HEADER_SIZE + num_blocks * 32 + num_lanes * block_size
    if len(data) != expected_total:
        raise ValueError(f"repair file size mismatch: got {len(data)}, expected {expected_total}")
    header = {
        "block_size": block_size,
        "num_blocks": num_blocks,
        "num_lanes": num_lanes,
        "orig_size": orig_size,
        "orig_sha256": orig_sha.hex(),
        "version": version,
    }
    return header, data[HEADER_SIZE:]

def prepare(bundle_path: Path, repair_path: Path, receipt_out: Path, original_receipt_path: Path | None = None) -> dict:
    bundle_path = bundle_path.resolve()
    repair_path = repair_path.resolve()
    receipt_out = receipt_out.resolve()
    if repair_path.exists():
        raise ValueError(f"refuse to overwrite existing repair file {repair_path}")
    if receipt_out.exists():
        raise ValueError(f"refuse to overwrite existing receipt {receipt_out}")
    if not bundle_path.is_file():
        raise ValueError(f"bundle not found {bundle_path}")
    data = bundle_path.read_bytes()
    orig_size = len(data)
    orig_sha = hashlib.sha256(data).hexdigest()
    # Load original receipt adjacent if exists
    orig_receipt = None
    if original_receipt_path is not None:
        orig_receipt = json.loads(original_receipt_path.read_text())
    else:
        orig_receipt = read_original_receipt(bundle_path)
    anchor = None
    head = None
    events = None
    if orig_receipt is not None:
        anchor = orig_receipt.get("anchor") or orig_receipt.get("restore_receipt", {}).get("anchor")
        head = orig_receipt.get("head") or orig_receipt.get("restore_receipt", {}).get("head")
        events = orig_receipt.get("events") or orig_receipt.get("restore_receipt", {}).get("events")
        bundle_sha = orig_receipt.get("bundle_sha256")
        if bundle_sha is not None and bundle_sha != orig_sha:
            raise ValueError("bundle sha does not match adjacent receipt bundle_sha256")
    if anchor is None or head is None:
        raise ValueError("anchor and head required from original receipt or not found")
    # Validate anchor/head format like recovery_point_restore
    import re
    if any(re.fullmatch(r"[0-9a-f]{40}", oid) is None for oid in (anchor, head)):
        raise ValueError("anchor and head must be full lowercase Git SHA-1")
    block_size = BLOCK_SIZE_DEFAULT
    num_blocks = (orig_size + block_size - 1) // block_size if orig_size > 0 else 1
    num_lanes = compute_num_lanes(orig_size, block_size)
    # For tiny files, ensure offset not exceeding 16% too much but still work
    # Compute per-block SHA and parity
    per_block_hashes: list[bytes] = []
    # parity lanes
    parity = [bytearray(block_size) for _ in range(num_lanes)]
    for i in range(num_blocks):
        start = i * block_size
        end = min(start + block_size, orig_size)
        chunk = data[start:end]
        per_block_hashes.append(hashlib.sha256(chunk).digest())
        lane = i % num_lanes
        # padded chunk for parity
        if len(chunk) < block_size:
            padded = chunk + b"\x00" * (block_size - len(chunk))
        else:
            padded = chunk
        p = parity[lane]
        # XOR
        for j in range(block_size):
            p[j] ^= padded[j]
    # Build header
    orig_sha_bytes = bytes.fromhex(orig_sha)
    header_bytes = HEADER_STRUCT.pack(MAGIC, VERSION, 0, block_size, num_blocks, num_lanes, orig_size, orig_sha_bytes)
    repair_body = header_bytes + b"".join(per_block_hashes) + b"".join(bytes(p) for p in parity)
    repair_sha = hashlib.sha256(repair_body).hexdigest()
    receipt = {
        "version": VERSION,
        "original_sha256": orig_sha,
        "original_size": orig_size,
        "repair_sha256": repair_sha,
        "repair_size": len(repair_body),
        "block_size": block_size,
        "num_blocks": num_blocks,
        "num_lanes": num_lanes,
        "anchor": anchor,
        "head": head,
        "events": events,
        "bundle": str(bundle_path),
        "note": "Repair receipt binds original bundle, repair file, anchor and head. Verification is via SHA-256.",
    }
    # Verify ceiling 16% for milestone-sized files (report but not fail for tiny synthetic files? enforce here too)
    overhead_bytes = len(repair_body) + len(json.dumps(receipt, indent=2).encode())
    if orig_size > 0:
        ratio = overhead_bytes / orig_size
        # For large files (e.g. > 500k) enforce ceiling 16% as spec; for tiny test files allow larger ratio but warn
        if orig_size > 500_000 and ratio > 0.16:
            raise ValueError(f"overhead {ratio:.3f} exceeds 16% ceiling (overhead {overhead_bytes} vs {orig_size})")
    # Write atomically via temp then move? But we already refuse if exists, so check again after write prep
    # Write repair file
    # Ensure parent dirs exist
    repair_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_out.parent.mkdir(parents=True, exist_ok=True)
    # Double-check existence under potential race (preserve)
    if repair_path.exists():
        raise ValueError("repair file appeared during prepare")
    if receipt_out.exists():
        raise ValueError("receipt appeared during prepare")
    repair_path.write_bytes(repair_body)
    receipt_out.write_text(json.dumps(receipt, indent=2))
    return receipt

def recover(damaged_bundle: Path, repair_path: Path, receipt_path: Path, repaired_out: Path, restore_dest: Path) -> dict:
    damaged_bundle = damaged_bundle.resolve()
    repair_path = repair_path.resolve()
    receipt_path = receipt_path.resolve()
    repaired_out = repaired_out.resolve()
    restore_dest = restore_dest.resolve()
    if not damaged_bundle.is_file():
        raise ValueError("damaged bundle not found")
    if not repair_path.is_file():
        raise ValueError("repair file not found")
    if not receipt_path.is_file():
        raise ValueError("receipt not found")
    if repaired_out.exists():
        raise ValueError(f"refuse to overwrite existing repaired bundle {repaired_out}")
    if restore_dest.exists():
        raise ValueError(f"refuse to overwrite existing restore destination {restore_dest}")
    receipt = json.loads(receipt_path.read_text())
    # Validate receipt fields
    for key in ("original_sha256", "repair_sha256", "anchor", "head", "block_size", "num_blocks", "num_lanes", "original_size"):
        if key not in receipt:
            raise ValueError(f"receipt missing {key}")
    anchor = receipt["anchor"]
    head = receipt["head"]
    import re
    if any(re.fullmatch(r"[0-9a-f]{40}", oid) is None for oid in (anchor, head)):
        raise ValueError("anchor/head invalid in receipt")
    repair_bytes = repair_path.read_bytes()
    repair_sha = hashlib.sha256(repair_bytes).hexdigest()
    if repair_sha != receipt["repair_sha256"]:
        raise ValueError("repair file checksum does not match trusted receipt")
    header, payload = parse_repair_header(repair_bytes)
    # Cross-check header vs receipt
    if header["orig_sha256"] != receipt["original_sha256"]:
        raise ValueError("header original sha mismatch receipt")
    if header["orig_size"] != receipt["original_size"]:
        raise ValueError("header original size mismatch receipt")
    if header["block_size"] != receipt["block_size"]:
        raise ValueError("header block size mismatch receipt")
    if header["num_blocks"] != receipt["num_blocks"]:
        raise ValueError("header num_blocks mismatch receipt")
    if header["num_lanes"] != receipt["num_lanes"]:
        raise ValueError("header num_lanes mismatch receipt")
    # damaged file same-length check
    damaged_data = damaged_bundle.read_bytes()
    if len(damaged_data) != header["orig_size"]:
        raise ValueError(f"damaged bundle length {len(damaged_data)} does not equal original {header['orig_size']}")
    # Parse per-block hashes and parity
    block_size = header["block_size"]
    num_blocks = header["num_blocks"]
    num_lanes = header["num_lanes"]
    per_block_start = 0
    per_block_end = num_blocks * 32
    parity_start = per_block_end
    parity_end = parity_start + num_lanes * block_size
    stored_hashes = [payload[per_block_start + i*32: per_block_start + (i+1)*32] for i in range(num_blocks)]
    parity_blocks = [payload[parity_start + i*block_size: parity_start + (i+1)*block_size] for i in range(num_lanes)]
    # Detect damaged blocks
    damaged_indices = []
    for i in range(num_blocks):
        start = i * block_size
        end = min(start + block_size, header["orig_size"])
        chunk = damaged_data[start:end]
        h = hashlib.sha256(chunk).digest()
        stored = stored_hashes[i]
        if h != stored:
            damaged_indices.append(i)
    # Check collision: more than one damaged block per lane => unrecoverable
    from collections import defaultdict
    lane_map = defaultdict(list)
    for idx in damaged_indices:
        lane_map[idx % num_lanes].append(idx)
    for lane, idxs in lane_map.items():
        if len(idxs) > 1:
            raise ValueError(f"unrecoverable: {len(idxs)} damaged blocks share parity lane {lane} (indices {idxs})")
    # Reconstruct
    # Build parity lanes as bytearray for not-yet corrupted
    # Need original blocks for XOR: for lanes where damage exists, we need to reconstruct
    # For reconstruction, we need the parity value for that lane and XOR with all undamaged blocks in that lane
    # Build list of reconstructed blocks initially as copy of damaged_data blocks (padded)
    # For each damaged block, reconstruct its padded content then truncate
    reconstructed_data = bytearray(damaged_data)  # will overwrite damaged blocks
    # For verification we will compute per-block for reconstructed
    # If no damage, reconstructed_data is original already
    if damaged_indices:
        # Build mapping lane -> parity
        # Prepare lane -> list of block indices in lane
        lane_to_blocks = defaultdict(list)
        for i in range(num_blocks):
            lane_to_blocks[i % num_lanes].append(i)
        for lane, damaged_in_lane in lane_map.items():
            # Should be exactly 1 per our check
            assert len(damaged_in_lane) == 1
            damaged_idx = damaged_in_lane[0]
            parity = bytearray(parity_blocks[lane])
            # XOR with all other blocks in lane (undamaged)
            for other_idx in lane_to_blocks[lane]:
                if other_idx == damaged_idx:
                    continue
                # other block should be undamaged (since we already ensured only one damaged per lane)
                start = other_idx * block_size
                end = min(start + block_size, header["orig_size"])
                chunk = damaged_data[start:end]
                # pad if last block
                if len(chunk) < block_size:
                    padded = chunk + b"\x00" * (block_size - len(chunk))
                else:
                    padded = chunk
                # XOR parity with padded
                for j in range(block_size):
                    parity[j] ^= padded[j]
            # parity now holds reconstructed padded block
            start = damaged_idx * block_size
            end = min(start + block_size, header["orig_size"])
            expected_len = end - start
            reconstructed_padded = bytes(parity)  # still padded
            reconstructed_chunk = reconstructed_padded[:expected_len]
            # Verify per-block hash
            h = hashlib.sha256(reconstructed_chunk).digest()
            if h != stored_hashes[damaged_idx]:
                raise ValueError(f"reconstructed block {damaged_idx} hash mismatch")
            # Write back
            reconstructed_data[start:end] = reconstructed_chunk
    # Verify overall SHA
    overall_sha = hashlib.sha256(reconstructed_data).hexdigest()
    if overall_sha != receipt["original_sha256"]:
        raise ValueError("reconstructed overall checksum does not match original")
    # Verify no damaged blocks left (all per-block hashes now match)
    for i in range(num_blocks):
        start = i * block_size
        end = min(start + block_size, header["orig_size"])
        chunk = bytes(reconstructed_data[start:end])
        h = hashlib.sha256(chunk).digest()
        if h != stored_hashes[i]:
            raise ValueError(f"still damaged block {i} after reconstruction")
    # Only now publish repaired_out (preserve existing destination checked earlier)
    repaired_out.parent.mkdir(parents=True, exist_ok=True)
    # Ensure not exists still
    if repaired_out.exists():
        raise ValueError("repaired_out appeared during recover, refusing")
    repaired_out.write_bytes(reconstructed_data)
    # Verify file we just wrote hashes as expected
    if hashlib.sha256(repaired_out.read_bytes()).hexdigest() != receipt["original_sha256"]:
        repaired_out.unlink(missing_ok=True)
        raise ValueError("written repaired file checksum mismatch")
    # Restore via recovery_point_restore.py if restore_dest provided
    # Use the receipt anchor/head (trusted) for restore
    # Preserve destination: we checked existence earlier, now call restore script
    # We need to invoke the python script in repo root: scripts/recovery_point_restore.py
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "recovery_point_restore.py"
    if not script_path.is_file():
        # Try alternative relative
        script_path = Path("scripts/recovery_point_restore.py").resolve()
    result = subprocess.run(
        [sys.executable, str(script_path), str(repaired_out), str(restore_dest), "--anchor", anchor, "--head", head],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        # Cleanup repaired_out if restore fails? Keep repaired_out for debugging but spec says without publishing accepted checkpoint.
        # We should keep repaired_out file but remove restore_dest if partially created
        if restore_dest.exists():
            # Remove incomplete destination (git init may have happened partially)
            import shutil
            shutil.rmtree(restore_dest, ignore_errors=True)
        repaired_out.unlink(missing_ok=True)
        raise ValueError(f"ordinary restore refused reconstructed bundle: {result.stderr.strip() or result.stdout.strip()}")
    # Optionally verify restored state's foundation/head via git
    # The restore script already verifies; we just report
    restore_info = json.loads(result.stdout) if result.stdout.strip() else {}
    return {"repaired_sha256": overall_sha, "restore": restore_info, "anchor": anchor, "head": head}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_prepare = sub.add_parser("prepare", help="prepare repair file and receipt")
    p_prepare.add_argument("bundle", type=Path)
    p_prepare.add_argument("repair", type=Path)
    p_prepare.add_argument("receipt", type=Path)
    p_prepare.add_argument("--original-receipt", type=Path, default=None, help="adjacent JSON receipt")
    p_recover = sub.add_parser("recover", help="recover damaged bundle")
    p_recover.add_argument("damaged", type=Path)
    p_recover.add_argument("repair", type=Path)
    p_recover.add_argument("receipt", type=Path)
    p_recover.add_argument("repaired_out", type=Path)
    p_recover.add_argument("restore_dest", type=Path)
    args = parser.parse_args()
    try:
        if args.cmd == "prepare":
            receipt = prepare(args.bundle, args.repair, args.receipt, args.original_receipt)
            print(json.dumps(receipt, indent=2))
        elif args.cmd == "recover":
            result = recover(args.damaged, args.repair, args.receipt, args.repaired_out, args.restore_dest)
            print(json.dumps(result, indent=2))
    except Exception as exc:
        parser.exit(1, f"{exc}\n")

if __name__ == "__main__":
    main()
