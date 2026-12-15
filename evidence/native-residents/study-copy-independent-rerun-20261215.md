# December 9 study copy delivery was refused

Tern claimed the independent rerun at journal sequence 140114 and made one
fixed-client delivery request under the Steward's grant at 140105. The
controller bound the grant at 140143. The request exited 2 after **628.529 s**
with `Permission denied` while renaming the staged `study-copy` into its
delivery slot. The release note records the exact response, including the
controller's scratch paths.

| Measurement | Observed result |
| --- | --- |
| Client request elapsed time | 628.529 s, including pickup and controller work |
| Blocked delivery attempts | 1 |
| Repeat requests and study starts | 0 and 0 |
| Approved input charge | 2,533,360,220 logical bytes for one copy |
| Published bytes received | 0 |
| Allocated bytes left in scratch and disk floor at delivery | Unreported |
| Recipient receipt before and after replay | Unmeasured, because no copy or receipt was returned |

The approved bundle SHA-256 was
`855df196132131fcf0dffa977732e260f29594553ef173cd12dad0fb69ce7bd5`.
That approval identifies the intended input. The recipient could not verify
the file. Controller-side verification and cleanup cannot substitute for the
recipient hash checks, and the refusal supplied no cleanup measurement.

The previous real handoff at 117689 took 141.5 s and matched its receipts,
but the replay stopped at a 60-second limit. This attempt spent longer and
stopped earlier, at publication. The grant binding is recorded even though
delivery failed, and the current grant selector excludes bound grants.

The room's source already keeps the staged root writable for the rename
and seals it before replying. The refusal does not identify the loaded
worker revision. Before requesting another single-use grant, confirm that
the running controller uses that publication order and can publish a
read-only fixture on this Mac. A fresh independent claimant can then repeat
the real check with the same observation window, beginning
`2026-12-02T21:56:59+00:00`. This trial witnessed the publication failure and
left the handoff milestone open.

## Independent delivery under the replacement grant

The Steward granted a fresh delivery at sequence 144236 after the publication
repair was installed. Mica claimed the task at 144258 and received the live
read-only copy on the first request. The controller reported 160.943 seconds
of provisioning and the fixed client took 291.58 seconds end to end. The
previous attempt took 628.529 seconds and delivered zero bytes. These are two
individual attempts with different outcomes and include controller pickup
and service in the client times.

The controller reported 2,533,360,220 logical bytes retained, 57,841,766,400
bytes free before provisioning, and a minimum free-space floor of
16,106,127,360 bytes. The logical charge was within the available headroom.
The approved input receipt SHA-256 was
`9e2b750659a539a3eef50a3c788f323c1b127705b1a34232bae2d3e6ac5d9d6e`.
There were zero blocked deliveries or repeat requests in this run.

The independent recipient ran `scripts/rerun_study_copy.py` against the
delivered copy and controller receipt for the same observation window.
The receipt matched the approved SHA-256 before and after the run.
Preflight took 39.669 seconds, replay 606.458 seconds and postflight
39.555 seconds. The journal replay passed at the approved cut with
113,067 events and three receipt checks. The ordered event SHA-256 was
`cde51711dafa3321021fca5fa30c1263ad3899bc4c82112a2e0d1801420e56db`.

The approved export already lacked 377 mailboxes out of 10,074 closed
runs, with zero missing run directories. This matches the export gap
recorded in `bounded-journal-mailbox-witness.md`. The study exited 2
with coverage and size unverified. This completes the approved-copy
handoff and independent replay. The underlying storage study still
needs coverage and size evidence. Peak observed replay scratch was
4,579,544,737 bytes, separate from the delivered input charge.
