"""Locate verification receipt leads. Run with python3 -m scripts.verification_receipt_notice_scan."""

import argparse
from collections import defaultdict
import json
import subprocess

from scripts.verification_receipt_pair import compare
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


def scan(events):
    full = defaultdict(list)
    seen = set()
    paired = set()
    counts = {"full_notices": 0, "reuse_notices": 0}
    unsealed = {"count": 0, "first_sequence": None}
    full_check_reasons = {}
    leads = []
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
        encoded = json.dumps(result, sort_keys=True)
        first_notice = encoded not in seen
        seen.add(encoded)

        proof = result.get("verification")
        digest = proof.get("digest") if isinstance(proof, dict) else None
        mode = proof.get("mode") if isinstance(proof, dict) else None
        if first_notice and mode != "reuse":
            pending.pop(run, None)
        if not isinstance(digest, str):
            commands = result.get("test_commands")
            exit_code = result.get("test_exit")
            if (first_notice and result.get("status") in ("reviewed", "integrated")
                    and type(exit_code) is int and exit_code == 0
                    and isinstance(commands, list) and commands):
                if unsealed["count"] == 0:
                    unsealed["first_sequence"] = event["sequence"]
                unsealed["count"] += 1
            continue
        key = run, digest
        if mode is None or mode in ("full", "full-check"):
            if not first_notice:
                continue
            counts["full_notices"] += 1
            note = proof.get("note")
            reason = note.strip() if isinstance(note, str) and note.strip() else None
            summary = full_check_reasons.setdefault(
                reason, {"reason": reason, "count": 0, "first_sequence": event["sequence"]})
            summary["count"] += 1
            if result.get("status") == "reviewed":
                full[key].append((event["sequence"], result))
                if result.get("test_exit") == 0:
                    pending[run] = {"run": run, "full_sequence": event["sequence"]}
        elif mode == "reuse":
            counts["reuse_notices"] += int(first_notice)
            if key in paired:
                continue
            for full_sequence, prior in reversed(full.get(key, ())):
                try:
                    compare(prior, result)
                except ValueError:
                    continue
                leads.append({"run": run, "full_sequence": full_sequence,
                              "reuse_sequence": event["sequence"]})
                if pending.get(run, {}).get("full_sequence") == full_sequence:
                    pending.pop(run)
                paired.add(key)
                break
    return {"evidence": "journal notice leads; verify against trusted worker records",
            **counts, "unsealed_passing_notices": unsealed,
            "full_check_reasons": list(full_check_reasons.values()), "leads": leads,
            "pending_review_leads": list(pending.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as", dest="resident", required=True)
    parser.add_argument("--after", type=int, required=True, help="exclusive lower sequence")
    parser.add_argument("--through", type=int, required=True, help="inclusive upper sequence")
    args = parser.parse_args()
    try:
        report = scan(window_events(args.after, args.through,
                                    lambda after: read_page(args.resident, after)))
    except (ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"journal scan failed: {error}\n")
    print(json.dumps({"after": args.after, "through": args.through, **report}, indent=2))


if __name__ == "__main__":
    main()
