"""Stage review source into the reviewer's room at assignment time.

Best-effort coordinator hook: committed bytes only, bounded packet,
atomic publish under the ignored mailbox area. Failures leave no
partial packet and preserve the existing fixed-channel inspection path.
"""
from __future__ import annotations

import hashlib
import json
import os
import selectors
import shutil
import subprocess
import tempfile
from pathlib import Path
from time import monotonic

from .integrate import _patch_command

PROBE_TIMEOUT = 30
MAX_FILES = 64
MAX_PATCH_BYTES = 1_000_000


def _git_bytes(workspace: Path, *args: str) -> bytes:
    command = ["git", *args]
    deadline = monotonic() + PROBE_TIMEOUT
    output = bytearray()
    env = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1"}
    with subprocess.Popen(command, cwd=workspace, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                while selector.select(max(0, deadline - monotonic())):
                    chunk = os.read(proc.stdout.fileno(), min(65536, MAX_PATCH_BYTES + 1 - len(output)))
                    if not chunk:
                        if proc.wait(timeout=max(0, deadline - monotonic())):
                            raise subprocess.CalledProcessError(proc.returncode, command)
                        return bytes(output)
                    output.extend(chunk)
                    if len(output) > MAX_PATCH_BYTES:
                        raise ValueError("Git output exceeds review packet limit")
                    if monotonic() >= deadline:
                        break
            raise subprocess.TimeoutExpired(command, PROBE_TIMEOUT)
        finally:
            if proc.poll() is None:
                proc.kill()


def _file_statuses(source_ws: Path, commit: str, paths: list[str]) -> list[dict]:
    """Per-path status: present bytes, deleted, or too-large (bounded)."""
    entries = []
    for path in paths:
        tree = _git_bytes(source_ws, "--literal-pathspecs", "ls-tree", "-z", commit, "--", path)
        if not tree:
            entries.append({"path": path, "status": "deleted", "sha256": None, "bytes": 0})
            continue
        mode, kind, oid = tree.split(b"\t", 1)[0].split()
        if mode not in (b"100644", b"100755") or kind != b"blob":
            entries.append({"path": path, "status": "not-regular-file", "sha256": None, "bytes": 0})
            continue
        size = int(_git_bytes(source_ws, "cat-file", "-s", oid.decode()).strip())
        if size > MAX_PATCH_BYTES:
            entries.append({"path": path, "status": "too-large", "sha256": None, "bytes": size})
            continue
        body = _git_bytes(source_ws, "cat-file", "blob", oid.decode())
        if len(body) != size:
            raise ValueError("blob size changed; preserve it")
        entries.append({"path": path, "status": "ready", "sha256": hashlib.sha256(body).hexdigest(), "bytes": size, "_oid": oid.decode()})
    return entries


def stage_review_packet(source_ws: Path, report: dict, reviewer_run: str,
                        reviewer_ws: Path, *, source_run: str = "",
                        fail_after_prepare: bool = False) -> dict:
    """Stage committed source bytes; returns manifest or short safe status."""
    base, commit = report["base"], report["commit"]
    try:
        return _stage(source_ws, base, commit, reviewer_run, reviewer_ws, source_run, fail_after_prepare)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"status": "unavailable", "reviewer_run": reviewer_run, "source_run": source_run,
                "base": base, "contribution": commit,
                "detail": "Review source preparation unavailable; use the usual inspection instructions."}


def _stage(source_ws: Path, base: str, commit: str, reviewer_run: str,
           reviewer_ws: Path, source_run: str, fail_after_prepare: bool) -> dict:
    names = _git_bytes(source_ws, "--literal-pathspecs", "diff", "--no-ext-diff",
                       "--no-textconv", "--no-renames", "--name-only", "-z", base, commit, "--")
    paths = [path.decode("utf-8") for path in names.split(b"\0") if path]
    if len(paths) > MAX_FILES:
        raise ValueError("too many changed files")
    command = _patch_command({"base": base, "commit": commit}, paths)
    patch = _git_bytes(source_ws, *command[1:])
    entries = _file_statuses(source_ws, commit, paths)
    if fail_after_prepare:
        raise ValueError("forced preparation failure after partial preparation")
    mailbox = reviewer_ws / ".house-mailbox"
    mailbox.mkdir(parents=True, exist_ok=True)
    final = mailbox / ("review-packet-" + (source_run or commit))
    staging = Path(tempfile.mkdtemp(prefix=".review-packet-", dir=mailbox))
    try:
        files = []
        for entry in entries:
            safe = entry["path"]
            dest = staging / "files" / safe
            if entry["status"] == "ready":
                dest.parent.mkdir(parents=True, exist_ok=True)
                body = _git_bytes(source_ws, "cat-file", "blob", entry["_oid"])
                if hashlib.sha256(body).hexdigest() != entry["sha256"]:
                    raise ValueError("blob identity changed")
                dest.write_bytes(body)
            files.append({k: v for k, v in entry.items() if k != "_oid"})
        (staging / "contribution.patch").write_bytes(patch)
        manifest = {"status": "ready", "reviewer_run": reviewer_run, "source_run": source_run,
                    "base": base, "contribution": commit,
                    "patch_sha256": hashlib.sha256(patch).hexdigest(),
                    "patch_bytes": len(patch), "paths": paths, "files": files}
        (staging / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        if final.exists():
            raise ValueError("review packet already exists; preserve it")
        os.rename(staging, final)
        return manifest
    except BaseException:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        raise

