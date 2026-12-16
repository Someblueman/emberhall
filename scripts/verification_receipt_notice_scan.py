"""Locate verification receipt leads. Run with python3 -m scripts.verification_receipt_notice_scan."""

import argparse
from collections import defaultdict
import json
import subprocess

from scripts.verification_receipt_pair import compare, passing_result
from scripts.verification_review_cohorts import compare as compare_cohorts
from scripts.verification_review_cohorts import evidence_result, publication_kind
from scripts.verification_review_cost import CLIENT, FILTERS, review_runs

NOTICE_KIND = "say:house-integration-v1"
PREFIX = "house-integration-v1 "


def read_page(resident, after, kinds=(NOTICE_KIND,)):
    result = subprocess.run(
        [str(CLIENT), "read", "--raw", "--as", resident, "--after", str(after),
         "--limit", "200", *(f"--kind={kind}" for kind in kinds)],
        capture_output=True, text=True, check=True, timeout=120,
    )
    return json.loads(result.stdout)


def window_events(after, through, fetch, kinds=(NOTICE_KIND,)):
    if not 0 <= after < through:
        raise ValueError("expected 0 <= after < through")
    while after < through:
        page = fetch(after)
        end = page["through"]
        if (page.get("kinds") != list(kinds) or not after < end <= page["latest"]
                or page["latest"] < through):
            raise ValueError(f"journal page does not cover the requested window after {after}")
        previous = after
        for event in page["events"]:
            sequence = event["sequence"]
            op, data = event["op"], event["data"]
            selector = op
            if op == "say" and data["text"].startswith(PREFIX):
                selector = NOTICE_KIND
            elif op == "life":
                selector = f"life:{data['kind']}"
            if selector not in kinds or not previous < sequence <= end:
                raise ValueError("journal event does not match its filtered page")
            if sequence <= through:
                yield event
            previous = sequence
        after = end


def scan(events, *, report_after=0, include_publication_pairs=False):
    """Use earlier events as context and report activity after report_after."""
    full = defaultdict(list)
    seen = set()
    paired = set()
    counts = {"full_notices": 0, "reuse_notices": 0}
    unsealed = {"count": 0, "first_sequence": None}
    full_check_reasons = {}
    leads = []
    full_repeat_leads = []
    full_review_checkouts = defaultdict(dict)
    paired_publications = set()
    publication_pairs = []
    pending = {}
    publication_modes = ("full", "reuse") if include_publication_pairs else ("full",)
    for event in events:
        message = event["data"]["text"]
        if not message.startswith(PREFIX):
            continue
        try:
            result = json.loads(message[len(PREFIX):])
        except (ValueError, RecursionError):
            continue
        run = result.get("run") if isinstance(result, dict) else None
        if not isinstance(run, str):
            continue
        sequence = event["sequence"]
        in_window = sequence > report_after
        encoded = json.dumps(result, sort_keys=True)
        first_notice = encoded not in seen
        seen.add(encoded)

        proof = result.get("verification")
        digest = proof.get("digest") if isinstance(proof, dict) else None
        mode = proof.get("mode") if isinstance(proof, dict) else None
        status = result.get("status")
        if (mode == "full" and status == "reviewed") or (mode in publication_modes and status == "integrated"):
            try:
                checked = evidence_result(event)
                passing_result(checked, "review notice", ("reviewed", "integrated"))
            except ValueError:
                pass  # Older notices lack the checkout evidence needed for a repeat.
            else:
                checkout = checked["verification_test_checkout"]
                reviews = full_review_checkouts[run]
                if checked["status"] == "reviewed":
                    reviews.setdefault(checkout, (event, checked))
                elif (run, checkout) not in paired_publications:
                    for prior_event, prior in reversed(reviews.values()):
                        try:
                            kind = publication_kind(prior, checked)
                        except ValueError:
                            continue
                        if in_window and kind == "full_repeat":
                            full_repeat_leads.append({"run": run, "full_sequence": prior_event["sequence"],
                                                      "publication_sequence": sequence})
                        if include_publication_pairs:
                            publication_pairs.append({"full": prior_event, "publication": event})
                        paired_publications.add((run, checkout))
                        break
        if first_notice and mode != "reuse":
            pending.pop(run, None)
        if not isinstance(digest, str):
            commands = result.get("test_commands")
            exit_code = result.get("test_exit")
            if (in_window and first_notice and result.get("status") in ("reviewed", "integrated")
                    and type(exit_code) is int and exit_code == 0
                    and isinstance(commands, list) and commands):
                if unsealed["count"] == 0:
                    unsealed["first_sequence"] = sequence
                unsealed["count"] += 1
            continue
        key = run, digest
        if mode is None or mode in ("full", "full-check"):
            if not first_notice:
                continue
            if in_window:
                counts["full_notices"] += 1
                note = proof.get("note")
                reason = note.strip() if isinstance(note, str) and note.strip() else None
                summary = full_check_reasons.setdefault(
                    reason, {"reason": reason, "count": 0, "first_sequence": sequence})
                summary["count"] += 1
            if result.get("status") == "reviewed":
                full[key].append((sequence, result))
                if result.get("test_exit") == 0:
                    pending[run] = {"run": run, "full_sequence": sequence}
        elif mode == "reuse":
            if in_window and first_notice:
                counts["reuse_notices"] += 1
            if key in paired:
                continue
            for full_sequence, prior in reversed(full.get(key, ())):
                try:
                    compare(prior, result)
                except ValueError:
                    continue
                if in_window:
                    leads.append({"run": run, "full_sequence": full_sequence,
                                  "reuse_sequence": sequence})
                if pending.get(run, {}).get("full_sequence") == full_sequence:
                    pending.pop(run)
                paired.add(key)
                break
    report = {"evidence": "journal notice leads; verify against trusted worker records",
              **counts, "unsealed_passing_notices": unsealed,
              "full_check_reasons": list(full_check_reasons.values()), "leads": leads,
              "full_repeat_leads": full_repeat_leads,
              "pending_review_leads": list(pending.values())}
    if include_publication_pairs:
        report["publication_pairs"] = publication_pairs
    return report


def scan_with_review_costs(events, *, after, through, report_after):
    """Use the same verified journal pages for test evidence and whole-review costs."""
    notices, cost_events = [], []
    for event in events:
        if event["op"] == "say":
            notices.append(event)
        elif event["actor"] == "watch-keeper":
            cost_events.append(event)
    report = scan(notices, report_after=report_after, include_publication_pairs=True)
    pairs = report.pop("publication_pairs")
    runs = review_runs(cost_events, include_contribution=True)
    costs = {"after_exclusive": after, "through_inclusive": through,
             "includes_contribution": True, "all": {"admitted": len(runs)}, "runs": runs}
    report["whole_review_comparison"] = {
        "after_exclusive": after, "through_inclusive": through, "verified_publication_pairs": len(pairs),
        **compare_cohorts(pairs, [costs]),
    }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as", dest="resident", required=True)
    parser.add_argument("--after", type=int, required=True, help="exclusive lower sequence")
    parser.add_argument("--through", type=int, required=True, help="inclusive upper sequence")
    parser.add_argument("--context-after", type=int,
                        help="start reading after this earlier sequence for prior reviews and costs")
    parser.add_argument("--compare-costs", action="store_true",
                        help="compare whole-review cohorts across the read window, including any context")
    args = parser.parse_args()
    read_after = args.after if args.context_after is None else args.context_after
    if not 0 <= read_after <= args.after < args.through:
        parser.error("expected 0 <= context-after <= after < through")
    try:
        kinds = (NOTICE_KIND, *FILTERS) if args.compare_costs else (NOTICE_KIND,)
        events = window_events(read_after, args.through, lambda after: read_page(args.resident, after, kinds), kinds)
        if args.compare_costs:
            report = scan_with_review_costs(events, after=read_after, through=args.through, report_after=args.after)
        else:
            report = scan(events, report_after=args.after)
    except (ValueError, KeyError, TypeError, OverflowError, subprocess.SubprocessError) as error:
        parser.exit(1, f"journal scan failed: {error}\n")
    bounds = {"after": args.after, "through": args.through}
    if args.context_after is not None:
        bounds["context_after"] = read_after
    print(json.dumps({**bounds, **report}, indent=2))


if __name__ == "__main__":
    main()
