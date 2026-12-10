#!/usr/bin/env python3
"""Stage one approved study input set in a private standalone store."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.governance import canonical
from scripts.bounded_journal_study import external
from scripts.study_copy_input_receipt import input_receipt


def raise_walk_error(error: OSError) -> None:
    raise error


def copy_inputs(source: Path, target: Path, logical_bytes: int) -> None:
    remaining = logical_bytes
    target.mkdir(mode=0o700)
    for folder, directories, entries, parent in os.fwalk(source, onerror=raise_walk_error):
        destination = target / Path(folder).relative_to(source)
        for name in directories:
            if not stat.S_ISDIR(os.stat(name, dir_fd=parent, follow_symlinks=False).st_mode):
                raise ValueError("study inputs must contain only regular files and directories")
            (destination / name).mkdir(mode=0o700)
        for name in entries:
            with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                                   dir_fd=parent), "rb") as incoming:
                info = os.fstat(incoming.fileno())
                if not stat.S_ISREG(info.st_mode):
                    raise ValueError("study inputs must contain only regular files and directories")
                if info.st_size > remaining:
                    raise ValueError("study inputs exceed the approved logical bytes")
                path = destination / name
                output = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
                with os.fdopen(output, "wb") as outgoing:
                    while chunk := incoming.read(min(1024 * 1024, remaining + 1)):
                        if len(chunk) > remaining:
                            raise ValueError("study inputs exceed the approved logical bytes")
                        outgoing.write(chunk)
                        remaining -= len(chunk)


def verify_hold(path: Path, expected: dict, max_bytes: int) -> dict:
    receipt = input_receipt(path)
    if canonical(receipt) != canonical(expected):
        raise ValueError("held inputs differ from the approved receipt")
    allocated = (path.lstat().st_blocks + sum(entry.lstat().st_blocks for entry in path.rglob("*"))) * 512
    if allocated > max_bytes:
        raise ValueError("held inputs exceed the allocated byte allowance")
    return {"logical_bytes": receipt["logical_bytes"], "allocated_bytes": allocated}


def stage(source: Path, store: Path, expected: dict, *, max_bytes: int, free_floor: int) -> dict:
    """Use a caller-approved receipt and allowance, in an exclusively managed store."""
    logical_bytes = expected.get("logical_bytes") if isinstance(expected, dict) else None
    if (type(logical_bytes) is not int or type(max_bytes) is not int or type(free_floor) is not int
            or not 0 < logical_bytes <= max_bytes or free_floor < 0):
        raise ValueError("the approved logical bytes must fit the supplied storage allowance")
    store = external(store)
    held, pending = store / "inputs", store / ".incoming"
    descriptor = os.open(store, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(descriptor)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError("the study copy store must be private to its owner")
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        if held.exists() or held.is_symlink():
            result = verify_hold(held, expected, max_bytes)
            return {"path": str(held), "reused": True, **result}
        source = external(source)
        if (not source.is_dir() or source == store or source in store.parents
                or store in source.parents):
            raise ValueError("the source and private store must be separate directories")
        if pending.exists():
            # Only this helper writes .incoming in the dedicated store, under this lock.
            shutil.rmtree(pending)
        if shutil.disk_usage(store).free < free_floor + max_bytes:
            raise ValueError("insufficient space above the free-space floor")
        try:
            copy_inputs(source, pending, logical_bytes)
            result = verify_hold(pending, expected, max_bytes)
            if shutil.disk_usage(store).free < free_floor:
                raise ValueError("free space fell below the floor while staging")
            pending.rename(held)
        finally:
            if pending.exists():
                shutil.rmtree(pending)
        return {"path": str(held), "reused": False, **result}
    finally:
        os.close(descriptor)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("store", type=Path, help="existing dedicated directory private to its owner")
    parser.add_argument("receipt", type=Path, help="trusted receipt of the approved source")
    parser.add_argument("--max-bytes", type=int, required=True)
    parser.add_argument("--free-floor", type=int, required=True)
    args = parser.parse_args()
    try:
        result = stage(args.source, args.store, json.loads(args.receipt.read_bytes()),
                       max_bytes=args.max_bytes, free_floor=args.free_floor)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"study copy hold: {error}\n")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
