#!/usr/bin/env python3
"""Check documentation additions and task report filing before finishing."""
from __future__ import annotations

import argparse
import os
import posixpath
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from urllib.parse import unquote


INDEX = "docs/README.md"
SKILLS_INDEX = "docs/skills/README.md"
REPORT_FOLDER = "evidence/native-residents/"
INDEX_ENTRY = re.compile(r"^\s*[-*+]\s+(?:\[[^\]]+\]\(([^)]+)\)|`([^`]+)`)", re.M)
MARKDOWN_LINK = re.compile(r"\[[^\]\n]+\]\(([^)\n]+)\)")
REPORT_NAME = re.compile(
    r"^(?:review|handoff|trial|acceptance|endorsement|audit|integration[-_ ]note|task[-_ ]plan)$"
    r"|(?:^|[-_ ])(?:review|handoff|trial|acceptance|endorsement|audit|plan)"
    r"[-_ ]20\d{6}(?:[-_ ]|$)",
    re.I,
)
REPORT_HEADING = re.compile(
    r"^\s*#{1,6}\s+(?:independent\s+)?"
    r"(?:review|handoff|trial|acceptance|endorsement|audit|integration note|task plan)"
    r"(?:\s+(?:of|for|report|record)\b|\s*:|\s*$)",
    re.I | re.M,
)


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.PIPE)


def paths(output: bytes) -> set[str]:
    return {os.fsdecode(item) for item in output.split(b"\0") if item}


def index_targets(text: str, index: str, *, include_other_links: bool = False) -> set[str]:
    entries = [link or code for link, code in INDEX_ENTRY.findall(text)
               if link or "/" in code or "." in code]
    if include_other_links:
        entries.extend(MARKDOWN_LINK.findall(text))
    targets = set()
    for entry in entries:
        target = unquote(entry.split("#", 1)[0].strip().strip("<>"))
        if not target or ":" in target or target.startswith("/"):
            continue
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(index), target))
        if resolved.startswith("docs/"):
            targets.add(resolved)
    return targets


def local_path(root: Path, name: str) -> Path:
    path = root / name
    if not path.resolve().is_relative_to(root) or path.is_symlink():
        raise ValueError(f"{name}: expected a regular path inside the repository")
    return path


def looks_like_report(path: Path) -> bool:
    if REPORT_NAME.search(path.stem):
        return True
    if path.suffix.lower() != ".md":
        return False
    return bool(REPORT_HEADING.search(path.read_text(encoding="utf-8", errors="replace")))


def check(root: Path, base: str, artifacts: list[str]) -> list[str]:
    before = paths(git(root, "ls-tree", "-r", "-t", "--name-only", "-z", base, "--", "docs"))
    additions = paths(git(root, "diff", "--no-renames", "--diff-filter=A", "--name-only",
                          "-z", base, "--", "docs"))
    additions.update(paths(git(root, "ls-files", "--others", "--exclude-standard",
                               "-z", "--", "docs")))

    problems = []
    indexed = set()
    for index in (INDEX, SKILLS_INDEX):
        current = local_path(root, index)
        if not current.is_file():
            if index == INDEX or index in before:
                problems.append(f"{index}: missing documentation index")
            continue
        text = current.read_text(encoding="utf-8")
        targets = index_targets(text, index, include_other_links=True)
        old_targets = (
            index_targets(git(root, "show", f"{base}:{index}").decode("utf-8"),
                          index, include_other_links=True)
            if index in before else set()
        )
        for target in sorted(targets):
            if not local_path(root, target).exists() and (target not in old_targets or target in before):
                problems.append(f"{index}: stale entry for {target}")
        if index == INDEX:
            indexed = index_targets(text, index)

    for name in sorted(additions):
        if name in {INDEX, SKILLS_INDEX}:
            continue
        parts = PurePosixPath(name).parts
        path = local_path(root, name)
        if not path.is_file():
            continue
        if looks_like_report(path):
            problems.append(f"{name}: file the task report under {REPORT_FOLDER}")
        elif len(parts) < 3 or parts[1] == "reviews":
            problems.append(f"{name}: add lasting documents in an area listed in {INDEX}")
        else:
            area = "/".join(parts[:2])
            if area not in indexed:
                problems.append(f"{INDEX}: missing area entry for {area}/")
            if name not in indexed:
                problems.append(f"{INDEX}: missing document entry for {name}")

    for name in artifacts:
        path = PurePosixPath(name)
        if not path.as_posix().startswith(REPORT_FOLDER) or ".." in path.parts:
            problems.append(f"{name}: file the task report under {REPORT_FOLDER}")
        elif not local_path(root, path.as_posix()).is_file():
            problems.append(f"{name}: task report does not exist")
    return sorted(set(problems))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="HEAD", help="compare with this commit (default: HEAD)")
    parser.add_argument("--artifact", action="append", default=[], metavar="PATH",
                        help="repo-relative task report to check (repeatable)")
    args = parser.parse_args()
    try:
        root = Path(os.fsdecode(git(Path.cwd(), "rev-parse", "--show-toplevel")).rstrip("\n"))
        base = git(root, "rev-parse", "--verify", "--end-of-options",
                   args.base + "^{commit}").decode("ascii").strip()
        problems = check(root, base, args.artifact)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        detail = str(error)
        if isinstance(error, subprocess.CalledProcessError) and error.stderr:
            detail = os.fsdecode(error.stderr).strip()
        print(f"Docs Gardener could not check this tree: {detail}", file=sys.stderr)
        return 2
    if problems:
        print("\n".join(problems))
        return 1
    print("Docs Gardener: filing and index checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
