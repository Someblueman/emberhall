"""Copy-only closed-run archive trial: facade over the installed reader.

The reader itself lives in ``house.mailbox_archive`` (installed behind the
verified migration in ``docs/COLD_RECORDS_INSTALL.md``). This script keeps
the trial fixture builder and re-exports the installed implementation so
existing trial tests exercise the exact code the Steward would install.
Nothing live is packed, deleted or installed here.
"""
from __future__ import annotations

import json
from pathlib import Path

from house.mailbox_archive import (
    ARCHIVE_NAME,
    COMPRESS_LEVEL,
    LOCATOR_NAME,
    MANIFEST_NAME,
    ArchiveCorruptionError,
    SimulatedCrash,
    _read_entry,
    collect_sources,
    list_entries,
    lookup_receipt,
    pack_closed_run,
    recover,
    waiting_from_archive,
)

__all__ = [
    "ARCHIVE_NAME",
    "COMPRESS_LEVEL",
    "LOCATOR_NAME",
    "MANIFEST_NAME",
    "ArchiveCorruptionError",
    "SimulatedCrash",
    "build_fixture",
    "_read_entry",
    "collect_sources",
    "list_entries",
    "lookup_receipt",
    "pack_closed_run",
    "recover",
    "waiting_from_archive",
]


def build_fixture(root: Path, run: str = "trial-run") -> dict:
    """Write a representative closed-run fixture set under ``root``.

    Returns a dict of relative name -> bytes. Includes mailbox envelopes
    (read/wait/status), logs, job records and one unreadable receipt whose
    bytes are preserved exactly and counted as unmeasured, mirroring
    ``work_metrics.waiting``.
    """
    root = Path(root)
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
