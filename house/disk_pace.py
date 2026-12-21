"""Bounded local disk-headroom history and conditional recent-pace early warning."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re

HISTORY_FILENAME = "disk-pace.json"
HISTORY_VERSION = 1

# Frozen storage and estimator parameters (must not be tuned per trace).
MAX_SAMPLES = 720
MAX_HISTORY_BYTES = 256_000
MAX_RETENTION_SECONDS = 14 * 86_400
MIN_RECORD_INTERVAL_SECONDS = 1800
MIN_SIGNIFICANT_INTERVAL_SECONDS = 60
SIGNIFICANT_CHANGE_BYTES = 256 * 2**20

MIN_SPAN_SECONDS = 48 * 3600
MAX_WINDOW_SECONDS = 7 * 86_400
CONFIRM_WINDOW_SECONDS = 48 * 3600
HALF_WINDOW_SECONDS = 24 * 3600
MAX_GAP_SECONDS = 12 * 3600
MAX_STALE_SECONDS = 12 * 3600
MAX_FUTURE_SKEW_SECONDS = 60
WARNING_HORIZON_HOURS = 168
MIN_SUSTAINED_RATE_BYTES_PER_DAY = 250_000_000
MIN_HALF_DROP_BYTES = 250_000_000
MIN_SAMPLES = 4

_WARN_TOKEN = re.compile(r"^w([0-9]{1,4})h/([0-9]{1,4})h$")
_OK_TOKEN = re.compile(r"^ok/([0-9]{1,4})h$")
_UNKNOWN_TOKEN = re.compile(r"^u:(none|short|gap|stale|reset)$")


def history_path(volume: Path) -> Path:
    """Return the coordinator-private path for bounded disk-pace history."""
    return volume / "house-home" / HISTORY_FILENAME


def _valid_timestamp(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    val = float(value)
    return val if math.isfinite(val) and val >= 0.0 else None


def _valid_bytes(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def load_samples(path: Path) -> tuple[list[tuple[float, int]], str | None]:
    """Load validated chronological (timestamp, free_bytes) samples.

    Returns (samples, error_reason) where error_reason is None on success,
    'none' when no history exists yet, or 'reset' when unreadable/corrupt/non-monotonic.
    """
    try:
        st = path.stat()
    except FileNotFoundError:
        return [], "none"
    except OSError:
        return [], "reset"
    if not path.is_file() or st.st_size > MAX_HISTORY_BYTES:
        return [], "reset"
    try:
        raw = path.read_bytes()
    except OSError:
        return [], "reset"
    if len(raw) > MAX_HISTORY_BYTES:
        return [], "reset"
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return [], "reset"
    if not isinstance(doc, dict) or doc.get("version") != HISTORY_VERSION:
        return [], "reset"
    rows = doc.get("samples")
    if not isinstance(rows, list):
        return [], "reset"
    if not rows:
        return [], "none"
    samples: list[tuple[float, int]] = []
    prev_t = -1.0
    for row in rows:
        if not isinstance(row, list) or len(row) != 2:
            return [], "reset"
        t = _valid_timestamp(row[0])
        free = _valid_bytes(row[1])
        if t is None or free is None or t < prev_t:
            return [], "reset"
        samples.append((t, free))
        prev_t = t
    return samples, None


def _write_atomic_private(path: Path, payload: dict) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.chmod(tmp, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, separators=(",", ":"), sort_keys=True, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def record_sample(path: Path, *, at: float, free_bytes: int) -> bool:
    """Append a bounded free-space reading atomically; returns True if persisted."""
    ts = _valid_timestamp(at)
    free = _valid_bytes(free_bytes)
    if ts is None or free is None:
        return False

    samples, err = load_samples(path)
    reset_at: float | None = None
    if err is not None:
        samples = []

    if samples:
        last_t, last_free = samples[-1]
        if ts < last_t:
            # Backward clock jump: start a fresh monotonic series rather than mixing epochs.
            samples = []
            reset_at = ts
        else:
            dt = ts - last_t
            if dt < MIN_RECORD_INTERVAL_SECONDS:
                if dt < MIN_SIGNIFICANT_INTERVAL_SECONDS or abs(free - last_free) < SIGNIFICANT_CHANGE_BYTES:
                    return False

    samples.append((ts, free))
    cutoff = ts - MAX_RETENTION_SECONDS
    samples = [(t, b) for t, b in samples if t >= cutoff]
    if len(samples) > MAX_SAMPLES:
        samples = samples[-MAX_SAMPLES:]

    payload: dict = {
        "version": HISTORY_VERSION,
        "samples": [[round(t, 3), b] for t, b in samples],
    }
    if reset_at is not None:
        payload["reset_at"] = round(reset_at, 3)
    _write_atomic_private(path, payload)
    return True


def _interpolate_free(points: list[tuple[float, int]], target_t: float) -> float:
    if target_t <= points[0][0]:
        return float(points[0][1])
    if target_t >= points[-1][0]:
        return float(points[-1][1])
    for idx in range(1, len(points)):
        t0, f0 = points[idx - 1]
        t1, f1 = points[idx]
        if t0 <= target_t <= t1:
            if t1 <= t0:
                return float(f1)
            frac = (target_t - t0) / (t1 - t0)
            return f0 + frac * (f1 - f0)
    return float(points[-1][1])


def _ols_fall_rate_per_day(points: list[tuple[float, float]]) -> float:
    """Ordinary least-squares loss rate in bytes/day (positive = losing free space)."""
    n = len(points)
    if n < 2:
        return 0.0
    t0 = points[0][0]
    xs = [t - t0 for t, _ in points]
    ys = [float(f) for _, f in points]
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    denom = sum((x - mean_x) ** 2 for x in xs)
    if denom <= 0.0:
        return 0.0
    numer = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    slope_per_sec = numer / denom
    return -slope_per_sec * 86_400.0


def _unknown(reason: str) -> dict:
    return {
        "status": "unknown",
        "reason": reason,
        "hours_to_floor": None,
        "span_hours": None,
        "rate_bytes_per_day": None,
        "token": f"u:{reason}",
    }


def evaluate_pace(
    samples: list[tuple[float, int]],
    *,
    observed_at: float,
    free_bytes: int | None,
    floor_bytes: int | None,
    error_reason: str | None = None,
) -> dict:
    """Evaluate conditional recent-pace disk warning from chronological samples."""
    if error_reason is not None:
        return _unknown(error_reason)
    obs = _valid_timestamp(observed_at)
    free = _valid_bytes(free_bytes)
    floor = _valid_bytes(floor_bytes)
    if obs is None or free is None or floor is None:
        return _unknown("reset")
    if not samples:
        return _unknown("none")

    prev_t = -1.0
    for t, b in samples:
        if _valid_timestamp(t) is None or _valid_bytes(b) is None or t < prev_t:
            return _unknown("reset")
        prev_t = t

    latest_t = samples[-1][0]
    if latest_t > obs + MAX_FUTURE_SKEW_SECONDS:
        return _unknown("reset")
    if obs - latest_t > MAX_STALE_SECONDS:
        return _unknown("stale")

    # Build the contiguous gap-free tail ending at latest_t within MAX_WINDOW_SECONDS.
    window_start = obs - MAX_WINDOW_SECONDS
    tail: list[tuple[float, int]] = [samples[-1]]
    stopped_by_gap = False
    for idx in range(len(samples) - 2, -1, -1):
        t_cur, b_cur = samples[idx]
        t_next = tail[-1][0]
        if t_next - t_cur > MAX_GAP_SECONDS:
            stopped_by_gap = True
            break
        tail.append((t_cur, b_cur))
        if t_cur <= window_start:
            break
    tail.reverse()

    # Anchor live observation if newer than last recorded sample (already verified <= MAX_STALE_SECONDS).
    if obs > tail[-1][0]:
        tail.append((obs, free))

    span_seconds = tail[-1][0] - tail[0][0]
    if span_seconds < MIN_SPAN_SECONDS:
        return _unknown("gap" if stopped_by_gap else "short")
    if len(tail) < MIN_SAMPLES:
        return _unknown("short")

    t_end = tail[-1][0]
    t_mid = t_end - HALF_WINDOW_SECONDS
    t_confirm = t_end - CONFIRM_WINDOW_SECONDS
    free_confirm = _interpolate_free(tail, t_confirm)
    free_mid = _interpolate_free(tail, t_mid)
    free_end = float(tail[-1][1])

    drop_prev_24h = free_confirm - free_mid
    drop_last_24h = free_mid - free_end

    confirm_points: list[tuple[float, float]] = [(t_confirm, free_confirm)]
    confirm_points.extend((t, float(b)) for t, b in tail if t > t_confirm)
    rate_48h = _ols_fall_rate_per_day(confirm_points)
    span_hours = max(1, int(round(min(span_seconds, MAX_WINDOW_SECONDS) / 3600.0)))

    # Conservative sustained loss rate: requires both 24h sub-windows AND 48h OLS to show sustained drop.
    effective_rate = min(rate_48h, drop_prev_24h, drop_last_24h)
    if (
        drop_prev_24h >= MIN_HALF_DROP_BYTES
        and drop_last_24h >= MIN_HALF_DROP_BYTES
        and effective_rate >= MIN_SUSTAINED_RATE_BYTES_PER_DAY
    ):
        headroom = max(0, free - floor)
        eta_hours = (headroom / effective_rate) * 24.0
        if eta_hours <= WARNING_HORIZON_HOURS:
            rounded = max(0, min(WARNING_HORIZON_HOURS, int(round(eta_hours))))
            return {
                "status": "warn",
                "reason": None,
                "hours_to_floor": rounded,
                "span_hours": span_hours,
                "rate_bytes_per_day": round(effective_rate, 1),
                "token": f"w{rounded}h/{span_hours}h",
            }

    return {
        "status": "ok",
        "reason": None,
        "hours_to_floor": None,
        "span_hours": span_hours,
        "rate_bytes_per_day": round(max(0.0, effective_rate), 1),
        "token": f"ok/{span_hours}h",
    }


def pace_snapshot(
    volume: Path,
    *,
    observed_at: float,
    free_bytes: int | None,
    floor_bytes: int | None,
) -> dict:
    """Read local disk-pace history under volume and return its evaluation."""
    samples, err = load_samples(history_path(volume))
    return evaluate_pace(
        samples,
        observed_at=observed_at,
        free_bytes=free_bytes,
        floor_bytes=floor_bytes,
        error_reason=err,
    )


def parse_pace_token(token: object) -> dict | None:
    """Parse a compact Morning Round disk_pace token into structured fields."""
    if not isinstance(token, str):
        return None
    match = _WARN_TOKEN.fullmatch(token)
    if match:
        return {
            "status": "warn",
            "hours_to_floor": int(match.group(1)),
            "span_hours": int(match.group(2)),
            "reason": None,
        }
    match = _OK_TOKEN.fullmatch(token)
    if match:
        return {
            "status": "ok",
            "hours_to_floor": None,
            "span_hours": int(match.group(1)),
            "reason": None,
        }
    match = _UNKNOWN_TOKEN.fullmatch(token)
    if match:
        return {
            "status": "unknown",
            "hours_to_floor": None,
            "span_hours": None,
            "reason": match.group(1),
        }
    return None
