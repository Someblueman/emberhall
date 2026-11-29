#!/usr/bin/env python3
"""Offline representation experiment; reads local public Git objects, never publishes.

This is not a visitor loader. Full decoding is deliberately the equality oracle.
"""
from __future__ import annotations

import argparse
import bisect
import gzip
import hashlib
import json
import re
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from house.public_history import decode, encode, join_parts


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def reference(value, upper):
    if (not isinstance(value, dict) or set(value) != {"ref"}
            or type(value["ref"]) is not int or not 0 <= value["ref"] < upper):
        raise ValueError("Invalid backward reference")
    return value["ref"]


def sequence_refs(nodes, value):
    """Read encoded frame-list leaves without resolving any frame contents."""
    index = reference(value, len(nodes))
    node = nodes[index]
    if not isinstance(node, list):
        raise ValueError("Expected frame list")
    if len(node) == 1 and isinstance(node[0], list):
        result = []
        for child in node[0]:
            reference({"ref": child}, index)
            result.extend(sequence_refs(nodes, {"ref": child}))
        return result
    for item in node:
        reference(item, index)
    return node


def moment_projection(full, index):
    """Keep all public envelope fields and only the selected frame's scar catalogue."""
    if type(index) is not int or not 0 <= index < len(full["frames"]):
        raise ValueError("Moment outside archive")
    frame = full["frames"][index]
    return {**full, "frames": [frame],
            "scars": {scar["id"]: full["scars"][scar["id"]] for scar in frame["scars"]}}


def dependency_portion(wire, indices):
    """Copy reachable nodes into an independent DAG, preserving backward order."""
    nodes = wire["nodes"]
    root_index = reference(wire["root"], len(nodes))
    root = nodes[root_index]
    frames = sequence_refs(nodes, root["frames"])
    if not indices or any(type(index) is not int or not 0 <= index < len(frames) for index in indices):
        raise ValueError("Moment outside archive")
    frame_refs = [frames[index] for index in indices]
    # Read only this frame's scar membership, without decoding all nodes.
    def resolve(value, upper):
        if not isinstance(value, dict):
            return value
        ref = reference(value, upper)
        node = nodes[ref]
        if isinstance(node, list) and len(node) == 1 and isinstance(node[0], list):
            return [item for child in node[0] for item in resolve({"ref": child}, ref)]
        if isinstance(node, list):
            return [resolve(child, ref) for child in node]
        if isinstance(node, dict):
            return {key: resolve(child, ref) for key, child in node.items()}
        raise ValueError("Invalid node")

    scars = {}
    for frame_ref in frame_refs:
        raw_frame = nodes[reference(frame_ref, root_index)]
        scars.update({scar["id"]: scar for scar in resolve(raw_frame["scars"], frame_ref["ref"])})
    scars_raw = nodes[reference(root["scars"], root_index)]
    scar_refs = {scar["id"]: scars_raw[scar["id"]] for scar in scars.values()}
    seeds = {key: value for key, value in root.items() if key not in {"frames", "scars"}}
    reachable = set()

    def visit(value, upper):
        if not isinstance(value, dict):
            if isinstance(value, list):
                raise ValueError("Unexpected inline container")
            return
        ref = reference(value, upper)
        if ref in reachable:
            return
        node = nodes[ref]
        if isinstance(node, list) and len(node) == 1 and isinstance(node[0], list):
            for child in node[0]:
                visit({"ref": child}, ref)
        elif isinstance(node, (dict, list)):
            for child in (node.values() if isinstance(node, dict) else node):
                visit(child, ref)
        else:
            raise ValueError("Invalid node")
        reachable.add(ref)

    for value in [*seeds.values(), *frame_refs, *scar_refs.values()]:
        visit(value, root_index)
    ordered = sorted(reachable)
    mapping = {old: new for new, old in enumerate(ordered)}

    def remap(value):
        return {"ref": mapping[value["ref"]]} if isinstance(value, dict) else value

    out = []
    for old in ordered:
        node = nodes[old]
        if isinstance(node, list) and len(node) == 1 and isinstance(node[0], list):
            out.append([[mapping[child] for child in node[0]]])
        elif isinstance(node, list):
            out.append([remap(child) for child in node])
        else:
            out.append({key: remap(value) for key, value in node.items()})
    frames_ref = {"ref": len(out)}
    out.append([remap(frame_ref) for frame_ref in frame_refs])
    scars_ref = {"ref": len(out)}
    out.append({key: remap(value) for key, value in scar_refs.items()})
    out.append({**{key: remap(value) for key, value in seeds.items()},
                "frames": frames_ref, "scars": scars_ref})
    return {"version": 4, "parts": [], "nodes": out, "root": {"ref": len(out)-1}}, ordered


def dependency_moment(wire, index):
    return dependency_portion(wire, [index])


def blocks(nodes, target):
    """Deterministic node-range blocks, including JSON array punctuation."""
    result, start, size = [], 0, 2
    for index, node in enumerate(nodes):
        length = len(packed(node)) + (index > start)
        if size + length > target and index > start:
            result.append((start, index, len(packed(nodes[start:index]))))
            start, size = index, 2
            length = len(packed(node))
        size += length
    if start < len(nodes):
        result.append((start, len(nodes), len(packed(nodes[start:]))))
    return result


def block_cost(ranges, reachable):
    ends = [end for _, end, _ in ranges]
    selected = {bisect.bisect_right(ends, index) for index in reachable}
    return {"requests": len(selected), "bytes": sum(ranges[i][2] for i in selected)}


def git(repository, spec):
    return subprocess.check_output(["git", "-C", str(repository), "show", spec])


def probe(repository, publication):
    if not re.fullmatch(r"[0-9a-f]{40}", publication):
        raise ValueError("Pin a full local publication commit before probing")
    started = time.monotonic()
    body = git(repository, publication + ":history.json")
    listing = json.loads(body)
    parts = {part["path"]: git(repository, publication + ":" + part["path"])
             for part in listing["parts"]}
    wire = join_parts(listing, parts)  # verifies each sealed hash and count
    full = decode(listing, parts)
    if len(full["frames"]) < 50000:
        raise ValueError("Comparison requires an existing prefix of at least 50000 frames")
    oracle_seconds = time.monotonic() - started
    ranges = {str(size): blocks(wire["nodes"], size) for size in (65536, 262144)}
    sealed, offset = [], 0
    for part in listing["parts"]:
        sealed.append((offset, offset+part["nodes"], len(parts[part["path"]])))
        offset += part["nodes"]
    sealed.append((offset, len(wire["nodes"]), len(body)))
    rows = []
    for index in (0, len(full["frames"])//2, len(full["frames"])-1):
        start = time.monotonic()
        expected = moment_projection(full, index)
        independent = encode(expected, chunked=True)
        candidate, reachable = dependency_moment(wire, index)
        if not decode(independent) == expected == decode(candidate):
            raise ValueError("Selected projection differs from full decoder")
        if (packed(independent) != packed(encode(expected, chunked=True)) or
                packed(candidate) != packed(dependency_moment(wire, index)[0])):
            raise ValueError("Nondeterministic representation")
        raw, compact = packed(independent), packed(candidate)
        rows.append({"sequence": expected["frames"][0]["seq"], "equal": True,
                     "independent_bytes": len(raw), "independent_gzip_bytes": len(gzip.compress(raw, mtime=0)),
                     "reachable_bytes": len(compact), "reachable_nodes": len(reachable),
                     "reachable_sha256": hashlib.sha256(compact).hexdigest(),
                     "existing_parts": block_cost(sealed, reachable),
                     "indexed_blocks": {size: block_cost(value, reachable) for size, value in ranges.items()},
                     "seconds": round(time.monotonic()-start, 3)})
    portions = []
    for index in (0, len(full["frames"])//2, len(full["frames"])-1):
        start = time.monotonic()
        first = (index // 128) * 128
        indices = list(range(first, min(first+128, len(full["frames"]))))
        candidate, _ = dependency_portion(wire, indices)
        decoded = decode(candidate)
        expected_frames = [full["frames"][i] for i in indices]
        expected_scars = {scar["id"]: full["scars"][scar["id"]]
                          for frame in expected_frames for scar in frame["scars"]}
        if decoded != {**full, "frames": expected_frames, "scars": expected_scars}:
            raise ValueError("Portion differs from full decoder")
        raw = packed(candidate)
        portions.append({"first": expected_frames[0]["seq"], "last": expected_frames[-1]["seq"],
                         "equal": True, "bytes": len(raw),
                         "gzip_bytes": len(gzip.compress(raw, mtime=0)),
                         "seconds": round(time.monotonic()-start, 3)})
    return {"publication": publication, "journal_head": full["journal_head"],
            "source_head": full["source_head"], "frames": len(full["frames"]),
            "publication_bytes": len(body)+sum(map(len, parts.values())),
            "listing_bytes": len(body), "full_nodes": len(wire["nodes"]),
            "oracle_seconds": round(oracle_seconds, 3),
            "block_publication_bytes": {size: sum(r[2] for r in value) for size, value in ranges.items()},
            "visits": rows, "portions_128": portions,
            "limits": "Offline sample; no browser heap/timing, full independent archive size, reducers, seek listing or production loader acceptance."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, required=True)
    parser.add_argument("--publication", required=True, help="Pinned local public commit")
    args = parser.parse_args()
    print(json.dumps(probe(args.repository, args.publication), indent=2))
