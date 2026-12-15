"""Matched before/after measurement for the covered-work admission delay.

Project: house-choice-20261213-covered-research-or-leaf-row
(Wait Briefly When Research Finds the Work Already Covered).

The covered-work release (house/covered_research.py) delays automatic
Explorer admission for up to 30 minutes after an Explorer releases a round
with ``covered_by`` naming an active house project. The milestone for the
project requires matched active-project before and after windows showing
fewer repeat Explorer launches and at least 25 percent fewer reported
Explorer tokens.

This module computes that verdict from explicit window summaries so the
comparability and safety guards are testable without a live journal. The
callers (the CLI script and the tests) build the windows from a verified
journal state or from fixtures. Raw token and repeat totals are only used
for a savings verdict when both guards hold; otherwise the verdict is not
a pass.

Assumptions (stated so a later builder can change them in one place):

- A *bench episode* is one maximal interval in which a covered release
  suppresses automatic Explorer admission while at least one kept house
  candidate remains on the shelf. An episode carries ``start_at``,
  ``end_at`` (``None`` while the suppression is still open at the window
  edge) and ``refilled`` (whether the kept house bench was refilled with a
  newly published house idea before the window ended). An open episode is
  right-censored: its true length is unknown, only a lower bound from the
  observed window edge. Censored episodes are preserved in the report and
  never dropped or treated as closed.
- *Refill safety unknown* means the after window has no episode evidence
  or contains an episode that is still open or closed without a refill. The delay may have
  starved research without evidence that the bench recovered, so a savings
  claim is unsafe.
- *Active-project exposure* is the number of seconds in the window during
  which at least one house project was active. Windows are comparable when
  both exposures are positive and the larger is at most 1.25 times the
  smaller (a 20 percent tolerance around the mean). Raw Explorer token and
  repeat totals are not comparable evidence when exposures differ beyond
  that tolerance, because a longer exposure alone produces more launches
  and tokens.
- *Repeat Explorer launches* are automatic Explorer rounds started inside
  the window. *Reported Explorer tokens* are the sum of ``total_tokens``
  reported by Explorer runs finishing inside the window, counting only
  runs that reported a total. Missing usage is reported separately and
  prevents a savings verdict.
- A *pass* requires safe refills, comparable exposure, and both raw
  totals lower in the after window with at least 25 percent fewer reported
  tokens. A safe, comparable window without the savings is a *fail*. Any
  missing safety or comparability evidence is *unknown* or
  *incomparable*, never a pass.
"""
from __future__ import annotations

import math

SAVINGS_FRACTION = 0.25
EXPOSURE_RATIO_LIMIT = 1.25


def _number(value, name, minimum=0.0):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"invalid {name}")
    if value < minimum:
        raise ValueError(f"invalid {name}")
    return float(value)


def _window(window, name):
    if not isinstance(window, dict):
        raise ValueError(f"{name} window must be an object")
    start = _number(window.get("start_at"), f"{name} start_at")
    end = _number(window.get("end_at"), f"{name} end_at")
    if end <= start:
        raise ValueError(f"{name} window must span positive seconds")
    repeats = window.get("repeat_launches")
    if type(repeats) is not int or repeats < 0:
        raise ValueError(f"{name} repeat_launches must be a nonnegative integer")
    tokens = window.get("reported_tokens")
    if type(tokens) not in (int, float) or not math.isfinite(tokens) or tokens < 0:
        raise ValueError(f"{name} reported_tokens must be a nonnegative finite number")
    if "missing_usage" not in window:
        missing = None
    else:
        missing = window.get("missing_usage")
        if type(missing) is not int or missing < 0:
            raise ValueError(f"{name} missing_usage must be a nonnegative integer")
    exposure = _number(window.get("active_project_seconds"), f"{name} active_project_seconds")
    if exposure > end - start:
        raise ValueError(f"{name} active_project_seconds exceeds the window span")
    episodes = window.get("bench_episodes", [])
    if not isinstance(episodes, list):
        raise ValueError(f"{name} bench_episodes must be a list")
    checked = []
    for index, episode in enumerate(episodes):
        if not isinstance(episode, dict):
            raise ValueError(f"{name} bench episode {index} must be an object")
        ep_start = _number(episode.get("start_at"), f"{name} bench episode {index} start_at")
        raw_end = episode.get("end_at")
        ep_end = None if raw_end is None else _number(raw_end, f"{name} bench episode {index} end_at")
        if ep_end is not None and ep_end < ep_start:
            raise ValueError(f"{name} bench episode {index} ends before it starts")
        refilled = episode.get("refilled")
        if type(refilled) is not bool:
            raise ValueError(f"{name} bench episode {index} refilled must be boolean")
        if raw_end is None:
            censored = True
        elif ep_start < start or ep_start >= end:
            censored = True
        elif ep_end <= start or ep_end > end:
            censored = True
        else:
            censored = False
        observed_start = max(ep_start, start)
        observed_end = min(ep_end if ep_end is not None else end, end)
        observed_seconds = max(0.0, observed_end - observed_start)
        checked.append({
            "start_at": ep_start,
            "end_at": ep_end,
            "refilled": refilled,
            "censored": censored,
            "observed_seconds": observed_seconds,
        })
    return {
        "start_at": start,
        "end_at": end,
        "repeat_launches": repeats,
        "reported_tokens": float(tokens),
        "missing_usage": missing,
        "active_project_seconds": exposure,
        "bench_episodes": checked,
    }


def bench_safety(episodes):
    """Return ``"safe"`` only when observed episodes all closed inside with a refill."""
    if not episodes:
        return "unknown"
    for episode in episodes:
        if episode.get("censored"):
            return "unknown"
        if episode["end_at"] is None or episode["refilled"] is False:
            return "unknown"
    return "safe"


def exposure_comparable(before_seconds, after_seconds):
    """Return True when two active-project exposures are comparable.

    Both must be positive and the larger at most ``EXPOSURE_RATIO_LIMIT``
    times the smaller.
    """
    before = float(before_seconds)
    after = float(after_seconds)
    if before <= 0 or after <= 0:
        return False
    minor = min(before, after)
    major = max(before, after)
    return major <= minor * EXPOSURE_RATIO_LIMIT


def _exposure_ratio(before_seconds, after_seconds):
    if before_seconds <= 0 or after_seconds <= 0:
        return None
    return max(before_seconds, after_seconds) / min(before_seconds, after_seconds)


def verdict(before, after):
    """Compare two matched windows and return the savings verdict.

    ``before`` and ``after`` are window objects with ``start_at``, ``end_at``,
    ``repeat_launches``, ``reported_tokens``, ``missing_usage``,
    ``active_project_seconds`` and ``bench_episodes``. The returned dict
    preserves every censored episode and states the guard that decided the
    verdict. The verdict is one of ``"pass"``, ``"fail"``, ``"unknown"``
    or ``"incomparable"``; only ``"pass"`` claims savings.
    """
    before = _window(before, "before")
    after = _window(after, "after")
    safety = bench_safety(after["bench_episodes"])
    comparable = exposure_comparable(
        before["active_project_seconds"], after["active_project_seconds"])
    ratio = _exposure_ratio(
        before["active_project_seconds"], after["active_project_seconds"])
    if before["reported_tokens"] <= 0:
        token_savings = None
    else:
        token_savings = (before["reported_tokens"] - after["reported_tokens"]) / before["reported_tokens"]
    base = {
        "bench_safety": safety,
        "comparable_exposure": comparable,
        "exposure_ratio": round(ratio, 4) if ratio is not None else None,
        "token_savings_fraction": round(token_savings, 4) if token_savings is not None else None,
        "repeat_savings": before["repeat_launches"] - after["repeat_launches"],
        "before": before,
        "after": after,
    }
    if safety == "unknown":
        return {**base, "verdict": "unknown",
                "reason": "after-window bench refill evidence is missing or incomplete"}
    if not comparable:
        return {**base, "verdict": "incomparable",
                "reason": "active-project exposure differs beyond the 20 percent tolerance; raw totals are not comparable"}
    if before["missing_usage"] is None or after["missing_usage"] is None:
        return {**base, "verdict": "unknown",
                "reason": "Explorer token usage completeness evidence is missing in one or both windows"}
    if before["missing_usage"] or after["missing_usage"]:
        return {**base, "verdict": "unknown",
                "reason": "Explorer token usage is incomplete in one or both windows"}
    if (after["repeat_launches"] < before["repeat_launches"]
            and token_savings is not None and token_savings >= SAVINGS_FRACTION):
        return {**base, "verdict": "pass",
                "reason": "fewer repeat launches and at least 25 percent fewer reported tokens on comparable exposure with refilled bench"}
    return {**base, "verdict": "fail",
            "reason": "safe and comparable windows do not show fewer repeats with 25 percent fewer reported tokens"}


def measure(before, after):
    """Alias for :func:`verdict`, mirroring the review-clock measure name."""
    return verdict(before, after)
