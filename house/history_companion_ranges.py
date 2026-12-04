"""Sealed, sequence-local room and summary companions from public frames."""
from __future__ import annotations

from itertools import islice
import hashlib
import json
import marshal
import re
import struct
import zlib

from .history_cache import seal as cache_seal

from . import history_changes as changes, history_room_index as rooms, history_summary_index as summaries
from .history_companion_publish import MAX_REUSE_BYTES, PublicViews, prefix_fingerprints, producer_revision
from .history_portions import MAX_VISIT, validate_listing as validate_portions

LISTING = "history-companion-ranges.json"
VERSION = 2
RANGE_FRAMES = 4096
LOOKBACK = 601
MAX_LISTING = 128_000
CHECKPOINT_TAG = b"ranges\0"
KINDS = ("rooms", "summary")
MODULES = (rooms, summaries)


def validate_index(value, expected):
    if (not isinstance(value, dict) or set(value) != {*summaries.IDENTITY, "version", "last_sequence", "ranges"}
            or type(value["version"]) is not int or value["version"] != VERSION
            or any(not isinstance(value[key], str) or value[key] != expected.get(key) for key in summaries.IDENTITY)
            or type(value["last_sequence"]) is not int or value["last_sequence"] < 1
            or value["last_sequence"] != expected.get("last_sequence", value["last_sequence"])
            or len(rooms.packed(value)) > MAX_LISTING
            or not isinstance(value["ranges"], list)):
        raise ValueError("Invalid history companion range listing")
    first = 1
    for row in value["ranges"]:
        last = min(first + RANGE_FRAMES - 1, value["last_sequence"])
        if (not isinstance(row, list) or len(row) != 3 or first > last
                or type(row[0]) is not int or row[0] != last
                or not isinstance(row[1], list) or not isinstance(row[2], list)):
            raise ValueError("Invalid history companion range coverage")
        for module, seal in zip(MODULES, row[1:]):
            if (len(seal) != 3 or not isinstance(seal[0], str) or not re.fullmatch(r"[0-9a-f]{64}", seal[0])
                    or type(seal[1]) is not int or not 0 < seal[1] <= module.MAX_COMPRESSED_BYTES
                    or type(seal[2]) is not int or not 0 < seal[2] <= module.MAX_INDEX_BYTES):
                raise ValueError("Invalid history companion range seal")
        first = last + 1
    if first != value["last_sequence"] + 1:
        raise ValueError("Incomplete history companion ranges")
    return value["ranges"]


def seal_listing(kind, seal, identity):
    digest, compressed, decoded = seal
    return {**{key: identity[key] for key in summaries.IDENTITY}, "version": 1,
            "path": f"history/{kind}-{digest}.json.gz", "sha256": digest,
            "bytes": compressed, "decoded_bytes": decoded}


def open_range(kind, listing, body, identity, first, last):
    if kind == "rooms":
        value = rooms.open_index(listing, body, identity["journal_head"], identity["source_head"], identity["house_id"])
    else:
        value = summaries.open_index(listing, body, identity)
    context = max(1, first - LOOKBACK)
    sequences = value["sequences"]
    if sequences[-(last - context + 1):] != list(range(context, last + 1)):
        raise ValueError("History companion range has the wrong sequences")
    return value


def carry_summary(summary, room, old_growth, old_completions, core):
    """Prefix the shared ordinals with the sparse context queried across a seam."""
    sequences = summary["sequences"]
    first = sequences[0]
    earliest = min(moment["at"] for moment in core) - 12 * 3600
    previous_growth = [(seq, row) for seq, row in old_growth
                       if seq <= first and ("at" not in row or (row["at"] or 0) >= earliest)]
    completed = {project.get("idea") for moment in core for project in moment.get("shelf", {}).get("projects", [])
                 if project.get("status") == "done"}
    previous_completions = {}
    for seq, idea in old_completions:
        if seq <= first and idea in completed:
            previous_completions[idea] = seq

    prefix = sorted(({seq for seq, _ in previous_growth} | set(previous_completions.values())) - {first})
    offset = len(prefix)
    ordinals = {seq: i for i, seq in enumerate(prefix)}
    ordinals[first] = offset
    room["sequences"] = summary["sequences"] = prefix + sequences
    for entry in room["tasks"].values():
        for key, rows in entry.items():
            for row in rows:
                row[0] += offset
                if key == "presence":
                    row[1] += offset
    for key in ("activity", "growth", "completions"):
        for row in summary[key]:
            row[0] += offset
            if key == "activity":
                row[1]["index"] += offset
    summary["growth"][:0] = [[ordinals[seq], row] for seq, row in previous_growth]
    summary["completions"][:0] = sorted(
        ([ordinals[seq], idea] for idea, seq in previous_completions.items()), key=lambda row: row[0])


def prepare(history_body, parts, *, public_nodes, expected_identity):
    """Build bounded room/summary indexes and the existing optional catch-up index."""
    files, index, _ = prepare_incremental(history_body, parts, public_nodes=public_nodes,
                                          expected_identity=expected_identity)
    return files, index


def cache_revision():
    digest = hashlib.sha256(producer_revision().encode())
    digest.update(__loader__.get_data(__file__))
    return digest.hexdigest()


def read_checkpoint(checkpoint, revision, archive, *, key=None):
    # This is a bounded, private publisher checkpoint, never a public file.
    if not checkpoint or len(checkpoint) > MAX_REUSE_BYTES + 65:
        return None
    header, separator, payload = checkpoint.partition(b"\n")
    if (not separator or not payload.startswith(CHECKPOINT_TAG)
            or header != cache_seal(payload, key, b"companion-range-checkpoint").hex().encode()):
        return None
    try:
        saved = marshal.loads(payload[len(CHECKPOINT_TAG):])
        count = saved["count"]
        if (saved["revision"] != revision or type(count) is not int or not 1 <= count <= archive.frame_count
                or saved["index"]["house_id"] != archive.identity["house_id"]
                or not re.fullmatch(r"[0-9a-f]{64}", saved["prefix"])):
            return None
        completed = count // RANGE_FRAMES * RANGE_FRAMES
        context = max(0, completed - LOOKBACK - 1)
        if [frame["seq"] for frame in saved["tail"]] != list(range(context + 1, count + 1)):
            return None
        if len(saved["index"]["ranges"]) != completed // RANGE_FRAMES:
            return None
        if completed:
            validate_index(saved["index"], {**saved["index"], "last_sequence": completed})
        elif saved["segments"]:
            return None
        if not isinstance(saved["catchup"], dict) or len(saved["catchup"]["result"]["sequences"]) != count:
            return None
        if len(saved["segments"]) != completed // RANGE_FRAMES:
            return None
        for pair in saved["segments"]:
            if len(pair) != len(KINDS) or any(
                    not isinstance(data, bytes) or type(size) is not int or type(crc) is not int
                    or not 0 < size < module.MAX_INDEX_BYTES or not 0 <= crc <= 0xffffffff
                    or not 0 < len(data) < module.MAX_COMPRESSED_BYTES
                    for (data, size, crc), module in zip(pair, MODULES)):
                return None
        return saved
    except (AttributeError, EOFError, KeyError, TypeError, ValueError, RecursionError):
        return None


def deflate(raw, flush):
    compressor = zlib.compressobj(9, zlib.DEFLATED, -zlib.MAX_WBITS)
    return compressor.compress(raw) + compressor.flush(flush)


def range_segment(value):
    """A complete deflate prefix, flushed at the publication identity."""
    raw = rooms.packed({key: item for key, item in value.items() if key not in summaries.IDENTITY})[:-1]
    return deflate(raw, zlib.Z_FULL_FLUSH), len(raw), zlib.crc32(raw)


def range_proof(kind, listing, first, last):
    return hashlib.sha256(rooms.packed([kind, listing, first, last])).hexdigest()


class CheckedRange(bytes):
    def __new__(cls, body, proof):
        value = super().__new__(cls, body)
        value.proof = proof
        return value


def emit_range(segments, index, files, first, last, *, verify=False, authenticated=False):
    # Full flush resets the dictionary and reaches a byte boundary. Append
    # the small identity as the final block of the same ordinary gzip member.
    tail = b"," + rooms.packed({key: index[key] for key in summaries.IDENTITY})[1:]
    suffix = deflate(tail, zlib.Z_FINISH)
    entry = [last]
    for kind, module, (prefix, size, crc) in zip(KINDS, MODULES, segments):
        decoded = size+len(tail)
        trailer = struct.pack("<II", zlib.crc32(tail, crc), decoded)
        body = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff" + prefix + suffix + trailer
        if len(body) > module.MAX_COMPRESSED_BYTES or decoded > module.MAX_INDEX_BYTES:
            raise ValueError("Companion index exceeds its byte ceiling")
        descriptor = [hashlib.sha256(body).hexdigest(), len(body), decoded]
        listing = seal_listing(kind, descriptor, index)
        if verify:
            open_range(kind, listing, body, index, first, last)
        if verify or authenticated:
            body = CheckedRange(body, range_proof(kind, listing, first, last))
        files[listing["path"]] = body
        entry.append(descriptor)
    index["ranges"].append(entry)


def prepare_incremental(history_body, parts, *, public_nodes, expected_identity, checkpoint=None, views=None):
    """Projection is append-only after a verified prefix; only the active range is rebuilt."""
    archive = views if views is not None else PublicViews(history_body, parts, public_nodes)
    if any(archive.identity[key] != expected_identity.get(key) for key in summaries.IDENTITY):
        raise ValueError("Expected publication identity differs")
    if archive.frame_count != expected_identity.get("last_sequence", archive.frame_count):
        raise ValueError("Expected publication frame count differs")
    revision = cache_revision()
    key = getattr(archive, "key", None)
    saved = read_checkpoint(checkpoint, revision, archive, key=key)
    count = saved["count"] if saved else 0
    boundary, fingerprint = prefix_fingerprints(archive, count)
    if saved and boundary.hex() != saved["prefix"]:
        saved = None
        count = 0
    index = {**archive.identity, "version": VERSION, "last_sequence": archive.frame_count, "ranges": []}
    catchup = changes.Builder(archive.identity)
    lookback, partial, old_growth, old_completions = [], [], [], []
    files, segments = {}, []
    first = 1
    if saved:
        catchup.__dict__.update(saved["catchup"])
        old_growth, old_completions = saved["growth"], saved["completions"]
        segments = saved["segments"]
        try:
            for (last, *_), pair in zip(saved["index"]["ranges"], segments):
                emit_range(pair, index, files, first, last, verify=key is None, authenticated=key is not None)
                first = last + 1
        except (AttributeError, KeyError, TypeError, ValueError, zlib.error):
            return prepare_incremental(history_body, parts, public_nodes=public_nodes,
                                       expected_identity=expected_identity, views=archive)
        context = min(first - 1, LOOKBACK + 1)
        lookback, partial = saved["tail"][:context], saved["tail"][context:]

    moments = iter(archive.frames(count))
    while first <= archive.frame_count:
        added = list(islice(moments, RANGE_FRAMES - len(partial)))
        core = partial + added
        if not core:
            raise ValueError("Incomplete history companion source")
        window = lookback[-LOOKBACK:] + core
        last = first + len(core) - 1
        room_builder = rooms.Builder(archive.identity)
        summary_builder = summaries.Builder(archive.identity)
        if len(lookback) > LOOKBACK:
            room_builder.previous = {task["id"] for task in lookback[0].get("tasks", [])}
        for moment in window:
            room_builder.add(moment)
            summary_builder.add(moment)
        for moment in added:
            catchup.add(moment)
        room = room_builder.finish(archive.identity)
        summary = summary_builder.finish(archive.identity)
        sequences = summary["sequences"]
        growth = [(sequences[i], row) for i, row in summary["growth"] if sequences[i] >= first]
        completions = [(sequences[i], idea) for i, idea in summary["completions"] if sequences[i] >= first]
        carry_summary(summary, room, old_growth, old_completions, core)
        pair = tuple(map(range_segment, (room, summary)))
        emit_range(pair, index, files, first, last, verify=True)
        if len(core) < RANGE_FRAMES:
            partial = core
            break
        segments.append(pair)
        old_growth.extend(growth)
        old_completions.extend(completions)
        lookback = (lookback + core)[-(LOOKBACK + 1):]
        partial = []
        first = last + 1
    validate_index(index, {**expected_identity, "last_sequence": archive.frame_count})
    files[LISTING] = rooms.packed(index)
    seal, body = changes.seal(catchup.finish(archive.identity))
    changes.open_index(seal, body, archive.identity["journal_head"], archive.identity["source_head"])
    files["changes.json"] = changes.packed(seal)
    files[seal["path"]] = body
    completed = archive.frame_count // RANGE_FRAMES
    cache_index = {**index, "last_sequence": completed * RANGE_FRAMES, "ranges": index["ranges"][:completed]}
    payload = CHECKPOINT_TAG + marshal.dumps({
        "revision": revision, "count": archive.frame_count, "prefix": fingerprint.hex(),
        "index": cache_index, "segments": segments, "tail": lookback + partial,
        "growth": old_growth, "completions": old_completions, "catchup": vars(catchup),
    })
    checkpoint = None
    if len(payload) <= MAX_REUSE_BYTES:
        checkpoint = cache_seal(payload, key, b"companion-range-checkpoint").hex().encode() + b"\n" + payload
    return files, index, checkpoint


def legacy_listings(files, index):
    """Keep cached version 1 pages able to open the present snapshot."""
    for kind, descriptor in zip(KINDS, index["ranges"][-1][1:]):
        files[kind + ".json"] = rooms.packed(seal_listing(kind, descriptor, index))


def transfers(files, index):
    """Charge catch-up conservatively alongside a single room and summary pair."""
    catchup = json.loads(files["changes.json"])
    common = len(files[LISTING]) + len(files["changes.json"]) + len(files[catchup["path"]])
    return [common + room[1] + summary[1] for _, room, summary in index["ranges"]]


def range_reserve(costs, first, stop):
    return max(costs[first // RANGE_FRAMES:(stop - 1) // RANGE_FRAMES + 1])


def verify_visit(portion_body, index, costs, archive_transfer):
    listing = json.loads(portion_body)
    count = index["last_sequence"]
    identity = {key: index[key] for key in summaries.IDENTITY}
    identity.update(first_sequence=1, last_sequence=count, total_frames=count)
    entries = validate_portions(listing, identity)
    base = len(portion_body) + listing["metadata"]["bytes"] + archive_transfer
    worst = max(base + entry["bytes"] + range_reserve(costs, entry["first"] - 1, entry["last"])
                for entry in entries)
    if worst > MAX_VISIT:
        raise ValueError("Complete ranged cold visit byte ceiling")
    return worst
