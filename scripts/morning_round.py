#!/usr/bin/env python3
"""Read one short house health snapshot through a resident's fixed client."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from house.morning_round import MAX_REPLY_BYTES, report

PROBE_TIMEOUT = 60
INCIDENT = ROOT / "fixtures" / "morning_round" / "disk-full-20261129.json"


def probe(client: Path, resident: str) -> tuple[dict | None, str]:
    start = time.monotonic()
    try:
        result = subprocess.run(
            [str(client.resolve()), "status", "--morning-round", "--as", resident],
            capture_output=True, timeout=PROBE_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        elapsed = time.monotonic() - start
        return None, f"Mailbox timed out after {elapsed:.2f} s on one probe. Reply size unknown."
    except OSError:
        return None, "Mailbox could not start the client for one probe. Reply time and size unknown."

    elapsed = time.monotonic() - start
    if result.returncode:
        message = "timed out" if b"coordinator reply timed out" in result.stderr else "failed"
        return None, f"Mailbox {message} after {elapsed:.2f} s on one probe. Reply size unknown."

    size = len(result.stdout)
    measurement = f"{size:,} reply bytes as printed by the client in {elapsed:.2f} s"
    if size > MAX_REPLY_BYTES:
        return None, f"Mailbox reply exceeded the size limit on one probe. It returned {measurement}."
    try:
        snapshot = json.loads(result.stdout)
    except ValueError:
        snapshot = None
    if not isinstance(snapshot, dict):
        return None, f"Mailbox reply was unreadable on one probe. It returned {measurement}."
    return snapshot, f"Mailbox took {elapsed:.2f} s on one probe. The client printed {size:,} reply bytes."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    check = modes.add_parser("check", help="run one live mailbox probe")
    check.add_argument("--as", dest="resident", required=True)
    check.add_argument("--client", type=Path, default=Path(".house-client"),
                       help="fixed journal client (default: ./.house-client)")
    modes.add_parser("replay", help="replay the documented 29 November disk-full incident")
    args = parser.parse_args(argv)

    if args.mode == "check":
        snapshot, mailbox = probe(args.client, args.resident)
        lines, attention = report(snapshot, mailbox, checked_at=time.time())
    else:
        snapshot = json.loads(INCIDENT.read_bytes())
        lines, attention = report(snapshot, "Mailbox time and reply size unknown for this incident.",
                                  incident_date=date.fromisoformat(snapshot["incident_date"]))
    print("\n".join(lines))
    return int(attention)


if __name__ == "__main__":
    raise SystemExit(main())
