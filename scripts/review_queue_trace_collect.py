"""Retain one finite review timing window from a trusted host observation."""

import argparse
import json
import os
from pathlib import Path
import stat
from time import monotonic, sleep

from house.service_trace import SLOTS
from scripts.mailbox_installed_capture import DIR_FLAGS, Process, read_slot
from scripts.review_queue_process_observer import installed_process_observer
from scripts.review_queue_trace_retention import MAX_CHUNKS, load_chunks, retain_chunk
from scripts.warm_mailbox_coordinator_capture import is_hex64, is_number, require

TICKS_PER_CHUNK = SLOTS // 2
POLL_SECONDS = 1


def _tick_completed(process, expected_tick):
    directory = os.open(process.private, DIR_FLAGS)
    try:
        info = os.fstat(directory)
        require(info.st_uid == os.geteuid() and not stat.S_IMODE(info.st_mode) & 0o077,
                "trace directory is not private")
        try:
            raw = read_slot(directory, expected_tick)
        except FileNotFoundError:
            return False
    finally:
        os.close(directory)

    # The writer truncates and writes a slot in place. The retention reader
    # performs the full validation after the expected slot is readable.
    try:
        batch = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return False
    require(isinstance(batch, dict), "invalid review trace slot")
    wall = batch.get("wall_start")
    if batch.get("pid") != process.pid or (is_number(wall) and wall < process.started_at):
        return False
    tick = batch.get("tick")
    require(type(tick) is int and tick > 0 and (tick - expected_tick) % SLOTS == 0,
            "invalid review trace slot tick")
    require(tick <= expected_tick, f"review trace tick {expected_tick} already rotated out")
    return tick == expected_tick


def collect_chunks(destination, observe_process, archive, first_tick, last_tick, *, timeout):
    """Yield durable chunk references as one inclusive range becomes available.

    Supply the trusted host's running-process observer and an independently
    pinned executing archive. Record each reference as it arrives, then use
    load_chunks with the original bounds to verify coverage. A failed call
    leaves its already published chunks available for inspection.
    """
    require(type(first_tick) is int and type(last_tick) is int and 0 < first_tick <= last_tick,
            "expected inclusive positive tick bounds")
    require(last_tick - first_tick + 1 <= MAX_CHUNKS * TICKS_PER_CHUNK,
            "review trace collection exceeds the chunk limit")
    require(is_number(timeout) and timeout > 0, "expected a finite positive collection timeout")
    deadline = monotonic() + timeout
    process = observe_process()
    require(isinstance(process, Process) and type(process.pid) is int and process.pid > 0
            and is_number(process.started_at) and process.started_at > 0
            and is_hex64(archive) and process.runtime_sha256 == archive,
            "running archive identity mismatch")

    def same_process():
        require(observe_process() == process, "running coordinator changed during collection")
        return process

    for first in range(first_tick, last_tick + 1, TICKS_PER_CHUNK):
        last = min(first + TICKS_PER_CHUNK - 1, last_tick)
        while True:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError(f"review trace collection timed out waiting for tick {last}")
            if _tick_completed(same_process(), last):
                break
            sleep(min(POLL_SECONDS, remaining))
        yield retain_chunk(destination, same_process, archive, first, last)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pid", required=True, type=int, help="PID from the coordinator supervisor")
    parser.add_argument("--python", required=True, type=Path, help="absolute Python path in the launch command")
    parser.add_argument("--repo", required=True, type=Path, help="absolute checkout path in the launch command")
    parser.add_argument("--entry", required=True, type=Path, help="absolute archive path in the launch command")
    parser.add_argument("--archive-sha256", required=True, help="digest from the verified installation")
    parser.add_argument("--destination", required=True, type=Path, help="existing private output directory")
    parser.add_argument("--first-tick", required=True, type=int, help="first tick to retain, inclusive")
    parser.add_argument("--last-tick", required=True, type=int, help="last tick to retain, inclusive")
    parser.add_argument("--timeout", required=True, type=float, help="maximum seconds to wait for ticks")
    args = parser.parse_args(argv)

    chunks = []
    try:
        observe = installed_process_observer(pid=args.pid, python=args.python, repo=args.repo,
                                             entry=args.entry, expected_archive=args.archive_sha256)
        for chunk in collect_chunks(args.destination, observe, args.archive_sha256,
                                    args.first_tick, args.last_tick, timeout=args.timeout):
            chunks.append(chunk)
            print(json.dumps({"kind": "chunk", "path": str(chunk.path), "sha256": chunk.sha256}),
                  flush=True)
        load_chunks(chunks, args.archive_sha256, args.first_tick, args.last_tick)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")

    print(json.dumps({"kind": "complete", "first_tick": args.first_tick, "last_tick": args.last_tick,
                      "runtime_sha256": args.archive_sha256, "chunks": len(chunks)}), flush=True)


if __name__ == "__main__":
    main()
