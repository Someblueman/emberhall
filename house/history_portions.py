"""Experimental independent portions of the existing public projection.

No journal access or publisher activation. Inputs must already be public.
The listing binds immutable frame portions and a separate metadata companion.
Readers combine both into the original projection with a selected frame range.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import zlib

from .public_history import decode, join_parts

HISTORY_CONTRACT_VERSION = 3
MAX_COMPRESSED = 3_500_000
MAX_DECODED = 32_000_000
MAX_LISTING = 500_000
MAX_VISIT = 6_000_000
MAX_FRAMES = 256
MAX_SLOTS = 2_000_000
MAX_NODES = 100_000
REPACK_MIN_BYTES = 1_600_000
PATH = re.compile(r"history-portions/[0-9a-f]{64}\.json\.gz\Z")


def json_bytes(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8", "backslashreplace")


def decoded_work(wire):
    """Bound container allocation before the shared decoder expands concat nodes.

    Serialized bytes alone do not bound a DAG: repeated concatenations can
    describe exponentially long lists. Slots count all decoded list members
    and object properties, including intermediate concat arrays.
    """
    nodes = wire.get("nodes")
    if wire.get("version") != 4 or wire.get("parts") != [] or not isinstance(nodes, list) or len(nodes) > MAX_NODES:
        raise ValueError("Invalid or oversized portion node table")
    lengths = []
    total = 0
    for i, node in enumerate(nodes):
        concat = isinstance(node, list) and len(node) == 1 and isinstance(node[0], list)
        if concat:
            refs = node[0]
            if not refs or any(type(ref) is not int or not 0 <= ref < i or lengths[ref] is None for ref in refs):
                raise ValueError("Invalid concatenation")
            size = sum(lengths[ref] for ref in refs)
        elif isinstance(node, (dict, list)):
            for item in (node.values() if isinstance(node, dict) else node):
                if isinstance(item, dict):
                    ref = item.get("ref")
                    if set(item) != {"ref"} or type(ref) is not int or not 0 <= ref < i:
                        raise ValueError("Invalid reference")
                elif isinstance(item, list):
                    raise ValueError("Inline container")
            size = len(node)
        else:
            raise ValueError("Invalid node")
        total += size
        if total > MAX_SLOTS:
            raise ValueError("Portion exceeds decoded allocation budget")
        lengths.append(size if isinstance(node, list) else None)
    return total


class Archive:
    """Select reachable DAG nodes without decoding every historical frame."""

    def __init__(self, wire, parts=None):
        if wire.get("version") != 4:
            raise ValueError("Portions require version-4 public history")
        joined = join_parts(wire, parts)
        self.nodes = joined["nodes"]
        self.children = []
        for i, node in enumerate(self.nodes):
            concat = isinstance(node, list) and len(node) == 1 and isinstance(node[0], list)
            if concat:
                refs = node[0]
                if not refs:
                    raise ValueError("Empty concatenation")
            elif isinstance(node, (dict, list)):
                refs = []
                for item in (node.values() if isinstance(node, dict) else node):
                    if isinstance(item, dict):
                        if set(item) != {"ref"}:
                            raise ValueError("Invalid reference")
                        refs.append(item["ref"])
                    elif isinstance(item, list):
                        raise ValueError("Inline container")
            else:
                raise ValueError("Invalid node")
            if any(type(ref) is not int or not 0 <= ref < i for ref in refs):
                raise ValueError("References must point backwards")
            if concat and any(not isinstance(self.nodes[ref], list) for ref in refs):
                raise ValueError("Concatenation requires lists")
            self.children.append(refs)
        ref = joined.get("root")
        if not isinstance(ref, dict) or set(ref) != {"ref"} or type(ref["ref"]) is not int or not 0 <= ref["ref"] < len(self.nodes):
            raise ValueError("Invalid root")
        self.root = self.nodes[ref["ref"]]
        if not isinstance(self.root, dict) or self.root.get("version") != 1:
            raise ValueError("Invalid projection")
        self.frames = self._list(self.root["frames"])
        self.sequences = [self.nodes[entry["ref"]]["seq"] for entry in self.frames]
        if not self.sequences or any(type(seq) is not int or seq != i + 1 for i, seq in enumerate(self.sequences)):
            raise ValueError("Expected complete contiguous public history")
        self.identity = {key: self.root[key] for key in ("house_id", "journal_head", "source_head")}
        if any(not isinstance(value, str) for value in self.identity.values()):
            raise ValueError("Invalid publication identity")
        self.identity.update(total_frames=len(self.frames), first_sequence=1, last_sequence=self.sequences[-1])

    def _list(self, reference):
        node = self.nodes[reference["ref"]]
        if not isinstance(node, list):
            raise ValueError("Expected frame list")
        if len(node) == 1 and isinstance(node[0], list):
            return [item for ref in node[0] for item in self._list({"ref": ref})]
        if any(not isinstance(item, dict) or set(item) != {"ref"} for item in node):
            raise ValueError("Invalid frame reference")
        return node

    def reachable(self, first, stop):
        """Zero-based half-open frame selection, without publication metadata."""
        if type(first) is not int or type(stop) is not int or not 0 <= first < stop <= len(self.frames):
            raise ValueError("Invalid portion interval")
        todo = [item["ref"] for item in self.frames[first:stop]]
        return self._closure(todo)

    def _closure(self, todo):
        seen = set()
        while todo:
            ref = todo.pop()
            if ref not in seen:
                seen.add(ref)
                todo.extend(self.children[ref])
        return seen

    def portion(self, first, stop):
        if stop - first > MAX_FRAMES:
            raise ValueError("Too many frames in one portion")
        ids = self.reachable(first, stop)
        root = {"version": 1}
        return self._file(ids, root, self.frames[first:stop], {"first": first + 1, "last": stop})

    def metadata(self):
        root = {key: item for key, item in self.root.items() if key != "frames"}
        ids = self._closure([item["ref"] for item in root.values() if isinstance(item, dict)])
        return self._file(ids, root, None, {})

    def _file(self, ids, root, frames, bounds):
        ids = sorted(ids)
        wire = self._wire(ids, root, frames)
        slots = decoded_work(wire)
        body = json_bytes(wire)
        compressed = gzip.compress(body, mtime=0)
        if frames is not None and len(frames) > 1 and len(compressed) >= REPACK_MIN_BYTES:
            grouped = json_bytes(self._wire(self._group_by_shape(ids), root, frames))
            if len(grouped) <= MAX_DECODED:
                packed = gzip.compress(grouped, mtime=0)
                if len(packed) < len(compressed):
                    body, compressed = grouped, packed

        if len(body) > MAX_DECODED or len(compressed) > MAX_COMPRESSED:
            raise ValueError("Portion exceeds byte budget")
        digest = hashlib.sha256(compressed).hexdigest()
        entry = {**bounds, "path": f"history-portions/{digest}.json.gz",
                 "sha256": digest, "bytes": len(compressed), "decoded_bytes": len(body), "slots": slots}
        return entry, compressed

    def _group_by_shape(self, ids):
        # Nodes at the same depth cannot refer to one another. Putting similar
        # objects together within each depth lets gzip reuse nearby field data.
        depth = {}
        for node_id in ids:
            depth[node_id] = 1 + max((depth[ref] for ref in self.children[node_id]), default=-1)
        return sorted(ids, key=lambda node_id: (
            depth[node_id],
            tuple(self.nodes[node_id]) if isinstance(self.nodes[node_id], dict) else (),
        ))

    def _wire(self, ids, root, frames):
        remap = {old: new for new, old in enumerate(ids)}

        def value(item):
            return {"ref": remap[item["ref"]]} if isinstance(item, dict) else item

        nodes = []
        for old in ids:
            node = self.nodes[old]
            if isinstance(node, list) and len(node) == 1 and isinstance(node[0], list):
                nodes.append([[remap[ref] for ref in node[0]]])
            elif isinstance(node, list):
                nodes.append([value(item) for item in node])
            else:
                nodes.append({key: value(item) for key, item in node.items()})
        root = {key: value(item) for key, item in root.items()}
        if frames is not None:
            root["frames"] = {"ref": len(nodes)}
            nodes.append([value(item) for item in frames])
        nodes.append(root)
        return {"version": 4, "parts": [], "nodes": nodes, "root": {"ref": len(nodes) - 1}}

    def export(self, write, *, overhead=0, version=1, run_generation=None):
        """Stream portions to write(path, bytes); fail rather than omit a field.

        The optional overhead reserves cold-visit bytes that a first visit also
        downloads alongside this listing: the companion bundle and any extra
        transfer. A callable can reserve bytes for a zero-based frame interval
        when that transfer varies with the selected moment.
        """
        def budget(first, stop):
            reserve = overhead(first, stop) if callable(overhead) else overhead
            if type(reserve) is not int or reserve < 0:
                raise ValueError("Invalid transfer reserve")
            return MAX_VISIT - MAX_LISTING - reserve

        if not callable(overhead) and budget(0, len(self.frames)) <= 0:
            raise ValueError("Transfer reserve exceeds cold-visit budget")
        entries = []
        metadata, metadata_body = self.metadata()

        def emit(first, stop):
            available = budget(first, stop)
            try:
                if available <= metadata["bytes"]:
                    raise ValueError("Portion exceeds byte budget")
                entry, body = self.portion(first, stop)
                # Reserve the listing allowance and caller overhead before choosing sizes.
                if (entry["bytes"] + metadata["bytes"] > available or
                        entry["decoded_bytes"] + metadata["decoded_bytes"] > MAX_DECODED or
                        entry["slots"] + metadata["slots"] > MAX_SLOTS):
                    raise ValueError("Portion exceeds byte budget")
            except ValueError as error:
                if str(error) not in ("Portion exceeds byte budget", "Portion exceeds decoded allocation budget") or stop - first == 1:
                    raise
                middle = (first + stop) // 2
                emit(first, middle)
                emit(middle, stop)
                return
            write(entry["path"], body)
            entries.append(entry)

        for first in range(0, len(self.frames), MAX_FRAMES):
            emit(first, min(first + MAX_FRAMES, len(self.frames)))
        write(metadata["path"], metadata_body)
        listing = {"version": version, "identity": self.identity, "metadata": metadata, "portions": entries}
        if run_generation is not None:
            listing["run_generation"] = run_generation
        if len(json_bytes(listing)) > MAX_LISTING:
            raise ValueError("Seek listing exceeds byte budget")
        validate_listing(listing, self.identity)
        return listing


def _validate_file(entry):
    if not isinstance(entry, dict) or any(type(entry.get(key)) is not int for key in ("bytes", "decoded_bytes", "slots")):
        raise ValueError("Invalid file bounds")
    if not 0 < entry["bytes"] <= MAX_COMPRESSED or not 0 < entry["decoded_bytes"] <= MAX_DECODED:
        raise ValueError("Portion exceeds byte budget")
    if not 0 < entry["slots"] <= MAX_SLOTS:
        raise ValueError("Portion exceeds decoded allocation budget")
    path = entry.get("path")
    if not isinstance(path, str) or not PATH.fullmatch(path) or path != f"history-portions/{entry.get('sha256')}.json.gz":
        raise ValueError("Invalid immutable portion path")


def validate_listing(listing, identity):
    if (not isinstance(identity, dict) or
            any(not isinstance(identity.get(key), str) for key in ("house_id", "journal_head", "source_head")) or
            any(type(identity.get(key)) is not int for key in ("total_frames", "first_sequence", "last_sequence"))):
        raise ValueError("Invalid expected publication identity")
    if len(json_bytes(listing)) > MAX_LISTING or listing.get("version") not in (1, 2, HISTORY_CONTRACT_VERSION) or listing.get("identity") != identity:
        raise ValueError("Wrong or oversized history listing")
    if "run_generation" in listing:
        generation = listing["run_generation"]
        if (listing["version"] != HISTORY_CONTRACT_VERSION or not isinstance(generation, str)
                or not re.fullmatch(r"[0-9a-f]{64}", generation)):
            raise ValueError("Invalid history run generation")
    entries = listing.get("portions")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Missing history portions")
    _validate_file(listing.get("metadata"))
    next_seq = 1
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Invalid portion entry")
        if any(type(entry.get(key)) is not int for key in ("first", "last", "bytes", "decoded_bytes")):
            raise ValueError("Invalid portion bounds")
        if entry["first"] != next_seq or not entry["first"] <= entry["last"] < next_seq + MAX_FRAMES:
            raise ValueError("History interval gap or overlap")
        _validate_file(entry)
        next_seq = entry["last"] + 1
    if next_seq - 1 != identity.get("total_frames") or identity.get("first_sequence") != 1 or identity.get("last_sequence") != next_seq - 1:
        raise ValueError("Incomplete history listing")
    metadata = listing["metadata"]
    if len(json_bytes(listing)) + metadata["bytes"] + max(item["bytes"] for item in entries) > MAX_VISIT:
        raise ValueError("Cold visit exceeds transfer budget")
    if metadata["decoded_bytes"] + max(item["decoded_bytes"] for item in entries) > MAX_DECODED:
        raise ValueError("Cold visit exceeds decoded transport budget")
    if metadata["slots"] + max(item["slots"] for item in entries) > MAX_SLOTS:
        raise ValueError("Cold visit exceeds decoded allocation budget")
    return entries


def _read_file(entry, load):
    body = load(entry["path"])
    if len(body) != entry["bytes"] or hashlib.sha256(body).hexdigest() != entry["sha256"]:
        raise ValueError("History portion does not match listing")
    unzip = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        raw = unzip.decompress(body, entry["decoded_bytes"] + 1)
    except zlib.error as error:
        raise ValueError("Invalid compressed history") from error
    if len(raw) != entry["decoded_bytes"] or not unzip.eof or unzip.unused_data or unzip.unconsumed_tail:
        raise ValueError("Invalid or oversized decoded history")
    wire = json.loads(raw)
    if decoded_work(wire) != entry["slots"]:
        raise ValueError("Decoded allocation does not match listing")
    return decode(wire)


def read_portion(listing, sequence, identity, load):
    """Reference bounded reader; callers enforce byte limits while fetching.

    No fallback to another moment or publication. A browser must additionally
    cancel stale visits and evict previously decoded portions. The listing's
    hashes bind reusable frame bytes to this publication's metadata.
    """
    entries = validate_listing(listing, identity)
    if type(sequence) is not int or not 1 <= sequence <= identity["total_frames"]:
        raise ValueError("Moment is outside this publication")
    entry = next(item for item in entries if item["first"] <= sequence <= item["last"])
    projection = _read_file(listing["metadata"], load)
    if any(projection.get(key) != identity[key] for key in ("house_id", "journal_head", "source_head")):
        raise ValueError("Mixed history publication")
    selected = _read_file(entry, load)
    if (set(selected) != {"version", "frames"} or type(selected["version"]) is not int or
            type(projection.get("version")) is not int or "frames" in projection):
        raise ValueError("Unexpected portion fields")
    frames = selected.get("frames")
    if (not isinstance(frames, list) or any(not isinstance(frame, dict) or type(frame.get("seq")) is not int for frame in frames) or
            [frame["seq"] for frame in frames] != list(range(entry["first"], entry["last"] + 1))):
        raise ValueError("Wrong historical moments")
    return {**projection, "frames": frames}
