"""HMAC-authenticated incremental on-disk index for Hearth Lens queries.

Derived cache only: refs/heads/house-ledger and refs/house/foundation remain the
sole journal authority. Reuses the house's existing private integrity key under
a distinct HMAC purpose so a tampered, missing, insecure, mismatched, or
code-changed index always returns None and falls back cleanly to verified
streaming from the foundation.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
import hashlib
import hmac
import json
import os
from pathlib import Path
import stat
import struct
import zipfile
import zlib

from .governance import canonical
from . import record_checkpoint

INDEX_NAME = "hearth-lens-index-v1.idx"
MAGIC = b"EHLIDX01"
FORMAT_VERSION = 1
CODEC = "zlib-json"
MAC_SIZE = 32
PURPOSE = b"emberhall-lens-index-v1"
MAX_HEADER_BYTES = 8192
MAX_INDEX_BYTES = 512 * 1024 * 1024
MAX_DECOMPRESSED_BYTES = 1024 * 1024 * 1024
SAVE_TAIL_THRESHOLD = 50
SAVE_INTERVAL_SECONDS = 60

_INDEX_KEYS = (
    "by_task",
    "by_actor",
    "by_link",
    "edges",
    "help_seeds_by_task",
    "help_seeds_by_actor",
    "run_seeds_by_task",
    "run_seeds_by_resident",
    "expiries",
    "leases",
    "run_residents",
    "last_run_finish",
)
_FALLBACK_ERRORS = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    UnicodeDecodeError,
    RecursionError,
    RuntimeError,
    ImportError,
    zipfile.BadZipFile,
    zlib.error,
)


def empty_index() -> dict:
    """Return an empty incremental Hearth Lens index at sequence 0."""
    return {"sequence": 0, **{key: {} for key in _INDEX_KEYS}}


def _append_unique_seq(mapping: dict[str, list[int]], key: str, sequence: int) -> None:
    lst = mapping.get(key)
    if lst is None:
        mapping[key] = [sequence]
    elif lst[-1] != sequence:
        lst.append(sequence)


def _append_value(mapping: dict[str, list], key: str, value) -> None:
    lst = mapping.get(key)
    if lst is None:
        mapping[key] = [value]
    else:
        lst.append(value)


def update_index(index: dict, events: Iterable[tuple[int, dict]]) -> None:
    """Advance ``index`` over strictly consecutive 1-based ``(sequence, event)`` pairs."""
    from .hearth_lens import LINK_FIELDS, event_data

    by_task = index["by_task"]
    by_actor = index["by_actor"]
    by_link = index["by_link"]
    edges = index["edges"]
    help_seeds_by_task = index["help_seeds_by_task"]
    help_seeds_by_actor = index["help_seeds_by_actor"]
    run_seeds_by_task = index["run_seeds_by_task"]
    run_seeds_by_resident = index["run_seeds_by_resident"]
    expiries = index["expiries"]
    leases = index["leases"]
    run_residents = index["run_residents"]
    last_run_finish = index["last_run_finish"]
    link_fields = LINK_FIELDS
    expected_seq = index["sequence"] + 1

    for sequence, event in events:
        if sequence != expected_seq:
            raise ValueError(f"lens index expected sequence {expected_seq}, got {sequence}")
        expected_seq += 1
        op = event["op"]
        actor = event["actor"]
        data = event_data(event)
        task_val = data.get("task")
        if type(task_val) is str:
            _append_unique_seq(by_task, task_val, sequence)
        if type(actor) is str:
            _append_unique_seq(by_actor, actor, sequence)

        if op == "claim":
            prior = leases.get(data["task"])
            if prior is not None:
                owner, lease_sequence, until = prior
                if lease_sequence > last_run_finish.get(owner, 0) and until <= event["at"]:
                    expiries[str(sequence)] = {
                        "kind": "expired lease before reclaim",
                        "generation": int(data["expect"]),
                        "lease_until": until,
                        "compared_at": event["at"],
                        "basis": "clock inference, not a recorded expiry event or process observation",
                    }
        if op in ("claim", "renew"):
            leases[data["task"]] = [actor, sequence, event["at"] + data["seconds"]]
        elif op in ("release", "finish"):
            leases.pop(data["task"], None)
        elif op == "life":
            kind = data.get("kind")
            if kind == "help":
                req_key = "request:" + data["request"]
                if type(task_val) is str:
                    _append_value(help_seeds_by_task, task_val, req_key)
                if type(actor) is str:
                    _append_value(help_seeds_by_actor, actor, req_key)
                review_run = data.get("review_run")
                if type(review_run) is str and review_run:
                    _append_value(edges, "run:" + review_run, req_key)
            elif kind == "run-start":
                run_id = data["run"]
                run_key = "run:" + run_id
                res_id = data["resident"]
                run_residents[run_id] = res_id
                if type(task_val) is str:
                    _append_value(run_seeds_by_task, task_val, run_key)
                if type(res_id) is str:
                    _append_value(run_seeds_by_resident, res_id, run_key)
                help_request = data.get("help_request")
                if type(help_request) is str and help_request:
                    req_key = "request:" + help_request
                    _append_value(edges, req_key, run_key)
                    _append_value(edges, run_key, req_key)
            elif kind == "run-finish":
                owner = run_residents.pop(data["run"])
                last_run_finish[owner] = sequence

        for field, kind in link_fields:
            if field not in data:
                continue
            value = data[field]
            if type(value) is str:
                _append_unique_seq(by_link, f"{kind}:{value}", sequence)

    index["sequence"] = expected_seq - 1


def query_index(index: dict, *, task: str | None = None, resident: str | None = None) -> set[int]:
    """Return the exact set of 1-based matching sequences for one selector."""
    if (task is None) == (resident is None):
        raise ValueError("select exactly one task or resident")
    matched: set[int] = set()
    pending: list[str] = []
    if task is not None:
        matched.update(index["by_task"].get(task, ()))
        pending.extend(index["help_seeds_by_task"].get(task, ()))
        pending.extend(index["run_seeds_by_task"].get(task, ()))
    else:
        assert resident is not None
        matched.update(index["by_actor"].get(resident, ()))
        pending.extend(index["help_seeds_by_actor"].get(resident, ()))
        pending.extend(index["run_seeds_by_resident"].get(resident, ()))

    by_link = index["by_link"]
    edges = index["edges"]
    visited: set[str] = set()
    while pending:
        link = pending.pop()
        if link not in visited:
            visited.add(link)
            matched.update(by_link.get(link, ()))
            pending.extend(edges.get(link, ()))
    return matched


def _compute_mac(key: bytes, header_bytes: bytes, payload_bytes: bytes) -> bytes:
    mac = hmac.new(key, PURPOSE + b"\0", hashlib.sha256)
    mac.update(struct.pack(">I", len(header_bytes)))
    mac.update(header_bytes)
    mac.update(payload_bytes)
    return mac.digest()


def _valid_index(value: object, sequence: int) -> bool:
    if not isinstance(value, dict) or value.get("sequence") != sequence:
        return False
    return all(isinstance(value.get(key), dict) for key in _INDEX_KEYS)


def read_index_header(path: Path) -> dict | None:
    """Read header metadata for save throttling; loading still verifies the full HMAC."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb", buffering=0) as stream:
            info = os.fstat(stream.fileno())
            if not record_checkpoint._is_private_file(info, MAX_INDEX_BYTES):
                return None
            prefix_len = len(MAGIC) + 4
            prefix = stream.read(prefix_len)
            if len(prefix) != prefix_len or not prefix.startswith(MAGIC):
                return None
            header_len = struct.unpack(">I", prefix[len(MAGIC):])[0]
            if (not 0 < header_len <= MAX_HEADER_BYTES
                    or prefix_len + header_len + MAC_SIZE >= info.st_size):
                return None
            header = json.loads(stream.read(header_len).decode("utf-8"))
        if not isinstance(header, dict):
            return None
        if header.get("version") != FORMAT_VERSION or header.get("codec") != CODEC:
            return None
        if not record_checkpoint._is_hex(header.get("source_sha256"), 64):
            return None
        return header
    except _FALLBACK_ERRORS:
        return None


def save_index(
    checkpoint_dir: Path | str,
    anchor: str,
    commit: str,
    sequence: int,
    index: dict,
    *,
    source_sha256: str | None = None,
) -> Path:
    """Seal and atomically write an authenticated Hearth Lens index."""
    if not record_checkpoint._is_hex(anchor, 40) or not record_checkpoint._is_hex(commit, 40):
        raise ValueError("lens index anchor and commit must be 40-character lowercase SHA-1 hex")
    if type(sequence) is not int or sequence < 1:
        raise ValueError("lens index sequence must be a positive integer")
    if not _valid_index(index, sequence):
        raise ValueError("lens index payload must match sequence and required tables")
    code_digest = record_checkpoint.reducer_source_sha256() if source_sha256 is None else source_sha256
    if not record_checkpoint._is_hex(code_digest, 64):
        raise ValueError("source_sha256 must be a 64-character lowercase SHA-256 hex")

    folder = record_checkpoint._ensure_private_dir(Path(checkpoint_dir))
    key = record_checkpoint.read_key(folder)
    if key is None:
        raise PermissionError("existing house integrity key is unavailable")
    header = {
        "anchor": anchor,
        "codec": CODEC,
        "commit": commit,
        "sequence": sequence,
        "source_sha256": code_digest,
        "version": FORMAT_VERSION,
    }
    header_bytes = canonical(header)
    if len(header_bytes) > MAX_HEADER_BYTES:
        raise ValueError("lens index header exceeds maximum size")
    raw_json = json.dumps(
        index, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    payload_bytes = zlib.compress(raw_json, level=1)
    mac = _compute_mac(key, header_bytes, payload_bytes)
    envelope = MAGIC + struct.pack(">I", len(header_bytes)) + header_bytes + mac + payload_bytes
    if len(envelope) > MAX_INDEX_BYTES:
        raise ValueError("lens index exceeds maximum size")
    target = folder / INDEX_NAME
    record_checkpoint._atomic_write_private(target, envelope, prefix=".lens-idx-")
    return target


def load_index(
    checkpoint_dir: Path | str,
    anchor: str,
    commits: Sequence[str],
    *,
    source_sha256: str | None = None,
) -> tuple[int, dict] | None:
    """Verify and load a sealed lens index matching ``(anchor, commits, source_sha256)``."""
    if not commits or commits[0] != anchor or not record_checkpoint._is_hex(anchor, 40):
        return None
    folder = Path(checkpoint_dir)
    try:
        dir_info = os.lstat(folder)
    except OSError:
        return None
    if (not stat.S_ISDIR(dir_info.st_mode)
            or stat.S_ISLNK(dir_info.st_mode)
            or dir_info.st_uid != os.getuid()
            or dir_info.st_mode & 0o077):
        return None
    key = record_checkpoint.read_key(folder)
    if key is None:
        return None
    raw = record_checkpoint._read_private_file(folder / INDEX_NAME, max_bytes=MAX_INDEX_BYTES)
    if raw is None or len(raw) < len(MAGIC) + 4 + MAC_SIZE:
        return None
    if raw[:len(MAGIC)] != MAGIC:
        return None
    header_len = struct.unpack(">I", raw[len(MAGIC):len(MAGIC) + 4])[0]
    header_start = len(MAGIC) + 4
    header_end = header_start + header_len
    mac_end = header_end + MAC_SIZE
    if not (0 < header_len <= MAX_HEADER_BYTES) or mac_end >= len(raw):
        return None
    header_bytes = raw[header_start:header_end]
    mac = raw[header_end:mac_end]
    payload_bytes = raw[mac_end:]

    expected_mac = _compute_mac(key, header_bytes, payload_bytes)
    if not hmac.compare_digest(expected_mac, mac):
        return None

    try:
        expected_digest = record_checkpoint.reducer_source_sha256() if source_sha256 is None else source_sha256
        header = json.loads(header_bytes.decode("utf-8"))
        if not isinstance(header, dict):
            return None
        if header.get("version") != FORMAT_VERSION or header.get("codec") != CODEC:
            return None
        if header.get("anchor") != anchor or header.get("source_sha256") != expected_digest:
            return None
        sequence = header.get("sequence")
        commit = header.get("commit")
        if (type(sequence) is not int or not 1 <= sequence <= len(commits)
                or not record_checkpoint._is_hex(commit, 40)
                or commits[sequence - 1] != commit):
            return None
        decompressor = zlib.decompressobj()
        decompressed = decompressor.decompress(payload_bytes, MAX_DECOMPRESSED_BYTES + 1)
        if len(decompressed) > MAX_DECOMPRESSED_BYTES or not decompressor.eof:
            return None
        decompressed += decompressor.flush()
        if len(decompressed) > MAX_DECOMPRESSED_BYTES:
            return None
        index = json.loads(decompressed.decode("utf-8"))
        if not _valid_index(index, sequence):
            return None
        return sequence, index
    except _FALLBACK_ERRORS:
        return None
