"""Bound the inline run list and publish exact, optional pages of run revisions."""
from __future__ import annotations

import gzip
import hashlib
import json
import marshal
import re

from .door_summary import _FrameReader
from .history_portions import Archive, decoded_work, json_bytes
from .public_history import CHUNK, Encoder

PREVIEW_RUNS = 32
PREVIEW_BYTES = 160_000
PAGE_BYTES = 500_000
PAGE_DECODED = 4_000_000
DIRECTORY_BYTES = 128_000
CACHE_BYTES = 48_000_000
RETAINED_BYTES = 8_000_000
VERSION = 1
IDENTITY = ("house_id", "journal_head", "source_head")
HEX = re.compile(r"[a-f0-9]{64}\Z")
GIT = re.compile(r"[a-f0-9]{40}\Z")


def directory_path(identity):
    journal, source = (identity[key] for key in IDENTITY[1:])
    if not GIT.fullmatch(journal) or not GIT.fullmatch(source):
        raise ValueError("Invalid run history publication identity")
    return f"history-runs/{journal}-{source}.json"


def page_path(digest):
    return f"history-runs/{digest}.json.gz"


def validate_directory(raw, identity):
    if len(raw) > DIRECTORY_BYTES:
        raise ValueError("Run history directory byte ceiling")
    value = json.loads(raw)
    if (not isinstance(value, dict) or set(value) != {*IDENTITY, "version", "pages"}
            or type(value["version"]) is not int or value["version"] != VERSION
            or any(value[key] != identity[key] for key in IDENTITY)
            or not isinstance(value["pages"], list)):
        raise ValueError("Invalid run history directory")
    for index, row in enumerate(value["pages"]):
        if (not isinstance(row, list) or len(row) != 5 or row[0] != index * CHUNK
                or not isinstance(row[1], str) or not HEX.fullmatch(row[1])
                or type(row[2]) is not int or not 0 < row[2] <= PAGE_BYTES
                or type(row[3]) is not int or not 0 < row[3] <= PAGE_DECODED
                or type(row[4]) is not int or not 0 < row[4] <= 2_000_000):
            raise ValueError("Invalid run history page seal")
    return value


def _recent(values, size):
    """Preserve launch order, within both a byte and item limit."""
    chosen, used = [], 2
    for value in reversed(values[-PREVIEW_RUNS:]):
        cost = size(value) + 1
        if used + cost > PREVIEW_BYTES:
            break
        chosen.append(value)
        used += cost
    return chosen[::-1]


def _counts(run):
    return int((run.get("assignment") or {}).get("lane") == "review"), len(run.get("finished_tasks") or [])


def preview(frame):
    runs = frame.get("runs")
    if not isinstance(runs, list):
        return frame
    recent = _recent(runs, lambda run: len(json_bytes(run)))
    if len(recent) == len(runs):
        return frame
    reviews, finishes = map(sum, zip(*map(_counts, runs)))
    return {**frame, "runs": recent, "run_totals": {"runs": len(runs), "reviews": reviews, "finishes": finishes}}


def _prefix(source, count):
    """Authenticate cached node IDs against the exact sealed frame prefix."""
    digest = hashlib.sha256()
    end = source.frames[count - 1]["ref"] + 1
    digest.update(json_bytes(source.frames[:count]))
    for offset in range(0, end, 8192):
        digest.update(json_bytes(source.nodes[offset:min(offset + 8192, end)]))
    return digest.digest()


def _restore(source, path, revision):
    try:
        if path.is_symlink() or path.stat().st_size > CACHE_BYTES:
            return None
        digest, raw = path.read_bytes().split(b"\n", 1)
        if digest != hashlib.sha256(raw).hexdigest().encode():
            return None
        value = marshal.loads(raw)
        count = value["count"]
        if (value["revision"] == revision and type(count) is int and 0 < count <= len(source.frames)
                and value["prefix"] == _prefix(source, count)):
            return value
    except (OSError, ValueError, EOFError, TypeError, KeyError):
        pass
    return None


def _leaves(nodes, ref, leaves, cache):
    node = nodes[ref]
    if len(node) == 1 and isinstance(node[0], list):
        for child in node[0]:
            _leaves(nodes, child, leaves, cache)
    else:
        if ref not in cache:
            cache[ref] = [tuple(item["ref"] for item in node[first:first + CHUNK])
                          for first in range(0, len(node), CHUNK)]
        leaves.extend(cache[ref])


def _references(node):
    if isinstance(node, list) and len(node) == 1 and isinstance(node[0], list):
        return node[0]
    values = node.values() if isinstance(node, dict) else node
    return [item["ref"] for item in values if isinstance(item, dict)]


def _page(source, encoder, first, timelines):
    encoder.temporary()
    try:
        records = []
        for versions in timelines[first:first + CHUNK]:
            records.append(encoder.sequence([
                encoder.intern([seq, None if ref is None else {"ref": ref}]) for seq, ref in versions
            ]))
        root = {"version": 1, "first": first, "records": encoder.sequence(records)}
        pending = [root["records"]["ref"]]
        ids = set()
        while pending:
            ref = pending.pop()
            if ref not in ids:
                ids.add(ref)
                pending.extend(_references(encoder.nodes[ref]))
        wire = source._wire(sorted(ids), root, None)
        slots = decoded_work(wire)
        raw = json_bytes(wire)
        if len(raw) > PAGE_DECODED:
            raise ValueError("Decoded run history page byte ceiling")
        body = gzip.compress(raw, mtime=0)
        if len(body) > PAGE_BYTES:
            raise ValueError("Compressed run history page byte ceiling")
        return [first, hashlib.sha256(body).hexdigest(), len(body), len(raw), slots], body
    finally:
        encoder.forget()


def prepare(wire, private, revision):
    """Reuse prior run timelines and page bytes after checking the raw public prefix."""
    from .history_portion_publish import atomic_write

    source = Archive(wire)
    cache = private / "history-runs.cache"
    state = _restore(source, cache, revision)
    if state is None:
        state = {"count": 0, "previews": {}, "active": [], "timelines": [], "pages": {},
                 "totals": (0, 0), "last": None}
    previews, active, timelines, pages = (state[key] for key in ("previews", "active", "timelines", "pages"))
    reviews, finishes = state["totals"]
    last = state["last"]
    touched = set()
    reader = _FrameReader(source.frames, source.nodes)
    info = {}
    leaf_cache = {}

    def details(ref):
        if ref not in info:
            if len(reader._memo) > 32_000:
                reader._memo.clear()
            value = reader._resolve({"ref": ref})
            info[ref] = (*_counts(value), len(json_bytes(value)))
        return info[ref]

    for frame in source.frames[state["count"]:]:
        node = source.nodes[frame["ref"]]
        ref = node.get("runs", {}).get("ref")
        if ref == last:
            continue
        leaves = []
        if ref is not None:
            _leaves(source.nodes, ref, leaves, leaf_cache)
        for page in range(max(len(leaves), len(active))):
            older = active[page] if page < len(active) else ()
            newer = leaves[page] if page < len(leaves) else ()
            if older == newer:
                continue
            first = page * CHUNK
            for ordinal in range(max(len(older), len(newer))):
                old = older[ordinal] if ordinal < len(older) else None
                new = newer[ordinal] if ordinal < len(newer) else None
                if old == new:
                    continue
                if old is not None:
                    old_reviews, old_finishes, _ = details(old)
                    reviews -= old_reviews
                    finishes -= old_finishes
                if new is not None:
                    new_reviews, new_finishes, _ = details(new)
                    reviews += new_reviews
                    finishes += new_finishes
                position = first + ordinal
                while len(timelines) <= position:
                    timelines.append([])
                timelines[position].append((node["seq"], new))
            touched.add(first)
        active = leaves
        total = (len(leaves) - 1) * CHUNK + len(leaves[-1]) if leaves else 0
        selected = _recent([ref for leaf in leaves[-2:] for ref in leaf], lambda item: details(item)[2])
        previews[ref] = (selected, total, reviews, finishes)
        last = ref

    encoder = Encoder(source.nodes, chunked=True)
    for first in sorted(touched):
        pages[first] = _page(source, encoder, first, timelines)
    directory = {key: source.identity[key] for key in IDENTITY}
    entries = [pages[first][0] for first in sorted(pages)]
    raw = json_bytes({**directory, "version": VERSION, "pages": entries})
    validate_directory(raw, directory)
    files = {directory_path(directory): raw}
    files.update({page_path(entry[1]): pages[entry[0]][1] for entry in entries})

    count = len(source.frames)
    state.update(count=count, prefix=_prefix(source, count), revision=revision, active=active,
                 totals=(reviews, finishes), last=last)
    payload = marshal.dumps(state)
    if len(payload) + 65 <= CACHE_BYTES:
        private.mkdir(exist_ok=True, parents=True)
        atomic_write(cache, hashlib.sha256(payload).hexdigest().encode() + b"\n" + payload)

    frames = []
    for reference in source.frames:
        node = source.nodes[reference["ref"]]
        ref = node.get("runs", {}).get("ref")
        if ref is None:
            frames.append(reference)
            continue
        selected, total, reviews, finishes = previews[ref]
        if len(selected) == total:
            frames.append(reference)
            continue
        recent = encoder.sequence([{"ref": item} for item in selected])
        totals = encoder.value({"runs": total, "reviews": reviews, "finishes": finishes})
        frames.append(encoder.intern({**node, "runs": recent, "run_totals": totals}))
    root = encoder.intern({**source.root, "frames": encoder.sequence(frames)})
    return {"version": 4, "nodes": encoder.nodes, "parts": [], "root": root}, files


def retain(files, read_previous):
    """Keep existing run directories and all their sealed pages within the extra budget."""
    from .history_portion_publish import RETAINED_INDEX

    remaining = RETAINED_BYTES
    for path in json.loads(files[RETAINED_INDEX]):
        identity = json.loads(files[path])["identity"]
        directory = directory_path(identity)
        raw = read_previous(directory, DIRECTORY_BYTES)
        current = files.get(directory)
        if raw is None or raw == current:
            continue
        try:
            value = validate_directory(raw, identity)
            additions = {}
            cost = 0
            if current is None:
                additions[directory] = raw
                cost = len(raw)
            if cost > remaining:
                continue
            for _, digest, compressed, _, _ in value["pages"]:
                target = page_path(digest)
                if target in files or target in additions:
                    continue
                if cost + compressed > remaining:
                    raise ValueError("Retained run page byte ceiling")
                body = read_previous(target, compressed)
                if body is None or len(body) != compressed or hashlib.sha256(body).hexdigest() != digest:
                    raise ValueError("Missing or damaged retained run page")
                additions[target] = body
                cost += compressed
        except (TypeError, ValueError, KeyError):
            continue
        files.update(additions)
        remaining -= cost
