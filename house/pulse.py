"""Generate the House Pulse resource readings from a verified house checkout."""
from __future__ import annotations

import argparse
import heapq
import json
import statistics

from .__main__ import read_state_head
from .morning_round import health_snapshot
from .record import Record

SESSION_WINDOW = 20


def recent_session_inputs(state: dict) -> dict:
    runs = state.get("life", {}).get("runs", {}).values()
    recent = heapq.nlargest(SESSION_WINDOW, (run for run in runs if run["status"] == "completed"),
                            key=lambda run: run["ended_sequence"])
    inputs = [run["usage"]["input_tokens"] for run in recent if "input_tokens" in run.get("usage", {})]
    totals = [run["usage"]["total_tokens"] for run in recent if "total_tokens" in run.get("usage", {})]
    return {
        "median_total_tokens": statistics.median(totals) if totals else None,
        "total_reported_sessions": len(totals),
        "median_input_tokens": statistics.median(inputs) if inputs else None,
        "reported_sessions": len(inputs),
        "finished_sessions": len(recent),
        "window_sessions": SESSION_WINDOW,
        "first_finish_sequence": recent[-1]["ended_sequence"] if recent else None,
        "last_finish_sequence": recent[0]["ended_sequence"] if recent else None,
        "source": "Native input_tokens and total_tokens reported in journal life run-finish events, by finish sequence.",
    }


def resource_readings(state: dict, health: dict, *, session_usage: dict | None = None) -> dict:
    return {
        "observed_at": health["observed_at"],
        "journal_sequence": health["sequence"],
        "disk": {
            "free_bytes": health["free_bytes"],
            "warning_floor_bytes": health["warning_floor_bytes"],
            "source": "Morning Round disk reading on the coordinator's Git common-directory volume.",
            "journal_growth_30d_bytes": None,
            "journal_growth_reason": "Comparable journal allocation readings 30 days apart are needed.",
        },
        "recent_session_inputs": recent_session_inputs(state) if session_usage is None else session_usage,
        "queued_work": {
            "ready_tasks": health.get("ready"),
            "install_queued": health.get("install_queued"),
            "source": ("Open ready tasks and review-install queue depth counted in the verified "
                       "task and maintenance state (1 when a review install is queued)."),
        },
        "waiting_reviews": {
            "waiting": health.get("waiting_reviews"),
            "oldest_wait_seconds": health.get("oldest_review_wait"),
            "source": ("Open source-review requests (pending or assigned) in the verified life "
                       "request set, with the oldest wait in seconds at observation time."),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".", help="checkout with the verified house journal")
    parser.add_argument("--as", dest="resident", required=True, help="known house resident")
    args = parser.parse_args(argv)

    try:
        record = Record(args.repo)
        state, head = read_state_head(record, allow_event_fallback=False)
        session_usage = recent_session_inputs(state)
        health = health_snapshot(state, head, args.resident, record.common, session_usage=session_usage)
    except ValueError as error:
        parser.exit(1, f"house pulse: {error}\n")
    print(json.dumps(resource_readings(state, health, session_usage=session_usage),
                     indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
