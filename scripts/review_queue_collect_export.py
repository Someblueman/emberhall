"""Export retained review timing from the running supervisor on the trusted host."""

import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import stat
import subprocess

from house.record import Record
from scripts.review_queue_capture_bounds import preflight_window
from scripts.review_queue_live_comparison import require, sequence_window
from scripts.review_queue_manifest import export_manifest
from scripts.review_queue_process_observer import installed_process_observer
from scripts.review_queue_trace_retention import (
    RetainedChunk, _observe_archive, load_chunks,
)


OBSERVATION_ERRORS = (OSError, ValueError, subprocess.SubprocessError)


def _private_destination(path):
    info = path.lstat()
    mode = stat.S_IMODE(info.st_mode)
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and not mode & 0o077 and mode & 0o300 == 0o300,
            "export destination must be a writable owner-only directory")
    return info.st_dev, info.st_ino


def export_retained_window(record, private, window, chunks, ticks, destination, *,
                           observe_process, runtime_sha256, source):
    """Reopen retained chunks and preflight a finish window before reading receipts."""
    destination = Path(destination)
    try:
        identity = _private_destination(destination)
        require(isinstance(source, str) and source.strip(), "expected a trusted capture reference")
        process = _observe_archive(observe_process, runtime_sha256)
        try:
            captures = load_chunks(chunks, runtime_sha256, *ticks)
        except (AttributeError, KeyError, TypeError, RecursionError) as error:
            raise ValueError("invalid retained trace contents") from error
        # Retention drops the private path from each persisted process identity.
        retained_identity = replace(process, private=None)
        require(all(capture.process == retained_identity for capture in captures),
                "retained captures belong to a different coordinator process")
        check = preflight_window(record, window, captures, runtime_sha256=runtime_sha256)
        if check["window"] is None:
            return {"status": "indeterminate", "reason": check["reason"]}
        if (check["additional_measured_runs_needed"] or check["missing_phase_depth"]
                or check["non_review_runs_without_measurements"] or check["unknown_lane_runs"]):
            return {"status": "indeterminate", "reason": "incomplete timing preflight",
                    "preflight": check}
        require(_observe_archive(observe_process, runtime_sha256) == process,
                "running coordinator changed during export preflight")
        require(_private_destination(destination) == identity,
                "export destination changed during preflight")
        manifest = export_manifest(record, private, tuple(check["window"]), captures, destination,
                                   runtime_sha256=runtime_sha256, source=source)
    except OBSERVATION_ERRORS as error:
        return {"status": "indeterminate", "reason": str(error)}
    return {"status": "exported", "manifest": str(manifest), "preflight": check}


def _bounds(value):
    try:
        return sequence_window(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path,
                        help="supervisor's source checkout with attached journal")
    parser.add_argument("--pid", required=True, type=int, help="supervisor-selected coordinator PID")
    parser.add_argument("--python", required=True, type=Path,
                        help="absolute Python path from the supervisor launch")
    parser.add_argument("--entry", required=True, type=Path,
                        help="absolute executing archive path from the launch")
    parser.add_argument("--archive-sha256", required=True,
                        help="digest from the verified runtime installation")
    parser.add_argument("--window", required=True, type=_bounds, help="journal bounds FIRST:LAST")
    parser.add_argument("--ticks", required=True, type=_bounds, help="retained tick bounds FIRST:LAST")
    parser.add_argument("--chunk", required=True, action="append", nargs=2,
                        metavar=("PATH", "SHA256"),
                        help="repeat in tick order with each digest recorded at retention")
    parser.add_argument("--private-dir", required=True, type=Path,
                        help="trusted finished-run mailbox parent")
    parser.add_argument("--destination", required=True, type=Path,
                        help="existing owner-only output directory")
    parser.add_argument("--source", required=True, help="trusted manifest capture reference")
    args = parser.parse_args(argv)
    try:
        observe_process = installed_process_observer(
            pid=args.pid, python=args.python, repo=args.repo, entry=args.entry,
            expected_archive=args.archive_sha256,
        )
        record = Record(args.repo, checkpoint_dir=None)
        chunks = [RetainedChunk(Path(path), digest) for path, digest in args.chunk]
        result = export_retained_window(record, args.private_dir, args.window, chunks, args.ticks,
                                        args.destination, observe_process=observe_process,
                                        runtime_sha256=args.archive_sha256, source=args.source)
    except OBSERVATION_ERRORS as error:
        result = {"status": "indeterminate", "reason": str(error)}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "exported" else 2


if __name__ == "__main__":
    raise SystemExit(main())
