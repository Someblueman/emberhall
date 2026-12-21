#!/usr/bin/env python3
"""Compare resident-readable house-coordinator-timing-v1 windows under matched load.

Reads saved `house read` JSON pages, JSONL exports, or JSON event arrays without
privileged access. Validates controller authorship, runtime SHA-256 identity,
and trace coverage; stratifies by waiting-review depth and review arrival or
admission rate; and refuses a verdict whenever windows cannot be matched.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from house import coordinator_timing
from house.life import CONTROLLER

PREFIX = coordinator_timing.PREFIX
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
DEFAULT_MIN_WINDOW_SECONDS = 1800.0
DEFAULT_MIN_MATCHED_WINDOWS = 2
DEFAULT_MIN_PHASE_REDUCTION_PCT = 20.0
DEFAULT_DEPTH_BAND = 1
DEFAULT_RATE_BAND = 2.0
DISCOVERY_PHASE = "source_review.discovery"


def _is_int(value: object) -> bool:
    return type(value) is int


def _is_number(value: object) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _valid_sha256(value: object) -> bool:
    return isinstance(value, str) and bool(SHA256_RE.match(value))


def _validate_phase_stats(stats: object) -> dict | None:
    if not isinstance(stats, dict):
        return None
    count = stats.get("count")
    failed = stats.get("failed")
    total = stats.get("total_seconds")
    maximum = stats.get("max_seconds")
    p50 = stats.get("p50_seconds")
    p95 = stats.get("p95_seconds")
    if not (_is_int(count) and count > 0 and _is_int(failed) and failed >= 0):
        return None
    if not all(_is_number(v) and v >= 0 for v in (total, maximum, p50, p95)):
        return None
    return {
        "count": count,
        "failed": failed,
        "total_seconds": float(total),
        "max_seconds": float(maximum),
        "p50_seconds": float(p50),
        "p95_seconds": float(p95),
    }


def load_events(paths: list[str | Path]) -> list[dict]:
    """Load events from `house read` JSON pages, JSON arrays, or JSONL files."""
    loaded: list[dict] = []
    for raw_path in paths:
        text = Path(raw_path).read_text(encoding="utf-8").strip()
        if not text:
            continue
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            for line_no, line in enumerate(text.splitlines(), 1):
                stripped = line.strip()
                if not stripped:
                    continue
                item = json.loads(stripped)
                if not isinstance(item, dict):
                    raise ValueError(f"{raw_path}:{line_no}: expected JSON object")
                loaded.append(item)
            continue
        if isinstance(parsed, list):
            for item in parsed:
                if not isinstance(item, dict):
                    raise ValueError(f"{raw_path}: expected JSON object in array")
                loaded.append(item)
        elif isinstance(parsed, dict):
            if "events" in parsed and isinstance(parsed["events"], list):
                for item in parsed["events"]:
                    if not isinstance(item, dict):
                        raise ValueError(f"{raw_path}: expected event object in events list")
                    loaded.append(item)
            elif "event" in parsed and isinstance(parsed["event"], dict):
                loaded.append(parsed["event"])
            elif "sequence" in parsed and "op" in parsed:
                loaded.append(parsed)
            elif "lines" in parsed and isinstance(parsed["lines"], list):
                raise ValueError(
                    f"{raw_path}: slim read output contains clipped lines without full timing "
                    "payloads; fetch timing sequences with read --full SEQ"
                )
            else:
                raise ValueError(f"{raw_path}: unrecognized event container")
        else:
            raise ValueError(f"{raw_path}: unrecognized JSON root")
    return deduplicate_events(loaded)


def deduplicate_events(events: list[dict]) -> list[dict]:
    """Deduplicate by sequence, rejecting conflicting payloads for the same sequence."""
    by_seq: dict[int, dict] = {}
    for event in events:
        if not isinstance(event, dict) or not _is_int(event.get("sequence")):
            raise ValueError("event missing integer sequence")
        seq = event["sequence"]
        existing = by_seq.get(seq)
        if existing is not None:
            if existing != event:
                raise ValueError(f"conflicting event for sequence {seq}")
            continue
        by_seq[seq] = event
    return [by_seq[seq] for seq in sorted(by_seq)]


def _contiguous_arrival_counts(events: list[dict], windows: list[dict]) -> None:
    """Attach exact journal review-arrival counts when events contiguously cover a window."""
    if not events or not windows:
        return
    sequences = [e["sequence"] for e in events]
    min_seq, max_seq = sequences[0], sequences[-1]
    is_contiguous = (len(sequences) == max_seq - min_seq + 1)
    if not is_contiguous:
        return
    event_times = [e["at"] for e in events if _is_number(e.get("at"))]
    if not event_times:
        return
    span_start, span_end = min(event_times), max(event_times)
    review_helps = [
        e["at"]
        for e in events
        if e.get("op") == "life"
        and e.get("actor") == CONTROLLER
        and isinstance(e.get("data"), dict)
        and e["data"].get("kind") == "help"
        and "review_run" in e["data"]
        and _is_number(e.get("at"))
    ]
    for window in windows:
        ws, we = window["window_start"], window["window_end"]
        if span_start <= ws and we <= span_end:
            arrivals = sum(1 for at in review_helps if ws <= at <= we)
            hours = window["duration_seconds"] / 3600.0
            window["review_arrivals"] = arrivals
            window["review_arrival_rate_per_hour"] = round(arrivals / hours, 6)
            window["arrival_rate_source"] = "journal_help_events"


def extract_windows(
    events: list[dict],
    *,
    min_window_seconds: float = DEFAULT_MIN_WINDOW_SECONDS,
    runtime_sha256: str | None = None,
) -> dict:
    """Extract and validate controller timing windows with explicit coverage accounting."""
    ordered = deduplicate_events(events)
    ignored_non_controller = 0
    filtered_other_runtime = 0
    total_windows = 0
    eligible: list[dict] = []
    excluded: list[dict] = []
    excluded_by_reason: Counter[str] = Counter()
    runtimes_seen: dict[str, dict] = {}

    def note_runtime(sha: str, seq: int, is_eligible: bool) -> None:
        entry = runtimes_seen.setdefault(
            sha,
            {
                "total_windows": 0,
                "eligible_windows": 0,
                "first_sequence": seq,
                "last_sequence": seq,
            },
        )
        entry["total_windows"] += 1
        if is_eligible:
            entry["eligible_windows"] += 1
        entry["first_sequence"] = min(entry["first_sequence"], seq)
        entry["last_sequence"] = max(entry["last_sequence"], seq)

    for event in ordered:
        if event.get("op") != "say":
            continue
        data = event.get("data")
        text = data.get("text") if isinstance(data, dict) else None
        if not isinstance(text, str) or not text.startswith(PREFIX):
            continue
        if event.get("actor") != CONTROLLER:
            ignored_non_controller += 1
            continue
        total_windows += 1
        seq = event["sequence"]
        try:
            payload = json.loads(text[len(PREFIX):])
        except json.JSONDecodeError:
            excluded.append({"sequence": seq, "reasons": ["malformed_payload"]})
            excluded_by_reason["malformed_payload"] += 1
            continue
        if not isinstance(payload, dict):
            excluded.append({"sequence": seq, "reasons": ["malformed_payload"]})
            excluded_by_reason["malformed_payload"] += 1
            continue

        ws = payload.get("window_start")
        we = payload.get("window_end")
        ticks = payload.get("ticks")
        tick_elapsed = _validate_phase_stats(payload.get("tick_elapsed"))
        dropped = payload.get("dropped_spans")
        faulted = payload.get("faulted_traces")
        admissions = payload.get("review_admissions")
        phases = payload.get("phases")
        if not (
            _is_number(ws)
            and _is_number(we)
            and we > ws
            and _is_int(ticks)
            and ticks > 0
            and tick_elapsed is not None
            and _is_int(dropped)
            and dropped >= 0
            and _is_int(faulted)
            and faulted >= 0
            and _is_int(admissions)
            and admissions >= 0
            and isinstance(phases, dict)
        ):
            excluded.append({"sequence": seq, "reasons": ["malformed_payload"]})
            excluded_by_reason["malformed_payload"] += 1
            continue

        sha = payload.get("runtime_sha256")
        if runtime_sha256 is not None and sha != runtime_sha256:
            # Filtered out by explicit runtime selection; still record runtime seen.
            filtered_other_runtime += 1
            if _valid_sha256(sha):
                note_runtime(sha, seq, False)
            continue

        reasons: list[str] = []
        if not _valid_sha256(sha):
            reasons.append("missing_runtime_sha256")
        waiting = payload.get("waiting_reviews")
        if not (
            isinstance(waiting, dict)
            and _is_int(waiting.get("max"))
            and _is_int(waiting.get("last"))
            and waiting["max"] >= 0
            and waiting["last"] >= 0
            and waiting["last"] <= waiting["max"]
        ):
            reasons.append("missing_waiting_reviews")
            waiting_clean = None
        else:
            waiting_clean = {"max": waiting["max"], "last": waiting["last"]}

        sr = _validate_phase_stats(phases.get("source_review"))
        if sr is None:
            reasons.append("missing_source_review")
        elif sr["failed"] > 0:
            reasons.append("source_review_failed")

        if dropped > 0:
            reasons.append("dropped_spans")
        if faulted > 0:
            reasons.append("faulted_traces")

        duration = float(we - ws)
        if duration < min_window_seconds:
            reasons.append("short_window")

        if reasons:
            if _valid_sha256(sha):
                note_runtime(sha, seq, False)
            excluded.append({"sequence": seq, "reasons": reasons})
            for reason in reasons:
                excluded_by_reason[reason] += 1
            continue

        assert sr is not None and waiting_clean is not None and isinstance(sha, str)
        note_runtime(sha, seq, True)
        hours = duration / 3600.0
        discovery = _validate_phase_stats(phases.get(DISCOVERY_PHASE))
        mailbox_service = _validate_phase_stats(phases.get("mailbox.service"))
        light_mailbox = _validate_phase_stats(phases.get("service_mailboxes.light"))
        row = {
            "sequence": seq,
            "at": event.get("at"),
            "window_start": float(ws),
            "window_end": float(we),
            "duration_seconds": round(duration, 6),
            "runtime_sha256": sha,
            "ticks": ticks,
            "tick_elapsed": tick_elapsed,
            "review_admissions": admissions,
            "review_admission_rate_per_hour": round(admissions / hours, 6),
            "review_arrivals": None,
            "review_arrival_rate_per_hour": None,
            "arrival_rate_source": "window_review_admissions",
            "waiting_reviews": waiting_clean,
            "source_review": sr,
            "source_review_discovery": discovery,
            "mailbox_service": mailbox_service,
            "service_mailboxes_light": light_mailbox,
        }
        eligible.append(row)

    _contiguous_arrival_counts(ordered, eligible)

    seq_range = (
        [eligible[0]["sequence"], eligible[-1]["sequence"]] if eligible else None
    )
    coverage = {
        "total_windows": total_windows,
        "eligible_windows": len(eligible),
        "excluded_windows": len(excluded),
        "filtered_other_runtime": filtered_other_runtime,
        "excluded_by_reason": dict(excluded_by_reason),
        "excluded_sequences": [item["sequence"] for item in excluded],
        "ignored_non_controller": ignored_non_controller,
        "runtimes_seen": dict(sorted(runtimes_seen.items())),
        "eligible_sequence_range": seq_range,
        "total_ticks": sum(w["ticks"] for w in eligible),
        "total_duration_seconds": round(sum(w["duration_seconds"] for w in eligible), 6),
        "min_window_seconds": min_window_seconds,
    }
    return {"eligible": eligible, "excluded": excluded, "coverage": coverage}


def _depth_bucket(waiting: dict, depth_band: int) -> str:
    if depth_band <= 1:
        return f"max={waiting['max']},last={waiting['last']}"

    def quantize(value: int) -> str:
        if value == 0:
            return "0"
        low = ((value - 1) // depth_band) * depth_band + 1
        high = low + depth_band - 1
        return f"{low}-{high}"

    return f"max={quantize(waiting['max'])},last={quantize(waiting['last'])}"


def _rate_bucket(rate_per_hour: float, band: float) -> str:
    if rate_per_hour <= 0.0:
        return "0/h"
    step = int(math.ceil(rate_per_hour / band))
    low = (step - 1) * band
    high = step * band
    return f"({low:g},{high:g}]/h"


def _stratum_for(
    window: dict,
    *,
    depth_band: int,
    admission_rate_band: float,
    arrival_rate_band: float,
    use_journal_arrivals: bool,
) -> tuple[str, dict]:
    depth = _depth_bucket(window["waiting_reviews"], depth_band)
    adm = _rate_bucket(window["review_admission_rate_per_hour"], admission_rate_band)
    spec = {"waiting_depth": depth, "admission_rate": adm}
    key = f"depth:{depth}|adm:{adm}"
    if use_journal_arrivals:
        arr = _rate_bucket(window["review_arrival_rate_per_hour"], arrival_rate_band)
        spec["arrival_rate"] = arr
        key += f"|arr:{arr}"
    return key, spec


def _summarize_group(windows: list[dict]) -> dict:
    sr_total = sum(w["source_review"]["total_seconds"] for w in windows)
    sr_count = sum(w["source_review"]["count"] for w in windows)
    tick_total = sum(w["tick_elapsed"]["total_seconds"] for w in windows)
    tick_count = sum(w["tick_elapsed"]["count"] for w in windows)
    per_window_sr_mean = [
        w["source_review"]["total_seconds"] / w["source_review"]["count"] for w in windows
    ]
    summary = {
        "windows": len(windows),
        "sequences": [w["sequence"] for w in windows],
        "ticks": sum(w["ticks"] for w in windows),
        "duration_seconds": round(sum(w["duration_seconds"] for w in windows), 6),
        "review_admissions": sum(w["review_admissions"] for w in windows),
        "source_review_total_seconds": round(sr_total, 6),
        "source_review_mean_seconds_per_tick": round(sr_total / sr_count, 6),
        "source_review_window_mean_median_seconds": round(median(per_window_sr_mean), 6),
        "source_review_p50_median_seconds": round(
            median(w["source_review"]["p50_seconds"] for w in windows), 6
        ),
        "source_review_p95_median_seconds": round(
            median(w["source_review"]["p95_seconds"] for w in windows), 6
        ),
        "source_review_max_seconds": round(
            max(w["source_review"]["max_seconds"] for w in windows), 6
        ),
        "tick_elapsed_total_seconds": round(tick_total, 6),
        "tick_elapsed_mean_seconds_per_tick": round(tick_total / tick_count, 6),
        "source_review_share_of_tick_time": (
            round(sr_total / tick_total, 6) if tick_total > 0 else None
        ),
    }
    if all(w["review_arrivals"] is not None for w in windows):
        summary["review_arrivals"] = sum(w["review_arrivals"] for w in windows)
    disc_windows = [w for w in windows if w["source_review_discovery"] is not None]
    if disc_windows:
        d_total = sum(w["source_review_discovery"]["total_seconds"] for w in disc_windows)
        d_count = sum(w["source_review_discovery"]["count"] for w in disc_windows)
        summary["discovery"] = {
            "windows": len(disc_windows),
            "total_seconds": round(d_total, 6),
            "mean_seconds_per_tick": round(d_total / d_count, 6),
            "p50_median_seconds": round(
                median(w["source_review_discovery"]["p50_seconds"] for w in disc_windows), 6
            ),
            "p95_median_seconds": round(
                median(w["source_review_discovery"]["p95_seconds"] for w in disc_windows), 6
            ),
        }
    mb_windows = [w for w in windows if w["mailbox_service"] is not None]
    if mb_windows:
        summary["mailbox_service_p95_median_seconds"] = round(
            median(w["mailbox_service"]["p95_seconds"] for w in mb_windows), 6
        )
    return summary


def summarize_baseline(
    events: list[dict],
    *,
    runtime_sha256: str | None = None,
    min_window_seconds: float = DEFAULT_MIN_WINDOW_SECONDS,
    depth_band: int = DEFAULT_DEPTH_BAND,
    admission_rate_band: float = DEFAULT_RATE_BAND,
    arrival_rate_band: float = DEFAULT_RATE_BAND,
) -> dict:
    """Summarize verified resident-readable timing windows grouped by runtime and stratum."""
    extracted = extract_windows(
        events,
        min_window_seconds=min_window_seconds,
        runtime_sha256=runtime_sha256,
    )
    eligible = extracted["eligible"]
    use_arrivals = bool(eligible) and all(w["review_arrivals"] is not None for w in eligible)
    by_runtime: dict[str, list[dict]] = defaultdict(list)
    for window in eligible:
        by_runtime[window["runtime_sha256"]].append(window)

    runtimes_report = {}
    for sha, rows in sorted(by_runtime.items()):
        strata_map: dict[str, list[dict]] = defaultdict(list)
        specs: dict[str, dict] = {}
        for row in rows:
            key, spec = _stratum_for(
                row,
                depth_band=depth_band,
                admission_rate_band=admission_rate_band,
                arrival_rate_band=arrival_rate_band,
                use_journal_arrivals=use_arrivals,
            )
            strata_map[key].append(row)
            specs[key] = spec
        runtimes_report[sha] = {
            "overall": _summarize_group(rows),
            "strata": [
                {"key": key, "stratum": specs[key], "summary": _summarize_group(strata_map[key])}
                for key in sorted(strata_map)
            ],
        }
    return {
        "arrival_rate_mode": (
            "journal_help_events" if use_arrivals else "window_review_admissions"
        ),
        "coverage": extracted["coverage"],
        "runtimes": runtimes_report,
    }


def _reduction_pct(before_val: float, after_val: float) -> float | None:
    if before_val <= 0:
        return None
    return round((1.0 - (after_val / before_val)) * 100.0, 6)


def compare_events(
    before_events: list[dict],
    after_events: list[dict],
    *,
    before_runtime: str | None = None,
    after_runtime: str | None = None,
    min_window_seconds: float = DEFAULT_MIN_WINDOW_SECONDS,
    min_matched_windows: int = DEFAULT_MIN_MATCHED_WINDOWS,
    min_windows_per_stratum: int = 1,
    min_phase_reduction_pct: float = DEFAULT_MIN_PHASE_REDUCTION_PCT,
    depth_band: int = DEFAULT_DEPTH_BAND,
    admission_rate_band: float = DEFAULT_RATE_BAND,
    arrival_rate_band: float = DEFAULT_RATE_BAND,
) -> dict:
    """Compare before and after coordinator timing windows under matched load."""
    before_ext = extract_windows(
        before_events,
        min_window_seconds=min_window_seconds,
        runtime_sha256=before_runtime,
    )
    after_ext = extract_windows(
        after_events,
        min_window_seconds=min_window_seconds,
        runtime_sha256=after_runtime,
    )
    before_rows = before_ext["eligible"]
    after_rows = after_ext["eligible"]

    before_shas = sorted({w["runtime_sha256"] for w in before_rows})
    after_shas = sorted({w["runtime_sha256"] for w in after_rows})

    unmatched_reasons: list[str] = []
    if not before_rows:
        unmatched_reasons.append("missing_before_windows")
    if not after_rows:
        unmatched_reasons.append("missing_after_windows")
    if len(before_shas) > 1:
        unmatched_reasons.append("mixed_before_runtime")
    if len(after_shas) > 1:
        unmatched_reasons.append("mixed_after_runtime")
    if len(before_shas) == 1 and len(after_shas) == 1 and before_shas[0] == after_shas[0]:
        unmatched_reasons.append("same_runtime_sha256")
    overlapping_sequences = sorted(
        {w["sequence"] for w in before_rows} & {w["sequence"] for w in after_rows}
    )
    if overlapping_sequences:
        unmatched_reasons.append("overlapping_sequences")

    use_journal_arrivals = (
        bool(before_rows)
        and bool(after_rows)
        and all(w["review_arrivals"] is not None for w in before_rows)
        and all(w["review_arrivals"] is not None for w in after_rows)
    )
    arrival_mode = (
        "journal_help_events" if use_journal_arrivals else "window_review_admissions"
    )

    before_strata: dict[str, list[dict]] = defaultdict(list)
    after_strata: dict[str, list[dict]] = defaultdict(list)
    specs: dict[str, dict] = {}
    for row in before_rows:
        key, spec = _stratum_for(
            row,
            depth_band=depth_band,
            admission_rate_band=admission_rate_band,
            arrival_rate_band=arrival_rate_band,
            use_journal_arrivals=use_journal_arrivals,
        )
        before_strata[key].append(row)
        specs[key] = spec
    for row in after_rows:
        key, spec = _stratum_for(
            row,
            depth_band=depth_band,
            admission_rate_band=admission_rate_band,
            arrival_rate_band=arrival_rate_band,
            use_journal_arrivals=use_journal_arrivals,
        )
        after_strata[key].append(row)
        specs[key] = spec

    matched_strata: list[dict] = []
    unmatched_before: list[dict] = []
    unmatched_after: list[dict] = []
    all_keys = sorted(set(before_strata) | set(after_strata))
    for key in all_keys:
        b_list = before_strata.get(key, [])
        a_list = after_strata.get(key, [])
        if len(b_list) >= min_windows_per_stratum and len(a_list) >= min_windows_per_stratum:
            b_sum = _summarize_group(b_list)
            a_sum = _summarize_group(a_list)
            sr_red = _reduction_pct(
                b_sum["source_review_mean_seconds_per_tick"],
                a_sum["source_review_mean_seconds_per_tick"],
            )
            p50_red = _reduction_pct(
                b_sum["source_review_p50_median_seconds"],
                a_sum["source_review_p50_median_seconds"],
            )
            p95_red = _reduction_pct(
                b_sum["source_review_p95_median_seconds"],
                a_sum["source_review_p95_median_seconds"],
            )
            share_delta = None
            if (
                b_sum["source_review_share_of_tick_time"] is not None
                and a_sum["source_review_share_of_tick_time"] is not None
            ):
                share_delta = round(
                    (
                        a_sum["source_review_share_of_tick_time"]
                        - b_sum["source_review_share_of_tick_time"]
                    )
                    * 100.0,
                    6,
                )
            disc_red = None
            if "discovery" in b_sum and "discovery" in a_sum:
                disc_red = _reduction_pct(
                    b_sum["discovery"]["mean_seconds_per_tick"],
                    a_sum["discovery"]["mean_seconds_per_tick"],
                )
            matched_strata.append(
                {
                    "key": key,
                    "stratum": specs[key],
                    "before": b_sum,
                    "after": a_sum,
                    "source_review_reduction_pct": sr_red,
                    "source_review_p50_reduction_pct": p50_red,
                    "source_review_p95_reduction_pct": p95_red,
                    "source_review_share_delta_pp": share_delta,
                    "discovery_reduction_pct": disc_red,
                }
            )
        else:
            if b_list:
                unmatched_before.append(
                    {
                        "key": key,
                        "stratum": specs[key],
                        "windows": len(b_list),
                        "sequences": [w["sequence"] for w in b_list],
                    }
                )
            if a_list:
                unmatched_after.append(
                    {
                        "key": key,
                        "stratum": specs[key],
                        "windows": len(a_list),
                        "sequences": [w["sequence"] for w in a_list],
                    }
                )

    matched_before_count = sum(item["before"]["windows"] for item in matched_strata)
    matched_after_count = sum(item["after"]["windows"] for item in matched_strata)
    if before_rows and after_rows and not matched_strata:
        unmatched_reasons.append("no_overlapping_strata")
    elif matched_strata and (
        matched_before_count < min_matched_windows
        or matched_after_count < min_matched_windows
    ):
        unmatched_reasons.append("insufficient_matched_windows")

    # Undefined reductions (zero baseline time) must not be dropped from the
    # all-strata gate: a stratum moving from no source_review time to positive
    # time is a regression, even when another stratum improves. Zero-to-zero
    # strata (no time on either side) stay neutral, and a comparison with no
    # defined reduction at all still fails for lack of improvement evidence.
    undefined_strata = [
        {
            "key": item["key"],
            "before_mean_seconds_per_tick": item["before"][
                "source_review_mean_seconds_per_tick"
            ],
            "after_mean_seconds_per_tick": item["after"][
                "source_review_mean_seconds_per_tick"
            ],
        }
        for item in matched_strata
        if item["source_review_reduction_pct"] is None
    ]
    undefined_regressions = [
        entry
        for entry in undefined_strata
        if entry["after_mean_seconds_per_tick"] > 0
    ]

    reductions = [
        item["source_review_reduction_pct"]
        for item in matched_strata
        if item["source_review_reduction_pct"] is not None
    ]
    worst_reduction = min(reductions) if reductions else None

    if unmatched_reasons:
        status = "unmatched"
    elif undefined_regressions:
        status = "fail"
    elif worst_reduction is not None and worst_reduction >= min_phase_reduction_pct:
        status = "pass"
    else:
        status = "fail"

    return {
        "status": status,
        "unmatched_reasons": unmatched_reasons,
        "arrival_rate_mode": arrival_mode,
        "criteria": {
            "min_window_seconds": min_window_seconds,
            "min_matched_windows": min_matched_windows,
            "min_windows_per_stratum": min_windows_per_stratum,
            "min_phase_reduction_pct": min_phase_reduction_pct,
            "depth_band": depth_band,
            "admission_rate_band": admission_rate_band,
            "arrival_rate_band": arrival_rate_band,
        },
        "before": {
            "runtime_sha256": before_shas[0] if len(before_shas) == 1 else None,
            "runtimes": before_shas,
            "matched_windows": matched_before_count,
            "coverage": before_ext["coverage"],
        },
        "after": {
            "runtime_sha256": after_shas[0] if len(after_shas) == 1 else None,
            "runtimes": after_shas,
            "matched_windows": matched_after_count,
            "coverage": after_ext["coverage"],
        },
        "matched_strata": matched_strata,
        "unmatched_before_strata": unmatched_before,
        "unmatched_after_strata": unmatched_after,
        "undefined_reduction_strata": undefined_strata,
        "worst_stratum_reduction_pct": worst_reduction,
    }


def _format_baseline(report: dict) -> str:
    cov = report["coverage"]
    lines = [
        f"Coordinator timing baseline ({report['arrival_rate_mode']})",
        f"Coverage: {cov['eligible_windows']}/{cov['total_windows']} eligible windows "
        f"(excluded={cov['excluded_windows']}, non_controller={cov['ignored_non_controller']}), "
        f"ticks={cov['total_ticks']}, duration={cov['total_duration_seconds']:.1f}s",
    ]
    if cov["excluded_by_reason"]:
        lines.append(f"Excluded reasons: {cov['excluded_by_reason']}")
    for sha, info in report["runtimes"].items():
        ov = info["overall"]
        lines.append(
            f"Runtime {sha[:12]}: {ov['windows']} windows (seq {ov['sequences'][0]}..{ov['sequences'][-1]}), "
            f"source_review mean={ov['source_review_mean_seconds_per_tick']:.4f}s/tick, "
            f"p50={ov['source_review_p50_median_seconds']:.4f}s, "
            f"p95={ov['source_review_p95_median_seconds']:.4f}s, "
            f"share={(ov['source_review_share_of_tick_time'] or 0) * 100:.1f}%"
        )
        for item in info["strata"]:
            s = item["summary"]
            lines.append(
                f"  stratum {item['key']}: n={s['windows']}, "
                f"sr_mean={s['source_review_mean_seconds_per_tick']:.4f}s/tick, "
                f"p50={s['source_review_p50_median_seconds']:.4f}s, "
                f"p95={s['source_review_p95_median_seconds']:.4f}s, "
                f"share={(s['source_review_share_of_tick_time'] or 0) * 100:.1f}%"
            )
    return "\n".join(lines)


def _format_compare(report: dict) -> str:
    lines = [
        f"Coordinator timing comparison: {report['status'].upper()} ({report['arrival_rate_mode']})",
        f"Before runtime: {report['before']['runtime_sha256'] or report['before']['runtimes']} "
        f"(matched={report['before']['matched_windows']}, "
        f"eligible={report['before']['coverage']['eligible_windows']}/"
        f"{report['before']['coverage']['total_windows']})",
        f"After runtime:  {report['after']['runtime_sha256'] or report['after']['runtimes']} "
        f"(matched={report['after']['matched_windows']}, "
        f"eligible={report['after']['coverage']['eligible_windows']}/"
        f"{report['after']['coverage']['total_windows']})",
    ]
    if report["unmatched_reasons"]:
        lines.append(f"Unmatched reasons: {', '.join(report['unmatched_reasons'])}")
    if report["worst_stratum_reduction_pct"] is not None:
        lines.append(
            f"Worst matched stratum source_review reduction: "
            f"{report['worst_stratum_reduction_pct']:.2f}% "
            f"(required >= {report['criteria']['min_phase_reduction_pct']:.1f}%)"
        )
    for item in report["matched_strata"]:
        b, a = item["before"], item["after"]
        reduction = item["source_review_reduction_pct"]
        reduction_text = (
            f"({reduction:+.2f}%)" if reduction is not None else "(undefined)"
        )
        lines.append(
            f"  matched {item['key']}: n={b['windows']} vs {a['windows']}, "
            f"sr_mean {b['source_review_mean_seconds_per_tick']:.4f}s -> "
            f"{a['source_review_mean_seconds_per_tick']:.4f}s "
            f"{reduction_text}, "
            f"p50 {b['source_review_p50_median_seconds']:.4f}s -> "
            f"{a['source_review_p50_median_seconds']:.4f}s"
        )
    if report.get("undefined_reduction_strata"):
        lines.append(
            "  undefined reduction strata: "
            + ", ".join(
                f"{s['key']} "
                f"({s['before_mean_seconds_per_tick']:.4f}s -> "
                f"{s['after_mean_seconds_per_tick']:.4f}s)"
                for s in report["undefined_reduction_strata"]
            )
        )
    if report["unmatched_before_strata"]:
        lines.append(
            "  unmatched before strata: "
            + ", ".join(f"{s['key']} (n={s['windows']})" for s in report["unmatched_before_strata"])
        )
    if report["unmatched_after_strata"]:
        lines.append(
            "  unmatched after strata: "
            + ", ".join(f"{s['key']} (n={s['windows']})" for s in report["unmatched_after_strata"])
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    base = sub.add_parser("baseline", help="summarize resident-readable timing windows")
    base.add_argument("inputs", nargs="+", help="house read JSON pages, JSON arrays, or JSONL files")
    base.add_argument("--runtime", default=None, help="filter to one runtime SHA-256")
    base.add_argument("--min-window-seconds", type=float, default=DEFAULT_MIN_WINDOW_SECONDS)
    base.add_argument("--depth-band", type=int, default=DEFAULT_DEPTH_BAND)
    base.add_argument("--admission-rate-band", type=float, default=DEFAULT_RATE_BAND)
    base.add_argument("--arrival-rate-band", type=float, default=DEFAULT_RATE_BAND)
    base.add_argument("--json", action="store_true", dest="as_json")

    cmp_p = sub.add_parser("compare", help="compare before and after timing windows under matched load")
    cmp_p.add_argument("inputs", nargs="*", help="single event stream when splitting by runtime or sequence")
    cmp_p.add_argument("--before", nargs="+", default=None, help="before event files")
    cmp_p.add_argument("--after", nargs="+", default=None, help="after event files")
    cmp_p.add_argument("--before-runtime", default=None)
    cmp_p.add_argument("--after-runtime", default=None)
    cmp_p.add_argument("--split-sequence", type=int, default=None,
                       help="split single input stream into <= seq (before) and > seq (after)")
    cmp_p.add_argument("--min-window-seconds", type=float, default=DEFAULT_MIN_WINDOW_SECONDS)
    cmp_p.add_argument("--min-matched-windows", type=int, default=DEFAULT_MIN_MATCHED_WINDOWS)
    cmp_p.add_argument("--min-windows-per-stratum", type=int, default=1)
    cmp_p.add_argument("--min-phase-reduction-pct", type=float, default=DEFAULT_MIN_PHASE_REDUCTION_PCT)
    cmp_p.add_argument("--depth-band", type=int, default=DEFAULT_DEPTH_BAND)
    cmp_p.add_argument("--admission-rate-band", type=float, default=DEFAULT_RATE_BAND)
    cmp_p.add_argument("--arrival-rate-band", type=float, default=DEFAULT_RATE_BAND)
    cmp_p.add_argument("--json", action="store_true", dest="as_json")

    args = parser.parse_args(argv)
    if args.command == "baseline":
        events = load_events(args.inputs)
        report = summarize_baseline(
            events,
            runtime_sha256=args.runtime,
            min_window_seconds=args.min_window_seconds,
            depth_band=args.depth_band,
            admission_rate_band=args.admission_rate_band,
            arrival_rate_band=args.arrival_rate_band,
        )
        print(json.dumps(report, indent=2, sort_keys=True) if args.as_json else _format_baseline(report))
        return 0

    if args.before is not None or args.after is not None:
        if not args.before or not args.after:
            parser.error("--before and --after must both be provided")
        before_events = load_events(args.before)
        after_events = load_events(args.after)
    else:
        if not args.inputs:
            parser.error("provide either --before/--after or positional inputs")
        all_events = load_events(args.inputs)
        if args.split_sequence is not None:
            before_events = [e for e in all_events if e["sequence"] <= args.split_sequence]
            after_events = [e for e in all_events if e["sequence"] > args.split_sequence]
        elif args.before_runtime and args.after_runtime:
            before_events = all_events
            after_events = all_events
        else:
            parser.error("single-stream compare requires --split-sequence or both --before-runtime and --after-runtime")

    report = compare_events(
        before_events,
        after_events,
        before_runtime=args.before_runtime,
        after_runtime=args.after_runtime,
        min_window_seconds=args.min_window_seconds,
        min_matched_windows=args.min_matched_windows,
        min_windows_per_stratum=args.min_windows_per_stratum,
        min_phase_reduction_pct=args.min_phase_reduction_pct,
        depth_band=args.depth_band,
        admission_rate_band=args.admission_rate_band,
        arrival_rate_band=args.arrival_rate_band,
    )
    print(json.dumps(report, indent=2, sort_keys=True) if args.as_json else _format_compare(report))
    if report["status"] == "pass":
        return 0
    if report["status"] == "fail":
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
