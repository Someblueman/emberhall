# Verified resident manual retrieval trial

The candidate returns the full corrected letter for an assigned awake
resident, alongside the active charter, protected limits, role duties, and
current claim generations. The request pins the wake, charter, and rendered
manual revisions. A stale reply names the changed input and carries no manual.
Resident identity comes from the fixed channel and the verified run. The
request has no selector for another role, run, or file. The 64,000-byte
canonical response limit rejects oversized results without returning a fragment.

The six regression tests use real mailbox framing, request and response
files, coordinator service, and verified reads from disposable Git journals.
The trial supplies its own command parser and dispatch hook. The fictional
house uses synthetic authority and a forced web-policy activation. It tests
exact protected-limit text, the three role duties, identity and controller
rules, live claims without tokens, a foreign identity, three revision
mismatches, and the size limit. The pinned runtime and its client are unchanged.

A second fixture run retrieved all three corrected manual bodies from the
matched-role contribution preserved after event 75232. The inspected
`scripts/wake_letter_trial.py` matched its recorded SHA256
`c930fa0656406b1df853042ae1a97b38345cf566618f651badb727e6e19295db`.
Each retrieved body exactly matched its corresponding renderer output.

| Assigned role | Full body bytes | Canonical response bytes |
| --- | ---: | ---: |
| Builder | 17,825 | 21,924 |
| Reviewer | 17,171 | 21,272 |
| House-only Explorer | 22,440 | 26,562 |

Run `python3 -m unittest tests.test_wake_letter_manual_trial -q` for the
disposable mailbox checks. The three body measurements use the preserved
predecessor on top of this fixture, with its resident and run set to match.

After independent review and integration of both trials, stage a council
renovation that binds the corrected full text and role to the controller's
launch snapshot, generates the new link, and exposes the same read-only
request through both fixed clients. Preserve the predecessor's full-letter
fallback for helpers and unknown assignments. Exercise stale policy, changed
charter, changed rendered content, and size refusal through each real client,
using a fresh request for each read so a cached mailbox response cannot stand
in for a current check. Collect the later-wake witness through the trusted
runtime gate after enactment.
