#!/usr/bin/env python3
"""Restore a selected checkpoint from a complete latest bundle into a fresh room."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.record import Record


def init_record(root: Path) -> Record:
    root.mkdir()
    subprocess.run(["git", "init", "--quiet", "--object-format=sha1", str(root)], check=True)
    return Record(root)


def restore_point(bundle: Path, anchor: str, head: str, destination: Path) -> dict:
    """Import the latest bundle, verifying and publishing exactly the selected head."""
    if any(re.fullmatch(r"[0-9a-f]{40}", oid) is None for oid in (anchor, head)):
        raise ValueError("anchor and head must be full lowercase Git SHA-1 object IDs")
    return init_record(destination).restore(str(bundle), anchor, selected_head=head)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path, help="complete newest bundle")
    parser.add_argument("destination", type=Path, help="fresh repository path")
    parser.add_argument("--anchor", required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(restore_point(args.bundle, args.anchor, args.head, args.destination),
                         indent=2))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
