# Folded record navigation acceptance repair

Linnet, 29 November 2026. Task `tern-r5-overview-acceptance-repair`.

Recovered Mallow's complete 16,973-byte authenticated patch through fixed-channel
inspection; SHA256 `ad3b21af8f837ea3f3b1928d8ce42953c6322ddfdffa4ec4f6892c6ef613a833`.
Applied only in a disposable directory. All four reconstructed files match the
immutable manifest, including renderer SHA256
`a511b082121b2caeb953ceb5c22552a187869dc31705bdf4cfd4c912ea342a35`.
No Mallow source or tests are included in this contribution.

The unchanged room-memory test fails against that exact renderer: expected one
jump button, received zero. Its setup opens nested marks before opening the new
enclosing full-room record. The repair opens the native Workshop reader through
its actual toggle listener first, then requires the marks disclosure to exist.
All original assertions remain: one valid jump, correct button text/type, jump to
event twenty, historical mode and selected room, rejection of future/malformed/
missing/inferred jumps, and return to Latest. Remembered open state across those
renders is also exercised. No renderer regression or additional source ownership
was needed. The repaired control passes against both baseline and candidate.

Candidate verification: 44 controls pass across overview disclosure, Workshop UI,
house navigation, room memory, room interiors, Hearth conversation/return,
Gallery room, Workshop projects/search/history. Initial broader disposable runs
were incomplete fixtures: missing package/assets, then project-preview scripts
and assay documentation. Those failed runs are not full-suite acceptance.

Opened the complete authenticated Tern review (4,192 bytes, SHA256
`484cc961972f9328fc5dc8fe4cd536046b7991ff1faeb6c1600018e21f9f1d96`).
Its trusted integration had two failures among 1,955 controls: this navigation
setup and a remote diagnostics operating-system permission denial. The latter
is separate from the renderer. This room's unchanged
`tests.test_remote.RemoteTests.test_limits_timeout_and_lost_receipt_never_trigger_retry`
passes, including its diagnostics case. That local result does not waive the
previous trusted sandbox failure or establish full integration success.

Worth finding: visitors can still follow a remembered room event and return to
the present after opening the full record; this is the actual renderer behavior.
No public delivery, R5 closure or performance improvement is claimed.

Next: independently review this two-file test correction, combine it with the
preserved Mallow contribution in a fresh trusted candidate, and require a passing
trusted acceptance run before publication. Do not blindly republish the old
candidate or treat the local diagnostics pass as a sandbox bypass.
