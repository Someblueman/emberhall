#!/usr/bin/env python3
"""Measure matched active-project before/after windows for the covered-work delay.

Project: house-choice-20261213-covered-research-or-leaf-row
(Wait Briefly When Research Finds the Work Already Covered).

Compares two non-overlapping closed sequence windows (``before`` and ``after``)
against verified journal state (and optional verified event history or a
disposable repository checkout):
- Proves from journal project lifecycle bounds (``started_sequence``,
  ``closed_sequence``, ``deadline``/``project_expiry``, and event timestamps
  when supplied) that the same specified house project was active across BOTH
  windows, reporting ``not_matched`` if proven inactive in either window and
  ``indeterminate`` whenever activity across either window cannot be established.
- Counts automatic Explorer launches, reported input+output tokens, cached
  tokens separately, missing-usage runs separately, Explorer run minutes, kept
  house ideas produced, and (when full event history is available) time below
  the two-idea house bench against the 30-minute backstop.
- Exposes the verified wall-clock duration of each window and withholds the
  passing verdict when the after window is shorter than the before window or
  either duration cannot be established.

The measurement core lives in ``house.covered_research_windows`` so the
coordinator can also answer it with read-only ``status --covered-research``;
this module keeps the file/JSON/``--repo`` command line and re-exports the
core for existing callers.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from house import covered_research, record as record_mod
from house.covered_research_windows import (
    BACKSTOP_SECONDS,
    BENCH_TARGET,
    MIN_TOKEN_REDUCTION_PCT,
    REPORT_FORMAT,
    _event_index,
    _is_full_journal_events,
    _project_active_in_replayed_window,
    _replay_windows_single_pass,
    _idea_expiry_between,
    _validate_window,
    build_report,
    measure_window,
    project_active_in_window,
)

__all__ = [
    "BACKSTOP_SECONDS",
    "BENCH_TARGET",
    "MIN_TOKEN_REDUCTION_PCT",
    "REPORT_FORMAT",
    "_event_index",
    "_idea_expiry_between",
    "_is_full_journal_events",
    "_project_active_in_replayed_window",
    "_replay_windows_single_pass",
    "_validate_window",
    "build_report",
    "measure_repo",
    "measure_window",
    "project_active_in_window",
    "main",
]

def measure_repo(
    repo_path: Path,
    *,
    project_id: str,
    before: tuple[int, int],
    after: tuple[int, int],
) -> dict:
    """Verify a disposable repository's journal and evaluate before/after windows."""
    rec = record_mod.Record(repo_path)
    state, events, head = rec.read()
    report = build_report(state, project_id=project_id, before=before, after=after, events=events)
    report["journal_head"] = head
    return report


def _parse_range(raw: str) -> tuple[int, int]:
    parts = raw.split(":")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("sequence range must be START:END")
    try:
        start, end = int(parts[0]), int(parts[1])
    except ValueError as error:
        raise argparse.ArgumentTypeError("sequence range bounds must be integers") from error
    if start < 1 or end < start:
        raise argparse.ArgumentTypeError("sequence range must satisfy 1 <= START <= END")
    return start, end


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?", help="JSON journal state file (default: stdin)")
    parser.add_argument("--repo", type=Path, help="disposable git repo containing a verified house journal")
    parser.add_argument("--events", type=Path, help="optional JSON list of verified journal events")
    parser.add_argument("--project", required=True, help="active house project ID to verify across both windows")
    parser.add_argument("--before", required=True, type=_parse_range, help="before window START:END (inclusive)")
    parser.add_argument("--after", required=True, type=_parse_range, help="after window START:END (inclusive)")
    args = parser.parse_args(argv)

    if args.repo is not None and (args.input is not None or args.events is not None):
        parser.error("--repo cannot be combined with a state file or --events")

    try:
        if args.repo is not None:
            report = measure_repo(
                args.repo, project_id=args.project, before=args.before, after=args.after
            )
        else:
            if args.input is None:
                state = json.load(sys.stdin)
            else:
                with args.input.open(encoding="utf-8") as handle:
                    state = json.load(handle)
            events = None
            if args.events is not None:
                with args.events.open(encoding="utf-8") as handle:
                    events = json.load(handle)
            report = build_report(
                state,
                project_id=args.project,
                before=args.before,
                after=args.after,
                events=events,
            )
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot measure covered-research windows: {error}")

    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
