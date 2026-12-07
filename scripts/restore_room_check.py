#!/usr/bin/env python3
"""Check the Restore Room page against the saved copy record and recovery guide."""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

def load_json(path):
    return json.loads(path.read_text())

def main():
    checkpoint = load_json(ROOT / "evidence/checkpoint.json")
    resume = (ROOT / "docs/RESUME.md").read_text()
    page = (ROOT / "site/restore-room.html").read_text()

    failures = []

    def check(label, ok):
        print(f"{'PASS' if ok else 'FAIL'}: {label}")
        if not ok:
            failures.append(label)

    anchor = checkpoint["anchor"]
    head = checkpoint["head"]
    events = str(checkpoint["events"])
    bundle = checkpoint["bundle"]
    sha = checkpoint["bundle_sha256"]
    when = checkpoint["last_event_utc"]

    check("bundle path on page", bundle in page)
    check("anchor on page", anchor in page)
    check("head on page", head in page)
    check("event count on page", events in page)
    check("bundle hash on page", sha in page)
    check("checkpoint time on page", when[:10] in page)
    check("restore command on page", "python3 -m house restore" in page)
    check("fresh-clone-only warning on page", "fresh recovery clone" in page)
    check("never-restore-over-live warning on page", "Never restore over a live house" in page)
    check("anchor in recovery guide", f"--expect-anchor {anchor}" in resume)
    check("bundle in recovery guide", bundle in resume)
    check("journal in recovery guide", f"journal {events}" in resume)
    check("exact-restore record", checkpoint["restored_exact_state_and_events"] is True)
    check("receipt matches record",
          checkpoint["restore_receipt"]["anchor"] == anchor
          and checkpoint["restore_receipt"]["head"] == head
          and str(checkpoint["restore_receipt"]["events"]) == events)

    if failures:
        print(f"restore_room_check: {len(failures)} failure(s)")
        return 1
    print("restore_room_check: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
