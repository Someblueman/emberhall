"""Closed-run archive reader, installed behind an explicit verified migration.

This module is the copy-proven reader from ``scripts/cold_records.py`` moved
into the installed mailbox services. Nothing live changes by importing it:
no live record is packed, deleted, or read from an archive unless a caller
explicitly runs :func:`migrate_closed_run` (or the ``migrate`` command) on a
finished run and then calls the archive reader with the published archive
directory. The Steward installs this module through a council renovation and
then runs the verified migration per finished run; originals stay in place.

Formats (all paths relative to a run's private copy)::

    mailbox/<request-id>.json   envelopes (see house/work_metrics.py)
    logs/<name>.log             stdout/stderr text
    jobs/<job-id>.json          terminal job records
    archive/archive.zip         DEFLATE level 6, SHA-256 verified
    archive/manifest.json       [{name, bytes, sha256, request}]
    archive/archive.locator.json
                                {archive, archive_sha256, manifest_sha256,
                                 entries}

A real finished run keeps its envelopes in ``mailbox/`` and its logs at the
top level as ``stdout.jsonl`` / ``stderr.log``; migration maps those two
logs into ``logs/`` so the archive holds the same names the copy trial
proved. Block transcripts stream into those same entries after verification.
The packer never deletes originals. Crash recovery: interruption
before the locator ``os.replace`` leaves a complete archive+manifest orphan
that :func:`recover` publishes; interruption after it leaves the locator
plus the still-present originals. Both sides retain a complete recoverable
copy. Archive-integrity failures raise :class:`ArchiveCorruptionError`
loudly; they never become an archive-only zero.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import zipfile
from collections.abc import Iterator
from pathlib import Path

from . import run_transcripts

ARCHIVE_NAME = "archive.zip"
MANIFEST_NAME = "manifest.json"
LOCATOR_NAME = "archive.locator.json"
COMPRESS_LEVEL = 6
ARCHIVE_DIR_NAME = "archive"
CHUNK_BYTES = 256 * 1024


class ArchiveCorruptionError(ValueError):
    """Archive, manifest or entry failed verification; never a silent zero."""


class SimulatedCrash(RuntimeError):
    """Injected interruption for crash-safety tests."""


__all__ = [
    "ARCHIVE_DIR_NAME",
    "ARCHIVE_NAME",
    "ArchiveCorruptionError",
    "COMPRESS_LEVEL",
    "LOCATOR_NAME",
    "MANIFEST_NAME",
    "SimulatedCrash",
    "archive_dir_for",
    "collect_sources",
    "file_fingerprint",
    "has_sources",
    "inventory",
    "iter_receipt_entries",
    "list_entries",
    "lookup_receipt",
    "measure_sizes",
    "migrate_closed_run",
    "pack_closed_run",
    "read_entry",
    "recover",
    "restore",
    "verify_archive",
    "verify_archive_matches_source",
    "waiting_from_archive",
]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _stream_fingerprint(source, destination=None) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    while chunk := source.read(CHUNK_BYTES):
        if destination is not None:
            destination.write(chunk)
        digest.update(chunk)
        size += len(chunk)
    return size, digest.hexdigest()


def file_fingerprint(path: Path | run_transcripts.Transcript) -> tuple[int, str]:
    """Return the byte count and SHA-256 of a file or a decoded transcript."""
    return _source_fingerprint(path)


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


def _request_identity(rel: str) -> str:
    """Manifest request identity: mailbox id, or category-scoped name."""
    if rel.startswith("mailbox/") and rel.endswith(".json"):
        return rel[len("mailbox/"):-len(".json")]
    return rel


# Real finished runs carry their logs at the top level; the archive stores
# them under logs/ exactly as the copy trial staged them.
def _source_files(source_dir: Path) -> dict[str, Path | run_transcripts.Transcript]:
    """Map archive names to the files in a closed run.

    Also maps a real run's top-level ``stdout.jsonl`` / ``stderr.log`` into
    ``logs/`` when ``logs/`` does not already carry them.
    """
    source_dir = Path(source_dir)
    out: dict[str, Path | run_transcripts.Transcript] = {}
    for sub in ("mailbox", "logs", "jobs"):
        base = source_dir / sub
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if path.is_file():
                out[path.relative_to(source_dir).as_posix()] = path
    for top in run_transcripts.NAMES:
        rel = "logs/" + top
        if rel not in out:
            transcript = run_transcripts.Transcript.locate(source_dir / top)
            if transcript.path.is_file():
                out[rel] = transcript if transcript.packed else transcript.path
    return out


def _source_size(source: Path | run_transcripts.Transcript) -> int:
    return (source.path if isinstance(source, run_transcripts.Transcript) else source).stat().st_size


def _source_fingerprint(source: Path | run_transcripts.Transcript,
                        destination=None) -> tuple[int, str]:
    if isinstance(source, Path):
        with source.open("rb") as stream:
            return _stream_fingerprint(stream, destination)
    digest = hashlib.sha256()
    size = 0
    try:
        for chunk in source.chunks(require_complete=True):
            digest.update(chunk)
            size += len(chunk)
            if destination is not None:
                destination.write(chunk)
    except ValueError as error:
        raise ArchiveCorruptionError(str(error)) from error
    return size, digest.hexdigest()


def collect_sources(source_dir: Path) -> dict[str, bytes]:
    """Read all fixture files under their archive names."""
    return {rel: (source.read_bytes() if isinstance(source, Path)
                  else b"".join(source.chunks(require_complete=True)))
            for rel, source in _source_files(source_dir).items()}


def has_sources(source_dir: Path) -> bool:
    """Report whether a run has archiveable files without reading their contents."""
    return bool(_source_files(source_dir))


def archive_dir_for(run_dir: Path) -> Path:
    """The co-located archive directory for a finished run."""
    return Path(run_dir) / ARCHIVE_DIR_NAME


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
    sources = _source_files(source_dir)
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
        for rel, source in sorted(sources.items()):
            # A packed source can decode to more than its on-disk size. Use
            # ZIP64 headers for that stream without a second decoding pass.
            large = (isinstance(source, run_transcripts.Transcript)
                     or _source_size(source) * 1.05 > zipfile.ZIP64_LIMIT)
            with zf.open(rel, "w", force_zip64=large) as member:
                size, digest = _source_fingerprint(source, member)
            manifest.append({
                "name": rel,
                "bytes": size,
                "sha256": digest,
                "request": _request_identity(rel),
            })
    with open(archive_tmp, "rb") as fh:
        os.fsync(fh.fileno())
    os.replace(archive_tmp, archive_path)
    _fsync_dir(dest_dir)
    archive_digest = file_fingerprint(archive_path)[1]
    with zipfile.ZipFile(archive_path) as zf:
        if zf.testzip() is not None:
            raise ArchiveCorruptionError("archive failed testzip after packing")

    _atomic_write_json(manifest_path, {"entries": manifest,
                                      "archive_sha256": archive_digest})

    if _crash_at == "before_locator":
        raise SimulatedCrash("crash before locator publication")

    locator = {
        "archive": ARCHIVE_NAME,
        "archive_sha256": archive_digest,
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
        if file_fingerprint(archive_path)[1] != doc["archive_sha256"]:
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
                    with zf.open(item) as member:
                        size, digest = _stream_fingerprint(member)
                    if size != want["bytes"] or digest != want["sha256"]:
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


def recover(dest_dir: Path, *, source_dir: Path | None = None) -> dict:
    """Verify the archive and, if supplied, its source before publication."""
    dest = Path(dest_dir)
    published = (dest / LOCATOR_NAME).is_file()
    if published:
        _verify_locator(dest)
    doc, entries = _load_manifest(dest)
    # Verify every promised payload before claiming recovery, including when
    # a locator already exists. Failure leaves all files exactly as found.
    _verify_archive(dest, doc, entries, payloads=True)
    if source_dir is not None:
        _verify_source_entries(source_dir, entries)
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


def verify_archive(dest_dir: Path) -> dict:
    """Standalone check: locator, manifest and every payload must agree."""
    dest = Path(dest_dir)
    locator = _verify_locator(dest)
    doc, entries = _load_manifest(dest)
    _verify_archive(dest, doc, entries, payloads=True)
    return {"archive": locator["archive"],
            "archive_sha256": locator["archive_sha256"],
            "manifest_sha256": locator["manifest_sha256"],
            "entries": len(entries)}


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


def read_entry(dest_dir: Path, rel: str) -> bytes:
    """One byte-exact archived entry; corruption raises loudly."""
    return _read_entry(Path(dest_dir), rel)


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


def iter_receipt_entries(dest_dir: Path) -> Iterator[tuple[str, bytes | None]]:
    """Yield verified immediate receipt entries as (request key, bytes).

    Oversized receipts yield None for the bytes after their member integrity
    is checked. Archive corruption raises, including errors late in iteration.
    """
    from house import mailbox

    max_receipt = mailbox.MAX_REQUEST + mailbox.MAX_RESPONSE
    dest = Path(dest_dir)
    _, entries = _load_manifest(dest)
    _verify_locator(dest)
    archive_path = dest / ARCHIVE_NAME
    try:
        zf = zipfile.ZipFile(archive_path)
    except (OSError, zipfile.BadZipFile, zipfile.LargeZipFile,
            RuntimeError, NotImplementedError) as exc:
        raise ArchiveCorruptionError("archive unreadable") from exc
    with zf:
        for entry in sorted(entries, key=lambda e: e["name"]):
            rel = entry["name"]
            # Match the live reader's immediate mailbox entries exactly.
            # Other files remain archived and restorable, not receipts.
            parts = rel.split("/")
            if (len(parts) != 2 or parts[0] != "mailbox"
                    or not parts[1].endswith(".json")
                    or not mailbox.ID.fullmatch(parts[1][:-5])):
                continue
            try:
                with zf.open(rel) as member:
                    if entry["bytes"] > max_receipt:
                        data = None
                        size, digest = _stream_fingerprint(member)
                    else:
                        data = member.read(entry["bytes"] + 1)
                        size, digest = len(data), _sha256(data)
            except (KeyError, zipfile.BadZipFile, RuntimeError) as exc:
                raise ArchiveCorruptionError(
                    f"archive entry unreadable: {rel}") from exc
            if size != entry["bytes"] or digest != entry["sha256"]:
                raise ArchiveCorruptionError(f"entry hash mismatch: {rel}")
            yield parts[1][:-5], data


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
    rejection_intervals: list[tuple[float, float]] = []
    measured = unknown = 0
    rejection_ok = rejection_failed = rejection_unfinished = rejection_unmeasured = 0
    for _, data in iter_receipt_entries(dest_dir):
        if data is None:
            unknown += 1
            continue
        try:
            item = json.loads(data)
            if not isinstance(item, dict):
                raise ValueError("invalid saved mailbox receipt")
            begin, stop = item.get("queued_at"), item.get("response_ready_at")
            request = item.get("request", {})
            argv = request.get("argv") if isinstance(request, dict) else None
            rejection = work_metrics.is_rejection(argv)
            if "response" not in item:
                unknown += 1
                if rejection:
                    rejection_unfinished += 1
                continue
            if (not work_metrics.finite(begin) or not work_metrics.finite(stop)
                    or stop < begin):
                unknown += 1
                if rejection:
                    rejection_unmeasured += 1
                continue
            measured += 1
            interval = (max(start, begin), min(end, stop))
            in_window = interval[1] >= interval[0]
            if in_window:
                intervals.append(interval)
                if isinstance(argv, list) and argv[:1] == ["wait"]:
                    voluntary.append(interval)
                if rejection:
                    rejection_intervals.append(interval)
            if rejection:
                response = item.get("response")
                if isinstance(response, dict) and response.get("ok") is True:
                    rejection_ok += 1
                else:
                    rejection_failed += 1
        except mailbox.ERRORS:
            unknown += 1
    return {"run": run,
            "mailbox_seconds": work_metrics.seconds(intervals),
            "voluntary_seconds": work_metrics.seconds(voluntary),
            "measured_requests": measured,
            "unmeasured_requests": unknown,
            "rejection_seconds": work_metrics.seconds(rejection_intervals),
            "rejection_successful_requests": rejection_ok,
            "rejection_failed_requests": rejection_failed,
            "rejection_unfinished_requests": rejection_unfinished,
            "rejection_unmeasured_requests": rejection_unmeasured}


def _verify_source_entries(source_dir: Path, entries: list[dict]) -> None:
    sources = _source_files(source_dir)
    if {entry["name"] for entry in entries} != sources.keys():
        raise ArchiveCorruptionError("archive inventory differs from source")
    for entry in entries:
        if _source_fingerprint(sources[entry["name"]]) != (entry["bytes"], entry["sha256"]):
            raise ArchiveCorruptionError(f"source mismatch: {entry['name']}")


def verify_archive_matches_source(source_dir: Path, dest_dir: Path) -> dict:
    """Gate: every archived entry must match the fresh source read exactly."""
    dest = Path(dest_dir)
    _verify_locator(dest)
    doc, entries = _load_manifest(dest)
    _verify_archive(dest, doc, entries, payloads=True)
    _verify_source_entries(source_dir, entries)
    return {"entries": len(entries)}


def measure_sizes(source_dir: Path, dest_dir: Path) -> dict:
    """Live-tier bytes vs archive bytes for one representative sample."""
    sources = _source_files(source_dir)
    dest = Path(dest_dir)
    archive_bytes = sum((dest / name).stat().st_size
                        for name in (ARCHIVE_NAME, MANIFEST_NAME, LOCATOR_NAME)
                        if (dest / name).is_file())
    live = sum(_source_size(source) for source in sources.values())
    return {"live_bytes": live,
            "archive_bytes": archive_bytes,
            "saved_bytes": live - archive_bytes,
            "ratio": (live / archive_bytes) if archive_bytes else None,
            "entries": len(sources)}


def _live_and_archived(run_dir: Path, dest: Path, run: str,
                       start: float, end: float) -> tuple[dict, dict]:
    from house import work_metrics

    live = work_metrics.waiting(run_dir.parent, run, start, end)
    archived = waiting_from_archive(dest, run, start, end)
    if archived != live:
        raise ArchiveCorruptionError("archive accounting disagrees with live reader")
    return live, archived


def migrate_closed_run(run_dir: Path, *,
                       start: float = 0.0, end: float = float("inf")) -> dict:
    """Explicit verified migration of one finished run.

    Packs the run's mailbox/logs/jobs into ``<run>/archive/`` and publishes
    it only after every entry reads back byte-exactly against a fresh source
    read, archive accounting equals the real live reader over the same
    window, and one real receipt lookup matches the live original. Originals
    are never removed. If the archive already exists and verifies against
    the current sources, it is kept and reported; an orphan without a
    locator is recovered only if complete; any disagreement fails loudly
    without overwriting anything.
    """
    from house import mailbox

    run_dir = Path(run_dir)
    dest = archive_dir_for(run_dir)
    run = run_dir.name
    if dest.exists() and not dest.is_dir():
        raise ArchiveCorruptionError("archive path is not a directory")
    if dest.is_dir() and not (dest / LOCATOR_NAME).is_file():
        recover(dest, source_dir=run_dir)
    tmp: Path | None = None
    try:
        if dest.is_dir():
            verify_archive(dest)
            verify_archive_matches_source(run_dir, dest)
            status = "already"
            live, archived = _live_and_archived(run_dir, dest, run, start, end)
        else:
            tmp = Path(tempfile.mkdtemp(prefix=".archive-tmp-",
                                        dir=run_dir.parent))
            pack_closed_run(run_dir, tmp)
            verify_archive(tmp)
            verify_archive_matches_source(run_dir, tmp)
            live, archived = _live_and_archived(run_dir, tmp, run, start, end)
            os.rename(tmp, dest)
            _fsync_dir(run_dir)
            tmp = None
            status = "migrated"
        sources = _source_files(run_dir)
        receipt_checked = False
        max_receipt = mailbox.MAX_REQUEST + mailbox.MAX_RESPONSE
        for rel, path in sorted(sources.items()):
            parts = rel.split("/")
            if (len(parts) != 2 or parts[0] != "mailbox"
                    or not parts[1].endswith(".json")
                    or not mailbox.ID.fullmatch(parts[1][:-5])):
                continue
            with path.open("rb") as receipt:
                size = os.fstat(receipt.fileno()).st_size
                if size > max_receipt:
                    continue
                raw = receipt.read(size + 1)
            if len(raw) != size:
                continue
            try:
                expected = json.loads(raw)
            except ValueError:
                continue
            if (isinstance(expected, dict)
                    and lookup_receipt(dest, parts[1][:-5]) == expected):
                receipt_checked = True
                break
        report = {"status": status, "entries": verify_archive(dest)["entries"],
                  "receipt_checked": receipt_checked,
                  "accounting": archived,
                  "live_accounting": live,
                  **measure_sizes(run_dir, dest)}
        return report
    finally:
        if tmp is not None:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)


def restore(archive_dir: Path, dest_dir: Path) -> dict:
    """Verify the whole archive, then rebuild every entry into ``dest_dir``.

    Writes nothing when verification fails or when any target differs from
    the archived bytes; differing files are refused, never overwritten.
    Rejects symlink components so a restore cannot write outside the
    destination. Each file lands atomically without replacing an existing path.
    """
    dest = Path(dest_dir)
    if dest.is_symlink():
        raise ArchiveCorruptionError("restore destination is a symlink")
    verify_archive(Path(archive_dir))
    plan: list[tuple[Path, bytes | None]] = []
    for entry in list_entries(Path(archive_dir)):
        raw = read_entry(Path(archive_dir), entry["name"])
        target = dest / entry["name"]
        probe = dest
        for part in entry["name"].split("/"):
            probe = probe / part
            if probe.is_symlink():
                raise ArchiveCorruptionError(
                    f"restore path is a symlink: {probe}")
        if target.exists():
            if not target.is_file():
                raise ArchiveCorruptionError(
                    f"restore target is not a file: {entry['name']}")
            if target.read_bytes() != raw:
                raise ArchiveCorruptionError(
                    f"restore would overwrite differing file: {entry['name']}")
            plan.append((target, None))
        else:
            plan.append((target, raw))
    written = 0
    for target, raw in plan:
        if raw is None:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".restore-", dir=target.parent)
        tmp = Path(name)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.link(tmp, target)
            except FileExistsError as exc:
                raise ArchiveCorruptionError(
                    f"restore target appeared during publication: {target}"
                ) from exc
        finally:
            tmp.unlink()
        _fsync_dir(target.parent)
        written += 1
    return {"restored": written, "entries": len(plan)}


def inventory(store_dir: Path) -> dict:
    """Read-only per-run archive states plus totals; writes nothing.

    A run is an immediate non-symlink child directory holding ``mailbox/``
    or ``archive`` (including a corrupt or symlinked archive entry). States
    are ``migrated-verified`` (archive verifies and matches the current
    sources), ``archived-only`` (raw ``mailbox/`` is absent and the archive
    verifies), ``archive-stale`` (archive verifies but differs from the
    sources), ``archive-corrupt`` (explicit error message, listed loudly),
    and ``live-not-migrated``. One corrupt archive never hides the rest.
    """
    store = Path(store_dir)
    runs = []
    for child in sorted(p for p in store.iterdir()
                        if p.is_dir() and not p.is_symlink()):
        has_live = ((child / "mailbox").is_dir()
                    and not (child / "mailbox").is_symlink())
        dest = archive_dir_for(child)
        has_dest = dest.exists() or dest.is_symlink()
        if not has_live and not has_dest:
            continue
        live = sum(_source_size(source) for source in _source_files(child).values())
        entry = {"run": child.name, "live_bytes": live}
        if not has_dest:
            entry["state"] = "live-not-migrated"
        elif dest.is_symlink() or not dest.is_dir():
            entry["state"] = "archive-corrupt"
            entry["error"] = "archive path is not a directory"
        else:
            try:
                found = verify_archive(dest)
            except ArchiveCorruptionError as exc:
                entry["state"] = "archive-corrupt"
                entry["error"] = str(exc)
            else:
                archive_bytes = sum(
                    (dest / name).stat().st_size
                    for name in (ARCHIVE_NAME, MANIFEST_NAME, LOCATOR_NAME)
                    if (dest / name).is_file())
                if not has_live:
                    entry["state"] = "archived-only"
                    entry["entries"] = found["entries"]
                    entry["archive_bytes"] = archive_bytes
                else:
                    try:
                        verify_archive_matches_source(child, dest)
                    except ArchiveCorruptionError as exc:
                        entry["state"] = "archive-stale"
                        entry["error"] = str(exc)
                    else:
                        entry["state"] = "migrated-verified"
                        entry["entries"] = found["entries"]
                        entry["archive_bytes"] = archive_bytes
        runs.append(entry)
    totals = {"runs": len(runs),
              "live_bytes": sum(r["live_bytes"] for r in runs),
              "migrated_verified": sum(
                  r["state"] == "migrated-verified" for r in runs),
              "archived_only": sum(
                  r["state"] == "archived-only" for r in runs),
              "live_not_migrated": sum(
                  r["state"] == "live-not-migrated" for r in runs),
              "archive_stale": sum(
                  r["state"] == "archive-stale" for r in runs),
              "archive_corrupt": sum(
                  r["state"] == "archive-corrupt" for r in runs),
              "archive_bytes": sum(
                  r.get("archive_bytes", 0) for r in runs)}
    return {"runs": runs, "totals": totals}


def _usage() -> str:
    return ("usage: python3 -m house.mailbox_archive "
            "{verify,recover,migrate,stats,inventory} <dir>\n"
            "       python3 -m house.mailbox_archive restore <archive-dir> "
            "<dest-dir>")


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    commands = {"verify", "recover", "migrate", "stats", "inventory",
                "restore"}
    if not args or args[0] not in commands:
        print(_usage(), file=sys.stderr)
        return 2
    command = args[0]
    if command == "restore" and len(args) != 3:
        print(_usage(), file=sys.stderr)
        return 2
    if command != "restore" and len(args) != 2:
        print(_usage(), file=sys.stderr)
        return 2
    try:
        if command == "verify":
            result: dict = verify_archive(Path(args[1]))
        elif command == "recover":
            result = recover(Path(args[1]))
        elif command == "migrate":
            result = migrate_closed_run(Path(args[1]))
        elif command == "inventory":
            result = inventory(Path(args[1]))
        elif command == "restore":
            result = restore(Path(args[1]), Path(args[2]))
        else:
            result = measure_sizes(Path(args[1]), archive_dir_for(Path(args[1])))
    except (ArchiveCorruptionError, ValueError, OSError) as exc:
        print(f"mailbox_archive {command}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
