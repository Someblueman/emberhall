"""Publish only the record-generated public house to its dedicated Pages branch."""
from __future__ import annotations

import argparse
from contextlib import contextmanager, ExitStack
import fcntl
import gzip
import json
import os
import re
import shutil
import stat
import sys
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import tempfile
import time
import zlib
from urllib.parse import urlsplit

import hashlib

from .body import export_inputs, projection as build_projection, replay, replay_context
from .door_summary import _FrameReader, now_bytes
from .record import Record
from .public_history import Encoder

HISTORY_COMPANION_CACHE = "history-companion-checkpoint.cache"
VERIFIED_TREE = "history-published-tree"
# Bump CACHE_FORMAT whenever frames replayed by older code must not be served beside new ones: a changed
# frame shape or replay context, or a change to what a frame may show (a new redaction, say). A changed
# format forces a full rebuild before the next publication; a changed code identity (CACHE_FORMAT and
# FRAME_MODULES, see code_identity) keeps the old frames public until the fresh rebuild replaces them
# (see _history_with_cache and advance_rebuild). Other code changes keep the cache once its first frames
# replay identically (frames_agree).
CACHE_FORMAT = 2  # 2: long lists are stored as chunks (wire version 4)
# Each publication may spend up to this long, counted from its start, advancing that rebuild after it
# has published, so it returns well inside the publisher's twenty-minute limit.
REBUILD_BUDGET_SECONDS = 360

BRANCH = "codex/house-pages"
# A fetch can move origin's tracking ref without verifying a publication.
VERIFIED_REMOTE_REF = "refs/house-publication/verified-remote"
# Fail locally before GitHub's 100 MiB limit. On 17 November (evening) the history passed 64 MiB and
# the page stood still for forty minutes; it is now published in sealed parts, so nothing nears this.
MAX_PUBLIC_BLOB = 64 * 1024 * 1024
# The present view a visitor downloads first. Above the target the publisher still publishes and warns:
# a page that loads a little more is better than a house that stops publishing. Only the hard limit fails.
CURRENT_SNAPSHOT_TARGET_BYTES = 1_400_000
CURRENT_SNAPSHOT_MAX_BYTES = 8_000_000
# Cached listings can survive several publications. Keep their immutable targets
# available without growing the deployed tree indefinitely (no visitor downloads
# these extra files unless its listing names one).
CURRENT_RETAINED_COUNT = 32
CURRENT_RETAINED_BYTES = 32 * 1024 * 1024
CURRENT_RETENTION_INDEX = "current-retained.json"
CURRENT_COMPANION = re.compile(r"current/[0-9a-f]{16}\.json\.gz\Z")
CRAFT_REPORT_MAX_BYTES = 2_000_000
CRAFT_REPORT_RETAINED_COUNT = 8
CRAFT_REPORT_INDEX = "craft-retained.json"
CRAFT_REPORT_PATH = r"craft/([0-9a-f]{64})\.json"
HISTORY_COMPANION_RETAINED_BYTES = 8_000_000
HISTORY_COMPANION_MANIFEST = "history-companions-retained.json"
ARCHIVE_RETAINED_INDEX = "history-archive-retained.json"
ARCHIVE_RETAINED_BYTES = 8_000_000
ARCHIVE_RETAINED_COUNT = 2
ARCHIVE_LISTING = re.compile(r"history-archive-listings/[0-9a-f]{64}\.json\Z")
# A sealed part of the node table is closed once its JSON reaches this size and never changes again.
PART_TARGET = 8 * 1024 * 1024
PARTS_LAYOUT = 3
# A rebuild replays this many events at a time and saves its place this often (see history()).
REPLAY_BATCH = 100
CHECKPOINT_SECONDS = 120
PARTS_DIR = "history-parts"


def oversized_unpublished(record: Record, previous: str, remote: str | None) -> bool:
    # A rejected legacy tip may still have oversized blobs in its ancestors.
    args = ["rev-list", "--objects", "--no-object-names", previous]
    if remote:
        args.append("^" + remote)
    objects = record.git(*args)
    sizes = record.git("cat-file", "--batch-check=%(objecttype) %(objectsize)", data=objects)
    return any(kind == b"blob" and int(size) > MAX_PUBLIC_BLOB
               for kind, size in (line.split() for line in sizes.splitlines()))


def remote_pages_head(record: Record, ref: str) -> str | None:
    for line in record.git("ls-remote", "--refs", "origin", ref).decode().splitlines():
        oid, name = line.split()
        if name == ref:
            return oid
    return None


def push_pages(record, git, ref, commit, remote_head):
    git("push", "--force-with-lease=" + ref + ":" + (remote_head or ""), "origin", commit + ":" + ref)
    if remote_pages_head(record, ref) != commit:
        raise ValueError("remote Pages commit not verified")
    if commit != remote_head:
        git("update-ref", VERIFIED_REMOTE_REF, commit)


def committed_blob(record: Record, head: str, path: str, *, optional=False) -> bytes | None:
    """Read an exact regular-file entry from the captured source tree."""
    entry = record.git("ls-tree", "-z", head, "--", path)
    if not entry and optional:
        return None
    parts = entry.rstrip(b"\0").split(b"\t", 1)
    if len(parts) != 2 or parts[1].decode() != path:
        raise ValueError("Missing committed public file: " + path)
    metadata = parts[0].split()
    if len(metadata) != 3 or metadata[0] not in (b"100644", b"100755") or metadata[1] != b"blob":
        raise ValueError("Public file is not a regular blob: " + path)
    return record.git("cat-file", "blob", metadata[2].decode())


def previous_blob(record, head, path):
    """A missing blob from an earlier deployment can be dropped or rebuilt."""
    try:
        return committed_blob(record, head, path, optional=True)
    except subprocess.CalledProcessError:
        return None


class RoomScripts(HTMLParser):
    """Collect the room renderer scripts declared by the public shell."""

    def __init__(self):
        super().__init__()
        self.paths: set[str] = set()

    def handle_starttag(self, tag, attrs):
        if tag != "script":
            return
        reference = dict(attrs).get("src")
        if not reference:
            return
        url = urlsplit(reference)
        path = url.path.removeprefix("./")
        if not url.scheme and not url.netloc and re.fullmatch(r"(?:[a-z0-9-]+-room|dom-patch|hall-in-words)\.js", path):
            self.paths.add(path)


def project_contents(record: Record, head: str) -> dict[str, bytes]:
    raw = committed_blob(record, head, "site/projects.json", optional=True)
    if raw is None:
        return {}
    manifest = json.loads(raw)
    if (not isinstance(manifest, dict) or manifest.get("version") != 1
            or type(manifest.get("version")) is not int or not isinstance(manifest.get("projects"), list)):
        raise ValueError("Invalid project manifest")
    contents = {"projects.json": raw}
    ids = set()
    for project in manifest["projects"]:
        if (not isinstance(project, dict) or (not {"id", "title", "summary", "category", "action", "href", "files"} <= set(project)
                    or set(project) - {"id", "title", "summary", "category", "action", "href", "files", "native", "display"})
                or any(not isinstance(project[key], str) or not project[key] for key in
                       ("id", "title", "summary", "category", "action", "href"))
                or project["id"] in ids or project["category"] not in ("creation", "house-tool")
                or project["action"] not in ("Open", "Play", "Read guide")
                or not isinstance(project["files"], list)):
            raise ValueError("Invalid project entry")
        if "display" in project and project["display"] not in ("exhibit", "archive"):
            raise ValueError("Invalid project display")
        native = project.get("native")
        if "native" in project:
            if (not isinstance(native, dict) or set(native) != {"command", "recording", "provenance"}
                    or any(not isinstance(native[key], str) or not native[key].strip()
                           for key in ("command", "recording", "provenance"))
                    or len(native["command"]) > 1000 or len(native["provenance"]) > 1000
                    or len(native["recording"]) > 512
                    or any((ord(c) < 32 and c != "\n") or ord(c) == 127 for key in ("command", "provenance") for c in native[key])
                    or native["recording"] not in project["files"]
                    or not native["recording"].endswith(".txt")):
                raise ValueError("Invalid native exhibit")
        if project.get("display") == "exhibit" and project["action"] == "Read guide" and native is None:
            raise ValueError("Guide-only exhibit requires a native recording")
        ids.add(project["id"])
        for path in project["files"]:
            if not isinstance(path, str):
                raise ValueError("Invalid project path")
            parts = path.split("/")
            if (len(parts) < 3 or parts[0] != "projects" or
                    any(not part or part.startswith(".") or "\\" in part for part in parts)):
                raise ValueError("Unsafe project path: " + path)
            contents[path] = committed_blob(record, head, path)
        if native is not None:
            recording = contents[native["recording"]]
            if not recording or len(recording) > 64 * 1024:
                raise ValueError("Native recording must contain 1..65536 bytes")
            try:
                text = recording.decode("utf-8")
            except UnicodeDecodeError as error:
                raise ValueError("Native recording must be UTF-8 text") from error
            if not text.strip() or any((ord(c) < 32 and c not in "\n\r\t") or ord(c) == 127 for c in text):
                raise ValueError("Native recording must be plain text")
    return contents


BALANCE_AREAS = (("building", ("projects/", "site/", "research/")),
                 ("record", ("evidence/", "docs/")),
                 ("foundations", ("house/", "tests/")))


def building_balance(record: Record, head: str, days: int = 7) -> dict:
    """Changed lines per day by area, from committed source history (no merges).

    Building is chosen work and the house's public face; record is evidence and
    documentation; foundations is the house's own code and tests. Binary files
    count as zero lines, so large evidence bundles are listed separately.
    """
    raw = record.git("log", "--no-merges", "--numstat", "--format=@%ct", "--since=" + str(days + 1) + ".days",
                     head, "--").decode("utf-8", "replace")
    per_day: dict[str, dict] = {}
    day = None
    for line in raw.splitlines():
        if line.startswith("@"):
            day = time.strftime("%Y-%m-%d", time.gmtime(int(line[1:])))
            per_day.setdefault(day, {"building": 0, "record": 0, "foundations": 0, "other": 0,
                                     "binary_files": 0})
            continue
        parts = line.split("\t")
        if day is None or len(parts) != 3:
            continue
        added, removed, path = parts
        area = next((name for name, prefixes in BALANCE_AREAS if path.startswith(prefixes)), "other")
        if added == "-" or removed == "-":
            per_day[day]["binary_files"] += 1
            continue
        per_day[day][area] += int(added) + int(removed)
    ordered = [{"day": key, **value} for key, value in sorted(per_day.items())][-days:]
    return {"version": 1, "source_head": head, "target_building_share": 0.5, "days": ordered,
            "note": "Changed text lines per UTC day by area; merges excluded; binary files counted separately."}


# The modules whose code decides what a history frame shows: the page projection (body.py) and the helpers
# it calls, and the encoder. Residents installed four renovations on 29 November (integration, the
# coordinator, mailbox jobs, the record), none of which changes a frame, yet each one restarted the
# two-hour history rebuild, so it never finished and every publication spent its budget on it (Steward:
# "Hawthorn's storage study recommends giving the publisher its own format version"). Reducers are not
# listed: old events must replay identically whatever the code, which migrations already guarantee.
FRAME_MODULES = ("body.py", "council.py", "governance.py", "life.py", "maintenance.py", "providers.py",
                 "public_history.py", "shelf.py", "shelf_gate.py", "windows.py", "work_metrics.py")
# The sealed portions are also cut and written by their own modules.
PORTION_MODULES = ("history_portion_publish.py", "history_portions.py", "history_runs.py",
                   "history_run_blocks.py", "history_source.py")
# Whenever any house code changes, the first events are replayed afresh and compared byte for byte with the
# cached frames (about ten seconds), so a frame change made outside FRAME_MODULES is still caught when it
# shows from the start. Bump CACHE_FORMAT for one that would only show later.
FRAME_CHECK_EVENTS = 3000


def _house_sources() -> list[tuple[str, bytes]]:
    """Every house module's name and bytes, from the installed runtime archive or the source tree."""
    from .watch_recovery import RUNTIME
    if RUNTIME is not None:
        import zipfile
        with zipfile.ZipFile(RUNTIME) as archive:
            return sorted((name.removeprefix("house/"), archive.read(name)) for name in archive.namelist()
                          if name.startswith("house/") and name.endswith(".py") and name.count("/") == 1)
    return sorted((path.name, path.read_bytes()) for path in Path(__file__).parent.glob("*.py"))


def code_identity() -> str:
    """What builds the frames: the cache format and the frame modules. A change forces a fresh rebuild."""
    digest = hashlib.sha256(f"format {CACHE_FORMAT}".encode())
    sources = dict(_house_sources())
    for name in FRAME_MODULES:
        digest.update(b"\0" + name.encode() + b"\0" + sources.get(name, b""))
    return digest.hexdigest()


def portion_identity() -> str:
    """What writes the sealed history portions: the frames' identity and the portion modules."""
    digest = hashlib.sha256(code_identity().encode())
    sources = dict(_house_sources())
    for name in PORTION_MODULES:
        digest.update(b"\0" + name.encode() + b"\0" + sources.get(name, b""))
    return digest.hexdigest()


def full_code_identity() -> str:
    """The exact house code running now, all of it."""
    digest = hashlib.sha256()
    for name, body in _house_sources():
        digest.update(name.encode() + b"\0" + body)
    return digest.hexdigest()


def frames_agree(cache: dict, events: list) -> bool:
    """Whether the current code rebuilds the cache's first frames byte for byte."""
    count = min(FRAME_CHECK_EVENTS, cache["context"]["replayed"], len(events))
    fresh = new_cache(cache["code"])
    try:
        extend_cache(fresh, events[:count])
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        return False
    def exact(value) -> str:  # JSON bytes, so true differs from 1 and key order counts
        return json.dumps(value, separators=(",", ":"), allow_nan=False)
    return (exact(fresh["frames"]) == exact(cache["frames"][:count])
            and exact(fresh["nodes"]) == exact(cache["nodes"][:len(fresh["nodes"])]))


def checked(cache: dict, events: list, full: str) -> bool:
    """Whether the cache may be extended by the code running now; records a passing check in the cache."""
    if cache.get("checked") == full:
        return True
    if not frames_agree(cache, events):
        return False
    cache["checked"] = full
    return True


def part_bytes(private: Path, cache: dict, index: int) -> bytes:
    """A sealed part's exact bytes: from the private folder, else rebuilt from the cached nodes."""
    from .history_companion_publish import MAX_PART_BYTES

    entry, folder = cache["parts"][index], private / PARTS_DIR
    file = folder / entry["path"].rsplit("/", 1)[-1]
    try:
        with file.open("rb") as stream:
            data = stream.read(MAX_PART_BYTES + 1)
    except OSError:
        data = b""
    if len(data) > MAX_PART_BYTES or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        start = sum(part["nodes"] for part in cache["parts"][:index])
        data = json.dumps(cache["nodes"][start:start + entry["nodes"]], separators=(",", ":"),
                          allow_nan=False).encode()
        if len(data) > MAX_PART_BYTES:
            raise ValueError("Sealed public history part exceeds byte ceiling")
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError("History cache no longer matches its sealed part")
        write_private(file, data)
    return data


def write_private(path: Path, data: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    temporary.chmod(0o600)
    os.replace(temporary, path)


def read_companion_checkpoint(private):
    """Only the publisher's bounded private derived cache may seed reuse."""
    from .history_cache import cache_key
    from .history_companion_publish import MAX_REUSE_BYTES, read_private_state

    return read_private_state(private / HISTORY_COMPANION_CACHE, MAX_REUSE_BYTES+65, key=cache_key(private))


def companion_producer(private):
    from .history_companion_publish import IncrementalProducer
    try:
        return IncrementalProducer(read_companion_checkpoint(private))
    except (OSError, ValueError, RecursionError):
        return IncrementalProducer()


def save_companion_checkpoint(private, body):
    if body is not None:
        from .history_cache import cache_key, seal

        path = private / HISTORY_COMPANION_CACHE
        scope = f"file:{path.parent.name}/{path.name}".encode()
        try:
            write_private(path, seal(body, cache_key(private), scope)+body)
        except OSError:
            pass


def history(record: Record, private: Path, observed_at: float | None = None) -> tuple[bytes, dict, dict[str, bytes]]:
    """The public history.json and its sealed parts, replaying only events newer than the private cache.

    The persistent prefix of the node table is cut into parts of about PART_TARGET bytes. A part ends
    where the cache says (its node count is kept), so old parts keep their bytes and names and only
    new parts are added at the end. Everything after the last part stays in history.json.

    Frames depend only on the events up to them. The authenticated writer
    checkpoint keeps the replay context and the already encoded frames.
    """
    from .history_writer_store import WriterStore

    with WriterStore(private) as writer:
        body, summary, parts, _ = _history_with_cache(record, private, observed_at, writer=writer)
    return body, summary, parts


def new_cache(identity: str) -> dict:
    return {"format": CACHE_FORMAT, "code": identity, "context": replay_context(),
            "nodes": [], "seen": {}, "frames": []}


def matching_cache(record, cache, events, head):
    if (not cache or cache.get("format") != CACHE_FORMAT or not isinstance(cache.get("code"), str)
            or not 0 < cache["context"]["replayed"] <= events):
        return None
    if cache["head"] != head:
        try:
            record.journal_git("merge-base", "--is-ancestor", cache["head"], head)
        except ValueError:
            return None
    return cache


def update_lesson_sequences(events, sequences, first, stop):
    if hasattr(events, "update_lessons"):
        events.update_lessons(sequences, first, stop)
    else:
        sequences.update((event["data"]["lesson"], seq)
                         for seq, event in enumerate(events[first:stop], first+1) if event["op"] == "learn")


def extend_cache(cache: dict, events: list, *, save=None, deadline: float | None = None,
                 batch=REPLAY_BATCH) -> tuple[Encoder, bool]:
    """Replay events the cache has not seen, in batches, until done or past the deadline.

    A full rebuild used to hold every frame in memory at once and save nothing until the end; on
    18 November, with the machine short of memory, it passed the publisher's twenty-minute limit, was
    killed and began again from nothing, so the page stood still. Now a stopped rebuild resumes where
    its last checkpoint left it. The cache then names the current head while holding fewer events: the
    journal only grows, so its first events are the same.
    """
    context = cache["context"]
    encoder = Encoder(cache["nodes"], cache["seen"], chunked=True)
    new_frames, saved = False, time.monotonic()
    lesson_sequences = {}
    if context["replayed"] < len(events):
        update_lesson_sequences(events, lesson_sequences, 0, context["replayed"])
    while context["replayed"] < len(events):
        if deadline is not None and time.monotonic() >= deadline:
            break
        before = context["replayed"]
        stop = min(before+batch, len(events))
        update_lesson_sequences(events, lesson_sequences, before, stop)
        frames = replay(events[:stop], context, lesson_sequences=lesson_sequences)
        for frame in frames:
            cache["frames"].append(encoder.value(frame))
            encoder.appended(cache["frames"])  # a full chunk of the frame list joins the persistent table now
        new_frames = True
        if context["replayed"] <= before:
            raise ValueError("The history replay made no progress")
        if (save is not None and context["replayed"] < len(events)
                and time.monotonic() - saved >= CHECKPOINT_SECONDS):
            save()
            saved = time.monotonic()
    return encoder, new_frames


def advance_rebuild(record: Record, private: Path, deadline: float, *, writer, journal) -> dict:
    """Build the history afresh with the current code beside the one being served, until the deadline.

    The rebuild is saved in its own file and resumed by later publications. Once it holds every event
    it replaces the served cache, and the next publication serves it (its sealed parts are cut anew).
    """
    _, events, head, *_ = export_inputs(record, read=journal.read)
    identity = code_identity()
    cache = matching_cache(record, writer.load(), len(events), head)
    full = full_code_identity()
    if cache is None or cache["code"] != identity or not checked(cache, events, full):
        cache = new_cache(identity)  # none yet, or begun by code since replaced
        cache["checked"] = full
        writer.initialize(cache)

    def save() -> None:
        cache["head"] = head
        writer.save(cache)

    extend_cache(cache, events, save=save, deadline=deadline, batch=16)
    save()
    replayed = cache["context"]["replayed"]
    done = replayed >= len(events)
    return {"replayed": replayed, "events": len(events), "promoted": done}


def seal_history_parts(private, cache, nodes, persistent, root, *, disk=False):
    """Cut the persistent source at the same limits that the reader enforces."""
    from .history_companion_publish import (
        MAX_PART_BYTES, MAX_PART_NODES, MAX_PART_SLOTS, MAX_RANGED_SOURCE_BYTES,
        MAX_RANGED_SOURCE_NODES, MAX_RANGED_SOURCE_SLOTS, MAX_STREAMED_PARTS,
        MAX_STREAMED_SOURCE_BYTES, MAX_STREAMED_SOURCE_NODES, MAX_STREAMED_SOURCE_SLOTS, source_node_slots,
    )

    byte_limit, node_limit, slot_limit = MAX_RANGED_SOURCE_BYTES, MAX_RANGED_SOURCE_NODES, MAX_RANGED_SOURCE_SLOTS
    if disk:
        byte_limit, node_limit, slot_limit = MAX_STREAMED_SOURCE_BYTES, MAX_STREAMED_SOURCE_NODES, MAX_STREAMED_SOURCE_SLOTS
    if len(nodes) > node_limit:
        raise ValueError("Public node allocation ceiling")
    existing = cache.get("parts", ())
    sealed = sum(part["nodes"] for part in existing)
    part_slots = cache.get("part_slots")
    resegment = (cache.get("parts_layout") != PARTS_LAYOUT or sealed > persistent
                 or not isinstance(part_slots, list) or len(part_slots) != len(existing)
                 or any(part["nodes"] > MAX_PART_NODES for part in existing)
                 or any(type(cost) is not int or not 0 <= cost <= MAX_PART_SLOTS for cost in part_slots))
    if resegment:
        cache.update(parts=[], part_slots=[], parts_layout=PARTS_LAYOUT)
        sealed = 0
    total_slots = sum(cache["part_slots"])
    pending = []
    slots, size = 0, 1   # Size includes the closing bracket via the delimiter charge below.
    changed = resegment

    def pending_part():
        data = ("[" + ",".join(pending) + "]").encode()
        digest = hashlib.sha256(data).hexdigest()
        name = f"history/part-{len(cache['parts']):04d}-{digest[:16]}.json"
        return {"path": name, "nodes": len(pending), "sha256": digest}, data

    def seal():
        nonlocal slots, size, changed
        entry, data = pending_part()
        write_private(private / PARTS_DIR / entry["path"].rsplit("/", 1)[-1], data)
        cache["parts"].append(entry)
        cache["part_slots"].append(slots)
        pending.clear()
        slots, size, changed = 0, 1, True

    generated_bytes = 0
    for ordinal in range(sealed, persistent):
        node = nodes[ordinal]
        piece = json.dumps(node, separators=(",", ":"), allow_nan=False)
        cost = source_node_slots(node)
        if cost > MAX_PART_SLOTS or len(piece)+2 > MAX_PART_BYTES:
            raise ValueError("A public node exceeds the sealed part ceiling")
        if pending and (slots+cost > MAX_PART_SLOTS or size+len(piece)+1 > MAX_PART_BYTES):
            seal()
        pending.append(piece)
        slots += cost
        size += len(piece)+1
        total_slots += cost
        generated_bytes += len(piece)+1
        if generated_bytes > byte_limit:
            raise ValueError("Public archive total byte ceiling")
        if total_slots > slot_limit:
            raise ValueError("Public archive total slot ceiling")
        if size-1 >= PART_TARGET or len(pending) == MAX_PART_NODES:
            seal()

    tail = []
    tail_slots = tail_bytes = 0
    for ordinal in range(persistent, len(nodes)):
        node = nodes[ordinal]
        tail_slots += source_node_slots(node)
        piece = json.dumps(node, separators=(",", ":"), allow_nan=False)
        tail_bytes += len(piece)+1
        if (tail_slots > MAX_PART_SLOTS or len(tail) >= MAX_PART_NODES or tail_bytes >= MAX_PART_BYTES):
            raise ValueError("Public inline tail ceiling")
        tail.append(piece)
    if total_slots+tail_slots > slot_limit:
        raise ValueError("Public archive total slot ceiling")

    def prefix(entries):
        return ('{"version":4,"parts":' + json.dumps(entries, separators=(",", ":")) +
                ',"root":' + json.dumps(root, separators=(",", ":")) + ',"nodes":[')

    spill = None
    header = prefix(cache["parts"])
    if pending and (len(header)+size+tail_bytes+1 > MAX_PART_BYTES or
                    len(pending)+len(tail) > MAX_PART_NODES or slots+tail_slots > MAX_PART_SLOTS):
        # Observation-time nodes can spill the last persistent chunk for this
        # publication. Only permanent thresholds determine the cached cuts.
        spill_entry, spill = pending_part()
        header = prefix([*cache["parts"], spill_entry])
        pending.clear()
    body = (header + ",".join(pending + tail) + "]}").encode()
    if len(body) > MAX_PART_BYTES:
        raise ValueError("Public inline tail byte ceiling")
    if disk and len(cache["parts"])+int(spill is not None) > MAX_STREAMED_PARTS:
        raise ValueError("Public archive sealed part count ceiling")
    parts = {}
    used = len(body)
    part_stats = {}
    for number, entry in enumerate(cache["parts"]):
        if disk:
            from .history_cache import git_blob_oid
            from .history_portion_publish import FileBlob, file_stamp

            sealed_path = private / PARTS_DIR / entry["path"].rsplit("/", 1)[-1]
            known = cache.get("part_stats", {}).get(entry["sha256"])
            previous = None
            if isinstance(known, tuple) and len(known) == 2:
                stamp, oid = known
                previous = FileBlob(sealed_path, stamp[2], entry["sha256"], stamp, oid)
            if previous is not None and previous.unchanged():
                data = previous
            else:
                raw = part_bytes(private, cache, number)
                stamp = file_stamp(sealed_path)
                data = FileBlob(sealed_path, len(raw), entry["sha256"], stamp, git_blob_oid(raw))
            part_stats[entry["sha256"]] = (data.check, data.oid)
        else:
            data = part_bytes(private, cache, number)
        used += len(data)
        if used > byte_limit:
            raise ValueError("Public archive total byte ceiling")
        parts[entry["path"]] = data
    if disk:
        cache["part_stats"] = part_stats
    if spill is not None:
        if used+len(spill) > byte_limit:
            raise ValueError("Public archive total byte ceiling")
        parts[spill_entry["path"]] = spill
    return body, parts, changed


def _history_with_cache(
    record: Record,
    private: Path,
    observed_at: float | None = None,
    notes: dict | None = None,
    writer=None,
    journal=None,
    disk=False,
) -> tuple[bytes, dict, dict[str, bytes], dict]:
    if writer is None:
        from .history_writer_store import WriterStore

        with WriterStore(private) as opened:
            body, summary, parts, snapshot = _history_with_cache(
                record, private, observed_at, notes, writer=opened, journal=journal, disk=disk)
            snapshot["nodes"] = snapshot["nodes"][:]
            return body, summary, parts, snapshot
    if journal is None:
        inputs = export_inputs(record, observed_at)
    else:
        inputs = export_inputs(record, observed_at, read=journal.read)
    final, events, head, source_head, commits, observed_at = inputs
    identity = code_identity()
    # Any change to the house code used to throw the cache away, and a full rebuild of the history
    # takes over an hour: on 28 November an upgrade left the public page still for two hours while the
    # publisher was killed at its limit and resumed again and again. Now a cache written by older code
    # is kept serving, and new events are added to it by the current code, so the page moves on within
    # a minute. A fresh history is built beside it (advance_rebuild) and replaces it once caught up.
    loaded = matching_cache(record, writer.load(), len(events), head)
    if loaded is None:
        cache = new_cache(identity)
        writer.initialize(cache)
    else:
        cache = loaded
    before, loaded_code = cache.get("checked"), cache["code"]
    if loaded is None:
        cache["checked"] = full_code_identity()
    elif cache["code"] == identity and not checked(cache, events, full_code_identity()):
        # The frame modules are unchanged but other code now builds the first frames differently: serve the
        # cache as written by older code (as after a frame-module change) until the fresh rebuild replaces it.
        cache["code"] = "frames-differ:" + identity
    elif cache["code"] != identity and not cache["code"].startswith(("frames-differ:", "mixed:")):
        # Other frame code is about to add frames to this cache, so it no longer matches any one version:
        # going back to the code that began it must not make it current again.
        cache["code"] = "mixed:" + cache["code"]
    stale = cache["code"] != identity
    if notes is not None:
        notes["stale"] = stale

    def save() -> None:
        cache["head"] = head
        writer.save(cache)

    if loaded is not None and (cache.get("checked") != before or cache["code"] != loaded_code):
        save()  # keep the verdict even if this publication fails below

    # If the current code cannot extend an older cache, this raises and the served cache stays as it
    # is; publish() then advances the fresh rebuild, which replaces it once caught up.
    encoder, new_frames = extend_cache(cache, events, save=save, batch=8 if disk else REPLAY_BATCH)
    context = cache["context"]
    if not cache["frames"]:
        raise ValueError("No journal frames to publish")
    last_seq = len(cache["frames"])
    encoder.temporary()
    top = build_projection(final, head, source_head, observed_at, commits, [], context["scars"])
    root = encoder.intern({key: encoder.sequence(cache["frames"]) if key == "frames" else encoder.value(value)
                           for key, value in top.items()})
    part_stats = cache.get("part_stats")
    body, parts, changed_parts = seal_history_parts(private, cache, encoder.nodes, encoder.mark, root,
                                                    disk=disk)
    encoder.forget()
    if changed_parts:
        for stale in (private / PARTS_DIR).glob("part-*"):
            if "history/" + stale.name not in parts:
                stale.unlink(missing_ok=True)
    if new_frames or changed_parts or cache.get("head") != head or loaded is None or part_stats != cache.get("part_stats"):
        save()
    snapshot = {
        "final": final,
        "replay_state": context["state"],
        "journal_events": events if journal is not None else None,
        "head": head,
        "source_head": source_head,
        "commits": commits,
        "observed_at": observed_at,
        "frames": cache["frames"],
        "nodes": cache["nodes"],
        "stable_parts": cache["parts"],
        "scars": context["scars"],
    }
    return body, {"journal_head": head, "source_head": source_head, "seq": last_seq,
                  "at": final["at"], "history_version": 4}, parts, snapshot


def _current_projection(snapshot: dict, *, bounded_runs=False, history_contract=True) -> dict:
    """The present view as a decoded public projection (latest frame only)."""
    try:
        frames, nodes = snapshot["frames"], snapshot["nodes"]
        from .history_writer_store import StoredNodes

        if not isinstance(frames, list) or not frames or not isinstance(nodes, (list, StoredNodes)):
            raise ValueError("No current frame to publish")
        reader = _FrameReader(frames, nodes)
        last = len(frames) - 1
        raw = reader._raw(last)
        if not isinstance(raw, dict):
            raise ValueError("Invalid current frame")
        frame = {key: reader.field(last, key) for key in raw}
        if bounded_runs:
            from .history_runs import _finished, _workshop_start, preview
            finish_tasks = [task for ordinal in range(_workshop_start(frame["seq"])-1, last+1)
                            if (task := _finished(reader, ordinal))]
            frame = preview(frame, observed_at=snapshot["observed_at"], finish_tasks=finish_tasks)
        if type(frame.get("seq")) is not int or frame["seq"] < 1:
            raise ValueError("Invalid current frame sequence")
        if not isinstance(frame.get("scars"), list):
            raise ValueError("Invalid current frame scars")
        scars = {scar["id"]: snapshot["scars"][scar["id"]] for scar in frame["scars"]}
        projection = build_projection(
            snapshot["final"], snapshot["head"], snapshot["source_head"],
            snapshot["observed_at"], snapshot["commits"], [frame], scars,
        )
        projection["history"] = {"current_only": True, "total_frames": len(frames),
                                 "last_sequence": frame["seq"]}
        if bounded_runs:
            from .history_portions import HISTORY_CONTRACT_VERSION
            projection["version"] = HISTORY_CONTRACT_VERSION if history_contract else 2
            projection["history"]["run_generation"] = snapshot.get("run_generation")
            if history_contract and snapshot.get("run_generation"):
                projection["history"]["run_directory_version"] = 1
        return projection
    except (KeyError, IndexError, TypeError, RecursionError) as error:
        raise ValueError("Malformed current snapshot cache") from error


def current_snapshot_files(snapshot: dict, *, bounded_runs=False, history_contract=True) -> dict[str, bytes]:
    """Build the present view by resolving only nodes reachable from the latest frame."""
    projection = _current_projection(snapshot, bounded_runs=bounded_runs, history_contract=history_contract)
    if "craft_sha256" in snapshot:
        projection["craft_sha256"] = snapshot["craft_sha256"]
    body = json.dumps(projection, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8", "backslashreplace")
    if len(body) <= min(CURRENT_SNAPSHOT_TARGET_BYTES, CURRENT_SNAPSHOT_MAX_BYTES):
        return {"current.json": body}
    # GitHub Pages serves these as static files. Keep the complete projection
    # in a gzip companion when the plain JSON will not fit the transfer budget.
    compressed = gzip.compress(body, mtime=0)
    path = f"current/{hashlib.sha256(compressed).hexdigest()[:16]}.json.gz"
    manifest = json.dumps({
        "version": 1, "gzip": path, "journal_head": projection["journal_head"],
        "source_head": projection["source_head"], "history": projection["history"],
        "payload_version": projection["version"],
    }, separators=(",", ":")).encode()
    size = len(manifest) + len(compressed)
    if size > CURRENT_SNAPSHOT_MAX_BYTES:
        raise ValueError(f"The current snapshot is {size:,} bytes and exceeds its first-paint size budget "
                         f"of {CURRENT_SNAPSHOT_MAX_BYTES:,} bytes")
    if size > CURRENT_SNAPSHOT_TARGET_BYTES:
        print(f"house publish: the current snapshot is {size:,} bytes, over its "
              f"{CURRENT_SNAPSHOT_TARGET_BYTES:,}-byte target; slim the latest frame", file=sys.stderr)
    return {"current.json": manifest, path: compressed}


def first_page_files(snapshot: dict, contents: dict[str, bytes]) -> dict[str, bytes]:
    """The readable first page for this publication, from its own projection.

    Assembly verifies every creation destination against the project files
    already in ``contents``. A refusal propagates: the publication fails
    and the last valid tree stays, rather than a blank page going out.
    """
    from .first_page_publication import assemble
    catalog = json.loads(contents.get("projects.json", b'{"projects":[]}'))
    files = {name: body for name, body in contents.items() if name.startswith("projects/")}
    assembled = assemble(_current_projection(snapshot), catalog, files)
    return {"first-page.html": assembled["index.html"],
            "first-page.json": assembled["first-page.json"]}


def retain_current_snapshots(record: Record, previous: str | None, contents: dict[str, bytes]) -> None:
    """Keep newest-first compressed snapshots across replacement Pages trees."""
    retained = [path for path in contents if CURRENT_COMPANION.fullmatch(path)]
    size = sum(len(contents[path]) for path in retained)
    candidates = []
    if previous:
        # The previous listing also bootstraps retention on the first upgraded
        # publication. A plain (large) snapshot is not a companion listing.
        for name in ("current.json", CURRENT_RETENTION_INDEX):
            raw = previous_blob(record, previous, name)
            if raw is None or len(raw) > 4096:
                continue
            try:
                value = json.loads(raw)
            except (ValueError, UnicodeError):
                continue
            if name == "current.json" and isinstance(value, dict):
                candidates.append(value.get("gzip"))
            elif name == CURRENT_RETENTION_INDEX and isinstance(value, list):
                candidates.extend(value[:CURRENT_RETAINED_COUNT])
    seen = set(retained)
    for path in candidates:
        if len(retained) >= CURRENT_RETAINED_COUNT:
            break
        if not isinstance(path, str) or not CURRENT_COMPANION.fullmatch(path) or path in seen:
            continue
        seen.add(path)
        body = previous_blob(record, previous, path)
        if body is None or len(body) > MAX_PUBLIC_BLOB or hashlib.sha256(body).hexdigest()[:16] != path[8:24]:
            continue
        if size + len(body) > CURRENT_RETAINED_BYTES:
            # Preserve a contiguous newest-first window rather than keeping
            # older small files at the expense of a newer snapshot.
            break
        contents[path] = body
        retained.append(path)
        size += len(body)
    if retained:
        contents[CURRENT_RETENTION_INDEX] = json.dumps(retained, separators=(",", ":")).encode()


def retain_craft_reports(record, previous, contents, current_path):
    """Keep at most eight reports and 16 MB, including the current report."""
    retained = [current_path]
    if previous:
        index = previous_blobs(record, previous, {CRAFT_REPORT_INDEX: 4096},
                               re.escape(CRAFT_REPORT_INDEX), 4096, 4096)
        try:
            candidates = json.loads(index[CRAFT_REPORT_INDEX] or b"[]")
        except (ValueError, UnicodeError):
            candidates = []
        if isinstance(candidates, list):
            requests = {}
            for path in candidates[:CRAFT_REPORT_RETAINED_COUNT]:
                if isinstance(path, str) and path != current_path and re.fullmatch(CRAFT_REPORT_PATH, path):
                    requests[path] = CRAFT_REPORT_MAX_BYTES
            reports = previous_blobs(record, previous, requests, CRAFT_REPORT_PATH,
                                     CRAFT_REPORT_MAX_BYTES,
                                     CRAFT_REPORT_RETAINED_COUNT * CRAFT_REPORT_MAX_BYTES)
            for path, body in reports.items():
                if len(retained) == CRAFT_REPORT_RETAINED_COUNT:
                    break
                if body is not None and hashlib.sha256(body).hexdigest() == re.fullmatch(CRAFT_REPORT_PATH, path)[1]:
                    contents[path] = body
                    retained.append(path)
    contents[CRAFT_REPORT_INDEX] = json.dumps(retained, separators=(",", ":")).encode()


def chronicle_body(record: Record, contents: dict[str, bytes], snapshot=None) -> bytes:
    """The Chronicle Room page for the journal as it stands now."""
    from . import chronicle_page
    events = snapshot.get("journal_events") if snapshot is not None else None
    if events is None:
        state, events, _ = record.read()
        numbered = [event | {"sequence": sequence} for sequence, event in enumerate(events, 1)]
    else:
        state = snapshot["final"]
        numbered = list(events.chronicle_events())
    return chronicle_page.render_html(chronicle_page.select_milestones(numbered), through=len(events),
                                      house_id=state.get("house_id"),
                                      catalog=json.loads(contents.get("projects.json", b"null"))).encode()


def add_portrait_hall(contents, snapshot):
    """Publish the Hall and its front-door link from one verified snapshot."""
    marker = b"<!-- portrait-hall-link -->"
    index = contents["index.html"]
    if marker not in index:
        return

    from .portrait_folios import render_folios
    from .portrait_hall import project_portraits

    events = snapshot["journal_events"]
    portraits = project_portraits(snapshot["replay_state"], events)
    contents["portraits/index.html"] = render_folios(portraits, through=len(events)).encode()
    contents["index.html"] = index.replace(
        marker, b'<a href="portraits/index.html">Portrait Hall</a>', 1)


def retain_history_companions(contents, read_previous, *, range_checks=None):
    """Keep distinct verified companion sets for the retained portion identities.

    Mutable listing names always describe the new head. Cached old listings
    can still fetch their immutable bodies; expired identities must refresh.
    The recovery manifest is public derived data, never trusted without seals.
    """
    from . import history_changes as changes, history_companion_ranges as ranges, history_summary_index as summaries
    from .history_portion_publish import RETAINED_INDEX
    manifest = HISTORY_COMPANION_MANIFEST
    kinds = ("rooms", "summary", "changes")
    if ranges.LISTING in contents:
        current = {"ranges": json.loads(contents[ranges.LISTING]), "changes": json.loads(contents["changes.json"])}
    else:
        current = {kind: json.loads(contents[kind + ".json"]) for kind in kinds}
    identities = {}
    for path in json.loads(contents[RETAINED_INDEX]):
        identity = json.loads(contents[path])["identity"]
        identities[tuple(identity[key] for key in summaries.IDENTITY)] = identity["last_sequence"]
    candidates = [current]
    # Support migration from a publication without the recovery manifest.
    old = [read_previous(kind + ".json", 2048) for kind in kinds]
    old_ranges = read_previous(ranges.LISTING, ranges.MAX_LISTING)
    try:
        if old_ranges is not None and old[2] is not None:
            candidates.append({"ranges": json.loads(old_ranges), "changes": json.loads(old[2])})
        elif all(old):
            candidates.append(dict(zip(kinds, map(json.loads, old))))
    except ValueError:
        pass
    old_manifest = read_previous(manifest, 131072)
    if old_manifest is not None:
        try:
            entries = json.loads(old_manifest)
            if isinstance(entries, list):
                candidates.extend(entries)
        except ValueError:
            pass
    retained, seen, charged = [], set(), 0
    checked = set()
    known = range_checks if range_checks is not None else set()
    for candidate in candidates:
        try:
            root = candidate["ranges"] if "ranges" in candidate else candidate["rooms"]
            identity = {key: root[key] for key in summaries.IDENTITY}
            key = tuple(identity.values())
            if key not in identities:
                continue
            # A migration or rebuild can replace seals without changing either
            # head. Cached listings still refer to the earlier immutable set.
            bundle = json.dumps(candidate, sort_keys=True, separators=(",", ":"))
            if bundle in seen:
                continue
            additions, proofs, requests = {}, set(), []
            if "ranges" in candidate:
                first = 1
                for last, *seals in ranges.validate_index(root, {**identity, "last_sequence": identities[key]}):
                    for kind, descriptor in zip(ranges.KINDS, seals):
                        requests.append((kind, ranges.seal_listing(kind, descriptor, identity), first, last))
                    first = last + 1
            else:
                requests.extend((kind, candidate[kind], None, None) for kind in kinds[:2])
            requests.append(("changes", candidate["changes"], None, None))
            missing = {listing["path"]: listing["compressed_bytes" if kind == "changes" else "bytes"]
                       for kind, listing, _, _ in requests if listing["path"] not in contents}
            if any(type(size) is not int or not 0 < size <= 2_000_000 for size in missing.values()):
                raise ValueError("Unsafe retained companion size")
            if charged + sum(missing.values()) > HISTORY_COMPANION_RETAINED_BYTES:
                continue
            prefetched = None
            if missing and "ranges" in candidate and hasattr(read_previous, "companion_batch"):
                prefetched = read_previous.companion_batch(missing)

            def verify(kind, listing, first=None, last=None):
                path, digest = listing["path"], listing["sha256"]
                size = listing["compressed_bytes" if kind == "changes" else "bytes"]
                if (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                        or path != f"history/{kind}-{digest}.json.gz"
                        or type(size) is not int or not 0 < size <= 2_000_000):
                    raise ValueError("Unsafe retained companion")
                body = contents.get(path)
                if body is None:
                    body = prefetched.get(path) if prefetched is not None else read_previous(path, size)
                if body is None:
                    raise ValueError("Missing retained companion")
                if path not in contents:
                    additions[path] = body
                if kind == "changes":
                    changes.open_index(listing, body, identity["journal_head"], identity["source_head"])
                elif first is None:
                    module = ranges.MODULES[ranges.KINDS.index(kind)]
                    if kind == "rooms":
                        module.open_index(listing, body, identity["journal_head"], identity["source_head"], identity["house_id"])
                    else:
                        module.open_index(listing, body, identity)
                else:
                    proof = ranges.range_proof(kind, listing, first, last)
                    if isinstance(body, ranges.CheckedRange) and body.proof == proof:
                        pass
                    elif proof in known or proof in checked:
                        if len(body) != size or hashlib.sha256(body).hexdigest() != digest:
                            raise ValueError("Previously checked range differs from its seal")
                    else:
                        ranges.open_range(kind, listing, body, identity, first, last)
                    proofs.add(proof)

            for item in requests:
                verify(*item)
            cost = sum(map(len, additions.values()))
            if charged + cost > HISTORY_COMPANION_RETAINED_BYTES or len(changes.packed([*retained, candidate])) > 131072:
                continue
        except (ValueError, KeyError, TypeError, AttributeError):
            if candidate is current:
                raise ValueError("Invalid current history companions")
            continue
        contents.update(additions)
        charged += cost
        seen.add(bundle)
        retained.append(candidate)
        checked.update(proofs)
    contents[manifest] = changes.packed(retained)
    if range_checks is not None:
        range_checks.clear()
        range_checks.update(checked)


def archive_previous_blobs(record, previous, requests):
    """Read bounded regular trails from one immutable tree in small Git batches.

    Tree sizes are checked before requesting any body. Returned bytes still go
    through the complete Archive seal validator; Git identity is not that seal.
    """
    return previous_blobs(record, previous, requests, r"history/archive-[0-9a-f]{64}\.json\.gz",
                          256_000, ARCHIVE_RETAINED_BYTES)


def previous_blobs(record, previous, requests, pattern, file_limit, total_limit):
    requests = dict(requests)
    if (len(requests) > 8000
            or any(not re.fullmatch(pattern, name)
                   or type(limit) is not int or not 0 < limit <= file_limit
                   for name, limit in requests.items())
            or sum(requests.values()) > total_limit):
        raise ValueError("Invalid retained history read budget")
    result = dict.fromkeys(requests)
    names = list(requests)
    for start in range(0, len(names), 128):
        selected = names[start:start+128]
        entries = record.git("ls-tree", "-l", "-z", previous, "--", *selected)
        approved = []
        for entry in entries.split(b"\0"):
            if not entry:
                continue
            metadata, raw_name = entry.split(b"\t", 1)
            mode, kind, oid, raw_size = metadata.split()
            name = raw_name.decode('ascii')
            if name not in selected or result[name] is not None:
                raise ValueError("Unexpected retained Archive tree entry")
            size = int(raw_size)
            if mode not in (b"100644", b"100755") or kind != b"blob" or not 0 <= size <= requests[name]:
                continue
            approved.append((name, oid, size))
        if not approved:
            continue
        raw = record.git("cat-file", "--batch", data=b"".join(oid+b"\n" for _, oid, _ in approved))
        offset = 0
        for name, oid, size in approved:
            end = raw.find(b"\n", offset)
            expected = oid+b" blob "+str(size).encode()
            if end < 0 or raw[offset:end] != expected:
                raise ValueError("Invalid retained Archive batch header")
            offset = end+1
            body = raw[offset:offset+size]
            if len(body) != size or raw[offset+size:offset+size+1] != b"\n":
                raise ValueError("Incomplete retained Archive batch body")
            result[name] = body
            offset += size+1
        if offset != len(raw):
            raise ValueError("Trailing retained Archive batch bytes")
    return result


def retain_archive_history(contents, read_previous):
    """Retain complete verified lesson bundles for two recent portion identities."""
    from . import history_archive_index as archive
    from .history_portion_publish import RETAINED_INDEX
    allowed = {}
    for path in json.loads(contents[RETAINED_INDEX]):
        value = json.loads(contents[path])["identity"]
        allowed[tuple(value[key] for key in archive.IDENTITY)] = value
    current = contents["archive.json"]
    candidates = [(None, current), (None, read_previous("archive.json", archive.MAX_LISTING))]
    previous_index = read_previous(ARCHIVE_RETAINED_INDEX, 4096)
    if previous_index is not None:
        try:
            paths = json.loads(previous_index)
            if isinstance(paths, list):
                candidates.extend((path, None) for path in paths[:ARCHIVE_RETAINED_COUNT]
                                  if isinstance(path, str) and ARCHIVE_LISTING.fullmatch(path))
        except ValueError:
            pass
    retained, seen, charged = [], set(), 0
    for expected_path, raw in candidates:
        if len(retained) >= ARCHIVE_RETAINED_COUNT:
            break
        if raw is None and expected_path is not None:
            raw = read_previous(expected_path, archive.MAX_LISTING)
        if raw is None:
            continue
        path = "history-archive-listings/" + hashlib.sha256(raw).hexdigest() + ".json"
        if path in seen or expected_path not in (None, path):
            continue
        seen.add(path)
        try:
            listing = json.loads(raw)
            identity = {key: listing[key] for key in archive.IDENTITY}
            portion = allowed[tuple(identity.values())]
            archive.validate_listing(listing, identity)
            if (listing["total_frames"] != portion["total_frames"]
                    or listing["last_sequence"] != portion["last_sequence"]):
                raise ValueError("Archive frame count differs from portions")
            additions = {path: raw}
            missing = [(f"history/archive-{entry[1]}.json.gz", entry[2])
                       for entry in listing["lessons"]
                       if f"history/archive-{entry[1]}.json.gz" not in contents]
            if charged + len(raw) + sum(size for _, size in missing) > ARCHIVE_RETAINED_BYTES:
                raise ValueError("Retained Archive bundle exceeds byte ceiling")
            prefetched = read_previous.prefetch(missing) if missing and hasattr(read_previous, 'prefetch') else None
            for entry in listing["lessons"]:
                target = f"history/archive-{entry[1]}.json.gz"
                body = contents.get(target)
                if body is None:
                    if charged + sum(map(len, additions.values())) + entry[2] > ARCHIVE_RETAINED_BYTES:
                        raise ValueError("Retained Archive bundle exceeds byte ceiling")
                    body = prefetched.get(target) if prefetched is not None else read_previous(target, entry[2])
                    additions[target] = body
                # The full directory was validated above. A single-entry view
                # avoids revalidating every unrelated seal for each tiny trail.
                archive.open_trail({**listing, "lessons": [entry]}, entry[0], body, identity)
            extra = sum(len(body) for name, body in additions.items() if name not in contents)
            if charged + extra > ARCHIVE_RETAINED_BYTES:
                raise ValueError("Retained Archive bundle exceeds byte ceiling")
        except (ValueError, KeyError, TypeError, AttributeError):
            if raw is current:
                raise ValueError("Invalid current Archive publication")
            continue
        contents.update(additions)
        retained.append(path)
        charged += extra
    contents[ARCHIVE_RETAINED_INDEX] = json.dumps(retained, separators=(",", ":")).encode()


class RetryHistoryCache(ValueError):
    """A prepared publication failed validation before the public ref changed."""


CACHE_DIRS = ("history-segment-cache", "history-source-cache", "history-portion-cache", "history-run-blocks")
RANGE_CHECKS = "history-range-checks"


def maintain_private_history(private, *, discard=False):
    from .history_cache import clean_temps

    for folder in (private, private / PARTS_DIR, *(private / name for name in CACHE_DIRS)):
        clean_temps(folder)
    for name in ("history-cache.marshal", "history-cache.rebuild.marshal", HISTORY_COMPANION_CACHE):
        (private / (name+".tmp")).unlink(missing_ok=True)
    for path in (private / PARTS_DIR).glob("part-*.json.tmp"):
        if re.fullmatch(r"part-[0-9]{4,}-[0-9a-f]{16}\.json\.tmp", path.name):
            path.unlink(missing_ok=True)
    # The old receipt is no longer a source of object IDs.
    (private / "history-git-blobs").unlink(missing_ok=True)
    if discard:
        for name in (RANGE_CHECKS, "history-archive-checkpoint.cache",
                     "history-run-state.cache", "history-runs.cache"):
            (private / name).unlink(missing_ok=True)
        for name in CACHE_DIRS:
            folder = private / name
            if folder.is_dir():
                for path in folder.iterdir():
                    if re.fullmatch(r"[0-9a-f]{64}(?:\.entry\.json|\.json\.gz)?", path.name):
                        path.unlink(missing_ok=True)


INDEX_STAGE = re.compile(r"house-public-index-[a-z0-9_]{8}\Z")


def clean_public_staging(private):
    """The repository's publisher lock prevents a new stage from racing this scan."""
    for path in private.iterdir():
        if not INDEX_STAGE.fullmatch(path.name) or path.is_symlink() or not path.is_dir():
            continue
        try:
            fd = os.open(path / "lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "rb+") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                shutil.rmtree(path)
        except OSError:
            continue


def fallback_staging(private, *, create=False):
    directory_id = hashlib.sha256(os.fsencode(private.resolve())).hexdigest()
    folder = Path(tempfile.gettempdir()) / ("house-public-staging-" + directory_id)
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
    try:
        info = folder.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Publication staging directory is not private")
    clean_public_staging(folder)
    return folder


@contextmanager
def public_staging(private):
    with tempfile.TemporaryDirectory(prefix="house-public-index-", dir=private, ignore_cleanup_errors=True) as folder:
        with (Path(folder) / "lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield Path(folder), lock.fileno()


def publish(record: Record, *, push=False, rebuild_budget: float = REBUILD_BUDGET_SECONDS) -> dict:
    """Publish the house; if its history cache came from older code, then advance the fresh rebuild."""
    from sqlite3 import DatabaseError
    from .history_writer_store import InvalidWriterCache

    started = time.monotonic()
    notes: dict = {}
    try:
        try:
            result = _publish(record, push=push, notes=notes)
        except (DatabaseError, InvalidWriterCache):
            result = _publish(record, push=push, notes=notes, reset_writer=True, reset_derivatives=True)
        except RetryHistoryCache:
            result = _publish(record, push=push, notes=notes, reset_derivatives=True)
    except Exception as error:
        # Old frames the current code cannot extend or publish: keep the rebuild moving so that it
        # replaces them, rather than failing the same way at every attempt with nothing advancing.
        if notes.get("stale"):
            import traceback
            traceback.clear_frames(error.__traceback__)  # release the served cache held by the failure
            try:
                _advance(record, started + rebuild_budget)
            except Exception:
                pass  # the publication's own failure is the one to report
        raise
    if notes.get("stale"):
        try:
            rebuild = _advance(record, started + rebuild_budget)
        except Exception as error:
            rebuild = {"promoted": False, "error": str(error) or type(error).__name__}
        result = result | {"rebuild": rebuild}
    return result


def _advance(record: Record, deadline: float, *, private=None) -> dict:
    import gc
    from sqlite3 import DatabaseError
    from .history_journal import VerifiedJournal
    from .history_writer_store import InvalidWriterCache, WriterStore

    gc.collect()  # the served cache is no longer referenced; keep only one in memory at a time
    if private is None:
        private = record.common / "house-home"
    with (private / "publisher.lock").open("a+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        journal_path = private / "history-verified.sqlite3"
        writer_path = private / WriterStore.REBUILD_NAME

        def attempt():
            with (WriterStore(private, name=WriterStore.REBUILD_NAME) as writer,
                  VerifiedJournal(journal_path, record, full_code_identity()) as journal):
                return advance_rebuild(record, private, deadline, writer=writer, journal=journal)

        try:
            result = attempt()
        except (DatabaseError, InvalidWriterCache):
            journal_path.unlink(missing_ok=True)
            writer_path.unlink(missing_ok=True)
            result = attempt()
        if result["promoted"]:
            os.replace(writer_path, private / WriterStore.NAME)
        return result


def prepare_history_fragments(history_body, parts, public_nodes, identity, count, private, *,
                              ranged, archive_requested, bounded_runs=False, history_contract=True,
                              run_generation=None, disk=False, cold=False):
    """Prepare and verify one publication's history before updating its public ref."""
    from .history_portion_publish import portion_files, portion_files_from_wire, segmented_portion_files
    from . import history_companion_ranges as ranges
    from .history_companion_publish import MAX_BUNDLE_BYTES, IncrementalProducer, PublicViews
    views = None
    extended_listings = bounded_runs and history_contract
    if ranged and extended_listings:
        from .history_source import SegmentedViews

        views = SegmentedViews(history_body, parts, private / "history-segment-cache")
    elif ranged:
        views = PublicViews(history_body, parts, public_nodes, source_cache=private / "history-source-cache")
    archive_files, archive_transfer = {}, 0
    if archive_requested:
        from . import history_archive_index as archive
        if not extended_listings and count > archive.LEGACY_MAX_SEQUENCE:
            raise ValueError("Archive frame count requires the newer history reader")
        if views is not None:
            archive_files, _ = archive.prepare(
                history_body, parts, public_nodes=public_nodes, views=views,
                checkpoint=private / "history-archive-checkpoint.cache")
        else:
            archive_files, _ = archive.prepare(history_body, parts, public_nodes=public_nodes)
        archive_listing = json.loads(archive_files["archive.json"])
        archive.validate_listing(archive_listing, identity)
        if archive_listing["total_frames"] != count or archive_listing["last_sequence"] != count:
            raise ValueError("Archive publication frame count differs")
        archive_transfer = len(archive_files["archive.json"]) + max(
            (entry[2] for entry in archive_listing["lessons"]), default=0)
    checkpoint = None
    if ranged:
        companion_files, index, checkpoint = ranges.prepare_incremental(
            history_body, parts, public_nodes=public_nodes, expected_identity={**identity, "last_sequence": count},
            checkpoint=None if cold else read_companion_checkpoint(private), views=views)
        costs = ranges.transfers(companion_files, index)

        def reserve(first, stop):
            return ranges.range_reserve(costs, first, stop) + archive_transfer
    else:
        reserve = MAX_BUNDLE_BYTES + archive_transfer
    cache = private / "history-portion-cache"
    if ranged and extended_listings:
        files, stats = segmented_portion_files(views, cache, codec_identity=portion_identity(),
                                              overhead=reserve, run_generation=run_generation, disk=disk)
    elif views is not None:
        verified_wire = views.wire
        del views  # Release source fingerprints before the portion codec builds its own table.
        files, stats = portion_files_from_wire(verified_wire, None, cache, codec_identity=portion_identity(),
                                       overhead=reserve, bounded_runs=bounded_runs, history_contract=history_contract,
                                       run_generation=run_generation)
    else:
        files, stats = portion_files(history_body, parts, cache, codec_identity=portion_identity(),
                                     public_nodes=public_nodes, overhead=reserve,
                                     bounded_runs=bounded_runs, history_contract=history_contract,
                                     run_generation=run_generation)
    portion_body = files["history-portions.json"]
    if ranged:
        cold = ranges.verify_visit(portion_body, index, costs, archive_transfer + stats.get("run_transfer", 0))
        ranges.legacy_listings(companion_files, index)
    else:
        producer = companion_producer(private) if not cold else IncrementalProducer()
        companion_files, stats = producer.prepare(
            history_body, parts, portion_listing=json.loads(portion_body), extra_transfer_bytes=archive_transfer,
            public_nodes=public_nodes, expected_identity=identity)
        checkpoint = producer.checkpoint()
        cold = stats["max_cold_visit_bytes"]
    if not extended_listings:
        from . import history_changes as changes
        catchup = json.loads(companion_files["changes.json"])
        if (catchup["compressed_bytes"] > changes.LEGACY_COMPRESSED_BYTES or
                catchup["decoded_bytes"] > changes.LEGACY_INDEX_BYTES):
            raise ValueError("Catch-up index requires the newer history reader")
    files.update(companion_files)
    files.update(archive_files)
    if any(len(body) > MAX_PUBLIC_BLOB for body in files.values()):
        raise ValueError("History portion exceeds the publication size budget")
    return files, checkpoint, cold


def verified_previous_blobs(record, previous, contents):
    """Use only existing Git blobs at their verified path and expected content hash."""
    from .history_portion_publish import FileBlob

    if not previous:
        return {}
    candidates = {}
    for name, body in contents.items():
        if isinstance(body, FileBlob) and re.fullmatch(r"[0-9a-f]{40}", body.oid or "") and body.unchanged():
            candidates[name.encode()] = (body.oid, len(body))
    if not candidates:
        return {}
    try:
        existing = {}
        for entry in record.git("ls-tree", "-r", "-z", "--full-tree", previous).split(b"\0"):
            if not entry:
                continue
            metadata, name = entry.split(b"\t", 1)
            mode, kind, oid = metadata.split()
            if name in candidates and mode == b"100644" and kind == b"blob" and oid.decode() == candidates[name][0]:
                existing[name] = oid.decode()
        expected = {oid: candidates[name][1] for name, oid in existing.items()}
        if not expected:
            return {}
        queries = ("\n".join(expected)+"\n").encode()
        response = record.git("cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)",
                              data=queries).decode().splitlines()
        verified = {oid for oid, line in zip(expected, response, strict=True)
                    if line == f"{oid} blob {expected[oid]}"}
        return {name.decode(): oid for name, oid in existing.items() if oid in verified}
    except (ValueError, subprocess.CalledProcessError):
        return {}


def publication_blobs_present(record, previous):
    """Check every blob named by an otherwise unchanged Git publication."""
    try:
        entries = record.git("ls-tree", "-r", "-z", "--full-tree", previous).split(b"\0")
        objects = set()
        for entry in entries:
            if entry:
                _, kind, oid = entry.split(b"\t", 1)[0].split()
                if kind != b"blob":
                    return False
                objects.add(oid)
        if not objects:
            return False
        queries = sorted(objects)
        response = record.git("cat-file", "--batch-check=%(objectname) %(objecttype)",
                              data=b"\n".join(queries)+b"\n").splitlines()
        return response == [oid+b" blob" for oid in queries]
    except (ValueError, subprocess.CalledProcessError):
        return False


def publication_tree(git, contents, temp, reused):
    from .history_portion_publish import FileBlob

    git("read-tree", "--empty")
    names, paths = [], []
    for number, (name, body) in enumerate(contents.items()):
        if name in reused:
            continue
        path = Path(temp) / f"blob-{number}"
        if isinstance(body, FileBlob):
            if body.unchanged():
                path = body.path
            else:
                path.write_bytes(body.read())
        else:
            path.write_bytes(body)
        paths.append(str(path))
        names.append(name)
    hashed = []
    for start in range(0, len(paths), 128):
        hashed.extend(git("hash-object", "-w", "--no-filters", "--", *paths[start:start+128]).splitlines())
    blobs = dict(reused)
    for name, oid in zip(names, hashed, strict=True):
        body = contents[name]
        if isinstance(body, FileBlob) and body.oid is not None and oid != body.oid:
            raise ValueError("A prepared public file changed before Git indexed it")
        blobs[name] = oid
    entries = b"".join(f"100644 {blobs[name]}\t{name}".encode() + b"\0" for name in contents)
    git("update-index", "-z", "--index-info", data=entries)
    return git("write-tree")


def _publish(record: Record, *, push=False, notes: dict | None = None, reset_writer=False,
             reset_derivatives=False) -> dict:
    from .history_cache import cache_key

    private = record.common / "house-home"
    private.mkdir(mode=0o700, exist_ok=True)
    with (private / "publisher.lock").open("a+b") as lock, ExitStack() as staging:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            clean_public_staging(private)
            cache_key(private)
            stage = staging.enter_context(public_staging(private))
        except OSError as error:
            # Keep only an unfinished rebuild here, so a publisher timeout
            # can resume the cold work without trusting any original cache.
            scratch = fallback_staging(private, create=True)
            work = scratch / "rebuild"
            stage = staging.enter_context(public_staging(scratch))
            result = _publish_locked(record, work, stage, push=push, notes=notes,
                                     reset_writer=reset_writer, reset_derivatives=True)
            shutil.rmtree(work, ignore_errors=True)
            return result | {"cache": "cold", "cache_detail": str(error)}
        try:
            scratch = fallback_staging(private)
        except (OSError, ValueError):
            scratch = None  # Existing external scratch cannot affect a normal publication.
        result = _publish_locked(record, private, stage, push=push, notes=notes,
                                 reset_writer=reset_writer, reset_derivatives=reset_derivatives)
        if scratch is not None:
            shutil.rmtree(scratch / "rebuild", ignore_errors=True)
        return result


def _publish_locked(record, private, stage, *, push, notes, reset_writer=False, reset_derivatives=False):
    from .history_companion_publish import read_private_state, save_private_state
    from .history_portion_publish import FileBlob
    from .history_writer_store import InvalidWriterCache, WriterStore
    from .history_journal import VerifiedJournal

    private.mkdir(mode=0o700, exist_ok=True)
    with ExitStack() as stack:
        maintain_private_history(private, discard=reset_derivatives)
        journal_path = private / "history-verified.sqlite3"
        if reset_writer:
            (private / WriterStore.NAME).unlink(missing_ok=True)
            journal_path.unlink(missing_ok=True)
        writer = stack.enter_context(WriterStore(private))
        journal = stack.enter_context(VerifiedJournal(journal_path, record, full_code_identity()))
        history_body, summary, parts, snapshot = _history_with_cache(record, private, notes=notes, writer=writer,
                                                                    journal=journal, disk=True)
        next_companion_checkpoint = None
        head = summary["source_head"]
        if not head:
            raise ValueError("No source HEAD")
        contents = {name: committed_blob(record, head, "site/" + name)
                    for name in ("index.html", "house.css", "house.js")}
        room_scripts = RoomScripts()
        room_scripts.feed(contents["index.html"].decode())
        for path in sorted(room_scripts.paths):
            contents[path] = committed_blob(record, head, "site/" + path)
        for page in ("404.html", "restore-room.html", "library-map.html"):
            body = committed_blob(record, head, "site/" + page, optional=True)
            if body is not None:
                contents[page] = body
        contents.update(project_contents(record, head))
        add_portrait_hall(contents, snapshot)
        craft_path = None
        if b"craft.json" in contents["house.js"]:
            from .craft_outcomes import PUBLIC_WINDOW, PUBLIC_WINDOW_BYTES, public_window

            contents["craft.json"] = json.dumps(public_window(
                journal.recent(PUBLIC_WINDOW, PUBLIC_WINDOW_BYTES), summary["seq"], summary["journal_head"], head,
            ), separators=(",", ":")).encode()
            if b"craft_sha256" in contents["house.js"] and len(contents["craft.json"]) <= CRAFT_REPORT_MAX_BYTES:
                digest = hashlib.sha256(contents["craft.json"]).hexdigest()
                craft_path = f"craft/{digest}.json"
                contents[craft_path] = contents["craft.json"]
                snapshot["craft_sha256"] = digest
                summary["craft_sha256"] = digest
        # Only the Chronicle page is public, never its journal input. It is
        # rebuilt from the journal on every publication so it cannot go stale;
        # the committed page is the fallback (and decides whether the room exists).
        chronicle = committed_blob(record, head, "site/chronicle/index.html", optional=True)
        if chronicle is not None:
            try:
                chronicle = chronicle_body(record, contents, snapshot)
            except InvalidWriterCache:
                raise
            except (OSError, ValueError, KeyError, TypeError):
                pass
            contents["chronicle/index.html"] = chronicle
        # Optional Ten-Second Door summary: always rebuilt from the public journal,
        # activated once site/house.js requests now.json or site/now.json is committed.
        door_marker = committed_blob(record, head, "site/now.json", optional=True)
        if door_marker is not None or b"now.json" in contents["house.js"]:
            contents["now.json"] = now_bytes(
                final=snapshot["final"],
                head=snapshot["head"],
                source_head=snapshot["source_head"],
                observed_at=snapshot["observed_at"],
                commits=snapshot["commits"],
                frames=snapshot["frames"],
                nodes=snapshot["nodes"],
                catalog_raw=contents.get("projects.json"),
            )
        contents.update(parts)
        contents["history.json"] = history_body
        bounded_runs = all(marker in contents["house.js"] for marker in
                           (b"history-portions.json", b"history-companion-ranges.json", b"history-runs/"))
        history_contract = bounded_runs and b"historyContractVersion===3" in contents["house.js"]
        if bounded_runs:
            from . import history_runs
            snapshot["run_generation"] = history_runs.source_generation(snapshot["stable_parts"], snapshot["nodes"])
            contents.update(current_snapshot_files(snapshot, bounded_runs=True, history_contract=history_contract))
        else:
            contents.update(current_snapshot_files(snapshot))
        # Dormant first page: only a committed site/first-page.html marker
        # (whose bytes are replaced) asks the publisher to build it.
        if committed_blob(record, head, "site/first-page.html", optional=True) is not None:
            contents.update(first_page_files(snapshot, contents))
        # Dormant until a committed client explicitly requests the new listing.
        # The old current-first reader continues to publish exactly as before.
        portion_requested = b"history-portions.json" in contents["house.js"]
        from .history_companion_ranges import LISTING as COMPANION_RANGES, VERSION as RANGE_VERSION
        ranged = portion_requested and COMPANION_RANGES.encode() in contents["house.js"]
        companion_version = RANGE_VERSION if ranged else 1
        companion_listings = ("rooms.json", "summary.json")
        if ranged:
            companion_listings += (COMPANION_RANGES,)
        if portion_requested:
            summary["history_portions_version"] = 2 if bounded_runs else 1
            if history_contract:
                from .history_portions import HISTORY_CONTRACT_VERSION
                summary["history_portions_version"] = HISTORY_CONTRACT_VERSION
            summary["history_companions_version"] = companion_version
        archive_requested = portion_requested and any(
            b"archive.json" in contents[name] for name in ("index.html", "house.js"))
        if archive_requested:
            summary["history_archive_version"] = 1
        if bounded_runs:
            summary["history_runs_version"] = history_runs.VERSION
            summary["history_run_generation"] = snapshot["run_generation"]
            run_directory = history_runs.directory_path(
                {"journal_head": summary["journal_head"], "source_head": head},
                snapshot["run_generation"] if history_contract else None)
        # External components are copied only when the captured committed client
        # requests them. Inline copies need no separate publisher assets.
        for asset in ("history-companions.js", "history-companion-loader.js", "history-archive.js"):
            if any(asset.encode() in contents[name] for name in ("index.html", "house.js")):
                contents[asset] = committed_blob(record, head, "site/" + asset)
        # Visitors poll this tiny file and fetch a new snapshot when it changes.
        contents["head.json"] = json.dumps(summary, separators=(",", ":"), sort_keys=True).encode()
        try:
            contents["balance.json"] = json.dumps(building_balance(record, head), separators=(",", ":")).encode()
        except (OSError, ValueError, subprocess.SubprocessError):
            pass  # The balance is a view; never block publication of the record.
        contents[".nojekyll"] = b""
        ref = "refs/heads/" + BRANCH
        previous = record.ref(ref)
        retain_current_snapshots(record, previous, contents)
        if craft_path:
            retain_craft_reports(record, previous, contents, craft_path)
        if any(len(body) > MAX_PUBLIC_BLOB for body in contents.values()):
            raise ValueError("Public snapshot exceeds the publication size budget")
        temp, stage_lock = stage
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(temp) / "index"),
                   GIT_AUTHOR_NAME="Emberhall", GIT_AUTHOR_EMAIL="house@local",
                   GIT_COMMITTER_NAME="Emberhall", GIT_COMMITTER_EMAIL="house@local")
        def git(*args, data=None):
            return subprocess.run(["git", "-C", str(record.root), *args], env=env,
                                  input=data, capture_output=True, check=True, pass_fds=(stage_lock,)).stdout.decode().strip()
        previous_root = previous is not None and len(git("rev-list", "--parents", "-n", "1", previous).split()) == 1
        remote_head = None
        recovering = False
        if push:
            remote_head = remote_pages_head(record, ref)
            verified_remote = record.ref(VERIFIED_REMOTE_REF)
            if remote_head and remote_head != verified_remote:
                if remote_head != previous:
                    raise ValueError("Pages branch diverged remotely; reconcile before publication")
                # Record a matching deployment before the local ref can move. This
                # covers legacy installs and interrupted post-push verification.
                git("update-ref", VERIFIED_REMOTE_REF, remote_head)
            if previous and previous != remote_head and oversized_unpublished(record, previous, remote_head):
                # Preserve the rejected local tip before replacing it with a clean root.
                recovery = "refs/house-publication-recovery/" + previous
                saved = record.ref(recovery)
                if saved not in (None, previous):
                    raise ValueError("Publication recovery ref conflicts")
                if saved is None:
                    record.git("update-ref", recovery, previous, "0" * 40)
                recovering = True
        proof_path = private / VERIFIED_TREE
        proof = read_private_state(proof_path, 256, key=writer.key)
        if previous_root and not recovering and proof == previous.encode():
            try:
                old = json.loads(previous_blob(record, previous, "head.json") or b"{}")
            except ValueError:
                old = {}
            if (isinstance(old, dict) and old.get("history_version") == 4
                    and (old.get("journal_head"), old.get("source_head")) == (summary["journal_head"], summary["source_head"])
                    and record.git("ls-tree", previous, "--", "current.json")
                    and old.get("craft_sha256") == summary.get("craft_sha256")
                    and (not craft_path or record.git("ls-tree", previous, "--", craft_path))
                    and (not portion_requested or (old.get("history_portions_version") == summary["history_portions_version"]
                         and old.get("history_companions_version") == companion_version
                         and all(record.git("ls-tree", previous, "--", path) for path in
                                 ("history-portions.json", "changes.json", *companion_listings))))
                    and (not archive_requested or (old.get("history_archive_version") == 1
                         and record.git("ls-tree", previous, "--", "archive.json")))
                    and (not bounded_runs or (old.get("history_runs_version") == summary["history_runs_version"]
                         and old.get("history_run_generation") == summary["history_run_generation"]
                         and record.git("ls-tree", previous, "--", run_directory)))
                    and publication_blobs_present(record, previous)):
                if push:
                    push_pages(record, git, ref, previous, remote_head)
                return {"changed": False, "commit": previous, "pushed": push}
        try:
            if portion_requested:
                from .history_portion_publish import retain_listings
                # Prepare and verify all fragments before creating a Git tree.
                identity = {"house_id": snapshot["final"]["house_id"],
                            "journal_head": summary["journal_head"], "source_head": head}
                inputs = parts
                if not (ranged and history_contract):
                    def inputs(name):
                        value = parts[name]
                        return value.read() if isinstance(value, FileBlob) else value
                portion_contents, next_companion_checkpoint, _ = prepare_history_fragments(
                    history_body, inputs, None, identity, summary["seq"], private,
                    ranged=ranged, archive_requested=archive_requested, bounded_runs=bounded_runs,
                    history_contract=history_contract, run_generation=snapshot.get("run_generation"), disk=True,
                    cold=reset_derivatives)
                def previous_portion(path, limit):
                    if not previous:
                        return None
                    try:
                        size = int(record.git("cat-file", "-s", previous + ":" + path))
                    except (ValueError, subprocess.CalledProcessError):
                        return None
                    if size > limit:
                        return None
                    return previous_blob(record, previous, path)
                previous_portion.prefetch = lambda requests: archive_previous_blobs(record, previous, requests)
                if previous:
                    previous_portion.companion_batch = lambda requests: previous_blobs(
                        record, previous, requests, r"history/(?:rooms|summary|changes)-[0-9a-f]{64}\.json\.gz",
                        2_000_000, HISTORY_COMPANION_RETAINED_BYTES)
                retain_listings(portion_contents, previous_portion)
                if bounded_runs:
                    history_runs.retain(portion_contents, previous_portion, current=contents)
                checks_path = private / RANGE_CHECKS
                checks_raw = read_private_state(checks_path, 256_000, key=writer.key)
                try:
                    parsed = json.loads(checks_raw) if checks_raw is not None else []
                    checks = {item for item in parsed if isinstance(item, str) and re.fullmatch(r"[0-9a-f]{64}", item)}
                except (ValueError, TypeError):
                    checks = set()
                retain_history_companions(portion_contents, previous_portion, range_checks=checks)
                save_private_state(checks_path, json.dumps(sorted(checks)).encode(), key=writer.key)
                if archive_requested:
                    retain_archive_history(portion_contents, previous_portion)
                contents.update(portion_contents)
        except (ValueError, OSError, KeyError, IndexError, TypeError, EOFError, RecursionError, zlib.error) as error:
            if reset_derivatives or isinstance(error, InvalidWriterCache):
                raise
            raise RetryHistoryCache(str(error)) from error
        reused = verified_previous_blobs(record, previous, contents)
        try:
            try:
                tree = publication_tree(git, contents, temp, reused)
            except subprocess.CalledProcessError:
                if not reused:
                    raise
                # If an object disappeared after preflight, write it again
                # from the checked publisher file before updating the ref.
                tree = publication_tree(git, contents, temp, {})
        except (ValueError, OSError) as error:
            if reset_derivatives:
                raise
            raise RetryHistoryCache(str(error)) from error
        if previous_root and not recovering and git("rev-parse", previous + "^{tree}") == tree:
            save_companion_checkpoint(private, next_companion_checkpoint)
            save_private_state(proof_path, previous.encode(), key=writer.key)
            if push:
                push_pages(record, git, ref, previous, remote_head)
                return {"changed": False, "commit": previous, "pushed": True}
            return {"changed": False, "commit": previous}
        commit = git("commit-tree", tree, data=f"Emberhall journal view through {summary['seq']}\n".encode())
        git("update-ref", ref, commit, previous or "0" * 40)
        save_private_state(proof_path, commit.encode(), key=writer.key)
        save_companion_checkpoint(private, next_companion_checkpoint)
        if push:
            push_pages(record, git, ref, commit, remote_head)
    return {"changed": True, "commit": commit, "pushed": push,
            "url": "https://someblueman.github.io/emberhall/"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--push", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(publish(Record(args.repo), push=args.push), indent=2))
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(json.dumps({"published": False, "error": type(error).__name__, "detail": str(error)}))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
