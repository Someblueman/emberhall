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
