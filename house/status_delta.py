"""Canonical status framing and bounded delivery from verified journal events."""

import hashlib
import json
import math
import re

from .model import apply_event
from .status_snapshot import snapshot_cursor


HORIZON_EVENTS = 1000
MAX_DELTA_BYTES = 512 * 1024


def canonical(status):
    """Match the normal status command's stdout, including its newline."""
    return (json.dumps(status, indent=2, sort_keys=True) + "\n").encode("utf-8")


def wire(delta):
    return (json.dumps(delta, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def digest(status):
    return hashlib.sha256(canonical(status)).hexdigest()


def validate_cursor(since, head, horizon):
    if any(type(value) is not int for value in (since, head, horizon)):
        raise ValueError("status cursors must be integers")
    if not 0 <= horizon <= head or not 0 <= since <= head:
        raise ValueError("invalid status cursor")
    if since < horizon:
        raise ValueError("status cursor is older than the fallback horizon; request full status")


def map_delta(before, after):
    patch = {"upsert": {}, "delete": sorted(before.keys() - after.keys())}
    nested = {}
    for key, value in after.items():
        previous = before.get(key)
        if isinstance(previous, dict) and isinstance(value, dict):
            child = map_delta(previous, value)
            if child:
                if len(wire(child)) < len(wire(value)):
                    nested[key] = child
                else:
                    patch["upsert"][key] = value
        # Membership distinguishes a new null from an absent key. JSON
        # distinguishes booleans from numbers even when Python equality doesn't.
        elif key not in before or wire(value) != wire(previous):
            patch["upsert"][key] = value
    if nested:
        patch["rows"] = nested
    return patch if any(patch.values()) else None


def frame(before, after, horizon):
    since, head = before["sequence"], after["sequence"]
    validate_cursor(since, head, horizon)
    if before["house_id"] != after["house_id"]:
        raise ValueError("status snapshots belong to different houses")
    removed = sorted(before.keys() - after.keys())
    replaced = {}
    rows = {}
    for key, value in after.items():
        previous = before.get(key)
        if isinstance(previous, dict) and isinstance(value, dict):
            patch = map_delta(previous, value)
            if patch:
                rows[key] = patch
        elif key != "sequence" and (key not in before or wire(previous) != wire(value)):
            replaced[key] = value
    return {
        "since": since, "head": head, "horizon": horizon,
        "base_sha256": digest(before), "head_sha256": digest(after),
        "removed": removed, "replaced": replaced, "rows": rows,
    }


def apply_rows(before, patch):
    deleted = set(patch["delete"])
    section = {row: value for row, value in before.items() if row not in deleted}
    section.update(patch["upsert"])
    for key, child in patch.get("rows", {}).items():
        section[key] = apply_rows(section[key], child)
    return section


def reconstruct(before, delta):
    """Apply a frame to the exact saved snapshot and verify the target bytes."""
    validate_cursor(delta["since"], delta["head"], delta["horizon"])
    if before["sequence"] != delta["since"] or digest(before) != delta["base_sha256"]:
        raise ValueError("status delta does not match the saved snapshot")
    result = {key: value for key, value in before.items() if key not in delta["removed"]}
    result.update(delta["replaced"])
    for key, patch in delta["rows"].items():
        result[key] = apply_rows(result[key], patch)
    result["sequence"] = delta["head"]
    output = canonical(result)
    if hashlib.sha256(output).hexdigest() != delta["head_sha256"]:
        raise ValueError("reconstructed status does not match the target snapshot")
    return output


def status_delta(state, events, journal_head, since, base_at, base_sha256, observed_at, briefing):
    """Rebuild the saved projection only for a recent, well-formed cursor."""
    sequence = state["sequence"]
    horizon = max(1, sequence - HORIZON_EVENTS)
    if not 0 <= since <= sequence:
        raise ValueError("invalid status cursor")

    def fallback(reason):
        return {
            "kind": "snapshot-required",
            "reason": reason,
            "since": since,
            "sequence": sequence,
            "horizon": horizon,
            "command": "status --snapshot",
        }

    if since < horizon:
        return fallback("cursor is older than the status delta horizon")
    if (base_at is None or not math.isfinite(base_at) or base_at < 0
            or base_sha256 is None or not re.fullmatch(r"[0-9a-f]{64}", base_sha256)):
        raise ValueError("status --since requires --base-at and --base-sha256 from a saved snapshot")

    base_state = state
    if since != sequence:
        base_state = None
        for index in range(since):
            base_state = apply_event(base_state, events[index], prior_events=events)

    before = briefing(base_state, observed_at=base_at)
    if digest(before) != base_sha256:
        return fallback("saved status digest differs from the verified replay")
    after = briefing(state, observed_at=observed_at)
    reply = {
        "kind": "delta",
        "journal_head": journal_head,
        "observed_at": observed_at,
        "snapshot": snapshot_cursor(journal_head, observed_at),
        "delta": frame(before, after, horizon),
    }
    # The mailbox uses standard JSON with spaces and wraps this object.
    if len(json.dumps(reply).encode("utf-8")) > MAX_DELTA_BYTES:
        return fallback("status delta exceeds the reply bound")
    return reply
