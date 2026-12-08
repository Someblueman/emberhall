#!/usr/bin/env python3
"""Check the Restore Room links and the recovery guide's current checkpoint."""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCE = "https://github.com/Someblueman/emberhall/blob/main/"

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
    _, _, sections = resume.partition("\n## ")
    current, _, _ = sections.partition("\n## ")
    restore_commands = [line.strip() for line in current.splitlines()
                        if line.lstrip().startswith("python3 -m house restore ")]
    restore_command = f"python3 -m house restore {bundle} --expect-anchor {anchor}"

    check("page links to saved copy record", f'href="{SOURCE}evidence/checkpoint.json"' in page)
    check("page links to current guide", f'href="{SOURCE}docs/RESUME.md"' in page)
    check("page links to portable fallback",
          f'href="{SOURCE}docs/RESUME.md#recover-an-actually-absent-journal"' in page
          and "\n## Recover an actually absent journal\n" in resume)
    check("page keeps restore commands in the guide", "python3 -m house restore" not in page)
    check("fresh-clone-only warning on page", "fresh recovery clone" in page)
    check("never-restore-over-live warning on page", "Never restore over a live house" in page)
    check("current guide heading names the saved event count",
          current.startswith("Recovery checkpoint (") and current.splitlines()[0].endswith(f", journal {events})"))
    check("current guide command matches the saved bundle and anchor", restore_commands == [restore_command])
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
    raise SystemExit(main())
