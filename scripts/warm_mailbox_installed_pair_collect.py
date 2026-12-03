#!/usr/bin/env python3
"""Refuse installed-pair collection until a trusted live observer exists.

This checkout cannot attest the pinned runtime or observe coordinator ticks.
In particular, running local house code, waiting for timer intervals, or
accepting hashes supplied by a caller cannot establish installed evidence.
"""
from __future__ import annotations

import argparse
import json


UNSUPPORTED = (
    "installed capture is unsupported: no trusted collector is connected to "
    "the pinned runtime and coordinator observer"
)


def collect(_plan):
    """There is deliberately no source-run or caller-hash fallback."""
    return {"status": "unsupported", "reason": UNSUPPORTED}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", help="frozen plan (not executed by this tool)")
    parser.parse_args()
    print(json.dumps(collect(None), sort_keys=True))
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
