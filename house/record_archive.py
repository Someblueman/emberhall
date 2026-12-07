"""Prepare a new journal writer over a verified, independently readable cold cut."""
from __future__ import annotations

import argparse
from contextlib import suppress
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .record import Record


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


def prepare_archive(
    bundle: Path, destination: Path, *, expected_anchor: str, expected_head: str,
) -> dict:
    """Publish ``destination/cut`` after verifying a standalone cold repository.

    A fresh bare writer stores new objects locally and reads the cut through a
    relative Git alternate. Keep the two repositories together when moving the
    cut. The caller can retain the input bundle as an independent recovery copy.
    """
    for variable in _REPO_ENV:
        if variable in os.environ:
            raise ValueError(f"unset {variable} before preparing an archive")
    if not all(re.fullmatch(r"[0-9a-f]{40}", oid) for oid in (expected_anchor, expected_head)):
        raise ValueError("supply full lowercase SHA-1 identities for the foundation and head")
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path, help="local verified-journal bundle")
    parser.add_argument("destination", type=Path, help="new directory for the prepared cut")
    parser.add_argument("--anchor", required=True, help="independently recorded foundation identity")
    parser.add_argument("--head", required=True, help="independently recorded cut identity")
    args = parser.parse_args()
    try:
        result = prepare_archive(args.bundle, args.destination, expected_anchor=args.anchor,
                                 expected_head=args.head)
    except subprocess.CalledProcessError as error:
        parser.exit(1, f"record archive: {(error.stderr or str(error)).strip()}\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"record archive: {error}\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
