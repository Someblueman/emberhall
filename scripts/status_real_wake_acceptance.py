#!/usr/bin/env python3
"""Measure status framing on three recorded wakes from an immutable checkpoint."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

# The checkout root is needed when running this script directly.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.__main__ import briefing
from house.record import Record
from house.status_snapshot import PAGE_BYTES, snapshot_page
from scripts.status_since_framing import canonical, frame, reconstruct, validate_cursor, wire


def capture(state, head, observed_at):
    """Exercise the candidate's page contract at a verified prefix and time."""
    observed_at = float(observed_at)

    def render(at):
        if at != observed_at:
            raise ValueError("snapshot observation changed between pages")
        return briefing(state, observed_at=at)

    expected = canonical(render(observed_at))
    checksum = hashlib.sha256(expected).hexdigest()
    collected = bytearray()
    continuation = None
    pages = 0
    while True:
        with patch("house.status_snapshot.time.time", return_value=observed_at):
            page = snapshot_page(head, continuation, render)
        if (page["head"], page["offset"], page["total_bytes"], page["sha256"]) != (
                head, len(collected), len(expected), checksum):
            raise ValueError("snapshot metadata changed or disagrees with the full reply")
        chunk = base64.b64decode(page["data_base64"], validate=True)
        if len(chunk) != min(PAGE_BYTES, len(expected) - len(collected)):
            raise ValueError("snapshot page has the wrong decoded length")
        collected.extend(chunk)
        pages += 1
        continuation = page["continuation"]
        expected_token = (
            f"{head}:{observed_at}:{len(collected)}" if len(collected) < len(expected) else None
        )
        if continuation != expected_token:
            raise ValueError("snapshot continuation does not pin head, time and offset")
        if continuation is None:
            break
    if collected != expected:
        raise ValueError("paged snapshot differs from the canonical full reply")
    return expected, {"head": head, "observed_at": observed_at, "sha256": checksum,
                      "full_bytes": len(expected), "pages": pages}


def verify_case(cursor, sleep, wake, prefix_events, resident_before_wake):
    sleep_event = prefix_events[sleep]
    wake_event = prefix_events[wake]
    if (sleep_event["op"] != "sleep" or sleep_event["data"]["through"] != cursor
            or wake_event["op"] != "wake" or sleep_event["actor"] != wake_event["actor"]
            or resident_before_wake is None or resident_before_wake["awake"]
            or resident_before_wake["cursor"] != cursor
            or any(event["actor"] == wake_event["actor"] and event["op"] in {"wake", "sleep"}
                   for sequence, event in prefix_events.items() if sleep < sequence < wake)):
        raise ValueError(f"{sleep}:{cursor}:{wake} is not a saved cursor and its next wake")


def compare(base, target, horizon):
    base_bytes, base_info = base
    full_bytes, target_info = target
    before, after = json.loads(base_bytes), json.loads(full_bytes)
    delta = wire(frame(before, after, horizon))
    if reconstruct(before, json.loads(delta)) != full_bytes:
        raise ValueError("wire delta did not reconstruct the full status bytes")
    return {"saved_cursor": before["sequence"], "wake": after["sequence"],
            "base": base_info, "target": target_info, "delta_bytes": len(delta),
            "reduction": 1 - len(delta) / len(full_bytes)}


def rejection_checks(base, target):
    before, after = json.loads(base[0]), json.loads(target[0])
    try:
        frame(before, after, before["sequence"] + 1)
    except ValueError as error:
        if "request full status" not in str(error):
            raise
    else:
        raise ValueError("old cursor did not request full status")
    for invalid in (-1, after["sequence"] + 1, True):
        try:
            validate_cursor(invalid, after["sequence"], 0)
        except ValueError as error:
            if "request full status" in str(error):
                raise
        else:
            raise ValueError(f"accepted invalid cursor: {invalid!r}")


def measure(record, commits, cases, house_id):
    if len(cases) != 3 or len({cursor for _, cursor, _ in cases}) != 3 or len(
            {wake for _, _, wake in cases}) != 3:
        raise ValueError("supply three distinct saved cursors and wake sequences")
    if any(not 0 < cursor < sleep < wake <= len(commits) for sleep, cursor, wake in cases):
        raise ValueError("expected 0 < cursor < sleep < wake <= checkpoint length")

    captures = {}
    capture_points = {sequence for _, cursor, wake in cases for sequence in (cursor, wake)}
    events_needed = {sequence for sleep, _, wake in cases for sequence in (sleep, wake)}
    wake_predecessors = {wake - 1 for _, _, wake in cases}
    points = capture_points | events_needed | wake_predecessors
    points.update(range(1000, max(points), 1000))
    state = None
    done = 0
    prefix_events = {}
    sleepers = {}
    for sequence in sorted(points):
        state, events = record._replay_from(commits[:sequence], done, state, [])
        for index, event in enumerate(events, done + 1):
            if index in events_needed or event["op"] in {"sleep", "wake"}:
                prefix_events[index] = event
        if sequence in wake_predecessors:
            sleep = next(sleep for sleep, _, wake in cases if wake - 1 == sequence)
            actor = prefix_events[sleep]["actor"]
            resident = state["residents"].get(actor)
            sleepers[sequence + 1] = dict(resident) if resident else None
        if sequence in capture_points:
            if state["sequence"] != sequence or state["house_id"] != house_id:
                raise ValueError("checkpoint replay identity or sequence differs")
            captures[sequence] = capture(state, commits[sequence - 1], events[-1]["at"])
        done = sequence

    horizon = min(cursor for _, cursor, _ in cases)
    results = []
    for sleep, cursor, wake in cases:
        verify_case(cursor, sleep, wake, prefix_events, sleepers[wake])
        results.append({"sleep": sleep, **compare(captures[cursor], captures[wake], horizon)})
    _, cursor, wake = min(cases, key=lambda case: case[1])
    rejection_checks(captures[cursor], captures[wake])
    reduction = median(row["reduction"] for row in results)
    return {"cases": results, "horizon": horizon, "median_reduction": reduction,
            "median_full_bytes": median(row["target"]["full_bytes"] for row in results),
            "median_delta_bytes": median(row["delta_bytes"] for row in results),
            "passes_half_size": reduction >= 0.5,
            "old_cursor_fallback": True, "invalid_cursors_rejected": True}


def run(bundle, manifest, cases):
    with bundle.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    if checksum != manifest["bundle_sha256"]:
        raise ValueError("bundle does not match the checkpoint manifest")
    with TemporaryDirectory(prefix="status-real-wake-") as directory:
        root = Path(directory)
        # Initialize only an object database. The bundle never installs refs.
        subprocess.run(["git", "init", "--bare", "--quiet", str(root)], check=True)
        record = Record(root)
        refs = dict(line.split()[::-1] for line in
                    record.git("bundle", "unbundle", str(bundle.resolve())).decode().splitlines())
        head, anchor = manifest["head"], manifest["anchor"]
        if refs.get("refs/heads/house-ledger") != head or refs.get("refs/house/foundation") != anchor:
            raise ValueError("bundle does not advertise the checkpoint head and foundation")
        commits = record.git("rev-list", "--reverse", head).decode().splitlines()
        if len(commits) != manifest["events"] or commits[0] != anchor:
            raise ValueError("bundle ancestry differs from the checkpoint manifest")
        return {"checkpoint_sha256": checksum, **measure(record, commits, cases, manifest["house_id"])}


def parse_case(value):
    try:
        sleep, cursor, wake = map(int, value.split(":"))
    except ValueError as error:
        raise argparse.ArgumentTypeError("expected SLEEP:CURSOR:WAKE") from error
    return sleep, cursor, wake


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("wakes", type=parse_case, nargs=3, metavar="SLEEP:CURSOR:WAKE")
    args = parser.parse_args()
    try:
        report = run(args.bundle, json.loads(args.manifest.read_bytes()), args.wakes)
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passes_half_size"] else 1


if __name__ == "__main__":
    sys.exit(main())
