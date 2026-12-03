#!/usr/bin/env python3
"""Compare complete recovery copies with a complete latest copy and fallback."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.record import ANCHOR, REF, Record


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class SelectedPoint(Record):
    """Read a historical point in a disposable restore without moving any ref."""

    def __init__(self, root: Path, head: str) -> None:
        super().__init__(root)
        self.head = head

    def ref(self, name: str) -> str | None:
        return self.head if name == REF else super().ref(name)


def verify_prefixes(latest: Record, points: list[dict]) -> None:
    lineage = set(latest.git("rev-list", "--first-parent", REF).decode().splitlines())
    if any(point["head"] not in lineage for point in points):
        raise ValueError("checkpoint heads do not share the latest first-parent history")


def compare(bundles: list[Path], anchor: str, scratch: Path) -> dict:
    """Restore every complete copy and verify all points using the newest copy."""
    if len(bundles) < 3:
        raise ValueError("provide at least three bundles to compare with a two-copy fallback")
    if len(anchor) != 40 or any(char not in "0123456789abcdef" for char in anchor):
        raise ValueError("expected a trusted 40-character foundation object ID")

    points = []
    restores = {}
    for index, source in enumerate(bundles):
        copied = scratch / f"checkpoint-{index}.bundle"
        source_hash = digest(source)
        shutil.copyfile(source, copied)
        if digest(copied) != source_hash:
            raise ValueError(f"checkpoint changed while copying: {source}")
        start = time.perf_counter()
        root = scratch / f"restore-{index}"
        subprocess.run(["git", "init", "--quiet", "--object-format=sha1", str(root)],
                       check=True)
        record = Record(root)
        receipt = record.restore(str(copied), anchor)
        _, events, head = record.read()
        if (receipt != {"head": head, "events": len(events), "anchor": anchor}
                or record.ref(ANCHOR) != anchor):
            raise ValueError("complete restore differs from its receipt")
        if head in restores:
            raise ValueError(f"duplicate checkpoint head: {head}")
        restores[head] = record
        points.append({
            "source": str(source), "sha256": source_hash, "bytes": copied.stat().st_size,
            "head": head, "events": len(events), "complete_seconds": time.perf_counter() - start,
        })

    points.sort(key=lambda point: point["events"])
    fallback, newest = points[0], points[-1]
    latest = restores[newest["head"]]
    verify_prefixes(latest, points)
    for point in points:
        expected = restores[point["head"]].read()
        start = time.perf_counter()
        selected = SelectedPoint(latest.root, point["head"])
        if selected.ref(ANCHOR) != anchor or selected.read() != expected:
            raise ValueError(f"selected history differs from its complete restore: {point['head']}")
        point["shared_replay_seconds"] = time.perf_counter() - start
        if digest(Path(point["source"])) != point["sha256"]:
            raise ValueError(f"source checkpoint changed during comparison: {point['source']}")

    # The comparison retains the measured point identifiers and original bundle
    # hashes as a manifest. Runtime samples and local input paths stay out of it.
    manifest = {
        "anchor": anchor,
        "fallback": fallback["head"],
        "latest": newest["head"],
        "points": [{key: point[key] for key in ("head", "events", "sha256")} for point in points],
    }
    manifest_bytes = len(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode())
    return {
        "manifest": manifest,
        "points": points,
        "complete_bundle_bytes": sum(point["bytes"] for point in points),
        "latest_and_fallback_bytes": newest["bytes"] + fallback["bytes"] + manifest_bytes,
        "manifest_bytes": manifest_bytes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--anchor", required=True, help="trusted foundation object ID")
    parser.add_argument("bundles", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="recovery-points-") as directory:
            report = compare(args.bundles, args.anchor, Path(directory))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
