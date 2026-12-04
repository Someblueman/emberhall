"""Bounded byte pages of a verified full-status reply."""

import base64
import hashlib
import json
import math
import time


# Base64 adds one third. The largest encoded page is about four million
# bytes, leaving room for metadata and the mailbox's receipt envelope.
PAGE_BYTES = 3 * 1024 * 1024


def snapshot_page(head, continuation, briefing):
    if continuation:
        try:
            expected_head, encoded_at, encoded_offset = continuation.split(":")
            at, offset = float(encoded_at), int(encoded_offset)
        except ValueError as error:
            raise ValueError("invalid status snapshot continuation") from error
        if not math.isfinite(at) or at < 0 or offset <= 0 or offset % PAGE_BYTES:
            raise ValueError("invalid status snapshot continuation")
        if expected_head != head:
            raise ValueError("status snapshot head changed; restart with status --snapshot")
    else:
        at, offset = time.time(), 0
    full = (json.dumps(briefing(at), indent=2, sort_keys=True) + "\n").encode("utf-8")
    if offset >= len(full):
        raise ValueError("status snapshot continuation is beyond the full reply")
    end = min(offset + PAGE_BYTES, len(full))
    return {
        "head": head,
        "offset": offset,
        "total_bytes": len(full),
        "sha256": hashlib.sha256(full).hexdigest(),
        "data_base64": base64.b64encode(full[offset:end]).decode("ascii"),
        "continuation": f"{head}:{at}:{end}" if end < len(full) else None,
    }
