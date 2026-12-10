#!/usr/bin/env python3
"""Measure cold storage and byte-exact recovery of integrated source copies."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.home_work import RETAINED_SOURCE
from scripts import bounded_journal_study as study


def integrated_source(run: Path) -> Path | None:
    receipt_path = run / "integration.json"
    contribution_path = run / "contribution.json"
    if not receipt_path.is_file() or not contribution_path.is_file():
        return None
    receipt = json.loads(receipt_path.read_bytes())
    head = receipt.get("contribution")
    if (receipt.get("status") != "integrated" or receipt.get("run") != run.name
            or type(receipt.get("test_exit")) is not int or receipt["test_exit"] != 0
            or not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}", head)):
        return None
    contribution = json.loads(contribution_path.read_bytes())
    if contribution.get("commit") != head or contribution.get("retained_source") != RETAINED_SOURCE:
        return None
    source = run / f"source-{head}.git"
    return source if source.is_dir() else None


def round_trip(source: Path, scratch: Path) -> tuple[int, int, float]:
    relative = Path(source.parent.name, source.name)
    cold, restored = scratch / "cold" / relative, scratch / "restored" / relative
    original = study.fingerprint(source)
    cold.parent.mkdir(parents=True, exist_ok=True)
    restored.parent.mkdir(parents=True, exist_ok=True)
    study.copy_tree(source, cold)
    if study.fingerprint(cold) != original:
        raise ValueError("cold copy differs from the approved source")

    start = time.perf_counter()
    study.copy_tree(cold, restored)
    if study.fingerprint(restored) != original:
        raise ValueError("restored copy differs from the approved source")
    packs = restored / "objects" / "pack"
    indexes = {path.stem for path in packs.glob("*.idx")}
    if indexes != {path.stem for path in packs.glob("*.pack")}:
        raise ValueError("restored repository has an unmatched pack or index")
    study.verify_packs(restored / "objects")
    elapsed = time.perf_counter() - start
    shutil.rmtree(restored)
    return original[0], len(indexes), elapsed


def trial(runs: Path, report: dict, scratch: Path) -> dict:
    manifest = study.read_manifest(runs)
    closed = report["closed_runs"]
    journal = report["journal"]["source"]
    if report["checks"]["replay"] != "pass" or manifest.get("journal_head") != journal["head"]:
        raise ValueError("the report must have passed replay at the manifest's journal head")
    expected = (closed["source"]["bytes"], closed["source"]["sha256"])
    if study.fingerprint(runs) != expected:
        raise ValueError("closed-run copy differs from the study report")

    sources = [source for run in sorted(manifest["runs"])
               if (source := integrated_source(runs / run)) is not None]
    other_hot = closed["hot_bytes_by_kind"]["candidate"].get("other", 0)
    study.Scratch(scratch).reserve(2 * other_hot)
    moved = packs = 0
    restore_seconds = 0.0
    for source in sources:
        size, verified, elapsed = round_trip(source, scratch)
        moved += size
        packs += verified
        restore_seconds += elapsed

    if moved > other_hot:
        raise ValueError("selected repositories exceed the study's other hot bytes")
    if study.fingerprint(runs) != expected:
        raise ValueError("the approved run copy changed during the trial")
    cap = report["limits"]["hot_bytes"]
    hot = report["candidate"]["included_bytes"]["hot"]
    return {
        "input_tree_sha256": expected[1],
        "study_events": journal["events"],
        "study_checks": report["checks"],
        "study_missing_mailboxes": closed["checks"]["missing_mailboxes"],
        "repositories_restored": len(sources),
        "packs_verified": packs,
        "restore_and_verify_seconds": round(restore_seconds, 3),
        "candidate_hot_bytes_before": hot,
        "bytes_moved_to_cold": moved,
        "projected_candidate_hot_bytes": hot - moved,
        "hot_cap_bytes": cap,
        "projected_bytes_under_cap": cap - (hot - moved),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, help="approved standalone closed-run copy")
    parser.add_argument("study_report", type=Path, help="matching bounded journal study JSON")
    args = parser.parse_args()
    try:
        runs = study.external(args.runs)
        report = json.loads(study.external(args.study_report).read_bytes())
        parent = study.external(Path(tempfile.gettempdir()).resolve())
        with tempfile.TemporaryDirectory(prefix="cold-retained-source-", dir=parent) as directory:
            result = trial(runs, report, Path(directory))
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"cold source trial: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
