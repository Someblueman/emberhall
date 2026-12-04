"""Sealed, sequence-local room and summary companions from public frames."""
from __future__ import annotations

from itertools import islice
import json
import re

from . import history_changes as changes, history_room_index as rooms, history_summary_index as summaries
from .history_companion_publish import PublicViews
from .history_portions import MAX_VISIT, validate_listing as validate_portions

LISTING = "history-companion-ranges.json"
VERSION = 2
RANGE_FRAMES = 4096
LOOKBACK = 601
MAX_LISTING = 128_000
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
    archive = PublicViews(history_body, parts, public_nodes)
    if any(archive.identity[key] != expected_identity.get(key) for key in summaries.IDENTITY):
        raise ValueError("Expected publication identity differs")
    index = {**archive.identity, "version": VERSION, "last_sequence": archive.frame_count, "ranges": []}
    moments = iter(archive.frames())
    catchup = changes.Builder(archive.identity)
    lookback, old_growth, old_completions = [], [], []
    files = {}
    first = 1
    while core := list(islice(moments, RANGE_FRAMES)):
        window = lookback + core
        last = first + len(core) - 1
        room_builder = rooms.Builder(archive.identity)
        summary_builder = summaries.Builder(archive.identity)
        for moment in window:
            room_builder.add(moment)
            summary_builder.add(moment)
        for moment in core:
            catchup.add(moment)
        room = room_builder.finish(archive.identity)
        summary = summary_builder.finish(archive.identity)
        sequences = summary["sequences"]
        growth = [(sequences[i], row) for i, row in summary["growth"] if sequences[i] >= first]
        completions = [(sequences[i], idea) for i, idea in summary["completions"] if sequences[i] >= first]
        carry_summary(summary, room, old_growth, old_completions, core)
        old_growth.extend(growth)
        old_completions.extend(completions)
        entry = [last]
        for kind, module, value in zip(KINDS, MODULES, (room, summary)):
            seal, body = module.seal(value)
            open_range(kind, seal, body, archive.identity, first, last)
            files[seal["path"]] = body
            entry.append([seal["sha256"], seal["bytes"], seal["decoded_bytes"]])
        index["ranges"].append(entry)
        lookback = window[-LOOKBACK:]
        first = last + 1
    validate_index(index, {**expected_identity, "last_sequence": archive.frame_count})
    files[LISTING] = rooms.packed(index)
    seal, body = changes.seal(catchup.finish(archive.identity))
    changes.open_index(seal, body, archive.identity["journal_head"], archive.identity["source_head"])
    files["changes.json"] = changes.packed(seal)
    files[seal["path"]] = body
    return files, index


def transfers(files, index):
    """Charge catch-up conservatively alongside a single room and summary pair."""
    catchup = json.loads(files["changes.json"])
    common = len(files[LISTING]) + len(files["changes.json"]) + len(files[catchup["path"]])
    return [common + room[1] + summary[1] for _, room, summary in index["ranges"]]


def verify_visit(portion_body, index, costs, archive_transfer):
    listing = json.loads(portion_body)
    count = index["last_sequence"]
    identity = {key: index[key] for key in summaries.IDENTITY}
    identity.update(first_sequence=1, last_sequence=count, total_frames=count)
    entries = validate_portions(listing, identity)
    base = len(portion_body) + listing["metadata"]["bytes"] + archive_transfer
    worst = max(base + entry["bytes"] + max(costs[(entry["first"] - 1) // RANGE_FRAMES:
                                                (entry["last"] - 1) // RANGE_FRAMES + 1])
                for entry in entries)
    if worst > MAX_VISIT:
        raise ValueError("Complete ranged cold visit byte ceiling")
    return worst
