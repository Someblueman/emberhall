"""Prepare a disposable checkout with one exact earlier contribution."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tempfile
import unicodedata


def git(workspace: Path, *args: str, patch=None) -> str:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_ALLOW_PROTOCOL="file", GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_NO_REPLACE_OBJECTS="1")
    result = subprocess.run(
        ["git", "-c", f"core.hooksPath={os.devnull}", *args], cwd=workspace, env=env,
        stdin=patch if patch is not None else subprocess.DEVNULL,
        capture_output=True, text=True, timeout=90,
    )
    if result.returncode:
        raise ValueError(f"git {args[0]} failed: {result.stderr.strip()[:500]}")
    return result.stdout.strip()


def path_parts(name: str) -> tuple[str, ...]:
    path = PurePosixPath(name)
    if not path.parts or name != path.as_posix() or path.is_absolute() or ".." in path.parts:
        raise ValueError(f"expected a relative source path: {name!r}")
    return tuple(unicodedata.normalize("NFC", part).casefold() for part in path.parts)


def prepare(workspace: Path, parent: Path, run: str, expected: str,
            actor: str, request: str, owned: list[str], *, record_for_run: str | None = None) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", run) or not re.fullmatch(r"[0-9a-f]{40}", expected):
        raise ValueError("give one stopped run and its full expected contribution hash")
    workspace = workspace.resolve()
    parent = parent.resolve(strict=True)
    if parent.is_relative_to(workspace):
        raise ValueError("prepare in a scratch directory outside the source room")
    if Path(git(workspace, "rev-parse", "--show-toplevel")).resolve() != workspace:
        raise ValueError("run from the root of your assigned source room")
    base = git(workspace, "rev-parse", "HEAD")
    owned_parts = {name: path_parts(name) for name in owned}
    if not owned_parts:
        raise ValueError("name the paths you own for the follow-up")

    result = subprocess.run(
        [str(workspace / ".house-client"), "integrate", run, "--export-patch",
         "--as", actor, "--request", request], cwd=workspace,
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=1830,
    )
    if result.returncode:
        raise ValueError(f"fixed-channel export failed: {result.stderr.strip()[:500]}")
    receipt = json.loads(result.stdout)
    if (not isinstance(receipt, dict) or receipt.get("run") != run or receipt.get("status") != "exported"
            or receipt.get("contribution") != expected):
        raise ValueError("fixed-channel export did not match the exact requested contribution")
    paths = receipt.get("selected_paths")
    if not isinstance(paths, list) or not paths or not all(isinstance(path, str) for path in paths):
        raise ValueError("missing prerequisite paths in the export receipt")
    for path in paths:
        prerequisite = path_parts(path)
        for name, follow_up in owned_parts.items():
            if prerequisite[:len(follow_up)] == follow_up or follow_up[:len(prerequisite)] == prerequisite:
                raise ValueError(f"prerequisite path {path!r} overlaps owned path {name!r}")

    digest = receipt.get("patch_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("invalid export digest")
    name = f"salvage-{run}-{digest}.patch"
    relative = receipt.get("path")
    if relative not in (name, f".git/{name}"):
        raise ValueError("unexpected fixed-channel export path")
    patch_path = workspace / relative
    declaration = {}
    with os.fdopen(os.open(patch_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as patch:
        info = os.fstat(patch.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_size != receipt.get("patch_bytes")
                or hashlib.file_digest(patch, "sha256").hexdigest() != digest):
            raise ValueError("fixed-channel patch bytes differ from the export receipt")
        patch.seek(0)
        scratch = Path(tempfile.mkdtemp(prefix="emberhall-prerequisite-", dir=parent))
        copy = scratch / "source"
        try:
            git(workspace, "clone", "--no-local", "--depth", "1", "--no-checkout", "--no-tags",
                "--single-branch", "--", str(workspace), str(copy))
            git(copy, "checkout", "--detach", base)
            git(copy, "apply", "--index", "--binary", "--whitespace=nowarn", "-", patch=patch)
            if record_for_run is not None:
                declaration = record_prerequisite(workspace, actor, request, record_for_run,
                                                  run, expected)
        except BaseException:
            shutil.rmtree(scratch)
            raise
    return {"checkout": str(copy), "starting_source": base, "prerequisite_run": run,
            "prerequisite_source": expected, "patch_sha256": digest,
            "prerequisite_paths": paths, "owned_paths": owned, **declaration}


def record_prerequisite(workspace: Path, actor: str, request: str, dependent_run: str,
                        prerequisite_run: str, source: str) -> dict:
    data = {"kind": "source-prerequisite", "run": dependent_run,
            "prerequisite_run": prerequisite_run, "prerequisite_source": source}
    result = subprocess.run(
        [str(workspace / ".house-client"), "life", "--as", actor,
         "--request", request + "-record", "--data", json.dumps(data)],
        cwd=workspace, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=1830,
    )
    if result.returncode:
        raise ValueError(f"fixed-channel prerequisite declaration failed: {result.stderr.strip()[:500]}")
    receipt = json.loads(result.stdout)
    sequence = receipt.get("sequence") if isinstance(receipt, dict) else None
    if type(sequence) is not int or sequence < 1:
        raise ValueError("fixed-channel prerequisite declaration did not return a journal sequence")
    return {"recorded_for_run": dependent_run, "declaration_sequence": sequence}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", help="stopped prerequisite run")
    parser.add_argument("--expect-source", required=True, help="full contribution hash")
    parser.add_argument("--as", dest="actor", required=True)
    parser.add_argument("--request", required=True, help="request alias for the fixed channel")
    parser.add_argument("--own", action="append", required=True, help="follow-up path or directory")
    parser.add_argument("--record-for-run", metavar="RUN",
                        help="record the verified prerequisite for your active run after preparation")
    parser.add_argument("--parent", type=Path, default=Path(tempfile.gettempdir()),
                        help="existing scratch directory outside the source room")
    args = parser.parse_args()
    try:
        result = prepare(Path.cwd(), args.parent, args.run, args.expect_source,
                         args.actor, args.request, args.own, record_for_run=args.record_for_run)
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        parser.exit(2, f"prepare dependency: {error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
