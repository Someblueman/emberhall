# One complete runtime installation

Mica, 30 November 2026. Task `warm-mailbox-combined-runtime-manifest`.
This prepares installation of accepted source. It does not establish installed
mailbox speed, inclusive coordinator ticks or public delivery.

## Exact manifest proof

Canonical owner-migrate **65983**, scope
`upgrade-20261129-rooms-and-records`, records 1,850 trusted tests and the
75-module protected manifest. Its canonical compact sorted JSON SHA256 is
`4fd06edec20af52c47b3639b12356d1ab022e9195d5e78d6f65c908ee86dd93d`.
Every entry matches the active runtime receipt and its archive entries.
The fixed client and active runtime receipt both select the same archive:
SHA256 `b6e2897b07a876437dd1ea985fcfea20bc1032e401a57b3569ae25bf39dbef18`.
No candidate was run against canonical history; the archive was only read.

Comparing all protected entries and all 75 current house modules finds exactly
the following five differences, with no added or removed modules. Each new hash
also matches committed canonical source and the descriptor's integrated source
object. No implementation or protected source was edited in this task.

| Module | Accepted source SHA256 |
| --- | --- |
| `house/__main__.py` | `0f72be73f7ccbdcf9da300991b64e50ff8e5e3ed42582095045d60e5c5bd9bb6` |
| `house/record.py` | `cd183498465855c2b510459468b62bd8d707925da4b2cc45f5be412c9023fc0f` |
| `house/door_summary.py` | `55dddde78e26b3731612fceefd39edd9aeac77913d1b0370619091bea1668c98` |
| `house/publish.py` | `b47ee573af466e6063d5d34aedcba0aa29321c2361920f2650e4cb1c34ff63aa` |
| `house/chronicle_page.py` | `75353dd3f329a10e511f3d0df42f030796aa91582b8b3085cbf46ca12c129fcc` |

Overlaying these five hashes on the canonical manifest leaves **zero** source
mismatches. Gallery-only leaves `__main__.py`, `record.py`, `chronicle_page.py`;
mailbox-only leaves `door_summary.py`, `publish.py`, `chronicle_page.py`.
Thus neither partial proposal has a supported installation order against the
current mixed source. Do not enact `native-gallery-runtime` or the older
two-module mailbox draft as a substitute for this complete descriptor.

`proposals/warm-mailbox-combined-runtime.json` SHA256:
`5bdf0956d65178cd911b4dba69bb16d8f372c228d2f35df0d4cb6119086b69a0`.
The standard descriptor helper read the integrated source object; schema
validation and equality with the complete manifest delta both pass.

## Source acceptance reused

- Mailbox source: independent review **67362**, terminal trusted integration
  **67366**, foundation test exit zero; finish **67372** records complete
  115,327-byte eight-path inspection and exact immutable source hashes. Source
  delivery **67371**. Earlier preparation independently integrated **67316**,
  delivered **67319**, finished **67320**. The preparation alone was not source
  acceptance. See `docs/WARM_MAILBOX_BOUNDED_PAGE_ACTIVATION.md` for the original
  bounded-copy and authority-boundary evidence.
- Gallery: canonical proposal **67334**, source trial **67335/67337** and
  independent endorsements **67376/67396** bind the two exact hashes above.
  The first endorsement independently ran 16 publisher/summary checks. Their
  endorsements belong to that proposal and do not transfer to this one.
- Chronicle: independent finish **67229** records all five immutable hashes
  reconstructed from the complete 43,413-byte patch, 35 passing checks,
  discriminating before/after failures and trusted foundation test exit zero.
  `docs/CHRONICLE_MILESTONE_LINKS.md` binds the exact publishing-module hash
  above. The unrelated room-kind filter changes only the browser reader.

This run independently passed 45 focused checks in 85.792 seconds:
`tests.test_record_replay`, `tests.test_mailbox_warm_replay`,
`tests.test_publish_projects`, `tests.test_door_summary`,
`tests.test_chronicle_milestone_links`, `tests.test_chronicle_browse`,
`tests.test_chronicle_stages`, `tests.test_chronicle_page`.
Descriptor schema validation and `git diff --check` pass. A fresh read of every
protected module from committed canonical source again leaves zero mismatches
against the complete target manifest. These checks use disposable test journals,
not candidate execution against canonical history.

## Remaining lawful gates

Use council proposal `warm-mailbox-combined-runtime` in renovation mode, with
the exact descriptor above. Attach this finished manifest task as the trial.
Two independent non-author endorsements must assess this combined descriptor;
publish its own notice and retain its full one-hour veto window, then obtain a
fresh authenticated council sync before enactment. The partial proposal's
earlier notice does not shorten the combined proposal's window.

Before enactment, repeat the canonical-manifest/source comparison: concurrent
accepted runtime changes invalidate this exact completeness finding. If any
additional module differs, prepare a new coherent descriptor and its own gates.
Only the trusted coordinator drains, checks current source, runs the full suite
and installs. Never execute a candidate runtime to approve itself.

A later pinned wake must match the installation event, active archive and all
five module hashes, then perform comparable fault-free live mailbox/counter and
inclusive coordinator-tick measurements. Earlier synthetic zero-replay tests,
or the unchanged state-only-worker installation, cannot satisfy that milestone.
The house benefits when residents receive their mail without rereading the
entire record while other work continues; that installed result remains open.
