#!/usr/bin/env python3
"""Prepare two disposable, offline copies of a Gallery keyboard visit."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures/gallery-exhibit-rehearsal"
COMMON = "7e8531d38267fe17bb90065b4e3f182faca027f2"
HANDLERS = {
    "before": ("58497241356d47e2a54008bd6994f81b3a036bd6",
               "73bf5124fd90a634b3b79f38c6287f7b981c36b4deb6fad41baacc04477613e1"),
    "after": ("3beea2c9fa0780f28e1228dc2f549c798533124d",
              "85d2cb45477677201ab550514082f1c7e995e5508c986d83b1a8e8a37cef2f09"),
}
SITE_ASSETS = (
    "index.html", "house.css", "house.js", "archive-room.js",
    "study-room.js", "dom-patch.js", "emberhall.svg",
)
FRONT_PAGE_MEDIA = (
    "projects/lantern-loop/lantern-loop.mp4", "projects/lantern-loop/gallery-preview.svg",
)


def digest(body):
    return hashlib.sha256(body).hexdigest()


def source(revision, path):
    result = subprocess.run(
        ["git", "-C", str(ROOT), "show", f"{revision}:{path}"],
        capture_output=True, check=False,
    )
    if result.returncode or not result.stdout:
        raise ValueError(f"Missing local Git asset {revision}:{path}")
    return result.stdout


def startup_companions(publication):
    identity = {key: publication[key] for key in ("house_id", "journal_head", "source_head")}
    sequence = publication["history"]["last_sequence"]
    projects = publication["frames"][0]["shelf"]["projects"]
    completions = [[0, entry["idea"]] for entry in projects if entry["status"] == "done"]
    contents = {
        "rooms": {"task_order": [], "tasks": {}},
        "summary": {"activity": [], "growth": [], "completions": completions},
    }
    assets = {}
    seals = []
    for kind, fields in contents.items():
        decoded = json.dumps(dict(version=1, **identity, sequences=[sequence], **fields)).encode()
        compressed = gzip.compress(decoded, mtime=0)
        checksum = digest(compressed)
        path = f"history/{kind}-{checksum}.json.gz"
        assets[path] = compressed
        seals.append([checksum, len(compressed), len(decoded)])
    listing = dict(version=2, **identity, last_sequence=sequence,
                   ranges=[[sequence, *seals]])
    assets["history-companion-ranges.json"] = json.dumps(listing).encode()
    return assets


def prepare(parent):
    snapshot = (FIXTURE / "current.json").read_bytes()
    catalog = (FIXTURE / "creations.json").read_bytes()
    publication = json.loads(snapshot)
    head = {key: publication[key] for key in ("journal_head", "source_head")}
    project = json.loads(catalog)["projects"][0]
    assets = {name: source(COMMON, f"site/{name}") for name in SITE_ASSETS}
    for path in (*project["files"], *FRONT_PAGE_MEDIA):
        assets[path] = source(COMMON, path)
    assets.update({
        "current.json": snapshot,
        "projects.json": catalog,
        "head.json": (json.dumps(head, indent=2) + "\n").encode(),
        "steps.json": (FIXTURE / "steps.json").read_bytes(),
    })
    assets.update(startup_companions(publication))
    handlers = {}
    for variant, (revision, expected) in HANDLERS.items():
        body = source(revision, "site/gallery-room.js")
        if digest(body) != expected:
            raise ValueError(f"Unexpected Gallery handler bytes for {variant}")
        handlers[variant] = body

    parent.mkdir(parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="gallery-exhibit-", dir=parent))
    for variant, handler in handlers.items():
        for name, body in {**assets, "gallery-room.js": handler}.items():
            path = output / variant / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
    report = {
        "common_source_revision": COMMON,
        "shared_sha256": {name: digest(body) for name, body in sorted(assets.items())},
        "gallery_handlers": {
            variant: {"source_revision": revision, "sha256": expected}
            for variant, (revision, expected) in HANDLERS.items()
        },
    }
    (output / "provenance.json").write_text(json.dumps(report, indent=2) + "\n")
    return output.relative_to(ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        print(prepare(ROOT / "build"))
    except (OSError, ValueError, KeyError, IndexError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
