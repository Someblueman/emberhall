#!/usr/bin/env python3
"""Report the covered-work savings verdict for two matched windows.

Pass a JSON file containing ``{"before": {...}, "after": {...}}`` window
summaries, or pipe the JSON on stdin. Each window carries ``start_at``,
``end_at``, ``repeat_launches``, ``reported_tokens``, ``missing_usage``,
``active_project_seconds`` and ``bench_episodes``. A bench episode carries
``start_at``, ``end_at`` (null while open) and ``refilled``. The report
preserves censored episodes and refuses a pass when refill safety is
unknown or active-project exposure is incomparable. See
``house/covered_research_measure.py`` for the stated assumptions.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house.covered_research_measure import measure


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?", help="JSON windows file (default: stdin)")
    args = parser.parse_args(argv)
    try:
        if args.input is None:
            payload = json.load(sys.stdin)
        else:
            with args.input.open(encoding="utf-8") as handle:
                payload = json.load(handle)
        result = measure(payload["before"], payload["after"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot read windows: {error}")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
