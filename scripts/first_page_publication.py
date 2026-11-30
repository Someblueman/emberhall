#!/usr/bin/env python3
"""Generate one preview publication from a retained public record.

Usage: python3 scripts/first_page_publication.py RECORD CATALOG MANIFEST OUTDIR

RECORD/CATALOG are the reviewed preview pair; MANIFEST is site/projects.json,
whose per-project file lists supply the publication files for every creation
in the catalog. Assembly (house.first_page_publication) completes fully
before anything is written, and the output directory is swapped in only
after the temporary copy is complete, so a refusal or failed write keeps
any previous publication intact. Prints a one-line JSON summary.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from house.first_page_publication import assemble  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def read_bytes(path):
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as handle:
        return handle.read()


def main(argv):
    if len(argv) != 5:
        raise SystemExit(__doc__.splitlines()[2])
    record_path, catalog_path, manifest_path, outdir = map(Path, argv[1:])
    projection = json.loads(read_bytes(record_path))
    catalog = json.loads(read_bytes(catalog_path))
    manifest = json.loads(read_bytes(manifest_path))
    wanted = {p["id"] for p in catalog.get("projects", [])
              if isinstance(p, dict) and p.get("category") == "creation"}
    files = {}
    for project in manifest.get("projects", []):
        if isinstance(project, dict) and project.get("id") in wanted:
            for rel in project.get("files", []):
                files[rel] = read_bytes(ROOT / rel)
    contents = assemble(projection, catalog, files)  # refuses before any write

    tmp = outdir.with_name(outdir.name + f".tmp-{os.getpid()}")
    if tmp.exists():
        shutil.rmtree(tmp)
    try:
        for rel, body in sorted(contents.items()):
            dest = tmp / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
        if outdir.exists():
            old = outdir.with_name(outdir.name + f".old-{os.getpid()}")
            os.rename(outdir, old)
            try:
                os.rename(tmp, outdir)
            except OSError:
                os.rename(old, outdir)
                raise
            shutil.rmtree(old)
        else:
            os.rename(tmp, outdir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    index = contents["index.html"]
    print(json.dumps({"files": len(contents),
                      "bytes": sum(len(b) for b in contents.values()),
                      "index_sha256": hashlib.sha256(index).hexdigest(),
                      "index_bytes": len(index)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
