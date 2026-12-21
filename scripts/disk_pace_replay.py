#!/usr/bin/env python3
"""Deterministic held-out paired replay and disposable-coordinator before/after staged trial.

Run with no flags for both replay and staged trial, or pass:
  --replay [--json]        Compare stock fixed margin, simple 24h recent-rate, and disk_pace
                           on fixtures/disk_pace/traces.json using frozen parameters.
  --staged-trial [--json]  Exercise real Coordinator.disk_low() and status --morning-round
                           on a disposable house copy (before vs after history accumulation).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from house.__main__ import run as run_cli
from house.disk_pace import (
    MAX_GAP_SECONDS,
    WARNING_HORIZON_HOURS,
    evaluate_pace,
    history_path,
    load_samples,
)
from house.home import Coordinator, LOW_DISK_BYTES
from house.mailbox import parse as parse_cli
from house.morning_round import (
    MAILBOX_GROWTH_BYTES_PER_DAY,
    MAX_REPLY_BYTES,
    STORAGE_BUFFER_DAYS,
    report,
)
from house.record import Record

DEFAULT_FIXTURES = ROOT / "fixtures" / "disk_pace" / "traces.json"
HOUR = 3600
DAY = 86_400
GB = 1_000_000_000
GIB = 2**30
FIXED_MARGIN_BYTES = STORAGE_BUFFER_DAYS * MAILBOX_GROWTH_BYTES_PER_DAY


def _eval_fixed(free: int, floor: int) -> tuple[bool, bool]:
    """Return (warns, unknown) for stock 7 GB fixed margin advisory."""
    return (free - floor) < FIXED_MARGIN_BYTES, False


def _eval_simple_rate(prefix: list[tuple[float, int]], observed_at: float, free: int, floor: int) -> tuple[bool, bool]:
    """Simple recent-rate benchmark: raw 24h endpoint slope."""
    if len(prefix) < 2 or observed_at - prefix[0][0] < DAY:
        return False, True
    target = observed_at - DAY
    # Find closest sample at or before target within 4h.
    earlier = None
    for t, b in reversed(prefix[:-1]):
        if t <= target:
            earlier = (t, b)
            break
    if earlier is None or (observed_at - earlier[0]) <= 0:
        return False, True
    dt_days = (observed_at - earlier[0]) / DAY
    drop_per_day = (earlier[1] - free) / dt_days
    if drop_per_day <= 0:
        return False, False
    headroom = max(0, free - floor)
    eta_hours = (headroom / drop_per_day) * 24.0
    return eta_hours <= WARNING_HORIZON_HOURS, False


def _score_method(
    samples: list[tuple[float, int]],
    floor: int,
    step_hours: float,
    decisions: list[tuple[bool, bool]],
    gap_windows: list[tuple[float, float]],
) -> dict:
    """Compute lead hours, missed crossings, false forecast-days, unknown days, gap estimates."""
    crossing_idx = next((i for i, (_, b) in enumerate(samples) if b < floor), None)
    crossing_t = samples[crossing_idx][0] if crossing_idx is not None else None

    lead_hours: float | None = None
    missed_crossings = 0
    if crossing_idx is not None and crossing_t is not None:
        # Earliest pre-crossing warning within the contiguous warning run reaching crossing,
        # or earliest warning inside the 14-day approach before crossing.
        pre_warns = [
            samples[i][0]
            for i in range(crossing_idx)
            if decisions[i][0] and samples[i][0] >= crossing_t - 14 * DAY
        ]
        if pre_warns:
            lead_hours = round((crossing_t - pre_warns[0]) / HOUR, 1)
        else:
            missed_crossings = 1

    # False forecast-days: day buckets in the fully observed horizon (t <= t_end - 7d)
    # where method warned and no floor crossing occurred in the following 7 days.
    t0 = samples[0][0]
    t_end = samples[-1][0]
    full_horizon_end = t_end - 7 * DAY
    false_days: set[int] = set()
    unknown_steps = 0
    estimates_during_gap = 0

    for idx, (t, _) in enumerate(samples):
        warned, is_unknown = decisions[idx]
        if is_unknown:
            unknown_steps += 1
        for g_start, g_end in gap_windows:
            if g_start <= t < g_end and not is_unknown:
                estimates_during_gap += 1
        if warned and t <= full_horizon_end:
            has_crossing_within_7d = (
                crossing_t is not None and t <= crossing_t <= t + 7 * DAY
            )
            if not has_crossing_within_7d:
                false_days.add(int((t - t0) // DAY))

    return {
        "lead_hours": lead_hours,
        "missed_crossings": missed_crossings,
        "false_forecast_days": len(false_days),
        "unknown_days": round((unknown_steps * step_hours) / 24.0, 2),
        "estimates_during_gap": estimates_during_gap,
    }


def run_replay(fixture_path: Path = DEFAULT_FIXTURES) -> dict:
    doc = json.loads(fixture_path.read_text(encoding="utf-8"))
    floor = int(doc["floor_bytes"])
    step_hours = float(doc["step_hours"])
    rows = []

    for trace in doc["traces"]:
        samples = [(float(t), int(b)) for t, b in trace["samples"]]
        gap_windows: list[tuple[float, float]] = []
        for idx in range(1, len(samples)):
            if samples[idx][0] - samples[idx - 1][0] > MAX_GAP_SECONDS:
                # 48h window after restart where contiguous post-gap history is strictly < 48h.
                gap_windows.append((samples[idx][0], samples[idx][0] + 48 * HOUR))

        fixed_dec: list[tuple[bool, bool]] = []
        simple_dec: list[tuple[bool, bool]] = []
        pace_dec: list[tuple[bool, bool]] = []

        for idx, (t, free) in enumerate(samples):
            prefix = samples[: idx + 1]
            fixed_dec.append(_eval_fixed(free, floor))
            simple_dec.append(_eval_simple_rate(prefix, t, free, floor))
            ev = evaluate_pace(prefix, observed_at=t, free_bytes=free, floor_bytes=floor)
            pace_dec.append((ev["status"] == "warn", ev["status"] == "unknown"))

        fixed_m = _score_method(samples, floor, step_hours, fixed_dec, gap_windows)
        simple_m = _score_method(samples, floor, step_hours, simple_dec, gap_windows)
        pace_m = _score_method(samples, floor, step_hours, pace_dec, gap_windows)
        extra = (
            round(pace_m["lead_hours"] - fixed_m["lead_hours"], 1)
            if pace_m["lead_hours"] is not None and fixed_m["lead_hours"] is not None
            else None
        )
        rows.append({
            "name": trace["name"],
            "kind": trace["kind"],
            "expect_crossing": trace["expect_crossing"],
            "fixed": fixed_m,
            "simple_rate": simple_m,
            "pace": pace_m,
            "extra_lead_hours_vs_fixed": extra,
        })

    by_name = {r["name"]: r for r in rows}
    checks = {
        "fast_drop_extra_lead_ge_24h": (
            (by_name["sustained_fast_drop"]["extra_lead_hours_vs_fixed"] or -1) >= 24.0
        ),
        "gradual_drops_zero_missed": (
            by_name["sustained_fast_drop"]["pace"]["missed_crossings"] == 0
            and by_name["sustained_slow_drop"]["pace"]["missed_crossings"] == 0
            and by_name["noisy_drift"]["pace"]["missed_crossings"] == 0
        ),
        "stable_and_cleanup_zero_false_days": (
            by_name["stable_tight_headroom"]["pace"]["false_forecast_days"] == 0
            and by_name["housekeeping_bursts"]["pace"]["false_forecast_days"] == 0
            and by_name["housekeeping_burst_tight_cleanup"]["pace"]["false_forecast_days"] == 0
        ),
        "gap_zero_fabricated_estimates": (
            by_name["restart_gap_then_drop"]["pace"]["estimates_during_gap"] == 0
            and by_name["restart_gap_then_drop"]["pace"]["unknown_days"] > 0
        ),
    }
    return {
        "fixture": str(fixture_path.relative_to(ROOT)) if fixture_path.is_relative_to(ROOT) else str(fixture_path),
        "floor_bytes": floor,
        "traces": rows,
        "acceptance": {
            "passed": all(checks.values()),
            "checks": checks,
        },
    }


def _query_morning_round(record: Record, resident: str, *, now: float, free: int) -> tuple[dict, list[str], bool, int, int]:
    args = parse_cli(["status", "--morning-round", "--as", resident], record.root, record.root, resident)
    with patch("house.morning_round.time.time", return_value=now), \
            patch("house.morning_round.shutil.disk_usage") as usage:
        usage.return_value.free = free
        snap = run_cli(args, record=record)
    reply_bytes = len((json.dumps(snap, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    lines, attention = report(snap, "Mailbox took 0.10 s on one probe.")
    report_bytes = len(("\n".join(lines) + "\n").encode("utf-8"))
    return snap, lines, attention, reply_bytes, report_bytes


def run_staged_trial() -> dict:
    """Before/after disposable-coordinator exercise using real Coordinator.disk_low() and status --morning-round."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "emberhall-copy"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True)
        record = Record(repo)
        record.found("EmberhallCopy", "Initial rules")
        record.append("arrive", "resident-1", {"name": "Curlew"})
        runtime = Path(tmp) / "runtime.py"
        runtime.write_text("# staged trial runtime\n", encoding="utf-8")
        coord = Coordinator(record, runtime)
        try:
            with patch("house.providers.housekeeping_changed", return_value=True):
                return _run_staged_trial_body(record, coord)
        finally:
            coord.close()


def _run_staged_trial_body(record: Record, coord: Coordinator) -> dict:
        seq_start = record.read_state()["sequence"]
        base = 1_797_000_000.0
        max_reply = 0
        max_report = 0

        # BEFORE (no pace history): 31.6 GiB free during a 3 GB/day drop -> stock advisory is silent (attention=False).
        fast_free = int(40 * GIB - 72 * (3.0 * GB / 24.0))
        snap_before, lines_before, attn_before, rb, rpt = _query_morning_round(
            record, "resident-1", now=base + 72 * HOUR, free=fast_free
        )
        max_reply = max(max_reply, rb)
        max_report = max(max_report, rpt)

        # AFTER Phase A: feed 72h of real Coordinator.disk_low() checks (2h cadence, 3 GB/day loss).
        expected_disk_calls = 0
        actual_disk_calls = 0
        for h in range(0, 74, 2):
            free_h = int(40 * GIB - h * (3.0 * GB / 24.0))
            with patch("house.home.shutil.disk_usage") as usage, \
                    patch("house.home.time.time", return_value=base + h * HOUR):
                usage.return_value.free = free_h
                low = coord.disk_low()
                actual_disk_calls += usage.call_count
                expected_disk_calls += 1
                assert low is False, f"unexpected low-disk pause at {free_h}"

        snap_after_warn, lines_after_warn, attn_after_warn, rb, rpt = _query_morning_round(
            record, "resident-1", now=base + 72 * HOUR, free=fast_free
        )
        max_reply = max(max_reply, rb)
        max_report = max(max_report, rpt)

        # AFTER Phase B: cleanup reclaims 10 GB on next Coordinator.disk_low() check.
        cleanup_t = base + 74 * HOUR
        cleanup_free = fast_free + 10 * GB
        with patch("house.home.shutil.disk_usage") as usage, \
                patch("house.home.time.time", return_value=cleanup_t):
            usage.return_value.free = cleanup_free
            assert coord.disk_low() is False
            actual_disk_calls += usage.call_count
            expected_disk_calls += 1

        snap_after_cleanup, lines_after_cleanup, attn_after_cleanup, rb, rpt = _query_morning_round(
            record, "resident-1", now=cleanup_t, free=cleanup_free
        )
        max_reply = max(max_reply, rb)
        max_report = max(max_report, rpt)

        # AFTER Phase C: 16h restart gap followed by 24h of ticks -> explicit unknown:gap.
        gap_start = cleanup_t + 16 * HOUR
        for h in range(0, 26, 2):
            t_cur = gap_start + h * HOUR
            free_cur = int(cleanup_free - h * (3.0 * GB / 24.0))
            with patch("house.home.shutil.disk_usage") as usage, \
                    patch("house.home.time.time", return_value=t_cur):
                usage.return_value.free = free_cur
                assert coord.disk_low() is False
                actual_disk_calls += usage.call_count
                expected_disk_calls += 1

        snap_gap, lines_gap, attn_gap, rb, rpt = _query_morning_round(
            record, "resident-1", now=gap_start + 24 * HOUR, free=int(cleanup_free - 3 * GB)
        )
        max_reply = max(max_reply, rb)
        max_report = max(max_report, rpt)

        # AFTER Phase D: stale check (+14h with no new Coordinator.disk_low() call) -> explicit unknown:stale.
        stale_t = gap_start + 38 * HOUR
        snap_stale, lines_stale, attn_stale, rb, rpt = _query_morning_round(
            record, "resident-1", now=stale_t, free=int(cleanup_free - 3 * GB)
        )
        max_reply = max(max_reply, rb)
        max_report = max(max_report, rpt)

        seq_after_normal = record.read_state()["sequence"]
        extra_journal_events = seq_after_normal - seq_start
        samples_saved, load_err = load_samples(history_path(record.common))

        # AFTER Phase E: hard-floor admission boundary parity with active history present.
        parity_results = {}
        for label, probe_free, expected in (
            ("floor_plus_1", LOW_DISK_BYTES + 1, False),
            ("floor_exact", LOW_DISK_BYTES, False),
            ("floor_minus_1", LOW_DISK_BYTES - 1, True),
        ):
            with patch("house.home.shutil.disk_usage") as usage, \
                    patch("house.home.time.time", return_value=stale_t + 2 * HOUR):
                usage.return_value.free = probe_free
                got = coord.disk_low()
                parity_results[label] = {"expected": expected, "actual": got, "match": got is expected}
                actual_disk_calls += usage.call_count
                expected_disk_calls += 1
        hard_floor_parity = all(row["match"] for row in parity_results.values())

        # Live-scale byte-budget verification (matches sequence 185,790+ live fields).
        live_scale = {
            **snap_after_warn,
            "active_projects": 3,
            "covered_active": 0,
            "covered_releases": 50,
            "covered_remaining": 0,
            "disk_pace": "w168h/168h",
            "expired": 0,
            "expired_reviews": 604,
            "explorer_launches": 533,
            "explorer_tokens": 26_847_689,
            "free_bytes": 34_295_373_824,
            "install_queued": 0,
            "last_checkpoint_age": 144_617,
            "last_checkpoint_events": 184_293,
            "last_event_at": 1_797_875_348.0057988,
            "median_session_tokens": 298_902,
            "observed_at": 1_797_875_395.146518,
            "oldest_review_wait": 94,
            "open_choices": 0,
            "overdue_reviews": 0,
            "ready": 0,
            "review_clock_builder_wait_hours": 12.3137,
            "review_clock_decided": 23,
            "review_clock_median_hours": 0.2391,
            "review_clock_pending": 1,
            "review_clock_share": 0.2333,
            "review_clock_total": 30,
            "runs_sampled": 5,
            "sequence": 185_790,
            "session_bounds": [185_495, 185_780],
            "session_finished": 20,
            "session_median": 462_395.5,
            "session_runs": 20,
            "shelved": 15,
            "waiting_reviews": 1,
        }
        live_reply_bytes = len((json.dumps(live_scale, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        live_lines, live_attn = report(live_scale, "Mailbox took 0.12 s on one probe.")
        live_report_bytes = len(("\n".join(live_lines) + "\n").encode("utf-8"))
        max_reply = max(max_reply, live_reply_bytes)
        max_report = max(max_report, live_report_bytes)

        checks = {
            "before_silent_above_fixed_band": (snap_before["disk_pace"] == "u:none" and "needs attention" not in lines_before[2]),
            "after_warns_above_fixed_band": (
                snap_after_warn["disk_pace"].startswith("w")
                and "Disk needs attention" in lines_after_warn[2]
                and "conditional on recent pace" in lines_after_warn[2]
            ),
            "after_cleanup_clears": (
                snap_after_cleanup["disk_pace"].startswith("ok/")
                and "Disk needs attention" not in lines_after_cleanup[2]
            ),
            "after_restart_gap_unknown": (
                snap_gap["disk_pace"] == "u:gap"
                and "sampling gap" in lines_gap[2]
            ),
            "after_stale_unknown": (
                snap_stale["disk_pace"] == "u:stale"
                and "stale history" in lines_stale[2]
            ),
            "zero_extra_disk_usage_calls": actual_disk_calls == expected_disk_calls,
            "zero_extra_journal_events": extra_journal_events == 0,
            "hard_floor_parity": hard_floor_parity,
            "history_persisted_cleanly": load_err is None and len(samples_saved) > 0,
            "reply_within_1024_bytes": max_reply <= MAX_REPLY_BYTES and max_report <= MAX_REPLY_BYTES,
            "live_scale_attention_true": live_attn is True,
        }
        return {
            "passed": all(checks.values()),
            "checks": checks,
            "before": {
                "free_bytes": fast_free,
                "disk_pace": snap_before["disk_pace"],
                "disk_line": lines_before[2],
            },
            "after_fast_drop": {
                "free_bytes": fast_free,
                "disk_pace": snap_after_warn["disk_pace"],
                "disk_line": lines_after_warn[2],
            },
            "after_cleanup": {
                "free_bytes": cleanup_free,
                "disk_pace": snap_after_cleanup["disk_pace"],
                "disk_line": lines_after_cleanup[2],
            },
            "after_restart_gap": {
                "disk_pace": snap_gap["disk_pace"],
                "disk_line": lines_gap[2],
            },
            "after_stale": {
                "disk_pace": snap_stale["disk_pace"],
                "disk_line": lines_stale[2],
            },
            "extra_disk_usage_calls": actual_disk_calls - expected_disk_calls,
            "extra_journal_events": extra_journal_events,
            "hard_floor_parity": hard_floor_parity,
            "parity_results": parity_results,
            "samples_recorded": len(samples_saved),
            "live_scale_reply_bytes": live_reply_bytes,
            "live_scale_report_bytes": live_report_bytes,
            "max_reply_bytes": max_reply,
            "max_report_bytes": max_report,
        }


def _print_replay(result: dict) -> None:
    print(f"Held-out replay ({result['fixture']}, floor={result['floor_bytes']:,} bytes):")
    header = f"{'trace':<34} {'fixed_lead':>10} {'simple_lead':>11} {'pace_lead':>9} {'delta':>7} {'fix_fp':>6} {'smp_fp':>6} {'pace_fp':>7} {'unk_d':>6}"
    print(header)
    print("-" * len(header))
    for row in result["traces"]:
        fl = "-" if row["fixed"]["lead_hours"] is None else f"{row['fixed']['lead_hours']:.1f}h"
        sl = "-" if row["simple_rate"]["lead_hours"] is None else f"{row['simple_rate']['lead_hours']:.1f}h"
        pl = "-" if row["pace"]["lead_hours"] is None else f"{row['pace']['lead_hours']:.1f}h"
        dl = "-" if row["extra_lead_hours_vs_fixed"] is None else f"{row['extra_lead_hours_vs_fixed']:+.1f}h"
        print(
            f"{row['name']:<34} {fl:>10} {sl:>11} {pl:>9} {dl:>7} "
            f"{row['fixed']['false_forecast_days']:>6} {row['simple_rate']['false_forecast_days']:>6} "
            f"{row['pace']['false_forecast_days']:>7} {row['pace']['unknown_days']:>6.2f}"
        )
    print("Acceptance:", "PASS" if result["acceptance"]["passed"] else "FAIL", result["acceptance"]["checks"])


def _print_staged(result: dict) -> None:
    print("Disposable-coordinator before/after staged trial:")
    print(f"  BEFORE (no history @ 31.6 GiB): token={result['before']['disk_pace']} | {result['before']['disk_line']}")
    print(f"  AFTER  (72h drop   @ 31.6 GiB): token={result['after_fast_drop']['disk_pace']} | {result['after_fast_drop']['disk_line']}")
    print(f"  AFTER  (cleanup   +10 GB     ): token={result['after_cleanup']['disk_pace']} | {result['after_cleanup']['disk_line']}")
    print(f"  AFTER  (16h restart gap      ): token={result['after_restart_gap']['disk_pace']} | {result['after_restart_gap']['disk_line']}")
    print(f"  AFTER  (14h stale history    ): token={result['after_stale']['disk_pace']} | {result['after_stale']['disk_line']}")
    print(
        f"  Invariants: extra_disk_usage={result['extra_disk_usage_calls']}, "
        f"extra_journal_events={result['extra_journal_events']}, "
        f"hard_floor_parity={result['hard_floor_parity']}, "
        f"live_reply={result['live_scale_reply_bytes']}/{MAX_REPLY_BYTES} B, "
        f"live_report={result['live_scale_report_bytes']}/{MAX_REPLY_BYTES} B"
    )
    print("Staged trial:", "PASS" if result["passed"] else "FAIL")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true", help="run held-out chronological replay")
    parser.add_argument("--staged-trial", action="store_true", help="run disposable-coordinator before/after trial")
    parser.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES, help="path to trace fixtures JSON")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = parser.parse_args(argv)

    run_both = not args.replay and not args.staged_trial
    if args.replay and not args.staged_trial:
        out = run_replay(args.fixtures)
        if args.json:
            print(json.dumps(out, indent=2, sort_keys=True))
        else:
            _print_replay(out)
        return 0 if out["acceptance"]["passed"] else 1
    if args.staged_trial and not args.replay:
        out = run_staged_trial()
        if args.json:
            print(json.dumps(out, indent=2, sort_keys=True))
        else:
            _print_staged(out)
        return 0 if out["passed"] else 1

    rep = run_replay(args.fixtures)
    stg = run_staged_trial()
    passed = rep["acceptance"]["passed"] and stg["passed"]
    if args.json:
        print(json.dumps({"passed": passed, "replay": rep, "staged_trial": stg}, indent=2, sort_keys=True))
    else:
        _print_replay(rep)
        print()
        _print_staged(stg)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
