#!/usr/bin/env python3
"""Trial: verification receipts vs full re-run on reviewed contributions.

`seal` runs one contribution's focused suite once and records a receipt:
the checked-out commit, the exact command, and the sha256 of its combined
output. `verify` is the second reviewer's path on the same commit: the
commit and exact argument vector must match, the receipt must be well-formed
and record a passing exit code, and one named spot-check test must pass.
Otherwise verification returns requires_rerun. `run_trial`
measures, per contribution, wall seconds for a full re-run versus the
verify path (3 repetitions, median) and returns a JSON summary.

Local use::

    python3 scripts/verification_receipt_trial.py --root /path/to/reviewed-checkout --contribution small-status \\
        --full "python3 -m unittest tests.test_small_status" \\
        --spot "python3 -m unittest tests.test_small_status.SmallStatusProjectionTests.test_incompatible_status_options_do_not_queue_a_mailbox_request"

Each command runs in a fresh archive of the recorded commit. Archive setup
is excluded from command timings. The script never touches the journal.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import shlex
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path
from statistics import median

_HEX = set("0123456789abcdef")


def _git(root: Path, *args: str) -> bytes:
    result = subprocess.run(
        ["git", *args], cwd=root, capture_output=True, check=True, timeout=30,
    )
    return result.stdout


def _run(root: Path, commit: str, argv: list[str]) -> tuple[int, str, float]:
    if current_commit(root) != commit:
        raise ValueError("checkout HEAD changed")
    if _git(root, "status", "--porcelain", "--untracked-files=no"):
        raise ValueError("checkout has tracked changes")
    archive = _git(root, "archive", "--format=tar", commit)
    with tempfile.TemporaryDirectory(prefix="receipt-trial-") as snapshot:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tree:
            tree.extractall(snapshot, filter="data")
        start = time.monotonic()
        proc = subprocess.run(
            argv, cwd=snapshot, capture_output=True, text=True, timeout=120,
        )
        seconds = time.monotonic() - start
    return proc.returncode, proc.stdout + proc.stderr, seconds


def _digest(output: str) -> str:
    return hashlib.sha256(output.encode("utf-8")).hexdigest()


def current_commit(root: Path) -> str:
    return _git(root, "rev-parse", "--verify", "HEAD").decode().strip()


def seal(root: Path, commit: str, argv: list[str]) -> dict:
    """Run the exact command in a fresh snapshot and return its receipt."""
    code, output, seconds = _run(root, commit, argv)
    return {
        "commit": commit,
        "argv": list(argv),
        "output_sha256": _digest(output),
        "exit_code": code,
        "seconds": round(seconds, 3),
    }


def _well_formed(receipt: object) -> bool:
    return (
        isinstance(receipt, dict)
        and isinstance(receipt.get("commit"), str)
        and bool(receipt["commit"])
        and isinstance(receipt.get("argv"), list)
        and len(receipt["argv"]) > 0
        and all(isinstance(a, str) for a in receipt["argv"])
        and isinstance(receipt.get("output_sha256"), str)
        and len(receipt["output_sha256"]) == 64
        and set(receipt["output_sha256"]) <= _HEX
    )


def verify(root: Path, receipt: object, commit: str, expected_argv: list[str],
           spot_argv: list[str]) -> dict:
    """Second-reviewer's check: receipt + one spot-check, or rerun."""
    if not _well_formed(receipt):
        return {"ok": False, "requires_rerun": True,
                "reason": "malformed-receipt", "seconds": 0.0}
    if receipt["commit"] != commit:
        return {"ok": False, "requires_rerun": True,
                "reason": "commit-mismatch", "seconds": 0.0}
    if receipt["argv"] != expected_argv:
        return {"ok": False, "requires_rerun": True,
                "reason": "command-mismatch", "seconds": 0.0}
    exit_code = receipt.get("exit_code")
    if type(exit_code) is not int or exit_code != 0:
        return {"ok": False, "requires_rerun": True,
                "reason": "seal-did-not-pass", "seconds": 0.0}
    code, _output, seconds = _run(root, commit, spot_argv)
    if code != 0:
        return {"ok": False, "requires_rerun": True,
                "reason": "spot-check-failed", "seconds": round(seconds, 3)}
    return {"ok": True, "requires_rerun": False,
            "reason": "receipt-and-spot-check", "seconds": round(seconds, 3)}


def run_trial(*, root: Path, full_argv: list[str],
              spot_argv: list[str], repeats: int = 3) -> dict:
    """Compare full re-run against receipt verification, medians."""
    if repeats < 1:
        raise ValueError("repeats must be positive")
    commit = current_commit(root)
    sealed = seal(root, commit, full_argv)
    if sealed["exit_code"] != 0:
        raise ValueError(f"sealed check failed with exit code {sealed['exit_code']}")
    full_times = []
    verify_times = []
    for repeat in range(1, repeats + 1):
        code, _output, t = _run(root, commit, full_argv)
        if code != 0:
            raise ValueError(f"full repeat {repeat} failed with exit code {code}")
        full_times.append(t)
        verdict = verify(root, sealed, commit, full_argv, spot_argv)
        if not verdict["ok"]:
            raise ValueError(f"receipt repeat {repeat} failed ({verdict['reason']})")
        verify_times.append(verdict["seconds"])
    return {
        "commit": commit,
        "full_command": list(full_argv),
        "spot_command": list(spot_argv),
        "sealed_exit_code": sealed["exit_code"],
        "sealed_output_sha256": sealed["output_sha256"],
        "sealed_seconds": sealed["seconds"],
        "repetitions": repeats,
        "full_median_seconds": round(median(full_times), 3),
        "verify_median_seconds": round(median(verify_times), 3),
        "verify_ok": True,
        "altered_command_reruns": verify(
            root, {**sealed, "argv": [*full_argv, "extra-argument"]},
            commit, full_argv, spot_argv,
        )["requires_rerun"],
        "foreign_commit_reruns": verify(
            root, {**sealed, "commit": "0" * 40}, commit, full_argv, spot_argv
        )["requires_rerun"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="reviewed Git checkout")
    parser.add_argument("--contribution", required=True,
                        help="label for the contribution under trial")
    parser.add_argument("--full", required=True,
                        help="focused-suite command, quoted as one string")
    parser.add_argument("--spot", required=True,
                        help="one named spot-check command, quoted as one string")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args(argv)
    try:
        summary = run_trial(
            root=args.root.resolve(),
            full_argv=shlex.split(args.full),
            spot_argv=shlex.split(args.spot),
            repeats=args.repeats,
        )
    except (ValueError, OSError, subprocess.SubprocessError, tarfile.TarError) as error:
        parser.exit(1, f"trial failed: {error}\n")
    summary["contribution"] = args.contribution
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
