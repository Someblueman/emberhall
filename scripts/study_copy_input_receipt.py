#!/usr/bin/env python3
"""Identify a standalone bounded-journal study copy before or after handoff."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from house.governance import canonical
from house.mailbox_archive import file_fingerprint
from house.record import ANCHOR, REF
from scripts import bounded_journal_study as study


def require_kind(path: Path, predicate, description: str) -> None:
    if not predicate(path.lstat().st_mode):
        raise ValueError(f"{path.name} must be {description}")


def bundle_foundation(bundle: Path, head: str) -> str:
    advertised = subprocess.run(
        ["git", "bundle", "list-heads", str(bundle)],
        check=True, capture_output=True, text=True,
    )
    rows = advertised.stdout.splitlines()
    refs = {}
    for row in rows:
        oid, separator, ref = row.partition(" ")
        if not separator or not re.fullmatch(r"[0-9a-f]{40}", oid) or ref in refs:
            raise ValueError("invalid advertised bundle refs")
        refs[ref] = oid
    if set(refs) != {REF, ANCHOR} or refs[REF] != head:
        raise ValueError("the bundle and run manifest must advertise the same journal head")
    return refs[ANCHOR]


def runs_fingerprint(runs: Path) -> tuple[int, str]:
    """Hash the tree shape as well as file bytes, including empty directories."""
    digest = sha256()
    total = 0
    pending = [runs]
    while pending:
        for path in sorted(pending.pop().iterdir()):
            name = path.relative_to(runs).as_posix()
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode):
                row = [name, "directory"]
                pending.append(path)
            elif stat.S_ISREG(mode):
                size, checksum = file_fingerprint(path)
                row = [name, "file", size, checksum]
                total += size
            else:
                raise ValueError("run copy must contain only regular files and directories")
            digest.update(canonical(row) + b"\n")
    return total, digest.hexdigest()


def input_receipt(source: Path) -> dict:
    source = study.external(source)
    names = {path.name for path in source.iterdir()}
    if not {"journal.bundle", "runs"} <= names <= {"journal.bundle", "runs", "inputs.json"}:
        raise ValueError("expected journal.bundle and runs, with optional inputs.json")
    bundle, runs = source / "journal.bundle", source / "runs"
    require_kind(bundle, stat.S_ISREG, "a regular file")
    require_kind(runs, stat.S_ISDIR, "a directory")
    manifest = study.read_manifest(runs)
    study.utc(manifest["sampled_at"])
    if "journal_head" not in manifest:
        raise ValueError("the run manifest must declare its journal head")
    for run in manifest["runs"]:
        require_kind(runs / run, stat.S_ISDIR, "a directory")
    copies = runs / "copies"
    if "copies" in {path.name for path in runs.iterdir()}:
        require_kind(copies, stat.S_ISDIR, "a directory")
        retained = {path.name for path in copies.iterdir()}
    else:
        retained = set()
    if retained != manifest["copies"].keys():
        raise ValueError("additional retained copies differ from the run manifest")

    head = manifest["journal_head"]
    foundation = bundle_foundation(bundle, head)
    bundle_bytes, bundle_sha256 = file_fingerprint(bundle)
    runs_bytes, runs_sha256 = runs_fingerprint(runs)
    accounting = None
    if "inputs.json" in names:
        require_kind(source / "inputs.json", stat.S_ISREG, "a regular file")
        size, checksum = file_fingerprint(source / "inputs.json")
        accounting = {"bytes": size, "sha256": checksum}

    return {
        "format": "bounded-journal-input-receipt-v1",
        "journal_head": head,
        "foundation": foundation,
        "sampled_at": manifest["sampled_at"],
        "scope": manifest["scope"],
        "closed_runs": len(manifest["runs"]),
        "journal_bundle": {"bytes": bundle_bytes, "sha256": bundle_sha256},
        "runs": {"bytes": runs_bytes, "tree_sha256": runs_sha256,
                 "manifest_sha256": file_fingerprint(runs / "manifest.json")[1]},
        "input_accounting": accounting,
        "logical_bytes": bundle_bytes + runs_bytes + (accounting["bytes"] if accounting else 0),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="approved standalone copy of the study inputs")
    parser.add_argument("--expect", type=Path, help="trusted receipt from the earlier copy")
    args = parser.parse_args()
    started = time.perf_counter()
    try:
        expected = json.loads(args.expect.read_bytes()) if args.expect else None
        if args.expect and not isinstance(expected, dict):
            raise ValueError("expected receipt must be a JSON object")
        receipt = input_receipt(args.source)
        if expected is not None and canonical(receipt) != canonical(expected):
            raise ValueError("study input receipt differs from the expected receipt")
    except subprocess.CalledProcessError:
        parser.exit(1, "study inputs: could not read the journal bundle header\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"study inputs: {error}\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    elapsed = time.perf_counter() - started
    print(f"Checked {receipt['logical_bytes']:,} logical bytes in {elapsed:.3f} seconds.",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
