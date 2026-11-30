"""Assemble one preview publication around the Python first page.

Pure component: the caller supplies one verified public projection, its
committed catalog and the publication files as ``{path: bytes}``. Every
creation destination named by the first page must exist among those files
or assembly refuses and returns nothing, so a caller that writes only a
successful result keeps its last valid publication. No filesystem, journal,
process or network operation happens here; the live renderer (house.js) is
not part of the result.
"""
from __future__ import annotations

import hashlib
import json

from house import first_page, first_page_scene

MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_PUBLICATION_BYTES = 64 * 1024 * 1024
RESERVED = ("index.html", "first-page.json", "projects.json")


def _check_files(files):
    if not isinstance(files, dict):
        raise ValueError("Expected publication files as a mapping")
    checked = {}
    total = 0
    for path, body in files.items():
        parts = path.split("/") if isinstance(path, str) else []
        if (not parts or path in RESERVED or path.startswith("/")
                or any(not part or part in (".", "..") or "\\" in part for part in parts)):
            raise ValueError(f"Unsafe or reserved publication path: {path!r}")
        if not isinstance(body, (bytes, bytearray)):
            raise ValueError(f"Publication file is not bytes: {path}")
        body = bytes(body)
        if len(body) > MAX_FILE_BYTES:
            raise ValueError(f"Publication file exceeds byte budget: {path}")
        total += len(body)
        if total > MAX_PUBLICATION_BYTES:
            raise ValueError("Publication exceeds byte budget")
        checked[path] = body
    return checked


def _destination(href):
    return href + "index.html" if href.endswith("/") else href


def assemble(projection, catalog, files):
    """Return the preview publication contents, or raise ``ValueError``.

    The first page is rendered from the projection's single recorded
    identity. Each selected creation href (a directory href resolves to
    its ``index.html``) must be present in ``files``; all supplied files
    are carried into the publication unchanged, as the publisher carries
    its contents mapping. Inputs are never mutated and no partial
    publication is produced on refusal.
    """
    checked = _check_files(files)
    model = first_page.select(projection, catalog)
    destinations = []
    missing = []
    for creation in model["creations"]:
        dest = _destination(creation["href"])
        if dest not in checked:
            missing.append(dest)
            continue
        body = checked[dest]
        destinations.append({"id": creation["id"], "href": creation["href"],
                             "file": dest, "bytes": len(body),
                             "sha256": hashlib.sha256(body).hexdigest()})
    if missing:
        raise ValueError("Creation destinations missing from publication: "
                         + ", ".join(sorted(missing)[:20]))
    index = first_page_scene.render(projection, catalog).encode("utf-8")
    manifest = {
        "version": 1,
        "house_id": model["house_id"],
        "journal_head": model["journal_head"],
        "source_head": model["source_head"],
        "seq": model["seq"],
        "recorded": model["recorded"],
        "counts": {key: len(model[key]) for key in
                   ("rooms", "residents", "tasks", "projects", "creations")},
        "destinations": destinations,
        "index": {"bytes": len(index), "sha256": hashlib.sha256(index).hexdigest()},
    }
    contents = dict(checked)
    contents["projects.json"] = json.dumps(
        catalog, separators=(",", ":"), sort_keys=True, ensure_ascii=False).encode("utf-8")
    contents["first-page.json"] = json.dumps(
        manifest, separators=(",", ":"), sort_keys=True, ensure_ascii=False).encode("utf-8")
    contents["index.html"] = index
    return contents
