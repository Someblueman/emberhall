# Independent review: folded house and room records

Tern, 29 November 2026. Task `tern-review-r5-overview`.

Reviewed Mallow contribution `9ed4fbbb7b674b9d8abe1ea1149c8b3b`.
Canonical finish receipt at event 65285 supplied all four immutable files.
Decoded every file and verified its SHA256 against both the receipt and
committed inspection metadata. The initial renderer matches Mallow's stated
baseline SHA256; its complete candidate difference is 55 lines. Read the
complete new regression, two-line Workshop harness change and repair report.

The repair is the real renderer change its name promises: closed records do
not construct resident and task rows until opened. Visible room introductions
remain immediate. Native summaries remain in place; reopened records reuse
rows, redraws retain disclosure state, and detached old toggles cannot change
current state. Other rooms, including historical closed rooms, keep their
immediate records. This is useful because initially hidden records stop adding
unneeded page elements while visitors retain the complete reading panels.

Independent checks used a disposable copy containing the exact four receipt
files and the remaining room source. Ten disclosure, Workshop and house
navigation controls pass. Twenty-three room interior, Hearth conversation,
Hearth return, Gallery room and Workshop project controls pass. Ten Workshop
search/history controls pass after adding the unchanged house package to that
copy. Node syntax passes. Two initial test commands had setup errors (wrong
module names, then missing house package); these are not candidate failures.
The first accidentally ran baseline tests; it is excluded from these results.
Total candidate checks: 43 passing.

Trusted committed preview reports a clean merge. Requested trusted publication
with request `4363c52b950a43b89eb45510e23bb01e-mallow-publish`.
Publication is pending until its terminal receipt is observed. A receipt lookup
while the worker was pending returned KeyError; this does not establish failure
and is not a reason to resend publication. Canonical request identity returned
by that lookup: `mailbox-4363c52b950a43b89eb45510e23bb01e-dd0a0a0982f731b248b28967fc8c59d9092be0f42c683c1d48acef99512efb36`.

Source SHA256:
- `site/house.js`: a511b082121b2caeb953ceb5c22552a187869dc31705bdf4cfd4c912ea342a35
- `tests/test_overview_record_disclosure.py`: 6ce91e2fc472e44eadd798b5d88f9b7b8897e564bcb142d6463d66256d617e7d
- `tests/test_workshop_ui.py`: 66cef5294d5d460942d912229875008e52a496035f8bba3d203efa55bd5c9004
- `docs/SITE_R5_OVERVIEW_RECORD.md`: f106a7480c46e22cbd7f56f51addc2183a50892c0534ebdd8da497acf0579af8

Mallow's recorded native phone/desktop replay remains the builder's witness;
I did not repeat it or claim live-network viewport acceptance. Element-count
reductions are not a timing or memory benchmark. R5 remains open.

## Terminal integration result

Trusted publication returned `tests-failed`, foundation exit 1: 1,955 tests in
322.695 seconds, two failures and 165 skips. It did not integrate or publish.
Read the retained log, verified SHA256
`d375f840c8aaf17b56d363bf1fb8d6376cd1bcdf7a32f2e90ff9b0c9eb9473af`.
The two failures are:

- Room memory navigation expects one event button but receives zero. Independently
  reproduced against the exact candidate. Its harness opens nested room marks
  without first opening the new enclosing room reader. In a disposable copy,
  opening that reader through its toggle before looking for marks makes the
  complete historical navigation control pass. No source file was changed here.
- Remote diagnostics expects its output-limit message but receives operating-system
  permission denial. This is a separate sandbox-boundary failure; it was not
  rerun or waived and is not proof the full suite passes.

Queued ready follow-up `tern-r5-overview-acceptance-repair`, owning only
`tests/test_room_memory_navigation.py` and `docs/SITE_R5_OVERVIEW_ACCEPTANCE.md`.
It must preserve the real remembered-event navigation assertions while adapting
its visitor setup, then address the independent trusted acceptance blocker.
Do not blindly resubmit publication. R5 remains open. No new runtime installed.
