#!/usr/bin/env python3
"""Build a hybrid cold-dispatch fixture archive for comparison.

Uses the pre-warm-dispatch source for the two dispatch modules and the
modern instrumented modules for everything else. Static checks do not establish
runtime compatibility or canonical installation provenance.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

COLD_FILES = ("house/__main__.py", "house/mailbox.py")
INSTRUMENTATION = {
    "house/record_work.py": {"initialize", "snapshot", "bump", "difference"},
    "house/service_trace.py": {"phase", "call", "traced"},
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git_show(rev: str, path: str) -> bytes:
    return subprocess.check_output(["git", "show", f"{rev}:{path}"])


def git_ls(rev: str) -> list[str]:
    out = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", rev, "house/"], text=True)
    return [l for l in out.splitlines() if l.endswith(".py")]


def validate_cold_modules(modules: dict[str, bytes]) -> None:
    """Require the old dispatch shape and the instrumentation the harness imports.

    These are structural prerequisites, not a claim that hybrid modules execute
    compatibly. Only the paired controls can establish that for a workload.
    """
    trees = {}
    for name in (*COLD_FILES, *INSTRUMENTATION):
        if name not in modules:
            raise ValueError(f"missing required module {name}")
        try:
            trees[name] = ast.parse(modules[name], filename=name)
        except (SyntaxError, ValueError) as error:
            raise ValueError(f"invalid required module {name}") from error
    runs = [n for n in trees[COLD_FILES[0]].body
            if isinstance(n, ast.FunctionDef) and n.name == "run"]
    if (len(runs) != 1 or [a.arg for a in runs[0].args.args] != ["args"]
            or runs[0].args.posonlyargs or runs[0].args.kwonlyargs
            or runs[0].args.vararg or runs[0].args.kwarg
            or runs[0].args.defaults
            or runs[0].args.args[0].annotation is None or runs[0].returns is None
            or ast.unparse(runs[0].args.args[0].annotation) != "argparse.Namespace"
            or ast.unparse(runs[0].returns) != "object"):
        raise ValueError("missing cold run(args: argparse.Namespace) -> object signature")
    dispatches = [n for n in ast.walk(trees[COLD_FILES[1]])
                  if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                  and n.func.id == "dispatch"]
    if not dispatches or any(len(n.args) != 1 or n.keywords for n in dispatches):
        raise ValueError("mailbox must dispatch one argument without Record injection")
    for name, required in INSTRUMENTATION.items():
        functions = {n.name for n in trees[name].body if isinstance(n, ast.FunctionDef)}
        if not required <= functions:
            raise ValueError(f"missing instrumentation functions in {name}")


def build_cold(cold_rev: str, modern_rev: str, output: Path) -> dict:
    modern_files = git_ls(modern_rev)
    cold_files = set(git_ls(cold_rev))
    for f in COLD_FILES:
        if f not in cold_files:
            raise ValueError(f"cold rev missing {f}")
    sources = {name: git_show(cold_rev if name in COLD_FILES else modern_rev, name)
               for name in modern_files}
    validate_cold_modules(sources)
    event_path = output.with_suffix(".json")
    if output.exists() or output.is_symlink() or event_path.exists() or event_path.is_symlink():
        raise ValueError("use fresh archive and fixture envelope paths")
    with output.open("xb") as stream, zipfile.ZipFile(stream, "w") as bundle:
        for name, data in sources.items():
            bundle.writestr(name, data)
    with zipfile.ZipFile(output) as bundle:
        mods = {n: sha(bundle.read(n)) for n in bundle.namelist()}
    manifest = {
        "cold_rev": cold_rev,
        "modern_rev": modern_rev,
        "archive_sha256": sha(output.read_bytes()),
        "modules": mods,
        "cold_signature_present": True,
        "warm_dispatch_absent": True,
        "instrumentation_present": True,
        "runtime_compatibility_verified": False,
        "canonical_installation": False,
        "dispatch_files": list(COLD_FILES),
    }
    payload = {"fixture_only": True, "events": [{"op": "renovation-install", "sequence": 1, "data": {"runtime_sha256": manifest["archive_sha256"], "protected_files": mods, "proposal": "cold-archive-builder-fixture"}}]}
    with event_path.open("x") as stream:
        json.dump(payload, stream)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cold-rev", default="35ad0bb6")
    parser.add_argument("--modern-rev", default="HEAD")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.exit(2, "use a fresh output\n")
    try:
        manifest = build_cold(args.cold_rev, args.modern_rev, args.output)
        print(json.dumps({k: manifest[k] for k in ("cold_rev", "modern_rev", "archive_sha256", "cold_signature_present")}, indent=2))
        return 0
    except Exception as e:
        parser.exit(2, "builder: " + str(e) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
