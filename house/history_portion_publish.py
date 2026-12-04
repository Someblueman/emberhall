"""Incremental, opt-in publisher adapter for independent public history portions.

The caller serializes access to the private cache (publish holds publisher.lock).
This cache is a trusted private optimization, not an authenticated journal.
No active runtime or public ref is changed by this module's measurement CLI.
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import sys
import tempfile
import time

from .history_portions import Archive, HISTORY_CONTRACT_VERSION, MAX_COMPRESSED, MAX_FRAMES, MAX_LISTING, _validate_file, json_bytes, validate_listing
from .public_history import join_parts, sealed_node_bytes

CACHE_VERSION = 2
CACHE_NAME = re.compile(r"[0-9a-f]{64}\.(?:entry\.json|json\.gz)\Z")
RETAINED_INDEX = "history-portions-retained.json"
LISTING_PATH = re.compile(r"history-portion-listings/[0-9a-f]{64}\.json\Z")
RETAINED_BYTES = 32_000_000
RETAINED_LISTINGS = 16


def node_fingerprints(nodes):
    """Merkle fingerprints bind descendants, independent of global node IDs."""
    hashes = []
    for node in nodes:
        def value(item):
            return {"digest": hashes[item["ref"]]} if isinstance(item, dict) else item

        if isinstance(node, list) and len(node) == 1 and isinstance(node[0], list):
            representation = ["concat", [hashes[ref] for ref in node[0]]]
        elif isinstance(node, list):
            representation = ["list", [value(item) for item in node]]
        else:
            representation = ["object", [[key, value(item)] for key, item in node.items()]]
        hashes.append(hashlib.sha256(json_bytes(representation)).hexdigest())
    return hashes


def atomic_write(path, body):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".portion-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(body)
            stream.flush()
            os.chmod(temporary, 0o600)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class CachedArchive(Archive):
    def __init__(self, wire, parts, cache, codec_identity):
        super().__init__(wire, parts)
        if not isinstance(codec_identity, str) or not codec_identity:
            raise ValueError("Missing codec identity")
        self.cache = Path(cache)
        self.cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.codec_identity = codec_identity
        self.fingerprints = node_fingerprints(self.nodes)
        self.paths = {}
        self.stats = {"encoded": 0, "cache_hits": 0, "cache_repairs": 0}

    def portion(self, first, stop):
        if (type(first) is not int or type(stop) is not int or not 0 <= first < stop <= len(self.frames)
                or stop - first > MAX_FRAMES):
            raise ValueError("Invalid portion interval")
        # The changing tail is never cached. At most one new full block is
        # created for each 256 appended frames, not one cache entry per event.
        complete = stop <= len(self.frames) // MAX_FRAMES * MAX_FRAMES
        key = hashlib.sha256(json_bytes({
            "version": CACHE_VERSION, "codec": self.codec_identity,
            "frames": [self.fingerprints[frame["ref"]] for frame in self.frames[first:stop]],
        })).hexdigest()
        entry_path = self.cache / f"{key}.entry.json"
        body_path = self.cache / f"{key}.json.gz"
        existed = entry_path.exists() or body_path.exists()
        if complete and existed:
            try:
                if entry_path.stat().st_size > 4096 or body_path.stat().st_size > MAX_COMPRESSED:
                    raise ValueError("Oversized cache file")
                saved = json.loads(entry_path.read_bytes())
                entry = saved["entry"]
                envelope = {"version": saved["version"], "key": saved["key"], "entry": entry}
                if hashlib.sha256(json_bytes(envelope)).hexdigest() != saved.get("checksum"):
                    raise ValueError("Corrupt cache descriptor")
                _validate_file(entry)
                if (saved["key"] != key or saved["version"] != CACHE_VERSION or
                        type(entry.get("first")) is not int or type(entry.get("last")) is not int or
                        (entry["first"], entry["last"]) != (first + 1, stop)):
                    raise ValueError("Wrong cache binding")
                body = body_path.read_bytes()
                if len(body) != entry["bytes"] or hashlib.sha256(body).hexdigest() != entry["sha256"]:
                    raise ValueError("Corrupt cached portion")
                self.paths[(first + 1, stop)] = (entry_path.name, body_path.name)
                self.stats["cache_hits"] += 1
                return entry, body
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                self.stats["cache_repairs"] += 1
        entry, body = super().portion(first, stop)
        self.stats["encoded"] += 1
        if complete:
            atomic_write(body_path, body)
            envelope = {"version": CACHE_VERSION, "key": key, "entry": entry}
            atomic_write(entry_path, json_bytes({**envelope, "checksum": hashlib.sha256(json_bytes(envelope)).hexdigest()}))
            self.paths[(first + 1, stop)] = (entry_path.name, body_path.name)
        return entry, body

    def prune(self, listing):
        # Only this adapter's strict key-named files, after a successful export.
        # An exception never destroys the previous cache generation.
        used = {name for entry in listing["portions"] for name in self.paths.get((entry["first"], entry["last"]), ())}
        for path in self.cache.iterdir():
            if CACHE_NAME.fullmatch(path.name) and path.name not in used and path.is_file():
                path.unlink()


def with_public_nodes(wire, nodes):
    """Reuse the publisher's public node cache, verifying its public byte seals.

    The persistent cache omits the temporary metadata/root tail. Avoid parsing
    the sealed parts into a second copy of the entire node table. Hashing each
    seal and checking the overlap prevents mixing two cache/publication inputs.
    """
    if wire.get("version") != 4 or not isinstance(nodes, list) or not isinstance(wire.get("parts"), list) or not isinstance(wire.get("nodes"), list):
        raise ValueError("Invalid cached public node input")
    offset = 0
    for part in wire["parts"]:
        count = part.get("nodes")
        if type(count) is not int or count < 0 or offset + count > len(nodes):
            raise ValueError("Cached public nodes do not cover sealed parts")
        # The original writer uses ASCII JSON escapes for its sealed parts.
        body = sealed_node_bytes(nodes[offset:offset + count])
        if hashlib.sha256(body).hexdigest() != part.get("sha256"):
            raise ValueError("Cached public nodes do not match a sealed part")
        offset += count
    overlap = len(nodes) - offset
    if (overlap > len(wire["nodes"])
            or sealed_node_bytes(nodes[offset:]) != sealed_node_bytes(wire["nodes"][:overlap])):
        raise ValueError("Cached public tail does not match publication")
    return {"version": 4, "parts": [], "nodes": [*nodes, *wire["nodes"][overlap:]], "root": wire["root"]}


def portion_files(history_body, parts, cache, *, codec_identity, public_nodes=None, overhead=0,
                  bounded_runs=False, history_contract=True, run_generation=None):
    """Prepare an entire public tree fragment; never publish a partial listing.

    Overhead reserves cold-visit bytes for the companion bundle and extra
    transfer, so portions split finer and the complete visit fits the ceiling.
    """
    wire = json.loads(history_body)
    if public_nodes is not None:
        wire = with_public_nodes(wire, public_nodes)
    return portion_files_from_wire(wire, parts, cache, codec_identity=codec_identity,
                                   overhead=overhead, bounded_runs=bounded_runs, history_contract=history_contract,
                                   run_generation=run_generation)


def portion_files_from_wire(wire, parts, cache, *, codec_identity, overhead=0,
                             bounded_runs=False, history_contract=True, run_generation=None):
    """Use a normalized wire already verified by the ranged publisher."""
    files = {}
    run_transfer = 0
    if bounded_runs:
        from . import history_runs
        wire, files = history_runs.prepare({**join_parts(wire, parts), "parts": []}, Path(cache).parent, codec_identity)
        path = next(path for path in files if path.endswith(".json"))
        if history_contract:
            path, run_generation = history_runs.bind_directory(files, path, run_generation)
        directory = files[path]
        pages = json.loads(directory)["pages"]
        if pages:
            run_transfer = len(directory) + max(row[2] for row in pages)

    def reserve(first, stop):
        base = overhead(first, stop) if callable(overhead) else overhead
        return base + run_transfer

    archive = CachedArchive(wire, parts, cache, codec_identity)
    version = 1
    if bounded_runs:
        version = HISTORY_CONTRACT_VERSION if history_contract else 2
    listing = archive.export(files.__setitem__, overhead=reserve if run_transfer else overhead,
                             version=version, run_generation=run_generation if bounded_runs and history_contract else None)
    files["history-portions.json"] = json_bytes(listing)
    archive.prune(listing)
    if bounded_runs:
        archive.stats["run_transfer"] = run_transfer
    return files, archive.stats


def retain_listings(contents, read_previous, *, max_bytes=RETAINED_BYTES, max_listings=RETAINED_LISTINGS):
    """Retain complete prior snapshots within a bounded extra-byte allowance.

    read_previous(path, limit) must refuse oversized blobs before reading them.
    Shared immutable portions already in the current tree cost no extra bytes.
    Missing, corrupt or too-expensive old snapshots are omitted as a whole;
    clients must refresh an expired listing, never mix its surviving pieces.
    """
    if type(max_bytes) is not int or max_bytes < 2 or type(max_listings) is not int or not 0 <= max_listings <= RETAINED_LISTINGS:
        raise ValueError("Invalid retention allowance")
    current = contents["history-portions.json"]
    candidates = [(None, current)]
    previous = read_previous("history-portions.json", MAX_LISTING)
    if previous is not None:
        candidates.append((None, previous))
    old_index = read_previous(RETAINED_INDEX, 16_384)
    if old_index is not None:
        try:
            paths = json.loads(old_index)
            if isinstance(paths, list):
                for path in paths[:RETAINED_LISTINGS]:
                    if isinstance(path, str) and LISTING_PATH.fullmatch(path):
                        candidates.append((path, None))
        except (ValueError, TypeError):
            pass
    retained, seen, charged = [], set(), 0
    verified = {}
    for expected_path, body in candidates:
        if len(retained) >= max_listings:
            break
        if body is None:
            body = read_previous(expected_path, MAX_LISTING)
        if body is None or len(body) > MAX_LISTING:
            continue
        path = f"history-portion-listings/{hashlib.sha256(body).hexdigest()}.json"
        if path in seen or (expected_path is not None and expected_path != path):
            continue
        seen.add(path)
        try:
            listing = json.loads(body)
            entries = validate_listing(listing, listing["identity"])
        except (ValueError, KeyError, TypeError, AttributeError):
            if body is current:
                raise ValueError("Invalid current portion listing")
            continue
        additions = {path: body}
        index_size = len(json_bytes([*retained, path]))
        valid = True
        for entry in [listing["metadata"], *entries]:
            target = entry["path"]
            data = contents.get(target)
            if data is None:
                data = additions.get(target)
            if data is None:
                if charged + sum(map(len, additions.values())) + entry["bytes"] + index_size > max_bytes:
                    valid = False
                    break
                data = read_previous(target, entry["bytes"])
                if data is not None:
                    additions[target] = data
            if data is None:
                valid = False
                break
            if target not in verified:
                verified[target] = (len(data), hashlib.sha256(data).hexdigest())
            if verified[target] != (entry["bytes"], entry["sha256"]):
                valid = False
                break
        extra = sum(len(data) for name, data in additions.items() if name not in contents)
        if not valid and body is current:
            raise ValueError("Current listing has missing or corrupt companions")
        if valid and charged + extra + index_size <= max_bytes:
            contents.update(additions)
            charged += extra
            retained.append(path)
    index_body = json_bytes(retained)
    contents[RETAINED_INDEX] = index_body
    return {"retained_listings": len(retained), "extra_bytes": charged + len(index_body)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Existing extracted public tree")
    parser.add_argument("--cache", type=Path, required=True, help="Private local cache directory")
    parser.add_argument("--repeat", type=int, default=2, choices=range(1, 5))
    parser.add_argument("--reuse-nodes", action="store_true", help="Model the publisher's already loaded public node cache")
    args = parser.parse_args()
    body = (args.archive / "history.json").read_bytes()
    codec_identity = hashlib.sha256(Path(__file__).read_bytes() + Path(__file__).with_name("history_portions.py").read_bytes()).hexdigest()
    nodes = None
    prepared = time.monotonic()
    if args.reuse_nodes:
        nodes = join_parts(json.loads(body), lambda path: (args.archive / path).read_bytes())["nodes"]
    prepared = time.monotonic() - prepared
    reports = []
    for _ in range(args.repeat):
        started = time.monotonic()
        files, stats = portion_files(body, lambda path: (args.archive / path).read_bytes(), args.cache,
                                     codec_identity=codec_identity, public_nodes=nodes)
        listing = json.loads(files["history-portions.json"])
        reports.append({**stats, "seconds": round(time.monotonic() - started, 3),
                        "companions": len(files) - 1, "bytes": sum(map(len, files.values())),
                        "listing_sha256": hashlib.sha256(files["history-portions.json"]).hexdigest(),
                        "frames": listing["identity"]["total_frames"]})
        del files
        gc.collect()
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps({"runs": reports, "public_nodes_prepare_seconds": round(prepared, 3),
                      "python_peak_rss_bytes": peak if sys.platform == "darwin" else peak * 1024}, indent=2))


if __name__ == "__main__":
    main()
