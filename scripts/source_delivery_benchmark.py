"""Measure incremental accepted-source tracking on a disposable real-Git copy.

Usage: python3 scripts/source_delivery_benchmark.py [--commits N] [--polls N] [--runs N]

Builds a temporary Git repository with N commits on main and N run receipts,
then times accepted_target() across N unchanged polls before (full scan every
poll) and after (persistent delivery index). Prints wall-time percentiles,
Git output lines, full-scan counts and the before/after reduction.

Everything runs in a disposable temp directory; nothing is published.
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from house import source_delivery as delivery


def sh(root: Path, *args: str, inp: str | None = None) -> str:
    proc = subprocess.run(["git", "-C", str(root), *args], input=inp,
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr[:300]}")
    return proc.stdout.strip()


def build_history(root: Path, commits: int) -> str:
    sh(root, "init", "-q", "-b", "main", ".")
    sh(root, "config", "user.name", "Bench")
    sh(root, "config", "user.email", "bench@local")
    sh(root, "config", "commit.gpgsign", "false")
    if commits <= 0:
        raise ValueError("commits must be positive")
    plan = ["blob", "mark :99999999", "data 6", "bench\n",
            "commit refs/heads/main", "mark :1",
            "author Bench <bench@local> 1700000000 +0000",
            "committer Bench <bench@local> 1700000000 +0000",
            "data <<EOF", "commit 0", "EOF",
            "M 100644 :99999999 doc.txt", ""]
    for i in range(1, commits):
        plan += ["commit refs/heads/main", f"mark :{i + 1}",
                 "author Bench <bench@local> 1700000000 +0000",
                 "committer Bench <bench@local> 1700000000 +0000",
                 "data <<EOF", f"commit {i}", "EOF",
                 "M 100644 :99999999 doc.txt", ""]
    payload = "\n".join(plan)
    proc = subprocess.run(["git", "-C", str(root), "fast-import", "--quiet"],
                          input=payload, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"fast-import failed: {proc.stderr[:500]}")
    return sh(root, "rev-parse", "HEAD")


class StubRecord:
    def __init__(self, root: Path):
        self.root = root


def build_state(private: Path, runs: int, head: str) -> dict:
    state_runs = {}
    for i in range(runs):
        run = f"run-{i:04d}"
        folder = private / run
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "contribution.json").write_text(json.dumps({"commit": head}))
        if i == runs - 1:
            # Only the newest run is integrated; others are historical rejections.
            (folder / "integration.json").write_text(json.dumps(
                {"run": run, "actor": "alice", "status": "integrated",
                 "contribution": head, "candidate_head": head, "test_exit": 0}))
        else:
            (folder / "integration.json").write_text(json.dumps(
                {"run": run, "actor": "alice", "status": "rejected",
                 "contribution": head, "candidate_head": head, "test_exit": 1}))
        state_runs[run] = {"status": "completed", "resident": "writer",
                           "ended_sequence": i}
    return {"life": {"runs": state_runs}, "residents": {"alice": {}, "writer": {}},
            "receipts": {}}


def pct(values, q):
    if not values:
        return 0.0
    data = sorted(values)
    pos = (len(data) - 1) * (q / 100.0)
    lo = int(pos)
    hi = min(lo + 1, len(data) - 1)
    frac = pos - lo
    return data[lo] * (1 - frac) + data[hi] * frac


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commits", type=int, default=20000)
    parser.add_argument("--polls", type=int, default=42)
    parser.add_argument("--runs", type=int, default=300)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="source-delivery-bench-") as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()
        head = build_history(repo, args.commits)
        private = Path(tmp) / "private"
        private.mkdir()
        state = build_state(private, args.runs, head)
        record = StubRecord(repo)

        git_lines = {"n": 0, "full": 0}

        def counting_git(root, *argv):
            # Call the real implementation via subprocess directly.
            proc = subprocess.run(["git", "-C", str(root), *argv],
                                  capture_output=True, text=True, check=True, timeout=60)
            text = proc.stdout
            git_lines["n"] += len(text.splitlines())
            if argv and argv[0] == "rev-list":
                git_lines["full"] += 1
            return text.strip()

        # Before: full scan on every poll (index removed each time).
        full = delivery._accepted_target_full
        before_times, after_times = [], []
        before_lines0, before_full0 = 0, 0
        git_lines["n"] = 0
        git_lines["full"] = 0

        def timed(fn):
            start = time.perf_counter()
            result = fn()
            return result, (time.perf_counter() - start) * 1000.0

        original_git = delivery.git
        delivery.git = counting_git
        try:
            before_results = []
            for _ in range(args.polls):
                (private / delivery.DELIVERY_INDEX_NAME).unlink(missing_ok=True)
                result, ms = timed(lambda: delivery.accepted_target(record, private, state))
                before_results.append((result, ms))
            before_ms = [ms for _, ms in before_results]
            before_lines = git_lines["n"]
            before_full = git_lines["full"]
            git_lines["n"] = 0
            git_lines["full"] = 0
            (private / delivery.DELIVERY_INDEX_NAME).unlink(missing_ok=True)
            after_results = []
            for _ in range(args.polls):
                result, ms = timed(lambda: delivery.accepted_target(record, private, state))
                after_results.append((result, ms))
            after_ms = [ms for _, ms in after_results]
            after_lines = git_lines["n"]
            after_full = git_lines["full"]
        finally:
            delivery.git = original_git

        b_target = before_results[0][0]
        a_target = after_results[0][0]
        assert b_target == a_target == head, "before/after selection diverged"
        assert all(r == b_target for r, _ in before_results + after_results)

        def summary(times, lines, fullscans):
            return {"p50_ms": round(pct(times, 50), 2), "p95_ms": round(pct(times, 95), 2),
                    "mean_ms": round(statistics.fmean(times), 2) if times else 0.0,
                    "polls": len(times), "git_lines": lines, "full_scans": fullscans}

        before = summary(before_ms, before_lines, before_full)
        after = summary(after_ms, after_lines, after_full)
        wall_reduction = (1 - (after["mean_ms"] / before["mean_ms"])) * 100 if before["mean_ms"] else 0.0
        full_reduction = (1 - (after_full / before_full)) * 100 if before_full else 0.0
        line_reduction = (1 - (after_lines / before_lines)) * 100 if before_lines else 0.0
        print(json.dumps({"commits": args.commits, "runs": args.runs, "polls": args.polls,
                          "head": head, "target": b_target,
                          "before": before, "after": after,
                          "wall_reduction_pct": round(wall_reduction, 1),
                          "full_scan_reduction_pct": round(full_reduction, 1),
                          "git_line_reduction_pct": round(line_reduction, 1)},
                         indent=2))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
