"""The date, journal link and excerpt shown for a prior Explorer finding."""

from datetime import datetime, timezone
import hashlib
import json


def content(sequence: int, at: float, note: str) -> tuple[int, str, str]:
    day = datetime.fromtimestamp(at, timezone.utc).date().isoformat()
    reason = " ".join(note.split())
    encoded = reason.encode("utf-8")
    if len(encoded) > 280:
        reason = encoded[:277].decode("utf-8", errors="ignore").rstrip() + "…"
    return sequence, day, reason


def content_sha256(rows: list[tuple[int, str, str]]) -> str:
    payload = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
