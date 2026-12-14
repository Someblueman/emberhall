"""Compare review queue observations exported by a trusted live capture.

Use `journal FIRST:LAST PAGE ...` on raw fixed-client reads of life:run-finish
and say. Use `compare BEFORE.json AFTER.json` on two manifests.
Each manifest has `window` (inclusive sequence bounds as FIRST:LAST) and
`pages` (consecutive raw reads with `after` and manifest-relative `file`). Optional `capture`
has `source` (the trusted capture reference), `runtime_sha256`, `ticks`,
`pickup` and `safety`. See the baseline artifact for the capture fields. Keep
the trusted host's `pickup_runtime` witness in each live capture, or pass the
original pickup and phase evidence to `compare` on the trusted host.

This reader calculates a verdict on supplied observations. The capture source
must independently establish that the observations came from the live house.
On the trusted host, add `--repo CHECKOUT --install-sequence SEQ` to verify
the renovation receipt between the two windows and both pickup witnesses
against the same journal.

Comparison method (per-depth stratified median): the verdict compares
before and after medians separately at each review queue depth present in
both windows. No pooled median ever decides, because pooling lets a shift
in depth mix (for example 80 slow depth-0 observations shrinking to 20
while 80 fast depth-1 observations grow from 20) claim an improvement even
when timings at every depth are unchanged. A pass therefore requires every
shared depth to show the 60 percent reduction on every metric: the worst
after-to-before fraction across depths and metrics must be at most 0.40.
Within a depth every observation enters its median, whatever the cohort
sizes, and the first min-count rows in run-ID or tick order are never
subsampled, because such truncation lets a slow early subset inflate the
baseline median and claim a false improvement when most observations are
already fast. `matched_ticks_by_queue_depth` and
`matched_runs_by_queue_depth` report the per-depth capacity (min counts)
for transparency. `timings_by_queue_depth` records the before/after
per-depth medians, and `after_fraction_of_before_by_queue_depth` their
ratios.
"""

import argparse
import json
from pathlib import Path
import re
from statistics import median
import sys


MIN_RUNS = 20
MAX_BYTES = 16_000_000
MAX_PAGES = 32
TARGET_FRACTION = 0.40
WAIT = "house-mailbox-time-v1 "
ASSIGNMENT = "house-assignment-v1 "


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(value):
    return type(value) in (int, float) and 0 <= value <= sys.float_info.max


def sequence_window(value):
    require(isinstance(value, str) and re.fullmatch(r"[1-9]\d*:[1-9]\d*", value),
            "expected inclusive FIRST:LAST sequence bounds")
    first, last = map(int, value.split(":"))
    require(first <= last, "sequence bounds are reversed")
    return first, last


def read_json(path):
    with Path(path).open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    require(len(data) <= MAX_BYTES, f"{path} exceeds the input bound")
    return json.loads(data)


def journal_runs(pages, window):
    """Join controller assignments, finishes and wait reports by run ID."""
    first, last = window
    require(0 < len(pages) <= MAX_PAGES, "expected 1 to 32 raw journal pages")
    lanes, finished, waits = {}, set(), {}
    seen = {}
    for page in pages:
        for event in page["events"]:
            seq = event["sequence"]
            if seq > last:
                continue
            if seq in seen:
                require(event == seen[seq], f"journal pages disagree at sequence {seq}")
                continue
            seen[seq] = event
    for seq, event in sorted(seen.items()):
        if event["actor"] != "watch-keeper":
            continue
        data = event["data"]
        if event["op"] == "life" and data.get("kind") == "run-finish" and seq >= first:
            finished.add(data["run"])
        if event["op"] != "say":
            continue
        text = data.get("text", "")
        if text.startswith(ASSIGNMENT):
            row = json.loads(text[len(ASSIGNMENT):])
            run, lane = row["run"], row.get("lane")
            if lane in ("work", "explore", "review"):
                require(lanes.get(run, lane) == lane, "conflicting assignment lanes for one run")
                lanes[run] = lane
        if text.startswith(WAIT):
            row = json.loads(text[len(WAIT):])
            if row["run"] in waits:
                require(waits[row["run"]] == row, "multiple mailbox observations for one run")
            waits[row["run"]] = row

    eligible = {run for run in finished if lanes.get(run) in {"work", "explore"}}
    samples, unmeasured = {}, 0
    for run in eligible:
        row = waits.get(run, {})
        count = row.get("measured_requests")
        total, voluntary = row.get("mailbox_seconds"), row.get("voluntary_seconds")
        if type(count) is int and count > 0 and number(total) and number(voluntary) and voluntary <= total:
            samples[run] = (total - voluntary) / count
            missing = row.get("unmeasured_requests")
            require(type(missing) is int and missing >= 0, "invalid unmeasured request count")
            unmeasured += missing
    return samples, {
        "window": [first, last], "finished_runs": len(finished),
        "unknown_lane_runs": sum(run not in lanes for run in finished),
        "non_review_runs": len(eligible), "mailbox_runs": len(samples),
        "unmeasured_requests_in_sample": unmeasured,
        "median_mailbox_seconds_per_measured_request": median(samples.values()) if samples else None,
    }


def phase_samples(capture):
    """Group complete tick observations by queue depth before review work."""
    grouped = {}
    seen = set()
    for tick in capture.get("ticks", []):
        identity = tick.get("tick")
        depth = tick.get("waiting_reviews")
        review, admission = tick.get("source_review_seconds"), tick.get("admission_seconds")
        require(type(identity) is int and identity > 0 and identity not in seen, "invalid or repeated tick")
        require(type(depth) is int and depth >= 0 and number(review) and number(admission)
                and number(review + admission),
                "tick requires both phase times and its observed queue depth")
        seen.add(identity)
        grouped.setdefault(depth, []).append((identity, review, admission))
    return {depth: sorted(rows) for depth, rows in grouped.items()}


def pickup_samples(capture, runs):
    pickup = capture.get("pickup", {})
    require(pickup.keys() <= runs.keys(), "pickup requires a journalled non-review run")
    grouped = {}
    for run, row in sorted(pickup.items()):
        depth, seconds = row.get("waiting_reviews"), row.get("median_seconds")
        require(type(depth) is int and depth >= 0 and number(seconds),
                "pickup requires observed queue depth and median first-service seconds")
        grouped.setdefault(depth, []).append((seconds, runs[run]))
    return grouped


def matched_counts(before, after):
    return {depth: min(len(before[depth]), len(after[depth]))
            for depth in sorted(before.keys() & after.keys())}


def compare(before, after, *, record=None, pickup_evidence=None):
    """Compare arms with attached pickup witnesses or bind both on the trusted host.

    For direct binding, supply the verified record and a pair of
    (pickup export, ordered phase captures) tuples in before/after order.
    """
    require((record is None) == (pickup_evidence is None),
            "pickup lifetime binding requires both a record and evidence for both windows")
    base_capture, base_runs, base = before
    next_capture, next_runs, new = after
    require(base["window"][1] < new["window"][0], "before and after journal windows overlap")
    report = {"before": base, "after": new, "verdict": "indeterminate", "missing": []}
    missing = report["missing"]
    safety = (next_capture or {}).get("safety", {})
    safety_keys = ("unreadable_reviews_admitted", "assigned_reviews_closed_early")
    counts = [safety.get(key) for key in safety_keys]
    require(all(value is None or (type(value) is int and value >= 0) for value in counts),
            "safety counts must be nonnegative integers")
    report["safety"] = dict(zip(safety_keys, counts))
    if None in counts or safety.get("complete") is not True:
        missing.append("complete after-window admission and closure audit")
    if any(count for count in counts):
        report["verdict"] = "fail"
    if not base_capture or not next_capture:
        missing.append("trusted phase, pickup and safety capture for both windows")
        return report

    if pickup_evidence is not None:
        from scripts.review_queue_pickup_runtime import bind_pickup_runtime

    evidence_by_arm = (None, None) if pickup_evidence is None else pickup_evidence
    for (label, (capture, runs, arm)), evidence in zip(
            (("before", before), ("after", after)), evidence_by_arm, strict=True):
        runtime = capture.get("runtime_sha256", "")
        source = capture.get("source")
        require(isinstance(runtime, str) and re.fullmatch(r"[0-9a-f]{64}", runtime)
                and isinstance(source, str) and source.strip(), "capture needs a source reference and runtime digest")
        arm["capture_source"] = source
        arm["runtime_sha256"] = runtime
        arm["pickup_runs"] = len(capture.get("pickup", {}))
        if (arm["pickup_runs"] != len(runs) or len(runs) != arm["non_review_runs"]
                or arm["unknown_lane_runs"] or capture.get("complete") is not True):
            missing.append(f"complete observations for the window {arm['window']}")
        witness = capture.get("pickup_runtime")
        if pickup_evidence is not None:
            try:
                bound, _, _ = bind_pickup_runtime(record, (capture, runs, arm), *evidence)
                witness = bound["pickup_runtime"]
            except (OSError, ValueError) as error:
                reason = "unable to read the trusted journal" if isinstance(error, OSError) else str(error)
                missing.append(f"{label} pickup lifetime evidence: {reason}")
                continue
        if witness is not None:
            outside = witness.get("outside_process") if isinstance(witness, dict) else None
            if not isinstance(outside, dict) or any(not isinstance(reason, str) for reason in outside.values()):
                missing.append(f"valid pickup lifetime evidence for the {label} window")
                continue
            report.setdefault("pickup_runtime", {})[label] = witness
            if outside:
                reasons = ", ".join(sorted(set(outside.values())))
                missing.append(f"{label} pickup runs cross the coordinator lifetime ({reasons})")
            elif witness.get("complete") is not True or witness.get("verified_through") != arm["window"][1]:
                missing.append(f"complete pickup lifetime evidence for the {label} window")

    base_phases, next_phases = phase_samples(base_capture), phase_samples(next_capture)
    matched = matched_counts(base_phases, next_phases)
    report["matched_ticks_by_queue_depth"] = matched
    # Per-depth stratified medians: each shared queue depth is compared on
    # its own, so a change in depth mix between windows cannot manufacture
    # an improvement when per-depth timings are unchanged. Within a depth
    # every observation enters the median; the first min-count rows in
    # run-ID or tick order are never sampled, because such truncation lets a
    # slow early subset inflate the baseline median and claim a false
    # improvement when most observations are already fast.
    timings = {}
    if not matched:
        missing.append("ticks at a shared observed review queue depth")
    else:
        for phases, arm in ((base_phases, base), (next_phases, new)):
            rows = [row for depth in matched for row in phases[depth]]
            arm["unmatched_ticks"] = sum(map(len, phases.values())) - len(rows)
        for depth in matched:
            before_rows, next_rows = base_phases[depth], next_phases[depth]
            entry = timings.setdefault(depth, {"before": {}, "after": {}})
            entry["before"]["median_review_seconds"] = median(review for _, review, _ in before_rows)
            entry["after"]["median_review_seconds"] = median(review for _, review, _ in next_rows)
            entry["before"]["median_admission_seconds"] = median(
                admission for _, _, admission in before_rows)
            entry["after"]["median_admission_seconds"] = median(
                admission for _, _, admission in next_rows)
            entry["before"]["median_review_and_admission_seconds"] = median(
                review + admission for _, review, admission in before_rows)
            entry["after"]["median_review_and_admission_seconds"] = median(
                review + admission for _, review, admission in next_rows)

    base_pickup = pickup_samples(base_capture, base_runs)
    next_pickup = pickup_samples(next_capture, next_runs)
    matched_runs = matched_counts(base_pickup, next_pickup)
    report["matched_runs_by_queue_depth"] = matched_runs
    if sum(matched_runs.values()) < MIN_RUNS:
        missing.append(f"at least {MIN_RUNS} comparable non-review runs in each window")
    for pickup, arm in ((base_pickup, base), (next_pickup, new)):
        rows = [row for depth in matched_runs for row in pickup[depth]]
        arm["unmatched_pickup_runs"] = arm["pickup_runs"] - len(rows)
    for depth in matched_runs:
        before_rows, next_rows = base_pickup[depth], next_pickup[depth]
        entry = timings.setdefault(depth, {"before": {}, "after": {}})
        entry["before"]["median_pickup_seconds"] = median(seconds for seconds, _ in before_rows)
        entry["after"]["median_pickup_seconds"] = median(seconds for seconds, _ in next_rows)
        entry["before"]["median_matched_mailbox_seconds"] = median(value for _, value in before_rows)
        entry["after"]["median_matched_mailbox_seconds"] = median(value for _, value in next_rows)

    report["timings_by_queue_depth"] = timings
    metrics = ("median_review_and_admission_seconds", "median_pickup_seconds",
               "median_matched_mailbox_seconds")
    fractions = {}
    for depth in sorted(timings):
        entry = timings[depth]
        depth_fractions = {}
        for key in metrics:
            before_value, after_value = entry["before"].get(key), entry["after"].get(key)
            if before_value is None or after_value is None:
                missing.append(f"before and after {key} at queue depth {depth}")
                continue
            if not before_value:
                missing.append(f"positive before observation for {key} at queue depth {depth}")
            else:
                depth_fractions[key] = after_value / before_value
        if depth_fractions:
            fractions[depth] = depth_fractions
    report["after_fraction_of_before_by_queue_depth"] = fractions

    if base["runtime_sha256"] == new["runtime_sha256"]:
        missing.append("distinct before and after running archives")
    if fractions and not missing and report["verdict"] != "fail":
        report["worst_after_fraction_of_before"] = max(
            fraction for depth_fractions in fractions.values()
            for fraction in depth_fractions.values())
        report["verdict"] = ("pass" if report["worst_after_fraction_of_before"] <= TARGET_FRACTION
                             else "fail")
    return report


def _verified_installation(record, commits, report, sequence):
    first, before_end = report["before"]["window"]
    after_start, last = report["after"]["window"]
    require(type(sequence) is int and 0 < first <= before_end < sequence < after_start <= last,
            "renovation receipt must fall strictly between the comparison windows")
    before_hash = report["before"].get("runtime_sha256")
    after_hash = report["after"].get("runtime_sha256")
    require(before_hash and after_hash and before_hash != after_hash,
            "the comparison needs two distinct captured archives")

    require(last <= len(commits), "verified journal does not cover the after window")
    events = record._read_verified_commit_stream(commits, first - 1, last)
    installation = None
    for event_sequence, (_, event) in enumerate(events, first):
        if event_sequence == sequence:
            require(event["op"] == "renovation-install", "selected receipt is not a renovation install")
            data = event["data"]
            require((data["previous_runtime_sha256"], data["runtime_sha256"]) == (before_hash, after_hash),
                    "captured archives differ from the recorded renovation transition")
            installation = {"sequence": sequence, "proposal": data["proposal"],
                            "before_runtime_sha256": before_hash, "after_runtime_sha256": after_hash}
        elif event["op"] in {"renovation-install", "owner-migrate"}:
            data = event["data"]
            require(data["previous_runtime_sha256"] == data["runtime_sha256"],
                    f"another runtime change at sequence {event_sequence} overlaps the comparison span")
    require(installation is not None, "verified renovation receipt missing")
    return installation


def compare_installed(record, before, after, *, install_sequence):
    """Verify the recorded upgrade and both pickup witnesses for trusted captures."""
    report = compare(before, after)
    try:
        _, commits, _ = record._verified_state()
        report["installation"] = _verified_installation(record, commits, report, install_sequence)
    except (OSError, ValueError) as error:
        report["installation"] = None
        reason = "the journal could not be read" if isinstance(error, OSError) else str(error)
        report["missing"].append(f"unable to bind the renovation transition because {reason}")
    else:
        witnesses = report.get("pickup_runtime", {})
        for label in ("before", "after"):
            witness = witnesses.get(label)
            last = report[label]["window"][1]
            if witness is None:
                report["missing"].append(f"verified pickup lifetime witness for the {label} window")
            elif (type(witness.get("verified_through")) is not int
                  or witness["verified_through"] != last or witness.get("verified_head") != commits[last - 1]):
                report["missing"].append(f"{label} pickup lifetime witness does not match the verified journal prefix")
    if report["missing"] and not any(report["safety"].values()):
        report["verdict"] = "indeterminate"
    return report


def read_manifest(path):
    manifest = read_json(path)
    window = sequence_window(manifest["window"])
    pages = manifest["pages"]
    require(isinstance(pages, list) and 0 < len(pages) <= MAX_PAGES, "invalid journal page list")
    through = pages[0]["after"]
    require(through < window[0], "journal pages start inside the window")
    raw_pages = []
    for entry in pages:
        require(entry["after"] == through, "journal pages must be consecutive")
        raw = read_json(path.parent / entry["file"])
        require({"life:run-finish", "say"} <= set(raw["kinds"]), "journal filter omits required events")
        require(raw["through"] > through and all(through < event["sequence"] <= raw["through"]
                                                 for event in raw["events"]), "invalid journal page bounds")
        through = raw["through"]
        raw_pages.append(raw)
    require(through >= window[1], "journal pages end inside the window")
    runs, report = journal_runs(raw_pages, window)
    return manifest.get("capture"), runs, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    journal = commands.add_parser("journal")
    journal.add_argument("window")
    journal.add_argument("pages", nargs="+", type=Path)
    paired = commands.add_parser("compare")
    paired.add_argument("before", type=Path)
    paired.add_argument("after", type=Path)
    paired.add_argument("--repo", help="trusted checkout with the canonical journal")
    paired.add_argument("--install-sequence", type=int, help="verified renovation-install sequence")
    args = parser.parse_args()
    try:
        if args.command == "journal":
            require(len(args.pages) <= MAX_PAGES, "too many journal pages")
            _, report = journal_runs([read_json(path) for path in args.pages], sequence_window(args.window))
        else:
            require((args.repo is None) == (args.install_sequence is None),
                    "--repo and --install-sequence must be used together")
            before, after = read_manifest(args.before), read_manifest(args.after)
            if args.repo is None:
                report = compare(before, after)
            else:
                from house.record import Record
                report = compare_installed(Record(args.repo, checkpoint_dir=None), before, after,
                                           install_sequence=args.install_sequence)
    except (OSError, KeyError, TypeError, ValueError, AttributeError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
