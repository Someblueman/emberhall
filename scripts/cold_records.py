"""Copy-only closed-run archive trial: pack, manifest, locator, byte-exact reader.

First slice of milestone 1 (closed-run archive lookup). Nothing live is
packed, deleted or installed. The packer writes one ZIP archive plus a
crash-safe JSON manifest and publishes an archive locator atomically. The
reader answers work_metrics-style waiting accounting and single-receipt
lookup from the archive with hash verification, failing loudly on
missing/corrupt archives instead of returning an archive-only zero.

Layout (all paths relative to a run's private copy)::

    source/mailbox/<request-id>.json   envelopes (see house/work_metrics.py)
    source/logs/<name>.log             stdout/stderr text
    source/jobs/<job-id>.json          terminal job records
    dest/archive.zip                   DEFLATE level 6, SHA-256 verified
    dest/manifest.json                 [{name, bytes, sha256, request}]
    dest/archive.locator.json          {archive, archive_sha256, manifest_sha256, entries}

Crash recovery: interruption before the locator ``os.replace`` leaves a
complete archive+manifest orphan that :func:`recover` publishes; interruption
after it leaves the locator plus the still-present originals. Both sides
retain a complete recoverable copy; the trial never deletes originals.
Journal format, event identities and reserved refs are untouched.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import zipfile
from pathlib import Path

ARCHIVE_NAME = "archive.zip"
MANIFEST_NAME = "manifest.json"
LOCATOR_NAME = "archive.locator.json"
COMPRESS_LEVEL = 6


class ArchiveCorruptionError(ValueError):
    """Archive, manifest or entry failed verification; never a silent zero."""


class SimulatedCrash(RuntimeError):
    """Injected interruption for crash-safety tests."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _atomic_write_json(path: Path, value: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    compact = path.name == MANIFEST_NAME
    if compact:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    else:
        raw = json.dumps(value, sort_keys=True, indent=2).encode()
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    try:
        os.write(fd, raw)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)
    _fsync_dir(path.parent)


def build_fixture(root: Path, run: str = "trial-run") -> dict:
    """Write a representative closed-run fixture set under ``root``.

    Returns a dict of relative name -> bytes. Includes mailbox envelopes
    (read/wait/status), logs, job records and one unreadable receipt whose
    bytes are preserved exactly and counted as unmeasured, mirroring
    ``work_metrics.waiting``.
    """
    files: dict[str, bytes] = {}

    def add(rel: str, data: bytes) -> None:
        files[rel] = data
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    mailbox = [
        (0, {"queued_at": 0.0, "response_ready_at": 3.0,
             "request": {"argv": ["read"]}, "response": {"ok": True}}),
        (1, {"queued_at": 2.0, "response_ready_at": 5.0,
             "request": {"argv": ["wait"]}, "response": {"ok": True}}),
        (2, {"queued_at": 10.0, "response_ready_at": 14.0,
             "request": {"argv": ["status"]}, "response": {"big": "x" * 2000}}),
        (3, {"queued_at": 12.0, "response_ready_at": 13.0,
             "request": {"argv": ["read"]}, "response": {"ok": True}}),
        (4, {"queued_at": 20.0, "response_ready_at": 40.0,
             "request": {"argv": ["wait"]}, "response": {"ok": True}}),
        (5, {"queued_at": 30.0, "response_ready_at": 32.0,
             "request": {"argv": ["read"]}, "response": {"ok": True}}),
    ]
    for i, envelope in mailbox:
        rid = format(i + 1, "064x")
        add(f"mailbox/{rid}.json",
            json.dumps(envelope, sort_keys=True).encode())

    # Unreadable/corrupt receipt: not valid JSON, preserved byte-exact.
    add(f"mailbox/{format(7, '064x')}.json", b'{"queued_at": 50, truncated\xff')

    add("logs/stdout.log", b"house-assignment-v1 {}\n" + b"line\n" * 16)
    add("logs/stderr.log", b"warn: trial log\n")

    add("jobs/job-001.json",
        json.dumps({"id": "job-001", "status": "done",
                    "result": {"ok": True}}).encode())
    add("jobs/job-002.json",
        json.dumps({"id": "job-002", "status": "done",
                    "result": {"ok": True}}).encode())

    return files


def _request_identity(rel: str) -> str:
    """Manifest request identity: mailbox id, or category-scoped name."""
    if rel.startswith("mailbox/") and rel.endswith(".json"):
        return rel[len("mailbox/"):-len(".json")]
    return rel


def collect_sources(source_dir: Path) -> dict[str, bytes]:
    """Read all fixture files under mailbox/, logs/ and jobs/."""
    out: dict[str, bytes] = {}
    for sub in ("mailbox", "logs", "jobs"):
        base = source_dir / sub
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if path.is_file():
                out[path.relative_to(source_dir).as_posix()] = path.read_bytes()
    return out


def pack_closed_run(source_dir: Path, dest_dir: Path,
                    _crash_at: str | None = None) -> dict:
    """Pack ``source_dir`` into ``dest_dir`` with manifest + atomic locator.

    Returns the locator dict. ``_crash_at`` is ``"before_locator"`` or
    ``"after_locator"`` to simulate an interruption on either side of the
    locator publication (tests only); the exception leaves the on-disk
    state exactly as a real crash would.
    """
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    sources = collect_sources(Path(source_dir))
    if not sources:
        raise ValueError("source directory holds no fixture files")
    archive_path = dest_dir / ARCHIVE_NAME
    manifest_path = dest_dir / MANIFEST_NAME
    locator_path = dest_dir / LOCATOR_NAME

    # Archive to a temp file first, then rename into place and fsync.
    archive_tmp = archive_path.with_suffix(".zip.tmp")
    manifest: list[dict] = []
    with zipfile.ZipFile(archive_tmp, "w",
                         compression=zipfile.ZIP_DEFLATED,
                         compresslevel=COMPRESS_LEVEL) as zf:
        for rel in sorted(sources):
            data = sources[rel]
            zf.writestr(rel, data)
            manifest.append({
                "name": rel,
                "bytes": len(data),
                "sha256": _sha256(data),
                "request": _request_identity(rel),
            })
    with open(archive_tmp, "rb") as fh:
        os.fsync(fh.fileno())
    os.replace(archive_tmp, archive_path)
    _fsync_dir(dest_dir)
    archive_bytes = archive_path.read_bytes()
    if zipfile.ZipFile(archive_path).testzip() is not None:
        raise ArchiveCorruptionError("archive failed testzip after packing")

    _atomic_write_json(manifest_path, {"entries": manifest,
           "archive_sha256": _sha256(archive_bytes)})

    if _crash_at == "before_locator":
        raise SimulatedCrash("crash before locator publication")

    locator = {
        "archive": ARCHIVE_NAME,
        "archive_sha256": _sha256(archive_bytes),
        "manifest_sha256": _sha256(manifest_path.read_bytes()),
        "entries": len(manifest),
    }
    _atomic_write_json(locator_path, locator)

    if _crash_at == "after_locator":
        raise SimulatedCrash("crash after locator publication")

    return locator


def _digest(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _load_manifest(dest_dir: Path) -> tuple[dict, list[dict]]:
    try:
        doc = json.loads((Path(dest_dir) / MANIFEST_NAME).read_bytes())
    except (OSError, ValueError, RecursionError) as exc:
        raise ArchiveCorruptionError("manifest unreadable") from exc
    if (not isinstance(doc, dict) or not isinstance(doc.get("entries"), list)
            or not _digest(doc.get("archive_sha256"))):
        raise ArchiveCorruptionError("manifest shape invalid")
    seen = set()
    for entry in doc["entries"]:
        if not isinstance(entry, dict):
            raise ArchiveCorruptionError("manifest entry shape invalid")
        name = entry.get("name")
        if not isinstance(name, str):
            raise ArchiveCorruptionError("manifest entry name invalid")
        parts = name.split("/")
        if (len(parts) < 2 or parts[0] not in {"mailbox", "logs", "jobs"}
                or any(part in {"", ".", ".."} for part in parts)
                or name in seen):
            raise ArchiveCorruptionError("manifest entry name invalid or duplicated")
        seen.add(name)
        if (type(entry.get("bytes")) is not int or entry["bytes"] < 0
                or not _digest(entry.get("sha256"))
                or entry.get("request") != _request_identity(name)):
            raise ArchiveCorruptionError("manifest entry metadata invalid")
    return doc, doc["entries"]


def _verify_archive(dest_dir: Path, doc: dict, entries: list[dict],
                    *, payloads: bool = False) -> None:
    """Verify a bijection, not just that archived names have manifest entries."""
    archive_path = Path(dest_dir) / ARCHIVE_NAME
    try:
        if _sha256(archive_path.read_bytes()) != doc["archive_sha256"]:
            raise ArchiveCorruptionError("archive hash mismatch")
        by_name = {entry["name"]: entry for entry in entries}
        with zipfile.ZipFile(archive_path) as zf:
            info = zf.infolist()
            names = [entry.filename for entry in info]
            if len(names) != len(set(names)) or set(names) != set(by_name):
                raise ArchiveCorruptionError("archive and manifest entries differ")
            for item in info:
                want = by_name[item.filename]
                if item.is_dir() or item.file_size != want["bytes"]:
                    raise ArchiveCorruptionError("archive entry size mismatch")
                if payloads:
                    raw = zf.read(item)
                    if len(raw) != want["bytes"] or _sha256(raw) != want["sha256"]:
                        raise ArchiveCorruptionError("archive entry hash mismatch")
    except (OSError, zipfile.BadZipFile, zipfile.LargeZipFile,
            RuntimeError, NotImplementedError) as exc:
        raise ArchiveCorruptionError("archive unreadable") from exc


def _verify_locator(dest_dir: Path) -> dict:
    dest = Path(dest_dir)
    try:
        locator = json.loads((dest / LOCATOR_NAME).read_bytes())
    except (OSError, ValueError, RecursionError) as exc:
        raise ArchiveCorruptionError("archive locator unreadable; run recover()") from exc
    if (not isinstance(locator, dict) or locator.get("archive") != ARCHIVE_NAME
            or not _digest(locator.get("archive_sha256"))
            or not _digest(locator.get("manifest_sha256"))
            or type(locator.get("entries")) is not int or locator["entries"] < 0):
        raise ArchiveCorruptionError("archive locator shape invalid")
    doc, entries = _load_manifest(dest)
    if (locator["archive_sha256"] != doc["archive_sha256"]
            or locator["entries"] != len(entries)):
        raise ArchiveCorruptionError("archive locator disagrees with manifest")
    if _sha256((dest / MANIFEST_NAME).read_bytes()) != locator["manifest_sha256"]:
        raise ArchiveCorruptionError("manifest hash mismatch")
    _verify_archive(dest, doc, entries)
    return locator


def recover(dest_dir: Path) -> dict:
    """Publish only a complete verified inventory; never deletes originals."""
    dest = Path(dest_dir)
    published = (dest / LOCATOR_NAME).is_file()
    if published:
        _verify_locator(dest)
    doc, entries = _load_manifest(dest)
    # Verify every promised payload before claiming recovery, including when
    # a locator already exists. Failure leaves all files exactly as found.
    _verify_archive(dest, doc, entries, payloads=True)
    if published:
        return {"status": "published", "recovered": False}
    locator = {
        "archive": ARCHIVE_NAME,
        "archive_sha256": doc["archive_sha256"],
        "manifest_sha256": _sha256((dest / MANIFEST_NAME).read_bytes()),
        "entries": len(entries),
    }
    _atomic_write_json(dest / LOCATOR_NAME, locator)
    return {"status": "recovered", "recovered": True, "entries": len(entries)}


def _read_entry(dest_dir: Path, rel: str) -> bytes:
    _verify_locator(Path(dest_dir))
    _, entries = _load_manifest(Path(dest_dir))
    want = {e["name"]: e for e in entries}.get(rel)
    if want is None:
        raise ArchiveCorruptionError(f"entry missing from manifest: {rel}")
    archive_path = Path(dest_dir) / ARCHIVE_NAME
    with zipfile.ZipFile(archive_path) as zf:
        try:
            data = zf.read(rel)
        except (KeyError, zipfile.BadZipFile, RuntimeError) as exc:
            raise ArchiveCorruptionError(
                f"archive entry unreadable: {rel}") from exc
    if len(data) != want["bytes"] or _sha256(data) != want["sha256"]:
        raise ArchiveCorruptionError(f"entry hash mismatch: {rel}")
    return data


def lookup_receipt(dest_dir: Path, request: str) -> dict:
    """One receipt lookup: byte-exact envelope dict from the archive."""
    data = _read_entry(Path(dest_dir), f"mailbox/{request}.json")
    parsed = json.loads(data)
    if not isinstance(parsed, dict):
        raise ArchiveCorruptionError("receipt is not an envelope dict")
    return parsed


def list_entries(dest_dir: Path) -> list[dict]:
    _verify_locator(Path(dest_dir))
    _, entries = _load_manifest(Path(dest_dir))
    return entries


def waiting_from_archive(dest_dir: Path, run: str,
                         start: float, end: float) -> dict:
    """Work_metrics-style waiting accounting from the archive only.

    Mirrors ``house.work_metrics.waiting`` exactly (union seconds, voluntary
    wait argv, measured/unmeasured counts) but reads entry bytes from the
    verified archive. Any missing/corrupt archive state raises
    :class:`ArchiveCorruptionError`; it never returns an archive-only zero.
    """
    from house import mailbox, work_metrics

    intervals: list[tuple[float, float]] = []
    voluntary: list[tuple[float, float]] = []
    measured = unknown = 0
    _, entries = _load_manifest(Path(dest_dir))
    _verify_locator(Path(dest_dir))
    for entry in sorted(entries, key=lambda e: e["name"]):
        rel = entry["name"]
        # Match the live reader's immediate mailbox entries exactly. Other
        # files remain archived and restorable, but are not receipts.
        parts = rel.split("/")
        if (len(parts) != 2 or parts[0] != "mailbox"
                or not parts[1].endswith(".json")
                or not mailbox.ID.fullmatch(parts[1][:-5])):
            continue
        data = _read_entry(Path(dest_dir), rel)
        try:
            if len(data) > mailbox.MAX_REQUEST + mailbox.MAX_RESPONSE:
                raise ValueError("mailbox entry must be bounded")
            item = json.loads(data)
            if not isinstance(item, dict):
                raise ValueError("invalid saved mailbox receipt")
            begin, stop = item.get("queued_at"), item.get("response_ready_at")
            if (not work_metrics.finite(begin) or not work_metrics.finite(stop)
                    or stop < begin or "response" not in item):
                unknown += 1
                continue
            measured += 1
            interval = (max(start, begin), min(end, stop))
            if interval[1] >= interval[0]:
                intervals.append(interval)
                request = item.get("request", {})
                argv = request.get("argv") if isinstance(request, dict) else None
                if isinstance(argv, list) and argv[:1] == ["wait"]:
                    voluntary.append(interval)
        except mailbox.ERRORS:
            unknown += 1
    return {"run": run,
            "mailbox_seconds": work_metrics.seconds(intervals),
            "voluntary_seconds": work_metrics.seconds(voluntary),
            "measured_requests": measured,
            "unmeasured_requests": unknown}
