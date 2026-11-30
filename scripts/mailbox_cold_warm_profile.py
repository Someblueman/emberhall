#!/usr/bin/env python3
"""Compare authenticated original-cold coordinator with warm dispatch.

This wrapper reuses the verified coordinator tick harness from
mailbox_runtime_pair_profile.py, but requires the baseline to be a
genuine pre-warm-dispatch archive. It never emulates cold by stripping
a Record argument. Current pinned warm archive is the warm side.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

TOOL_BYTES = Path(__file__).read_bytes()
BASE_PATH = Path(__file__).resolve().parents[1] / "scripts/mailbox_runtime_pair_profile.py"
spec = importlib.util.spec_from_file_location("runtime_pair_profile", BASE_PATH)
profile = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profile)
builder_spec = importlib.util.spec_from_file_location(
    "cold_archive_builder", Path(__file__).with_name("build_cold_archive.py"))
builder = importlib.util.module_from_spec(builder_spec)
builder_spec.loader.exec_module(builder)

WARM_MARKER = "record: Record | None"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def is_warm_archive(archive: Path) -> bool:
    """Return True when the archive's dispatch reuses the coordinator Record."""
    try:
        with zipfile.ZipFile(archive) as bundle:
            raw = bundle.read("house/__main__.py")
    except Exception:
        return False
    text = raw.decode("utf-8", errors="ignore")
    # Warm dispatch signature introduced in 877db751: def run(..., *, record: ...)
    return WARM_MARKER in text and "def run(args" in text


def authenticate(archive: Path, event_file: Path):
    return profile.authenticate(archive, event_file)


def has_cold_prerequisites(archive: Path) -> bool:
    """Static eligibility only; execution controls and canonical origin are separate."""
    try:
        with zipfile.ZipFile(archive) as bundle:
            modules = {name: bundle.read(name)
                       for name in (*builder.COLD_FILES, *builder.INSTRUMENTATION)}
        builder.validate_cold_modules(modules)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return False
    return True


def _fivefold_and_halved(medians: dict, controls_pass: bool, matched: bool) -> dict:
    ratio = medians.get("baseline", 0) / medians["current"] if controls_pass and matched and medians.get("current", 0) > 0 else None
    fivefold = bool(ratio is not None and ratio >= 5.0)
    halved = bool(ratio is not None and ratio >= 2.0)  # halved wait <=> ratio >=2
    return {"ratio": ratio, "fivefold_pass": fivefold, "halved_wait_pass": halved}


def make_profile(baseline: Path, baseline_event: Path, current: Path, current_event: Path, *, events=20, pairs=2, rounds=10000, burst=1, rooms=1):
    identities = {
        "baseline": authenticate(baseline, baseline_event),
        "current": authenticate(current, current_event),
    }
    baseline_warm = is_warm_archive(baseline)
    current_warm = is_warm_archive(current)
    baseline_cold = not baseline_warm and has_cold_prerequisites(baseline)
    cold_vs_warm = baseline_cold and current_warm

    # Reuse the proven paired-tick harness; it does matched history, authority
    # refusal, quiet-room fairness, saturated burst, failed publication and
    # separate cold initialization. No Record-stripping emulation occurs here.
    base_report = profile.profile(baseline, baseline_event, current, current_event, events=events, pairs=pairs, rounds=rounds, burst=burst, rooms=rooms)

    medians = base_report["median_response_seconds"]
    eligible = (cold_vs_warm and base_report["controls_pass"]
                and base_report["phase_deadline_pass"])
    checks = _fivefold_and_halved(medians, eligible, base_report["matched_executable_workload"])

    blocker = None
    if not cold_vs_warm:
        if baseline_warm and not current_warm:
            blocker = "inverted: baseline is warm and current is cold"
        elif baseline_warm and current_warm:
            blocker = (
                "diagnostic baseline is already warm (event 65517 class); cannot prove original "
                "cold-to-warm fivefold/halved targets. Use an authentic pre-warm installed "
                "runtime identified via fixed journal reads; never strip the Record argument."
            )
        elif not baseline_warm and not current_warm:
            blocker = "neither archive is warm dispatch; not a cold/warm comparison"
        else:
            blocker = "baseline lacks verified cold dispatch and instrumentation prerequisites"
    elif not base_report["matched_executable_workload"]:
        blocker = "paired executable workloads differ; fixture ratios withheld"
    elif not base_report["controls_pass"]:
        blocker = "paired execution controls failed; fixture ratios withheld"
    elif not base_report["phase_deadline_pass"]:
        blocker = "named-phase service deadline failed; fixture ratios withheld"

    report = {
        "version": 1,
        "kind": "authenticated original-cold/current-warm comparison",
        "installations": identities,
        "cold_vs_warm": cold_vs_warm,
        "baseline_is_warm": baseline_warm,
        "baseline_has_cold_prerequisites": baseline_cold,
        "current_is_warm": current_warm,
        "blocker": blocker,
        "matched_executable_workload": base_report["matched_executable_workload"],
        "controls_pass": base_report["controls_pass"],
        "phase_deadline_pass": base_report["phase_deadline_pass"],
        "warm_coordinator_zero_apply": base_report["warm_coordinator_zero_apply"],
        "median_response_seconds": medians,
        "baseline_over_current": checks["ratio"],
        "fivefold_pass": checks["fivefold_pass"] if cold_vs_warm else False,
        "halved_wait_pass": checks["halved_wait_pass"] if cold_vs_warm else False,
        "ratio": checks["ratio"],
        "live_acceptance": False,
        "trials": base_report["trials"],
        "seed": base_report["seed"],
        "workload": base_report["workload"],
        "tool_sha256": sha(TOOL_BYTES),
        "limits": (
            "Real archived coordinator tick and dispatch; synthetic fixture work only. "
            "No wall-time bound inferred from named-phase deadlines. "
            "Timing ratios are fixture measurements, not live coordinator latency. "
            "Supplied installation events require independent canonical verification."
        ),
    }
    # Preserve original harness trace batch completeness
    report["complete_tick_traces"] = base_report.get("complete_tick_traces")
    return report


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--internal":
        # delegate to base harness internal
        return profile.main()

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "current"):
        parser.add_argument("--" + name, type=Path, required=True)
        parser.add_argument("--" + name + "-event", type=Path, required=True)
    parser.add_argument("--events", type=int, default=20)
    parser.add_argument("--pairs", type=int, default=2)
    parser.add_argument("--rounds", type=int, default=10000)
    parser.add_argument("--burst", type=int, default=1)
    parser.add_argument("--rooms", type=int, default=1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.is_symlink() or not args.output.parent.is_dir():
            parser.exit(2, "use a fresh output\n")
        result = make_profile(args.baseline, args.baseline_event, args.current, args.current_event, events=args.events, pairs=args.pairs, rounds=args.rounds, burst=args.burst, rooms=args.rooms)
        with args.output.open("x") as stream:
            json.dump(result, stream, indent=2, sort_keys=True)
            stream.write("\n")
        print(json.dumps({k: result[k] for k in ("cold_vs_warm", "matched_executable_workload", "controls_pass", "median_response_seconds", "baseline_over_current", "fivefold_pass", "halved_wait_pass", "blocker")}))
        # exit 0 only when true cold->warm with both controls and deadlines passing
        if result["cold_vs_warm"] and result["controls_pass"] and result["phase_deadline_pass"]:
            return 0
        return 1
    except Exception as error:
        parser.exit(2, "cold-warm-profile: " + str(error) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
