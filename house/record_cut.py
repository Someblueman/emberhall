"""Select a prepared journal cut while its readers and writers are paused."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import fcntl
import json
import os
from pathlib import Path
import tempfile

from .record import ANCHOR, REF
from .record_archive import _open_prepared_repo, _validate_cut


SELECTION = "active-cut.json"


def _cut_directory(root: Path, name: str) -> Path:
    if not isinstance(name, str) or not name or Path(name).name != name or name in {".", ".."}:
        raise ValueError("a cut name must be one directory name")
    prepared = root / name
    cut = prepared / "cut"
    if prepared.is_symlink() or cut.is_symlink() or not cut.is_dir():
        raise ValueError(f"prepared cut directory is missing or linked: {cut}")
    return cut


def _selected_cut(root: Path) -> Path | None:
    try:
        name = json.loads((root / SELECTION).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    return _cut_directory(root, name)


def selected_writer(root: Path) -> Path:
    """Return the path to the currently selected writer, failing if it is absent."""
    cut = _selected_cut(root.resolve(strict=True))
    if cut is None:
        raise ValueError("no cut has been selected")
    hot = cut / "hot.git"
    if hot.is_symlink() or not hot.is_dir():
        raise ValueError(f"selected writer is missing or linked: {hot}")
    return hot


def _save_selection(root: Path, name: str) -> None:
    with tempfile.TemporaryDirectory(prefix=".select-", dir=root) as staging:
        candidate = Path(staging) / SELECTION
        with candidate.open("w", encoding="utf-8") as output:
            json.dump(name, output)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        folder = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.replace(candidate, root / SELECTION)
            os.fsync(folder)
        finally:
            os.close(folder)


def select_cut(root: Path, name: str, *, expected_anchor: str, expected_head: str) -> Path:
    """Select a fresh pair at the supplied head. Resume only the returned writer.

    The caller quiesces the old and new pairs for the entire operation and obtains
    the initial head from its trusted stock journal. Writer locks catch a stale cut
    during selection but cannot stop an old process from resuming afterward.
    """
    _validate_cut(expected_anchor, expected_head)
    root = root.resolve(strict=True)
    candidate = _cut_directory(root, name)
    with (root / ".cut-selection.lock").open("a+b") as selection_lock, ExitStack() as locks:
        fcntl.flock(selection_lock.fileno(), fcntl.LOCK_EX)
        previous = _selected_cut(root)
        if previous is not None and previous != candidate:
            prior_writer = _open_prepared_repo(previous / "hot.git")
            locks.enter_context(prior_writer.locked())
            if prior_writer.ref(ANCHOR) != expected_anchor or prior_writer.ref(REF) != expected_head:
                raise ValueError("previously selected writer differs from the expected foundation or head")

        hot = _open_prepared_repo(candidate / "hot.git")
        cold = _open_prepared_repo(candidate / "cold.git")
        locks.enter_context(hot.locked())
        alternate = os.path.relpath(cold.common / "objects", hot.common / "objects")
        if (hot.common / "objects/info/alternates").read_bytes() != f"{alternate}\n".encode():
            raise ValueError("prepared writer does not point to its companion cold repository")
        if (cold.common / "objects/info/alternates").exists():
            raise ValueError("cold repository must be independently recoverable")
        if any(record.ref(ANCHOR) != expected_anchor or record.ref(REF) != expected_head
               for record in (cold, hot)):
            raise ValueError("candidate repositories differ from the expected foundation or head")
        cold.read_state()
        hot.read_state()
        if previous != candidate:
            _save_selection(root, name)
    return hot.root


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="directory containing the prepared cuts")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("show", help="print the currently selected writer path")
    select = commands.add_parser("select", help="select a cut with both writers paused")
    select.add_argument("name", help="name of the prepared cut directory under root")
    select.add_argument("--anchor", required=True, help="trusted journal foundation")
    select.add_argument("--head", required=True, help="exact journal head to preserve")
    args = parser.parse_args()
    try:
        if args.command == "select":
            writer = select_cut(args.root, args.name, expected_anchor=args.anchor, expected_head=args.head)
        else:
            writer = selected_writer(args.root)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(writer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
