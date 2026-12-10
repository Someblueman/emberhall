#!/usr/bin/env python3
"""Compare source review before and after moving a retained repository to cold scratch."""
from __future__ import annotations

import argparse
import filecmp
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.home_work import RETAINED_SOURCE, validate_contribution_identity, verify_retained_source
from house.integrate import changed_paths, inspection_diff_command
from house.mailbox_archive import file_fingerprint
from scripts import bounded_journal_study as study


def read_review(source: Path, base_repo: Path, report: dict, output: Path) -> dict:
    start = time.perf_counter()
    verify_retained_source(source, base_repo, report["base"], report["commit"])
    paths = changed_paths(source, report["base"], report["commit"])
    with output.open("xb") as diff:
        subprocess.run(inspection_diff_command(report), cwd=source, stdout=diff,
                       stderr=subprocess.PIPE, check=True, timeout=30)
    return {"paths": paths, "seconds": round(time.perf_counter() - start, 6)}


def compare(run: Path, base_repo: Path, expected_base: str, scratch: Path) -> dict:
    if not re.fullmatch(r"[0-9a-f]{32}", run.name):
        raise ValueError("supply one run directory from an approved closed-run export")
    report = json.loads((run / "contribution.json").read_bytes())
    receipt = json.loads((run / "integration.json").read_bytes())
    validate_contribution_identity(report, expected_base)
    head = report["commit"]
    if (report.get("retained_source") != RETAINED_SOURCE or receipt.get("status") != "integrated"
            or receipt.get("run") != run.name or receipt.get("contribution") != head
            or type(receipt.get("test_exit")) is not int or receipt["test_exit"] != 0):
        raise ValueError("run needs a matching successful integration receipt and retained source")

    source_name = f"source-{head}.git"
    original = run / source_name
    if original.is_symlink() or not original.is_dir():
        raise ValueError("retained source copy is unavailable")
    dependency = base_repo / "objects"
    if (not dependency.is_dir() or dependency.resolve() != dependency
            or any(os.path.lexists(dependency / "info" / name)
                   for name in ("alternates", "http-alternates"))
            or any((dependency / "pack").glob("*.promisor"))):
        raise ValueError("approved base needs a standalone Git object store")
    subprocess.run(["git", "-C", str(base_repo), "cat-file", "-e", expected_base + "^{commit}"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True, timeout=30)

    original_fingerprint = study.fingerprint(original)
    hot = scratch / "hot" / run.name / source_name
    cold = scratch / "cold" / run.name / source_name
    hot.parent.mkdir(parents=True)
    cold.parent.mkdir(parents=True)
    study.Scratch(scratch).reserve(original_fingerprint[0])
    study.copy_tree(original, hot)
    alternate = hot / "objects/info/alternates"
    prior = alternate.read_text().splitlines()
    if (len(prior) != 1 or not Path(prior[0]).is_absolute()
            or (hot / "objects/info/http-alternates").exists()
            or any((hot / "objects/pack").glob("*.promisor"))):
        raise ValueError("retained source needs one local base object dependency")
    alternate.write_text(str(dependency) + "\n")
    staged_fingerprint = study.fingerprint(hot)
    hot_diff, cold_diff = scratch / "hot.diff", scratch / "cold.diff"
    hot_review = read_review(hot, base_repo, report, hot_diff)
    hot.rename(cold)
    cold_review = read_review(cold, base_repo, report, cold_diff)
    if (hot.exists() or study.fingerprint(cold) != staged_fingerprint
            or study.fingerprint(original) != original_fingerprint
            or hot_review["paths"] != cold_review["paths"]
            or not filecmp.cmp(hot_diff, cold_diff, shallow=False)):
        raise ValueError("cold source read differs from the hot source read")

    diff_bytes, diff_sha256 = file_fingerprint(cold_diff)
    return {
        "base": expected_base, "head": head, "changed_paths": cold_review["paths"],
        "diff_bytes": diff_bytes, "diff_sha256": diff_sha256,
        "hot_read_seconds": hot_review["seconds"], "cold_read_seconds": cold_review["seconds"],
        "hot_source_bytes_before": staged_fingerprint[0], "hot_source_bytes_after": 0,
        "cold_source_bytes_after": staged_fingerprint[0],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_copy", type=Path, help="one approved closed-run directory")
    parser.add_argument("base_repository", type=Path, help="approved standalone bare source repository")
    parser.add_argument("--expect-base", required=True, help="original contribution base from the run record")
    args = parser.parse_args()
    os.environ.update(GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1")
    try:
        run = study.external(args.run_copy)
        base = study.external(args.base_repository)
        parent = study.external(Path(tempfile.gettempdir()).resolve())
        with tempfile.TemporaryDirectory(prefix="cold-source-reader-", dir=parent) as directory:
            result = compare(run, base, args.expect_base, Path(directory))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"cold source reader: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
