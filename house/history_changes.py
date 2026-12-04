"""Experimental exact catch-up index over already-public frames; not activated.

No journal replay or private filtering lives here. The publisher must supply its
existing public projection and bind these bytes to that publication's identity.
"""
from __future__ import annotations

from bisect import bisect_left
import hashlib
import gzip
import zlib
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import time

LEGACY_INDEX_BYTES = 4_000_000
LEGACY_COMPRESSED_BYTES = 1_000_000
MAX_INDEX_BYTES = 8_000_000
MAX_RESULT_BYTES = 4_000_000
MAX_COMPRESSED_BYTES = 2_000_000
MAX_LISTING_BYTES = 2048


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8", "backslashreplace")


# ECMAScript WhiteSpace + LineTerminator, matching titleFor().trim(). Python's
# strip() differs for BOM and several control characters.
_JS_SPACE = "\u0009\u000a\u000b\u000c\u000d\u0020\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
_MISSING = object()


def _integer(value):
    return type(value) is int or (type(value) is float and math.isfinite(value) and value.is_integer())


def _same_number(left, right):
    return type(left) in (int, float) and type(right) in (int, float) and left == right


def _title(project):
    title = project.get("title")
    return title if isinstance(title, str) and title.strip(_JS_SPACE) and title != project.get("id") else "Untitled project"


def _project_changes(previous, project, sequence):
    title = _title(project)
    common = {"id": project.get("id") or title, "title": title,
              "status": project.get("status"), "seq": sequence}
    stages = project.get("milestones")
    completed = project.get("completed")
    completed = completed if isinstance(completed, list) else []
    earlier = (previous or {}).get("completed")
    earlier = earlier if isinstance(earlier, list) else []
    receipts = [entry for entry in completed if _same_number(entry.get("sequence"), sequence)
                and _integer(entry.get("stage")) and entry["stage"] >= 0
                and isinstance(stages, list) and entry["stage"] < len(stages)
                and not any(_same_number(old.get("stage"), entry["stage"])
                            and _same_number(old.get("sequence"), entry["sequence"]) for old in earlier)]
    if receipts:
        result = []
        for entry in receipts:
            row = {**common, "verb": f"{'Final stage' if project['status'] == 'done' else 'Stage'} {int(entry['stage'])+1} of {len(stages)} completed"}
            milestone = entry.get("milestone") or stages[int(entry["stage"])].get("milestone", _MISSING)
            if milestone is not _MISSING:
                row["milestone"] = milestone
            result.append(row)
        return result
    if (previous or {}).get("status") == project.get("status"):
        return []
    verb = {"active": "Project started", "done": "Milestone completed", "dropped": "Project dropped"}.get(project.get("status"))
    return [{**common, "verb": verb}] if verb else []


class Builder:
    """Append catch-up observations with bounded last-frame and room context."""
    def __init__(self, identity):
        self.result = {"version": 1, "journal_head": identity['journal_head'],
                       "source_head": identity.get('source_head'), "sequences": [],
                       "tasks": [], "rooms": [], "projects": []}
        self.seen_rooms = {}
        self.previous = {}

    def add(self, frame):
        sequences, tasks, rooms, projects = (self.result[key] for key in
                                            ('sequences', 'tasks', 'rooms', 'projects'))
        previous, seen_rooms = self.previous, self.seen_rooms
        index = len(sequences)
        seq = frame["seq"]
        if type(seq) is not int or seq < 1 or (sequences and seq <= sequences[-1]):
            raise ValueError("Public frame sequences must strictly increase")
        sequences.append(seq)
        event = frame.get("event") or {}
        if event.get("op") == "finish" and event.get("title"):
            task_id = event["title"]
            meta = next((task for task in previous.get("tasks", []) if task["id"] == task_id), {})
            tasks.append([index, task_id, {"title": meta.get("plain") or meta.get("title") or task_id, "seq": seq}])
        for room in frame.get("rooms", []):
            signature = f"{room.get('status') or 'open'}:{room.get('name') or ''}"
            old = seen_rooms.get(room["id"])
            changed = old is None or old[0] != signature
            prior = old[1] if old else -2
            if changed or prior != index-1:
                row = {"status": room.get("status") or "open", "seq": seq}
                if "name" in room:
                    row["name"] = room["name"]
                rooms.append([index, prior, changed, row])
            seen_rooms[room["id"]] = (signature, index)
        old_projects = {project.get("id") or _title(project): project
                        for project in previous.get("shelf", {}).get("projects", [])}
        for project in frame.get("shelf", {}).get("projects", []):
            if project.get("status") not in {"active", "done"}:
                continue
            old = old_projects.get(project.get("id") or _title(project))
            for row in _project_changes(old, project, seq):
                projects.append([index, row])
        self.previous = frame

    def finish(self, identity):
        self.result.update(journal_head=identity['journal_head'], source_head=identity.get('source_head'))
        if len(packed(self.result)) > MAX_INDEX_BYTES:
            raise ValueError("Change index exceeds byte ceiling; partition it before publishing")
        return self.result


def build(projection):
    """Encode sparse observations; frame ordinal stays separate from event number."""
    builder = Builder(projection)
    for frame in projection['frames']:
        builder.add(frame)
    return builder.finish(projection)


def validate(value, journal_head, source_head):
    """Reject a different publication and malformed record ordinals before query."""
    if not isinstance(value, dict):
        raise ValueError("Expected a change index object")
    if len(packed(value)) > MAX_INDEX_BYTES:
        raise ValueError("Change index exceeds byte ceiling")
    if set(value) != {"version", "journal_head", "source_head", "sequences", "tasks", "rooms", "projects"}:
        raise ValueError("Unexpected change index fields")
    if (type(value.get("version")) is not int or value.get("version") != 1 or value.get("journal_head") != journal_head
            or value.get("source_head") != source_head):
        raise ValueError("Change index identity mismatch")
    seqs = value.get("sequences")
    if not isinstance(seqs, list) or any(type(seq) is not int or seq < 1 for seq in seqs):
        raise ValueError("Invalid sequence index")
    if any(a >= b for a, b in zip(seqs, seqs[1:])):
        raise ValueError("Unordered sequence index")
    for key, width, row_position in (("tasks", 3, 2), ("rooms", 4, 3), ("projects", 2, 1)):
        records = value.get(key)
        if not isinstance(records, list):
            raise ValueError("Missing change records")
        previous = -1
        for record in records:
            if (not isinstance(record, list) or len(record) != width or type(record[0]) is not int
                    or not 0 <= record[0] < len(seqs) or record[0] < previous
                    or not isinstance(record[row_position], dict)
                    or record[row_position].get("seq") != seqs[record[0]]):
                raise ValueError("Invalid change record")
            row = record[row_position]
            if key == "tasks" and (not isinstance(record[1], str) or not record[1]
                                   or set(row) != {"title", "seq"} or not isinstance(row["title"], str)):
                raise ValueError("Invalid task change")
            if key == "rooms" and (not {"status", "seq"} <= set(row) <= {"status", "seq", "name"}
                                   or not isinstance(row["status"], str)
                                   or ("name" in row and not isinstance(row["name"], str))):
                raise ValueError("Invalid room change")
            if key == "projects" and (not {"id", "title", "status", "seq", "verb"} <= set(row)
                                      <= {"id", "title", "status", "seq", "verb", "milestone"}
                                      or any(not isinstance(row[field], str) for field in row if field not in {"seq", "milestone"})
                                      or ("milestone" in row and row["milestone"] is not None
                                          and not isinstance(row["milestone"], str))):
                raise ValueError("Invalid project change")
            previous = record[0]
            if key == "rooms" and (type(record[1]) is not int or not -2 <= record[1] < record[0]
                                   or type(record[2]) is not bool):
                raise ValueError("Invalid room observation")
    return value


def query(value, end_index, requested_start=None):
    """Match buildCatchupDigest, including its last-50-frames default and gaps.

    Call validate() once on receipt before using this trusted local structure.
    The result ceiling refuses excess rather than silently dropping changes.
    """
    seqs = value["sequences"]
    if type(end_index) is not int:
        raise ValueError("End must be a frame ordinal")
    end = min(max(end_index+1, 0), len(seqs))
    if not end:
        return {"startSeq": 0, "endSeq": 0, "count": 0, "isDefault": True,
                "tasks": [], "rooms": [], "projects": []}
    default = not (_integer(requested_start) and 0 < requested_start <= seqs[end-1])
    start = max(0, end-50) if default else bisect_left(seqs, requested_start, 0, end)
    def records(key):
        rows = value[key]
        first = bisect_left(rows, start, key=lambda row: row[0])
        last = bisect_left(rows, end, key=lambda row: row[0])
        return rows[first:last]

    tasks, seen = [], set()
    for index, task_id, row in records("tasks"):
        if start <= index < end and task_id not in seen:
            seen.add(task_id)
            tasks.append(dict(row))
    rooms = [dict(row) for index, prior, changed, row in records("rooms")
             if start <= index < end and (changed or prior < start-1)]
    projects = [dict(row) for index, row in records("projects") if start <= index < end]
    result = {"startSeq": seqs[start], "endSeq": seqs[end-1], "count": end-start,
              "isDefault": default, "tasks": tasks, "rooms": rooms, "projects": projects}
    if len(packed(result)) > MAX_RESULT_BYTES:
        raise ValueError("Catch-up answer exceeds byte ceiling; request a smaller range")
    return result


def seal(value):
    """A deterministic gzip companion and a small publication-bound listing."""
    validate(value, value["journal_head"], value["source_head"])
    raw = packed(value)
    compressed = gzip.compress(raw, mtime=0)
    if len(compressed) > MAX_COMPRESSED_BYTES:
        raise ValueError("Compressed change index exceeds byte ceiling")
    digest = hashlib.sha256(compressed).hexdigest()
    listing = {"version": 1, "journal_head": value["journal_head"], "source_head": value["source_head"],
               "path": f"history/changes-{digest}.json.gz", "sha256": digest,
               "compressed_bytes": len(compressed), "decoded_bytes": len(raw)}
    if len(packed(listing)) > MAX_LISTING_BYTES:
        raise ValueError("Change listing exceeds byte ceiling")
    return listing, compressed


def open_index(listing, compressed, journal_head, source_head):
    """Validate before installing; never return a partial or mismatched index.

    The decompressor stops at the decoded ceiling and rejects trailing members.
    The caller retains its last valid view on any error from this function.
    """
    if not isinstance(listing, dict) or not isinstance(compressed, bytes):
        raise ValueError("Expected a listing object and companion bytes")
    if len(packed(listing)) > MAX_LISTING_BYTES:
        raise ValueError("Change listing exceeds byte ceiling")
    if (set(listing) != {"version", "journal_head", "source_head", "path", "sha256", "compressed_bytes", "decoded_bytes"}
            or type(listing["version"]) is not int or listing["version"] != 1 or listing["journal_head"] != journal_head
            or listing["source_head"] != source_head):
        raise ValueError("Change listing identity mismatch")
    digest = listing["sha256"]
    if (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or listing["path"] != f"history/changes-{digest}.json.gz"):
        raise ValueError("Unsafe change companion path")
    if (type(listing["compressed_bytes"]) is not int or not 0 < listing["compressed_bytes"] <= MAX_COMPRESSED_BYTES
            or type(listing["decoded_bytes"]) is not int or not 0 < listing["decoded_bytes"] <= MAX_INDEX_BYTES
            or len(compressed) != listing["compressed_bytes"]
            or hashlib.sha256(compressed).hexdigest() != digest):
        raise ValueError("Change companion bytes mismatch")
    try:
        inflater = zlib.decompressobj(16+zlib.MAX_WBITS)
        raw = inflater.decompress(compressed, listing["decoded_bytes"]+1)
        if (len(raw) != listing["decoded_bytes"] or not inflater.eof
                or inflater.unused_data or inflater.unconsumed_tail):
            raise ValueError("Change companion decoded size mismatch")
        value = json.loads(raw)
    except (zlib.error, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Malformed change companion") from error
    return validate(value, journal_head, source_head)


def write_bundle(value, destination):
    """Export to a new local directory; existing files are never replaced.

    The listing is written last, so a failed export cannot expose a listing
    pointing at an unwritten companion. This is not the public publisher.
    """
    destination = Path(destination)
    listing, companion = seal(value)
    destination.mkdir()  # fences an existing directory or concurrent writer
    (destination/"history").mkdir()
    (destination/listing["path"]).write_bytes(companion)
    body = packed(listing)
    (destination/"changes.json").write_bytes(body)
    return {"changes.json": {"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()},
            listing["path"]: {"bytes": len(companion), "sha256": listing["sha256"]}}


def javascript_oracle(wire, queries, source):
    """Run the actual shipped decoder and reducer, without evaluating page startup."""
    runner = r'''
const fs=require('node:fs'), vm=require('node:vm');
const code=fs.readFileSync(process.argv[1],'utf8');
const between=(first,last)=>code.slice(code.indexOf(first),code.indexOf(last));
const functions=between('function titleFor(', 'const p =')+
 between('function projectProgressChanges(', 'let catchupStartSeq=')+
 between('function decodePublicHistory(', 'function refreshView(');
const ctx=vm.createContext({});vm.runInContext(functions,ctx);
const wire=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const queries=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
const full=ctx.decodePublicHistory(wire);
process.stdout.write(JSON.stringify(queries.map(([end,start])=>ctx.buildCatchupDigest(full.frames,end,start))));
'''
    with tempfile.TemporaryDirectory(prefix="history-changes-") as folder:
        folder = Path(folder)
        (folder/"wire.json").write_bytes(packed(wire))
        (folder/"queries.json").write_bytes(packed(queries))
        run = subprocess.run(["node", "-e", runner, str(source), str(folder/"wire.json"), str(folder/"queries.json")],
                             capture_output=True, check=True, timeout=180)
        return json.loads(run.stdout)


def measure(repository, publication, source, output=None):
    from .public_history import decode, join_parts
    if not re.fullmatch(r"[0-9a-f]{40}", publication):
        raise ValueError("Pin a full local publication commit")
    def blob(path):
        return subprocess.check_output(["git", "-C", str(repository), "show", publication+":"+path])
    listing = json.loads(blob("history.json"))
    parts = {part["path"]: blob(part["path"]) for part in listing["parts"]}
    wire = {**join_parts(listing, parts), "parts": []}
    full = decode(wire)
    if len(full["frames"]) < 50000:
        raise ValueError("At least 50000 public frames required")
    started = time.monotonic()
    value = build(full)
    validate(value, full["journal_head"], full["source_head"])
    elapsed = time.monotonic()-started
    total = len(full["frames"])
    queries = [(end, start) for end in (0, 127, total//2, total-1)
               for start in (None, 1, full["frames"][max(0, end-60)]["seq"], full["frames"][end]["seq"])]
    oracle = javascript_oracle(wire, queries, source)
    query_started = time.monotonic()
    answers = [query(value, *args) for args in queries]
    query_elapsed = time.monotonic()-query_started
    if oracle != answers:
        failed = [args for args, old, new in zip(queries, oracle, answers) if old != new]
        raise ValueError(f"JavaScript equality failed for {failed}")
    if packed(value) != packed(build(full)):
        raise ValueError("Nondeterministic index")
    listing, companion = seal(value)
    if open_index(listing, companion, full["journal_head"], full["source_head"]) != value:
        raise ValueError("Sealed index round trip differs")
    report = {"frames": total, "journal_head": full["journal_head"],
            "source_head": full["source_head"], "index_bytes": len(packed(value)),
            "gzip_bytes": len(companion), "listing_bytes": len(packed(listing)),
            "sha256": hashlib.sha256(packed(value)).hexdigest(),
            "build_validate_seconds": round(elapsed, 3), "equal_queries": len(queries), "query_seconds": round(query_elapsed, 4),
            "records": {key: len(value[key]) for key in ("tasks", "rooms", "projects")},
            "max_answer_bytes": max(map(lambda answer: len(packed(answer)), answers))}
    if output is not None:
        report["bundle_files"] = write_bundle(value, output)
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, required=True)
    parser.add_argument("--publication", required=True)
    parser.add_argument("--source", type=Path, default=Path("site/house.js"))
    parser.add_argument("--output", type=Path, help="Optional new local bundle directory; never published")
    args = parser.parse_args()
    print(json.dumps(measure(args.repository, args.publication, args.source, args.output), indent=2))
