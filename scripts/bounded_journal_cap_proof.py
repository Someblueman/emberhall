#!/usr/bin/env python3
"""Measure the retained hot bytes after moving integrated repositories to cold scratch."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.governance import canonical
from house.home_work import RETAINED_SOURCE
from scripts import bounded_journal_mailbox_gaps as gaps
from scripts import bounded_journal_study as study
from scripts import study_copy_input_receipt as input_copy


def integrated_source(run: Path) -> Path | None:
    receipt = run / "integration.json"
    contribution = run / "contribution.json"
    if not receipt.is_file() or not contribution.is_file():
        return None
    approval = json.loads(receipt.read_bytes())
    head = approval.get("contribution")
    if (approval.get("status") != "integrated" or approval.get("run") != run.name
            or type(approval.get("test_exit")) is not int or approval["test_exit"] != 0
            or not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}", head)):
        return None
    report = json.loads(contribution.read_bytes())
    if report.get("commit") != head or report.get("retained_source") != RETAINED_SOURCE:
        return None
    source = run / f"source-{head}.git"
    if not gaps.directory_present(source, "integrated source"):
        raise ValueError(f"missing retained repository for integrated run {run.name}")
    if (source / "HEAD").read_text().strip() != head:
        raise ValueError(f"retained repository has an unexpected head for run {run.name}")
    return source


def retire(source: Path, cold: Path, scratch: study.Scratch) -> tuple[int, int]:
    original = input_copy.runs_fingerprint(source)
    scratch.reserve(original[0])
    cold.parent.mkdir(parents=True)
    source.rename(cold)
    with tempfile.TemporaryDirectory(dir=scratch.root) as directory:
        restored = Path(directory) / "source.git"
        study.copy_tree(cold, restored)
        if input_copy.runs_fingerprint(restored) != original:
            raise ValueError("restored repository differs from the hot copy")
        objects = restored / "objects"
        packs = {path.stem for path in (objects / "pack").glob("*.pack")}
        indexes = {path.stem for path in (objects / "pack").glob("*.idx")}
        if not packs or packs != indexes:
            raise ValueError("restored repository requires matching Git packs and indexes")
        study.verify_packs(objects)
    return original[0], len(packs)


def candidate_bytes(candidate: Path, run_ids: dict) -> dict[str, int]:
    runs = candidate / "runs"
    hot = study.narrow.store_bytes(candidate / "journal.git") + (runs / "manifest.json").stat().st_size
    cold = sum(study.narrow.store_bytes(path) for path in
               (candidate / "sealed", candidate / "cold-source", runs / "copies"))
    for run in run_ids:
        size, _ = study.run_storage(runs / run)
        hot += size["hot"]
        cold += size["cold"]
    if hot + cold != study.narrow.store_bytes(candidate):
        raise ValueError("candidate storage includes unaccounted files")
    return {"hot": hot, "cold": cold, "total": hot + cold}


def prove(source: Path, expected: dict, since: str, scratch: study.Scratch) -> dict:
    source = study.external(source)
    receipt = input_copy.input_receipt(source)
    if canonical(receipt) != canonical(expected) or receipt["scope"] != "complete":
        raise ValueError("the cap proof requires the expected complete study copy")
    runs = source / "runs"
    run_ids = study.read_manifest(runs)["runs"]
    report = study.run_study(scratch.root, bundle=source / "journal.bundle",
                             anchor=receipt["foundation"], head=receipt["journal_head"],
                             runs=runs, observed_at=None, since=study.utc(since))
    if report["checks"]["replay"] != "pass":
        raise study.ReplayFailure("matched journal replay did not pass")
    journal = report["journal"]
    if journal["source"]["bundle_sha256"] != receipt["journal_bundle"]["sha256"]:
        raise ValueError("replayed bundle differs from the expected receipt")

    candidate = scratch.root / "candidate"
    candidate_runs = candidate / "runs"
    _, gaps_before = gaps.inventory(candidate_runs)
    missing = len(gaps_before["missing_mailboxes"])
    if gaps_before["missing_run_directories"] or missing != report["closed_runs"]["checks"]["missing_mailboxes"]:
        raise ValueError("candidate mailbox inventory differs from the matched study")
    before = candidate_bytes(candidate, run_ids)
    if before != report["candidate"]["included_bytes"]:
        raise ValueError("candidate bytes differ from the matched study")
    selected = [repo for run in run_ids if (repo := integrated_source(candidate_runs / run)) is not None]
    if not selected:
        raise ValueError("the study copy contains no integrated source repositories to move")

    moved = packs = 0
    started = time.perf_counter()
    for repo in selected:
        cold = candidate / "cold-source" / repo.relative_to(candidate_runs)
        size, verified_packs = retire(repo, cold, scratch)
        moved += size
        packs += verified_packs
    move_seconds = round(time.perf_counter() - started, 3)
    after = candidate_bytes(candidate, run_ids)
    _, gaps_after = gaps.inventory(candidate_runs)
    if (before["hot"] - after["hot"] != moved or after["cold"] - before["cold"] != moved
            or before["total"] != after["total"]):
        raise ValueError("candidate byte accounting does not reconcile after the move")
    if gaps_before != gaps_after:
        raise ValueError("the move changed the mailbox coverage gaps")
    if canonical(input_copy.input_receipt(source)) != canonical(receipt):
        raise ValueError("the approved input changed during the cap proof")

    return {"checks": {"replay": "pass", "coverage": report["checks"]["coverage"],
                       "hot_cap": "pass" if after["hot"] <= study.HOT_CAP else "fail"},
            "hot_cap_bytes": study.HOT_CAP, "candidate_before": before, "candidate_after": after,
            "bytes_moved_to_cold": moved, "headroom_bytes": study.HOT_CAP - after["hot"],
            "repositories_restored": len(selected), "packs_verified": packs, "move_and_verify_s": move_seconds,
            "missing_mailboxes_before": missing, "missing_mailboxes_after": len(gaps_after["missing_mailboxes"]),
            "journal": journal["source"], "replay_timings": journal["timings"],
            "run_tree_sha256": receipt["runs"]["tree_sha256"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="standalone approved study copy")
    parser.add_argument("--expect", required=True, type=Path, help="trusted input receipt saved at handoff")
    parser.add_argument("--since", required=True, help="earlier UTC date from the approved observation window")
    args = parser.parse_args()
    try:
        expected = json.loads(study.external(args.expect).read_bytes())
        parent = study.external(Path(tempfile.gettempdir()))
        with tempfile.TemporaryDirectory(prefix="bounded-journal-cap-", dir=parent) as directory:
            report = prove(args.source, expected, args.since, study.Scratch(Path(directory)))
    except (OSError, ValueError, OverflowError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        checks = {"replay": "fail" if isinstance(error, study.ReplayFailure) else "unverified",
                  "coverage": "unverified", "hot_cap": "unverified"}
        # Git errors may name individual retained paths or include stored data.
        message = "Git verification failed" if isinstance(error, subprocess.CalledProcessError) else str(error)
        study.print_report({"checks": checks, "error": message})
        return 1
    study.print_report(report)
    return int(report["checks"]["hot_cap"] != "pass")


if __name__ == "__main__":
    raise SystemExit(main())
