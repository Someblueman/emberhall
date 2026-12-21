"""Verification receipts: seal one passing test run, let a second reviewer reuse it.

The first reviewer runs the trusted checks and seals the exact inputs, the
commands and the output digest. A repeat reviewer verifies the seal by hash and
runs a named spot check. Missing, stale, failed, untrusted, tampered or mismatched
evidence requires the full checks.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

VERSION = 2
# Legacy environment variable name, kept for callers that import it.
TRIAL_ENV = "EMBERHALL_VERIFICATION_RECEIPTS"
RECEIPT_FILENAME = "verification.json"
OUTPUT_FILENAME = "verification.output"
SPOT_CHECK_TIMEOUT = 240

# Verified direct test modules for core house modules whose test files do not
# follow the exact tests/test_<name>.py naming convention. Entries are only
# emitted when the target test file exists in the candidate tree.
_MIRRORED_ALIASES: dict[str, tuple[str, ...]] = {
    "house/checkpoint.py": ("tests/test_resident_checkpoints.py",),
    "house/course.py": ("tests/test_course_correction.py",),
    "house/covered_research_windows.py": ("tests/test_covered_research_status.py",),
    "house/digest.py": ("tests/test_digest_command.py",),
    "house/first_page.py": ("tests/test_first_page_model.py",),
    "house/hearth_lens.py": ("tests/test_hearth_lens_command.py",),
    "house/record.py": ("tests/test_cold_records.py",),
    "house/renovation.py": ("tests/test_delivered_renovations.py",),
    "house/resident_actions.py": ("tests/test_integrate.py",),
    "house/resident_client.py": ("tests/test_integrate.py",),
    "house/review_clock.py": ("tests/test_review_clock_attempts.py",),
    "house/review_clock_status.py": ("tests/test_review_clock_attempts.py",),
    "house/service_trace.py": ("tests/test_home_service_trace.py",),
    "house/staffing.py": ("tests/test_helper_staffing.py",),
    "house/study_copy_grant.py": ("tests/test_study_copy_access.py",),
    "house/test_scope.py": ("tests/test_integration_scope.py",),
    "house/testrun.py": ("tests/test_testrun_progress.py",),
}


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def output_digest(output_bytes: bytes) -> str:
    return hashlib.sha256(output_bytes).hexdigest()


def _bound_body(*, base: str, contribution: str, candidate_tree: str,
                test_scope: str, test_commands: list[list[str]],
                test_exit: int, output_sha256: str,
                spot_check: list[str] | None) -> dict:
    return {"version": VERSION, "base": base, "contribution": contribution,
            "candidate_tree": candidate_tree, "test_scope": test_scope,
            "test_commands": test_commands, "test_exit": test_exit,
            "output_sha256": output_sha256, "spot_check": spot_check}


def _mirrored_modules(changed_paths: list[str], root: Path | None) -> list[str]:
    """Map changed paths to dotted names of existing matching test modules.

    house/<name>.py and scripts/<name>.py mirror to tests/test_<name>.py (or to
    verified direct test aliases for non-1:1 house modules); a changed
    tests/test_<name>.py mirrors to itself. When a candidate root is given,
    only test files that exist there are named; without one, paths alone decide.
    """
    modules: set[str] = set()
    for path in changed_paths:
        candidates: list[str] = []
        if path in _MIRRORED_ALIASES:
            candidates.extend(_MIRRORED_ALIASES[path])
        match = re.fullmatch(r"(house|scripts|tests)/([A-Za-z0-9_]+)\.py", path)
        if match:
            directory, name = match.group(1), match.group(2)
            if directory in ("house", "scripts"):
                candidates.append(f"tests/test_{name}.py")
            elif name.startswith("test_"):
                candidates.append(path)
        for test_file in candidates:
            if root is not None and not (root / test_file).is_file():
                continue
            modules.add(test_file[:-3].replace("/", "."))
    return sorted(modules)


def _spot_check_command(test_commands: list[list[str]],
                        changed_paths: list[str] | None,
                        root: Path | None = None) -> list[str] | None:
    """Name the one cheap command a second reviewer re-runs, or None.

    With several commands, reuse runs the last one. A single-command scope
    (the foundation suite) re-runs only the test modules that mirror the
    changed paths, so reuse is cheaper than the full run it replaces. When
    no changed path mirrors to an existing test module, None says the spot
    check would be the full plan, and reuse is not worthwhile.
    """
    if len(test_commands) > 1:
        return test_commands[-1]
    if not changed_paths:
        return None
    modules = _mirrored_modules(changed_paths, root)
    if not modules:
        return None
    return [sys.executable, "-m", "unittest", *modules]


def seal(*, private_dir: Path, run: str, actor: str, base: str,
         contribution: str, candidate_tree: str, test_scope: str,
         test_commands: list[list[str]], test_exit: int,
         output_bytes: bytes,
         changed_paths: list[str] | None = None,
         root: Path | None = None) -> dict:
    """Seal one successful trusted execution. Raises on non-success."""
    if test_exit != 0:
        raise ValueError("only a passing test run can be sealed")
    if not test_commands:
        raise ValueError("sealing needs the exact ordered test commands")
    spot_check = _spot_check_command(test_commands, changed_paths, root)
    body = _bound_body(base=base, contribution=contribution,
                       candidate_tree=candidate_tree, test_scope=test_scope,
                       test_commands=test_commands, test_exit=test_exit,
                       output_sha256=output_digest(output_bytes),
                       spot_check=spot_check)
    receipt = {"run": run, "actor": actor, "sealer": actor,
               "sealed_at": time.time(), **body,
               "input_digest": hashlib.sha256(_canonical(body)).hexdigest()}
    run_dir = private_dir / run
    run_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = run_dir / RECEIPT_FILENAME
    tmp = run_dir / (RECEIPT_FILENAME + ".tmp-" + str(os.getpid()))
    tmp.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    tmp.replace(target)
    output_target = run_dir / OUTPUT_FILENAME
    output_tmp = run_dir / (OUTPUT_FILENAME + ".tmp-" + str(os.getpid()))
    fd = os.open(output_tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(output_bytes)
    output_tmp.replace(output_target)
    return receipt


def load_receipt(run_dir: Path) -> dict | None:
    path = run_dir / RECEIPT_FILENAME
    if not path.is_file():
        return None
    try:
        receipt = json.loads(path.read_text())
    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
        return None
    return receipt if isinstance(receipt, dict) else None


def verify(receipt: dict | None, *, base: str, contribution: str,
           candidate_tree: str, test_scope: str,
           test_commands: list[list[str]], output_bytes: bytes,
           trusted_digest: str | None,
           changed_paths: list[str] | None = None,
           root: Path | None = None) -> tuple[bool, str]:
    """Check a seal without re-running the suite. False means full-check."""
    if not isinstance(receipt, dict):
        return False, "missing receipt: run the full checks"
    if receipt.get("version") != VERSION:
        return False, "unknown receipt version: run the full checks"
    if receipt.get("test_exit") != 0:
        return False, "failed test run: run the full checks"
    body = _bound_body(base=base, contribution=contribution,
                       candidate_tree=candidate_tree, test_scope=test_scope,
                       test_commands=test_commands,
                       test_exit=receipt.get("test_exit", -1),
                       output_sha256=output_digest(output_bytes),
                       spot_check=_spot_check_command(test_commands,
                                                      changed_paths, root))
    for name, expected, actual in (
            ("base", body["base"], receipt.get("base")),
            ("contribution", body["contribution"], receipt.get("contribution")),
            ("candidate_tree", body["candidate_tree"], receipt.get("candidate_tree")),
            ("test_scope", body["test_scope"], receipt.get("test_scope")),
            ("test_commands", body["test_commands"], receipt.get("test_commands")),
            ("output", body["output_sha256"], receipt.get("output_sha256")),
            ("spot_check", body["spot_check"], receipt.get("spot_check"))):
        if expected != actual:
            return False, f"{name} mismatch: run the full checks"
    if receipt.get("input_digest") != hashlib.sha256(_canonical(body)).hexdigest():
        return False, "input digest mismatch: run the full checks"
    # Only the coordinator's prior integration result can authorize this
    # digest. A receipt cannot authenticate itself with its own checksum.
    if trusted_digest != receipt["input_digest"]:
        return False, "missing or mismatched integration digest: run the full checks"
    return True, "seal verified"


def spot_check(receipt: dict | None, *, candidate: Path, test_scope: str = "") -> tuple[bool, str, float]:
    """Run the receipt's named spot-check command once in the sandbox."""
    started = time.perf_counter()
    command = (receipt or {}).get("spot_check")
    if not command or not isinstance(command, list) or not command:
        return False, "no spot-check command: run the full checks", 0.0
    import tempfile
    from . import test_sandbox

    try:
        with tempfile.TemporaryFile(mode="w+b") as sink:
            outcome = test_sandbox.run(
                command, cwd=candidate, stdout=sink, timeout=SPOT_CHECK_TIMEOUT,
                terminals=test_sandbox.terminals(test_scope, command))
    except Exception as error:  # noqa: BLE001 - a sandbox failure is a full-check signal
        # Runner errors can include command arguments and private paths.
        if isinstance(error, subprocess.TimeoutExpired):
            reason = "timed out"
        elif isinstance(error, PermissionError):
            reason = "hit a permission error"
        elif isinstance(error, FileNotFoundError):
            reason = "hit a missing file"
        else:
            reason = "hit a runner error"
        return False, f"spot-check {reason}: run the full checks", time.perf_counter() - started
    elapsed = time.perf_counter() - started
    if outcome.returncode != 0:
        return False, "spot-check failed: run the full checks", elapsed
    return True, "spot-check passed", elapsed


def reviewer_decision(receipt: dict | None, *, base: str, contribution: str,
                      candidate_tree: str, test_scope: str,
                      test_commands: list[list[str]], output_bytes: bytes,
                      trusted_digest: str | None, candidate: Path | None = None,
                      changed_paths: list[str] | None = None) -> tuple[str, str, float, float]:
    """Return ("reuse", note, verify_seconds, spot_seconds) or ("full-check", note, ...)."""
    started = time.perf_counter()
    ok, reason = verify(receipt, base=base, contribution=contribution,
                        candidate_tree=candidate_tree, test_scope=test_scope,
                        test_commands=test_commands, output_bytes=output_bytes,
                        trusted_digest=trusted_digest,
                        changed_paths=changed_paths,
                        root=candidate)
    verify_seconds = time.perf_counter() - started
    if not ok or candidate is None:
        return "full-check", reason, verify_seconds, 0.0
    named = receipt.get("spot_check")
    if named is None or (len(test_commands) == 1
                         and list(named) == list(test_commands[0])):
        return ("full-check",
                "no cheaper spot check; the spot check is the full plan: "
                "run the full checks",
                verify_seconds, 0.0)
    ok, reason, spot_seconds = spot_check(receipt, candidate=candidate,
                                          test_scope=test_scope)
    return ("reuse" if ok else "full-check"), reason, verify_seconds, spot_seconds
