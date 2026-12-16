"""Bounded byte pages of a verified full-status reply."""

import base64
import hashlib
import json
import math
import time


# Base64 adds one third. The largest encoded page is about four million
# bytes, leaving room for metadata and the mailbox's receipt envelope.
PAGE_BYTES = 3 * 1024 * 1024


def snapshot_cursor(head, observed_at, offset=0):
    return f"{head}:{observed_at}:{offset}"


def snapshot_summary(head, briefing):
    """Compact metadata for a full-status reply that exceeds the mailbox bound.

    Encodes the same bytes as snapshot_page but returns only the head,
    sequence, total size, checksum, and the page-1 cursor plus a short
    summary and an explicit retry instruction. A caller that follows the
    cursor with status --snapshot reconstructs the exact hashed bytes.
    """
    at = time.time()
    status = briefing(at)
    full = (json.dumps(status, indent=2, sort_keys=True) + "\n").encode("utf-8")
    digest = hashlib.sha256(full).hexdigest()
    cursor = snapshot_cursor(head, at)
    return {
        "head": head,
        "sequence": status["sequence"],
        "observed_at": at,
        "total_bytes": len(full),
        "sha256": digest,
        "continuation": cursor,
        "summary": f"status at sequence {status['sequence']}: {len(full)} bytes, sha256 {digest}",
        "retry": f"status --snapshot {cursor}",
    }


def snapshot_page(head, continuation, briefing):
    if continuation:
        try:
            expected_head, encoded_at, encoded_offset = continuation.split(":")
            at, offset = float(encoded_at), int(encoded_offset)
        except ValueError as error:
            raise ValueError("invalid status snapshot continuation") from error
        if not math.isfinite(at) or at < 0 or offset < 0 or offset % PAGE_BYTES:
            raise ValueError("invalid status snapshot continuation")
        if expected_head != head:
            raise ValueError("status snapshot head changed; restart with status --snapshot")
    else:
        at, offset = time.time(), 0
    status = briefing(at)
    full = (json.dumps(status, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if offset >= len(full):
        raise ValueError("status snapshot continuation is beyond the full reply")
    end = min(offset + PAGE_BYTES, len(full))
    return {
        "head": head,
        "sequence": status["sequence"],
        "observed_at": at,
        "offset": offset,
        "total_bytes": len(full),
        "sha256": hashlib.sha256(full).hexdigest(),
        "data_base64": base64.b64encode(full[offset:end]).decode("ascii"),
        "continuation": snapshot_cursor(head, at, end) if end < len(full) else None,
    }
