"""HMAC-authenticated on-disk verified state checkpoints for Record.

The publisher's existing integrity key seals this cache under a distinct purpose.
Derived caches only: refs/heads/house-ledger and refs/house/foundation remain the
sole journal authority. Any missing, tampered, insecure, mismatched, unreadable,
or code-changed checkpoint returns None so Record falls back cleanly to full
replay from refs/house/foundation.
"""
from __future__ import annotations

from collections.abc import Sequence
import hashlib
import hmac
import importlib.resources
import json
import os
from pathlib import Path
import stat
import struct
import tempfile
import zipfile

from .governance import canonical
from .history_cache import KEY_NAME

CHECKPOINT_NAME = "record-state-v1.ckpt"
MAGIC = b"EHCKPT01"
FORMAT_VERSION = 1
MAC_SIZE = 32
PURPOSE = b"emberhall-record-checkpoint-v1"
MAX_HEADER_BYTES = 8192
MAX_CHECKPOINT_BYTES = 2 * 1024 * 1024 * 1024
_HEX = frozenset("0123456789abcdef")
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
)


def _is_hex(value: object, length: int) -> bool:
    return isinstance(value, str) and len(value) == length and all(c in _HEX for c in value)


def _collect_python_sources(node, prefix: str = "") -> list[tuple[str, bytes]]:
    items: list[tuple[str, bytes]] = []
    for child in sorted(node.iterdir(), key=lambda entry: entry.name):
        name = child.name
        if name == "__pycache__":
            continue
        rel = f"{prefix}{name}" if not prefix else f"{prefix}/{name}"
        if child.is_dir():
            items.extend(_collect_python_sources(child, rel))
        elif child.is_file() and name.endswith(".py"):
            items.append((rel, child.read_bytes()))
    return items


def reducer_source_sha256(house_dir: Path | str | None = None) -> str:
    """Return a deterministic SHA-256 over all Python modules in the house package.

    Works identically whether the house package is imported from a filesystem
    checkout or from a packaged .pyz zip runtime.
    """
    try:
        root = (
            importlib.resources.files(__package__ or "house")
            if house_dir is None
            else Path(house_dir).resolve()
        )
        entries = _collect_python_sources(root)
    except _FALLBACK_ERRORS as exc:
        raise ValueError(f"cannot read reducer source files: {exc}") from exc
    if not entries:
        raise ValueError(f"no reducer source files found under {root}")
    entries.sort(key=lambda pair: pair[0])
    digest = hashlib.sha256()
    for rel_path, raw in entries:
        digest.update(rel_path.encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(len(raw)).encode("ascii"))
        digest.update(b"\0")
        digest.update(raw)
    return digest.hexdigest()


def _ensure_private_dir(checkpoint_dir: Path) -> Path:
    folder = Path(checkpoint_dir)
    if os.path.lexists(folder):
        info = os.lstat(folder)
        if (not stat.S_ISDIR(info.st_mode)
                or stat.S_ISLNK(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_mode & 0o077):
            raise PermissionError(f"unsafe checkpoint directory: {folder}")
        return folder
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = os.lstat(folder)
    if (not stat.S_ISDIR(info.st_mode)
            or stat.S_ISLNK(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077):
        raise PermissionError(f"unsafe checkpoint directory: {folder}")
    return folder


def _atomic_write_private(path: Path, body: bytes, *, prefix: str = ".record-ckpt-") -> None:
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=prefix, delete=False) as stream:
            temporary = Path(stream.name)
            os.fchmod(stream.fileno(), 0o600)
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _is_private_file(info: os.stat_result, max_bytes: int) -> bool:
    return (stat.S_ISREG(info.st_mode)
            and not info.st_mode & 0o077
            and info.st_uid == os.getuid()
            and info.st_size <= max_bytes)


def _read_private_file(path: Path, *, max_bytes: int) -> bytes | None:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not _is_private_file(info, max_bytes):
                return None
            chunks: list[bytes] = []
            total = 0
            while True:
                remaining = max_bytes + 1 - total
                chunk = stream.read(min(1024 * 1024, remaining))
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    return None
                chunks.append(chunk)
            return b"".join(chunks)
    except OSError:
        return None


def read_key(checkpoint_dir: Path | str) -> bytes | None:
    """Read an existing 32-byte 0600 private HMAC key without mutating the directory."""
    key = _read_private_file(Path(checkpoint_dir) / KEY_NAME, max_bytes=32)
    return key if key is not None and len(key) == 32 else None


def read_checkpoint_reducer_sha256(path: Path) -> str | None:
    """Read the header digest for save throttling. Loading still authenticates the envelope."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb", buffering=0) as stream:
            info = os.fstat(stream.fileno())
            if not _is_private_file(info, MAX_CHECKPOINT_BYTES):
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
        if header.get("version") != FORMAT_VERSION or header.get("codec") != "json":
            return None
        digest = header.get("reducer_sha256")
        return digest if _is_hex(digest, 64) else None
    except _FALLBACK_ERRORS:
        return None


def _compute_mac(key: bytes, header_bytes: bytes, payload_bytes: bytes) -> bytes:
    mac = hmac.new(key, PURPOSE + b"\0", hashlib.sha256)
    mac.update(struct.pack(">I", len(header_bytes)))
    mac.update(header_bytes)
    mac.update(payload_bytes)
    return mac.digest()


def save_checkpoint(
    checkpoint_dir: Path | str,
    anchor: str,
    commit: str,
    sequence: int,
    state: dict,
    *,
    reducer_sha256: str | None = None,
) -> Path:
    """Seal and atomically write a verified journal state checkpoint."""
    if not _is_hex(anchor, 40) or not _is_hex(commit, 40):
        raise ValueError("checkpoint anchor and commit must be 40-character lowercase SHA-1 hex")
    if type(sequence) is not int or sequence < 1:
        raise ValueError("checkpoint sequence must be a positive integer")
    if not isinstance(state, dict) or state.get("sequence") != sequence:
        raise ValueError("checkpoint state must be a dict matching sequence")
    code_digest = reducer_source_sha256() if reducer_sha256 is None else reducer_sha256
    if not _is_hex(code_digest, 64):
        raise ValueError("reducer_sha256 must be a 64-character lowercase SHA-256 hex")

    folder = _ensure_private_dir(Path(checkpoint_dir))
    key = read_key(folder)
    if key is None:
        raise PermissionError("existing house integrity key is unavailable")
    header = {
        "anchor": anchor,
        "codec": "json",
        "commit": commit,
        "reducer_sha256": code_digest,
        "sequence": sequence,
        "version": FORMAT_VERSION,
    }
    header_bytes = canonical(header)
    if len(header_bytes) > MAX_HEADER_BYTES:
        raise ValueError("checkpoint header exceeds maximum size")
    payload_bytes = json.dumps(
        state, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    mac = _compute_mac(key, header_bytes, payload_bytes)
    envelope = MAGIC + struct.pack(">I", len(header_bytes)) + header_bytes + mac + payload_bytes
    if len(envelope) > MAX_CHECKPOINT_BYTES:
        raise ValueError("checkpoint exceeds maximum size")
    target = folder / CHECKPOINT_NAME
    _atomic_write_private(target, envelope, prefix=".record-ckpt-")
    return target


def _load_envelope(
    checkpoint_dir: Path | str,
    anchor: str,
    reducer_sha256: str | None,
) -> tuple[str, int, bytes] | None:
    if not _is_hex(anchor, 40):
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
    key = read_key(folder)
    if key is None:
        return None
    raw = _read_private_file(folder / CHECKPOINT_NAME, max_bytes=MAX_CHECKPOINT_BYTES)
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
        expected_digest = reducer_source_sha256() if reducer_sha256 is None else reducer_sha256
        header = json.loads(header_bytes.decode("utf-8"))
        if not isinstance(header, dict):
            return None
        if header.get("version") != FORMAT_VERSION or header.get("codec") != "json":
            return None
        if header.get("anchor") != anchor or header.get("reducer_sha256") != expected_digest:
            return None
        sequence = header.get("sequence")
        commit = header.get("commit")
        if type(sequence) is not int or sequence < 1 or not _is_hex(commit, 40):
            return None
        return commit, sequence, payload_bytes
    except _FALLBACK_ERRORS:
        return None


def _decode_state(sequence: int, payload_bytes: bytes) -> dict | None:
    try:
        state = json.loads(payload_bytes.decode("utf-8"))
        if not isinstance(state, dict) or state.get("sequence") != sequence:
            return None
        return state
    except _FALLBACK_ERRORS:
        return None


def load_checkpoint(
    checkpoint_dir: Path | str,
    anchor: str,
    commits: Sequence[str],
    *,
    reducer_sha256: str | None = None,
) -> tuple[int, dict] | None:
    """Verify and load a sealed checkpoint matching (anchor, commits, reducer_sha256).

    Returns (sequence, state) on exact verification, or None on any missing,
    insecure, tampered, mismatched, or unreadable checkpoint.
    """
    if not commits or commits[0] != anchor:
        return None
    envelope = _load_envelope(checkpoint_dir, anchor, reducer_sha256)
    if envelope is None:
        return None
    commit, sequence, payload = envelope
    if sequence > len(commits) or commit != commits[sequence - 1]:
        return None
    state = _decode_state(sequence, payload)
    return (sequence, state) if state is not None else None


def load_checkpoint_base(
    checkpoint_dir: Path | str,
    anchor: str,
) -> tuple[str, dict] | None:
    """Authenticate a replay base against the foundation and current reducer.

    The caller must still verify that the returned commit is on its head's
    first-parent chain before using the state.
    """
    envelope = _load_envelope(checkpoint_dir, anchor, None)
    if envelope is None:
        return None
    commit, sequence, payload = envelope
    state = _decode_state(sequence, payload)
    return (commit, state) if state is not None else None
