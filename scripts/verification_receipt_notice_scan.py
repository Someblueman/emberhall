"""Locate verification receipt leads. Run with python3 -m scripts.verification_receipt_notice_scan."""

import argparse
from collections import defaultdict
import json
import subprocess

from scripts.verification_receipt_pair import compare, passing_result
from scripts.verification_review_cohorts import evidence_result, publication_kind
from scripts.verification_review_cost import CLIENT

NOTICE_KIND = "say:house-integration-v1"
PREFIX = "house-integration-v1 "


def read_page(resident, after):
    result = subprocess.run(
        [str(CLIENT), "read", "--raw", "--as", resident, "--after", str(after),
         "--limit", "200", f"--kind={NOTICE_KIND}"],
        capture_output=True, text=True, check=True, timeout=120,
    )
    return json.loads(result.stdout)


def window_events(after, through, fetch):
    if not 0 <= after < through:
        raise ValueError("expected 0 <= after < through")
    while after < through:
        page = fetch(after)
        end = page["through"]
        if (page.get("kinds") != [NOTICE_KIND] or not after < end <= page["latest"]
                or page["latest"] < through):
            raise ValueError(f"journal page does not cover the requested window after {after}")
        previous = after
        for event in page["events"]:
            sequence = event["sequence"]
            if (event["op"] != "say" or not previous < sequence <= end
                    or not event["data"]["text"].startswith(PREFIX)):
                raise ValueError("journal event does not match its notice page")
            if sequence <= through:
                yield event
            previous = sequence
        after = end


def scan(events, *, report_after=0):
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
    pending = {}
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
        if mode == "full" and result.get("status") in ("reviewed", "integrated"):
            try:
                checked = evidence_result(event)
                passing_result(checked, "full", ("reviewed", "integrated"))
            except ValueError:
                pass  # Older notices lack the checkout evidence needed for a repeat.
            else:
                checkout = checked["verification_test_checkout"]
                reviews = full_review_checkouts[run]
                if checked["status"] == "reviewed":
                    reviews.setdefault(checkout, (sequence, checked))
                elif (run, checkout) not in paired_publications:
                    for full_sequence, prior in reversed(reviews.values()):
                        try:
                            publication_kind(prior, checked)
                        except ValueError:
                            continue
                        if in_window:
                            full_repeat_leads.append({"run": run, "full_sequence": full_sequence,
                                                      "publication_sequence": sequence})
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
    return {"evidence": "journal notice leads; verify against trusted worker records",
            **counts, "unsealed_passing_notices": unsealed,
            "full_check_reasons": list(full_check_reasons.values()), "leads": leads,
            "full_repeat_leads": full_repeat_leads,
            "pending_review_leads": list(pending.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as", dest="resident", required=True)
    parser.add_argument("--after", type=int, required=True, help="exclusive lower sequence")
    parser.add_argument("--through", type=int, required=True, help="inclusive upper sequence")
    parser.add_argument("--context-after", type=int,
                        help="start reading after this earlier sequence to find prior full reviews")
    args = parser.parse_args()
    read_after = args.after if args.context_after is None else args.context_after
    if not 0 <= read_after <= args.after < args.through:
        parser.error("expected 0 <= context-after <= after < through")
    try:
        events = window_events(read_after, args.through, lambda after: read_page(args.resident, after))
        report = scan(events, report_after=args.after)
    except (ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"journal scan failed: {error}\n")
    bounds = {"after": args.after, "through": args.through}
    if args.context_after is not None:
        bounds["context_after"] = read_after
    print(json.dumps({**bounds, **report}, indent=2))


if __name__ == "__main__":
    main()
