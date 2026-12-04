"""A verified, disk-backed source for bounded history publication."""
from array import array
from bisect import bisect_right
from collections import OrderedDict
import hashlib
import json
import marshal
import re
import sys

from .history_cache import cache_key

from . import history_companion_publish as source
from . import history_summary_index as summaries
from .public_history import sealed_node_bytes


# Record an ordered node prefix every 256 nodes. A checkpoint ending in the
# old inline tail still verifies after those nodes move into a sealed part.
STAMP_INTERVAL = 256
RAW_PARTS = 8
HOT_BYTES = 32_000_000
RECEIPT_BYTES = 16_000_000
ZERO = hashlib.sha256(b"emberhall-ordered-source-v1").digest()
SEPARATORS = re.compile(r"[\t\n\r ,]*")


def stamp(previous, node):
    return hashlib.sha256(previous + sealed_node_bytes(node)).digest()


class SealedNodes:
    def __init__(self, inline, entries, load, receipt_dir, key):
        self.inline = inline
        self.entries = entries
        self.load = load
        self.starts = [0]
        for entry in entries:
            self.starts.append(self.starts[-1] + entry["nodes"])
        self.loaded = OrderedDict()
        self.hot = OrderedDict()
        self.hot_bytes = 0
        self.offsets = []
        self.flags = []
        self.groups = {}
        self.sequences = {}
        self.marks = {0: ZERO}
        self.decoded = self.reused = self.source_bytes = 0
        self.slots = self.max_slots = 0

        end = ZERO
        from .history_portion_publish import FileBlob

        chain = hashlib.sha256(b"emberhall-source-receipts-v2" + source.producer_revision().encode()).digest()
        for part, entry in enumerate(entries):
            first, stop = self.starts[part:part+2]
            seal = bytes.fromhex(entry["sha256"])
            chain = hashlib.sha256(chain + seal).digest()
            value = self._part(part)
            raw = None
            if isinstance(value, FileBlob) and value.digest == entry["sha256"] and value.unchanged():
                part_size = len(value)
            else:
                raw = self._raw(part, value)
                part_size = len(raw)
            if part_size > source.MAX_PART_BYTES:
                raise ValueError("Public part byte ceiling")
            self.source_bytes += part_size
            if self.source_bytes > source.MAX_STREAMED_SOURCE_BYTES:
                raise ValueError("Public archive total byte ceiling")
            path = receipt_dir / entry["sha256"]
            cached = source.read_private_state(path, RECEIPT_BYTES, key=key)
            receipt = None
            if cached is not None and cached.startswith(chain):
                try:
                    candidate = marshal.loads(cached[len(chain):])
                    flags, slots, groups, sequences, marks, final, positions = candidate
                    if (len(flags) == stop-first and 0 <= slots <= source.MAX_PART_SLOTS
                            and len(final) == 32 and marks.get(stop) == final
                            and len(positions) == 8*(stop-first)
                            and isinstance(groups, dict) and isinstance(sequences, dict)):
                        receipt = candidate
                except (AttributeError, EOFError, KeyError, TypeError, ValueError):
                    pass
            if receipt is None:
                if raw is None:
                    raw = self._raw(part, value)
                nodes, positions = self._decode(part, raw)
                receipt = (*self._index(first, nodes, end), positions)
                payload = chain + marshal.dumps(receipt)
                if len(payload) <= RECEIPT_BYTES:
                    source.save_private_state(path, payload, key=key)
            else:
                self.reused += 1
            self.offsets.append(array("I"))
            self.offsets[-1].frombytes(receipt[-1])
            end = self._accept(receipt[:-1])

        self._accept(self._index(self.starts[-1], inline, end))

    def _part(self, part):
        try:
            return self.load(self.entries[part]["path"])
        except (KeyError, OSError) as error:
            raise ValueError("Public history part is missing") from error

    def _raw(self, part, value=None):
        if part in self.loaded:
            self.loaded.move_to_end(part)
            return self.loaded[part]
        entry = self.entries[part]
        raw = self._part(part) if value is None else value
        if not isinstance(raw, bytes):
            from .history_portion_publish import FileBlob

            if isinstance(raw, FileBlob):
                raw = raw.read()
        if (not isinstance(raw, bytes) or len(raw) > source.MAX_PART_BYTES
                or hashlib.sha256(raw).hexdigest() != entry["sha256"]):
            raise ValueError("Public history part does not match its listing")
        self.loaded[part] = raw
        if len(self.loaded) > RAW_PARTS:
            self.loaded.popitem(last=False)
        return raw

    def _decode(self, part, raw):
        text = raw.decode("utf-8")
        nodes, offsets = [], array("I")
        pos = SEPARATORS.match(text).end()
        if text[pos:pos+1] != "[" or text[:pos].strip():
            raise ValueError("Public history part has the wrong node count")
        pos += 1
        byte_pos = pos
        parse = json.JSONDecoder().raw_decode
        for index in range(self.entries[part]["nodes"]):
            first = SEPARATORS.match(text, pos).end()
            gap = text[pos:first].strip()
            if gap != ("," if index else ""):
                raise ValueError("Malformed public history part")
            node, stop = parse(text, first)
            offset = byte_pos+first-pos
            byte_pos = offset+len(text[first:stop].encode())
            offsets.extend((offset, byte_pos))
            nodes.append(node)
            pos = stop
        if text[pos:].strip() != "]":
            raise ValueError("Public history part has the wrong node count")
        self.decoded += 1
        return nodes, offsets.tobytes()

    def _accept(self, receipt):
        flags, slots, groups, sequences, marks, end = receipt
        self.flags.append(flags)
        self.slots += slots
        if self.slots > source.MAX_STREAMED_SOURCE_SLOTS:
            raise ValueError("Public archive total slot ceiling")
        self.max_slots = max(self.max_slots, slots)
        self.groups.update(groups)
        self.sequences.update(sequences)
        self.marks.update(marks)
        return end

    def _index(self, first, nodes, end):
        flags = bytearray()
        slots = 0
        groups, sequences, marks = {}, {}, {}

        def prior_list(ref):
            if ref >= first:
                return flags[ref-first]
            part = bisect_right(self.starts, ref)-1
            return self.flags[part][ref-self.starts[part]]

        for i, node in enumerate(nodes, first):
            is_list = isinstance(node, list)
            concat = is_list and len(node) == 1 and isinstance(node[0], list)
            if concat:
                refs = node[0]
                if not refs or any(type(ref) is not int or not 0 <= ref < i or not prior_list(ref) for ref in refs):
                    raise ValueError("Invalid public concatenation")
                spans = [groups.get(ref) or self.groups.get(ref) for ref in refs]
                if all(spans) and all(a[1]+1 == b[0] for a, b in zip(spans, spans[1:])):
                    groups[i] = (spans[0][0], spans[-1][1], True, refs)
            elif isinstance(node, (dict, list)):
                for value in node.values() if isinstance(node, dict) else node:
                    if isinstance(value, dict):
                        source.reference(value, i)
                    elif isinstance(value, list):
                        raise ValueError("Inline public archive container")
                if is_list and node and all(isinstance(value, dict) for value in node):
                    refs = [value["ref"] for value in node]
                    seqs = [sequences.get(ref, self.sequences.get(ref)) for ref in refs]
                    if all(seq is not None for seq in seqs) and all(a+1 == b for a, b in zip(seqs, seqs[1:])):
                        groups[i] = (seqs[0], seqs[-1], False, refs)
                elif isinstance(node, dict) and type(node.get("seq")) is int:
                    sequences[i] = node["seq"]
            else:
                raise ValueError("Invalid public archive node")
            flags.append(is_list)
            slots += source.source_node_slots(node)
            if slots > source.MAX_PART_SLOTS:
                raise ValueError("Public source slot ceiling")
            end = stamp(end, node)
            if (i+1) % STAMP_INTERVAL == 0:
                marks[i+1] = end
        marks[first+len(nodes)] = end
        return bytes(flags), slots, groups, sequences, marks, end

    def __len__(self):
        return self.starts[-1]+len(self.inline)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [self[i] for i in range(*index.indices(len(self)))]
        if index < 0:
            index += len(self)
        if not 0 <= index < len(self):
            raise IndexError(index)
        part = bisect_right(self.starts, index)-1
        if part == len(self.entries):
            return self.inline[index-self.starts[-1]]
        if index in self.hot:
            self.hot.move_to_end(index)
            return self.hot[index][0]
        offset = 2*(index-self.starts[part])
        start, stop = self.offsets[part][offset:offset+2]
        raw = self._raw(part)
        node = json.loads(raw[start:stop])
        # Source containers are shallow references. Charge their scalar data,
        # the container and the entry before retaining an individual node.
        values = node.values() if isinstance(node, dict) else node
        used = 96+sys.getsizeof(node)+sum(map(sys.getsizeof, values))
        if used <= HOT_BYTES:
            self.hot[index] = node, used
            self.hot_bytes += used
            while self.hot_bytes > HOT_BYTES:
                _, (_, removed) = self.hot.popitem(last=False)
                self.hot_bytes -= removed
        return node

    def mark(self, stop):
        if stop in self.marks:
            return self.marks[stop]
        part = bisect_right(self.starts, stop)-1
        first = max(self.starts[part], stop // STAMP_INTERVAL * STAMP_INTERVAL)
        result = self.marks[first]
        for i in range(first, stop):
            result = stamp(result, self[i])
        return result


class SegmentedViews(source.PublicViews):
    """Project the same fields while keeping only a few decoded source parts."""
    def __init__(self, body, parts, receipt_dir):
        if len(body) > source.MAX_PART_BYTES:
            raise ValueError("Public listing byte ceiling")
        wire = json.loads(body)
        if wire.get("version") != 4 or not isinstance(wire.get("parts"), list) or not isinstance(wire.get("nodes"), list):
            raise ValueError("Invalid version-4 public history")
        entries, inline = wire["parts"], wire["nodes"]
        if len(entries) > source.MAX_STREAMED_PARTS or len(inline) > source.MAX_PART_NODES or any(
                not isinstance(entry, dict) or type(entry.get("nodes")) is not int
                or not 0 < entry["nodes"] <= source.MAX_PART_NODES
                or not source.PART_SEAL.fullmatch(str(entry.get("sha256")))
                or not source.PART_PATH.fullmatch(str(entry.get("path"))) for entry in entries):
            raise ValueError("Invalid public sealed-part descriptor")
        if len(inline) + sum(entry["nodes"] for entry in entries) > source.MAX_STREAMED_SOURCE_NODES:
            raise ValueError("Public node allocation ceiling")
        load = parts if callable(parts) else (parts or {}).__getitem__
        self.key = cache_key(receipt_dir.parent)
        nodes = self.nodes = SealedNodes(inline, entries, load, receipt_dir, self.key)
        if len(body) + nodes.source_bytes > source.MAX_STREAMED_SOURCE_BYTES:
            raise ValueError("Public archive total byte ceiling")
        self.root = nodes[source.reference(wire.get("root"), len(nodes))]
        if not isinstance(self.root, dict) or type(self.root.get("version")) is not int or self.root["version"] != 1:
            raise ValueError("Invalid public projection root")
        self.identity = {key: self.root.get(key) for key in summaries.IDENTITY}
        if any(not isinstance(value, str) or not value for value in self.identity.values()):
            raise ValueError("Missing public projection identity")
        frames = source.reference(self.root.get("frames"), len(nodes))
        root = nodes.groups.get(frames)
        if root is None or root[0] != 1:
            raise ValueError("Expected a bounded complete contiguous public prefix")
        self.frame_refs = array("I")
        pending = [(frames, 1)]
        steps = 0
        while pending:
            ref, depth = pending.pop()
            steps += 1
            if steps > source.MAX_STEPS or depth > source.MAX_DEPTH:
                raise ValueError("Public view traversal step ceiling")
            _, _, concat, refs = nodes.groups[ref]
            if concat:
                pending.extend((child, depth+1) for child in reversed(refs))
            else:
                self.frame_refs.extend(refs)
        self.frame_count = len(self.frame_refs)
        nodes.groups.clear()
        nodes.sequences.clear()
        nodes.flags.clear()
        self.prefixes = {}
        self.cache = OrderedDict()
        self.cache_slots = self.cache_bytes = self.steps = 0
        self.stats = dict(source_bytes=len(body)+nodes.source_bytes, source_nodes=len(nodes),
                          source_slots=nodes.slots, reused_source_parts=nodes.reused,
                          max_part_nodes=max([len(inline), *(entry["nodes"] for entry in entries)]),
                          max_part_slots=nodes.max_slots, passes=0, decoded_nodes=0, reused_fields=0,
                          max_frame_slots=0, max_frame_bytes=0, max_view_nodes=0, cache_hits=0,
                          cache_evictions=0, max_cache_slots=0, max_cache_bytes=0)
        source.prune_source_cache(receipt_dir, {entry["sha256"] for entry in entries})

    def prefix_digest(self, count):
        if count not in self.prefixes:
            refs = self.frame_refs[:count]
            end = max(refs)+1 if refs else 0
            # Include the exact frame references as well as all their ancestors.
            self.prefixes[count] = hashlib.sha256(
                self.nodes.mark(end)+sealed_node_bytes(refs.tolist())).digest()
        return self.prefixes[count]
