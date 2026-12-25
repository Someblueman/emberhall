#!/usr/bin/env python3
"""Disposable real-Git 500-tick staged trial for house-choice-20261226-coordinator-tick-cost.

Measures the exact incremental improvement over the pre-change baseline
(which already had PROBE_CACHE for committed diff probes, but ran uncached
verify_retained_source, source_head, and _main_head Git subprocesses on
every coordinator tick).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from house import home_work, integrate, source_delivery, watch_recovery
from house.record import Record
from house.review_probe_cache import PROBE_CACHE, SOURCE_CACHE


def _git(*args: str, cwd: Path) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True, timeout=30,
    ).stdout.strip()


def _setup_fixture(tmp: Path):
    root = tmp / "repo"
    root.mkdir()
    _git("init", "-q", "-b", "main", cwd=root)
    _git("config", "user.name", "Trial Resident", cwd=root)
    _git("config", "user.email", "trial@example.test", cwd=root)
    _git("config", "commit.gpgsign", "false", cwd=root)
    (root / "base.txt").write_text("base\n")
    _git("add", "base.txt", cwd=root)
    _git("commit", "-q", "-m", "base", cwd=root)
    base = _git("rev-parse", "HEAD", cwd=root)

    record = Record(root)
    record.found("Trial House", "Initial rules")
    runs_state: dict[str, dict] = {}
    targets: dict[str, tuple[Path, str]] = {}

    for idx in (1, 2):
        run_id = f"run-retained-{idx}"
        room = tmp / f"room-{idx}"
        _git("clone", "-q", "--shared", str(root), str(room), cwd=tmp)
        _git("config", "user.name", "Trial Resident", cwd=room)
        _git("config", "user.email", "trial@example.test", cwd=room)
        _git("config", "commit.gpgsign", "false", cwd=room)
        _git("checkout", "-q", base, cwd=room)
        (room / f"change-{idx}.txt").write_text(f"change {idx}\n")
        _git("add", f"change-{idx}.txt", cwd=room)
        _git("commit", "-q", "-m", f"change {idx}", cwd=room)
        head = _git("rev-parse", "HEAD", cwd=room)
        folder = record.common / "house-home" / run_id
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / "contribution.json"
        home_work.retain_source(room, base, head, dest)
        dest.write_text(json.dumps({
            "base": base,
            "commit": head,
            "retained_source": home_work.RETAINED_SOURCE,
        }))
        shutil.rmtree(room)
        runs_state[run_id] = {"status": "completed", "source_head": base}
        targets[run_id] = (folder / f"source-{head}.git", head)

    state = {"life": {"runs": runs_state}, "maintenance": {}, "residents": {}}
    return root, record, state, base, targets


def _count_git_calls(fn):
    real_run = subprocess.run
    count = 0

    def wrapped(*args, **kwargs):
        nonlocal count
        cmd = args[0] if args else kwargs.get("args")
        if isinstance(cmd, (list, tuple)) and cmd and Path(str(cmd[0])).name == "git":
            count += 1
        return real_run(*args, **kwargs)

    with patch("subprocess.run", side_effect=wrapped):
        result = fn()
    return result, count


def _run_before(record: Record, state: dict, ticks: int) -> dict:
    """Measure pre-change baseline (PROBE_CACHE warm, retained source + refs uncached)."""
    for run_id in ("run-retained-1", "run-retained-2"):
        folder = record.common / "house-home" / run_id
        rep = json.loads((folder / "contribution.json").read_text())
        PROBE_CACHE.fail((rep["base"], rep["commit"]))

    def work():
        sr_sec = 0.0
        ren_sec = 0.0
        for _ in range(ticks):
            t0 = time.perf_counter()
            for run_id in ("run-retained-1", "run-retained-2"):
                ws, report = integrate.contribution_source(record, run_id, state, fresh=True)
                integrate.probe_inspection_diff(ws, report, fresh=False)
            source_delivery.git(record.root, "rev-parse", "--verify", "refs/heads/main")
            sr_sec += time.perf_counter() - t0

            t1 = time.perf_counter()
            record.git("rev-parse", "--verify", "HEAD").decode().strip()
            ren_sec += time.perf_counter() - t1
        return sr_sec, ren_sec

    (sr_sec, ren_sec), git_calls = _count_git_calls(work)
    return {
        "ticks": ticks,
        "source_review_non_discovery_seconds": round(sr_sec, 6),
        "renovation_seconds": round(ren_sec, 6),
        "total_seconds": round(sr_sec + ren_sec, 6),
        "git_subprocesses": git_calls,
    }


def _run_after(record: Record, state: dict, targets: dict, base: str, ticks: int) -> dict:
    """Measure post-change code across 500 ticks (cold tick 1 + 499 unchanged ticks)."""
    for run_id, (target, head) in targets.items():
        SOURCE_CACHE.fail((str(target), f"{base}..{head}"))
        PROBE_CACHE.fail((base, head))

    # Populate once-per-PATH system config path discovery on cold tick 1.
    cold_sr = 0.0
    cold_ren = 0.0
    warm_sr = 0.0
    warm_ren = 0.0

    def cold_tick():
        nonlocal cold_sr, cold_ren
        t0 = time.perf_counter()
        for run_id in ("run-retained-1", "run-retained-2"):
            assert source_delivery.review_evidence_wait(record, state, run_id, fresh=False) is None
        assert source_delivery._main_head(record) == base
        cold_sr = time.perf_counter() - t0
        t1 = time.perf_counter()
        assert watch_recovery.source_head(record) == base
        cold_ren = time.perf_counter() - t1

    def warm_ticks():
        nonlocal warm_sr, warm_ren
        for _ in range(ticks - 1):
            t0 = time.perf_counter()
            for run_id in ("run-retained-1", "run-retained-2"):
                assert source_delivery.review_evidence_wait(record, state, run_id, fresh=False) is None
            assert source_delivery._main_head(record) == base
            warm_sr += time.perf_counter() - t0
            t1 = time.perf_counter()
            assert watch_recovery.source_head(record) == base
            warm_ren += time.perf_counter() - t1

    _, cold_git = _count_git_calls(cold_tick)
    _, warm_git = _count_git_calls(warm_ticks)
    sr_sec = cold_sr + warm_sr
    ren_sec = cold_ren + warm_ren
    return {
        "ticks": ticks,
        "source_review_non_discovery_seconds": round(sr_sec, 6),
        "renovation_seconds": round(ren_sec, 6),
        "total_seconds": round(sr_sec + ren_sec, 6),
        "git_subprocesses": cold_git + warm_git,
        "cold_tick_git_subprocesses": cold_git,
        "unchanged_ticks_git_subprocesses": warm_git,
    }


def _verify_mutations(root: Path, record: Record, state: dict, base: str, targets: dict) -> dict:
    # 1. Fresh admission call must run Git live.
    _, admission_git = _count_git_calls(
        lambda: source_delivery.review_evidence_wait(record, state, "run-retained-1", fresh=True)
    )
    assert admission_git >= 4, f"expected fresh admission Git probes, got {admission_git}"

    # 2. Advancing main is immediately visible to source_head and _main_head.
    (root / "base.txt").write_text("base-v2\n")
    _git("add", "base.txt", cwd=root)
    _git("commit", "-q", "-m", "advance", cwd=root)
    new_head = _git("rev-parse", "HEAD", cwd=root)
    assert watch_recovery.source_head(record) == new_head
    assert source_delivery._main_head(record) == new_head

    # 3. Malformed shallow metadata forces both warm and fresh rejection.
    target1, head1 = targets["run-retained-1"]
    (target1 / "shallow").write_text("invalid-shallow-line\n")
    for fresh in (False, True):
        try:
            home_work.verify_retained_source(target1, record.common, base, head1, fresh=fresh)
            raise AssertionError(f"expected shallow rejection for fresh={fresh}")
        except subprocess.CalledProcessError as err:
            assert err.returncode == 128
    (target1 / "shallow").unlink()

    # 4. Symlinked objects directory forces both warm and fresh rejection.
    objects = target1 / "objects"
    moved = target1 / "moved-objects"
    objects.rename(moved)
    objects.symlink_to(moved, target_is_directory=True)
    for fresh in (False, True):
        try:
            home_work.verify_retained_source(target1, record.common, base, head1, fresh=fresh)
            raise AssertionError(f"expected symlink rejection for fresh={fresh}")
        except ValueError as err:
            assert "retained source object dependency changed" in str(err)

    return {
        "fresh_admission_git_subprocesses": admission_git,
        "head_advance_observed": True,
        "shallow_metadata_rejected_warm_and_fresh": True,
        "symlinked_objects_rejected_warm_and_fresh": True,
    }


def main() -> int:
    ticks = 500
    with tempfile.TemporaryDirectory(prefix="review-probe-trial-") as raw:
        root, record, state, base, targets = _setup_fixture(Path(raw))
        before = _run_before(record, state, ticks)
        after = _run_after(record, state, targets, base, ticks)
        mutations = _verify_mutations(root, record, state, base, targets)

    sr_drop = (1.0 - after["source_review_non_discovery_seconds"] / before["source_review_non_discovery_seconds"]) * 100.0
    ren_drop = (1.0 - after["renovation_seconds"] / before["renovation_seconds"]) * 100.0
    git_drop = (1.0 - after["git_subprocesses"] / before["git_subprocesses"]) * 100.0
    unchanged_before = before["git_subprocesses"] * (ticks - 1) / ticks
    unchanged_git_drop = (1.0 - after["unchanged_ticks_git_subprocesses"] / unchanged_before) * 100.0

    passed = sr_drop >= 80.0 and ren_drop >= 80.0 and unchanged_git_drop >= 95.0 and git_drop >= 95.0
    report = {
        "ticks": ticks,
        "waiting_retained_reviews": 2,
        "before": before,
        "after": after,
        "reductions_percent": {
            "source_review_non_discovery_wall": round(sr_drop, 2),
            "renovation_wall": round(ren_drop, 2),
            "total_git_subprocesses": round(git_drop, 2),
            "unchanged_ticks_git_subprocesses": round(unchanged_git_drop, 2),
        },
        "mutations": mutations,
        "thresholds": {
            "source_review_non_discovery_wall_min_pct": 80.0,
            "renovation_wall_min_pct": 80.0,
            "git_subprocesses_min_pct": 95.0,
        },
        "passed": passed,
    }
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
