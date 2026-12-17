"""Project immutable artifact references and resolve their verified journal bytes."""
from __future__ import annotations

import base64
import hashlib


SCOPE = "upgrade-20261217-artifact-store"


def enabled(state: dict) -> bool:
    return SCOPE in state.get("maintenance", {}).get("migrations", {})


def _metadata(value: dict, sequence: int | None) -> dict:
    # The envelope was already validated. Each unpadded character carries six
    # bits; trailing padding (including accepted surplus padding) adds no bytes.
    size = len(value["base64"].rstrip("=")) * 3 // 4
    result = {"sha256": value["sha256"], "size": size}
    if sequence is not None:
        result["sequence"] = sequence
    return result


def project(state: dict, artifacts: dict, sequence: int) -> dict:
    if enabled(state):
        return {path: _metadata(value, sequence) for path, value in artifacts.items()}
    return {path: dict(value) for path, value in artifacts.items()}


def slim_existing(state: dict) -> None:
    for task in state["tasks"].values():
        for path, value in task.get("artifacts", {}).items():
            task["artifacts"][path] = _metadata(value, task["finished_at"])
    # Legacy lessons have no creation sequence in state. Resolve these on
    # demand so applying the migration does not walk the journal again.
    for lesson in state["lessons"].values():
        for path, value in lesson.get("artifacts", {}).items():
            lesson["artifacts"][path] = _metadata(value, None)


def _event_artifact(event: dict, op: str, key: str, item: str, path: str) -> dict:
    if event["op"] != op or event["data"].get(key) != item:
        raise ValueError("artifact reference points to a different journal event")
    return event["data"].get("artifacts", {})[path]


def _checked_bytes(envelope: dict, reference: dict) -> bytes:
    content = base64.b64decode(envelope["base64"], validate=True)
    digest = reference["sha256"]
    if envelope["sha256"] != digest or hashlib.sha256(content).hexdigest() != digest:
        raise ValueError("artifact digest mismatch")
    if "size" in reference and len(content) != reference["size"]:
        raise ValueError("artifact size mismatch")
    return content


def artifact_bytes(record, state: dict, task_id: str, path: str, *, prior_events=None) -> bytes:
    """Read a task artifact using Record or the reducer's verified event prefix."""
    reference = state["tasks"][task_id]["artifacts"][path]
    if "base64" in reference:
        return _checked_bytes(reference, reference)
    sequence = reference["sequence"]
    if prior_events is not None:
        event = prior_events[sequence - 1]
    else:
        event = record.read_event(sequence)
    envelope = _event_artifact(event, "finish", "task", task_id, path)
    return _checked_bytes(envelope, reference)


def lesson_artifact(record, state: dict, lesson: str, path: str) -> dict:
    """Return the verified lesson envelope used by the existing fetch protocol."""
    reference = state["lessons"][lesson]["artifacts"][path]
    if "base64" in reference:
        envelope = reference
    elif "sequence" in reference:
        event = record.read_event(reference["sequence"])
        envelope = _event_artifact(event, "learn", "lesson", lesson, path)
    else:
        migration = state["maintenance"]["migrations"][SCOPE]["sequence"]
        for event in record.iter_verified_events(through=migration - 1):
            if event["op"] == "learn" and event["data"].get("lesson") == lesson:
                envelope = _event_artifact(event, "learn", "lesson", lesson, path)
                break
        else:
            raise ValueError("lesson artifact source event is missing")
    _checked_bytes(envelope, reference)
    return envelope
