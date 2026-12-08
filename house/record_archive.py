"""Prepare or advance a journal writer over an independently readable cold cut."""
from __future__ import annotations

import argparse
from contextlib import suppress
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .record import ANCHOR, REF, Record


_REPO_ENV = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_INDEX_FILE", "GIT_NAMESPACE",
    "GIT_SHALLOW_FILE", "GIT_QUARANTINE_PATH", "GIT_GRAFT_FILE",
)


def _bare_record(path: Path) -> Record:
    subprocess.run(
        ["git", "init", "--quiet", "--bare", "--template=", "--object-format=sha1", str(path)],
        check=True, capture_output=True, text=True,
    )
    record = Record(path, checkpoint_dir=None)
    record.git("config", "--local", "core.logAllRefUpdates", "false")
    record.git("config", "--local", "gc.auto", "0")
    return record


def _validate_cut(expected_anchor: str, expected_head: str) -> None:
    for variable in _REPO_ENV:
        if variable in os.environ:
            raise ValueError(f"unset {variable} before preparing an archive")
    if not all(re.fullmatch(r"[0-9a-f]{40}", oid) for oid in (expected_anchor, expected_head)):
        raise ValueError("supply full lowercase SHA-1 identities for the foundation and head")


def prepare_archive(
    bundle: Path, destination: Path, *, expected_anchor: str, expected_head: str,
) -> dict:
    """Publish ``destination/cut`` after verifying a standalone cold repository.

    A fresh bare writer stores new objects locally and reads the cut through a
    relative Git alternate. Keep the two repositories together when moving the
    cut. The caller can retain the input bundle as an independent recovery copy.
    """
    _validate_cut(expected_anchor, expected_head)
    bundle = bundle.resolve(strict=True)
    if not bundle.is_file():
        raise ValueError("archive input must be a local bundle file")

    destination = destination.absolute()
    destination.mkdir(mode=0o700)
    cut = destination / "cut"
    try:
        with tempfile.TemporaryDirectory(prefix=".prepare-", dir=destination) as directory:
            stage = Path(directory) / "cut"
            stage.mkdir(mode=0o700)
            cold = _bare_record(stage / "cold.git")
            restored = cold.restore(str(bundle), expected_anchor)
            if restored["head"] != expected_head:
                raise ValueError("bundle head differs from the expected cut")

            hot = _bare_record(stage / "hot.git")
            hot_objects = hot.common / "objects"
            alternate = os.path.relpath(cold.common / "objects", hot_objects)
            (hot_objects / "info" / "alternates").write_text(f"{alternate}\n", encoding="utf-8")
            with hot.locked():
                hot._publish_restored_refs(expected_anchor, expected_head)

            os.rename(stage, cut)
    except BaseException:
        # Remove our empty reservation after ordinary failures. An unclean
        # interruption can leave staging behind but cannot expose a partial cut.
        with suppress(OSError):
            destination.rmdir()
        raise

    return {**restored, "cold": str(cut / "cold.git"), "hot": str(cut / "hot.git")}


def _open_prepared_repo(path: Path) -> Record:
    if path.is_symlink() or not path.is_dir():
        raise ValueError("source must contain the prepared cut's cold.git and hot.git directories")
    record = Record(path, checkpoint_dir=None)
    if record.common != path or record.git("rev-parse", "--is-bare-repository").strip() != b"true":
        raise ValueError("source cut repositories must be bare directories")
    return record


def advance_archive(
    prepared: Path, destination: Path, *, expected_anchor: str, expected_head: str,
) -> dict:
    """Seal the head of a paused prepared writer into a fresh, independent cut.

    Capture a verified bundle under the writer lock and restore it using the
    same publication path as an initial cut. The caller keeps the old writer
    paused until it has chosen which writer to resume.
    """
    _validate_cut(expected_anchor, expected_head)
    prepared = prepared.resolve(strict=True)
    destination = destination.absolute()
    resolved_destination = destination.resolve()
    if prepared == resolved_destination or prepared in resolved_destination.parents:
        raise ValueError("next cut must be outside the prepared source directory")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"cut destination already exists: {destination}")

    cut = prepared / "cut"
    if cut.is_symlink():
        raise ValueError("prepared cut directory must not be a symlink")
    cold = _open_prepared_repo(cut / "cold.git")
    hot = _open_prepared_repo(cut / "hot.git")
    hot_objects = hot.common / "objects"
    cold_objects = cold.common / "objects"
    alternate = os.path.relpath(cold_objects, hot_objects)
    alternate_file = hot_objects / "info" / "alternates"
    if not alternate_file.is_file() or alternate_file.read_bytes() != f"{alternate}\n".encode():
        raise ValueError("prepared writer does not point to its companion cold repository")
    if hot.ref(ANCHOR) != expected_anchor or cold.ref(ANCHOR) != expected_anchor:
        raise ValueError("prepared cut foundation differs from the expected foundation")
    if hot.ref(REF) != expected_head:
        raise ValueError("prepared writer head differs from the expected cut")
    previous_head = cold.ref(REF)
    if not previous_head or previous_head == expected_head:
        raise ValueError("next cut requires later journal entries")
    try:
        hot.journal_git("merge-base", "--is-ancestor", previous_head, expected_head)
    except ValueError as error:
        raise ValueError("prepared writer does not extend its cold cut") from error

    with tempfile.TemporaryDirectory(prefix=".advance-", dir=destination.parent) as directory:
        bundle = Path(directory) / "cut.bundle"
        captured = hot.bundle(str(bundle))
        if captured["head"] != expected_head or captured["anchor"] != expected_anchor:
            raise ValueError("prepared writer changed before the bundle was captured")
        return prepare_archive(
            bundle, destination, expected_anchor=expected_anchor, expected_head=expected_head,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="local verified-journal bundle or prepared directory")
    parser.add_argument("destination", type=Path, help="new directory for the prepared cut")
    parser.add_argument("--from-prepared", action="store_true",
                        help="seal a later head from a paused prepared writer")
    parser.add_argument("--anchor", required=True, help="independently recorded foundation identity")
    parser.add_argument("--head", required=True, help="independently recorded cut identity")
    args = parser.parse_args()
    try:
        operation = advance_archive if args.from_prepared else prepare_archive
        result = operation(args.source, args.destination, expected_anchor=args.anchor,
                           expected_head=args.head)
    except subprocess.CalledProcessError as error:
        parser.exit(1, f"record archive: {(error.stderr or str(error)).strip()}\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"record archive: {error}\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
